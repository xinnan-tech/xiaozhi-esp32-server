package xiaozhi.modules.agent.service.impl;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.sql.Timestamp;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;

import org.apache.ibatis.executor.Executor;
import org.apache.ibatis.mapping.BoundSql;
import org.apache.ibatis.mapping.MappedStatement;
import org.apache.ibatis.session.ResultHandler;
import org.apache.ibatis.session.RowBounds;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

import com.baomidou.mybatisplus.extension.plugins.MybatisPlusInterceptor;
import com.baomidou.mybatisplus.extension.plugins.inner.InnerInterceptor;

import xiaozhi.common.constant.Constant;
import xiaozhi.common.page.PageData;
import xiaozhi.modules.agent.dto.AgentChatHistoryDTO;
import xiaozhi.modules.agent.dto.AgentChatSessionDTO;
import xiaozhi.modules.agent.service.AgentChatHistoryService;
import xiaozhi.testsupport.IntegrationTestEnvironment;

/**
 * 聊天时间戳的端到端回归：真连 MySQL，连接时区固定为 Asia/Shanghai；
 * 读取时若用 {@code LocalDateTime.atZone(ZoneOffset.UTC)} 手工贴时区，断言会偏 8 小时。
 */
@SpringBootTest
@ActiveProfiles("dev")
@Transactional
@DisplayName("聊天记录时间戳的跨时区端到端回归")
class AgentChatTimestampIntegrationTest {

    /** 固定时刻 2026-07-10T13:21:42.123Z，即北京时间 21:21:42.123 */
    private static final long WRITTEN_INSTANT = 1783689702123L;

    /** 同一时刻在 +08 连接时区下应当呈现的墙钟 */
    private static final LocalDateTime WALL_CLOCK_IN_SHANGHAI = LocalDateTime.of(2026, 7, 10, 21, 21, 42, 123_000_000);

    @BeforeAll
    static void checkDependencies() {
        IntegrationTestEnvironment.requireDatabaseAndRedis();
    }

    /**
     * 不改配置文件，只把这次测试的数据源连接时区换成 +08。
     * 这样即便本地 dev 配置写成 UTC，也能复现生产（+08）的读取口径。
     */
    @DynamicPropertySource
    static void connectWithNonUtcTimezone(DynamicPropertyRegistry registry) {
        String url = IntegrationTestEnvironment.resolveDatasourceUrl();
        if (url == null || url.isBlank()) {
            return;
        }
        String shanghai = withServerTimezone(url, "Asia/Shanghai");
        registry.add("spring.datasource.druid.url", () -> shanghai);
        registry.add("spring.datasource.url", () -> shanghai);
    }

    @Autowired
    private AgentChatHistoryService agentChatHistoryService;

    @Autowired
    private JdbcTemplate jdbc;

    @Autowired
    private MybatisPlusInterceptor mybatis;

    @Test
    @DisplayName("会话时间戳等于写入时刻，而不是被时区平移过的值")
    void sessionTimestampPointsToWrittenInstant() {
        String agentId = uniqueId("agent");
        String sessionId = uniqueId("session");
        insertMessage(agentId, sessionId, WRITTEN_INSTANT);

        PageData<AgentChatSessionDTO> page = agentChatHistoryService.getSessionListByAgentId(
                Map.of("agentId", agentId, Constant.PAGE, 1, Constant.LIMIT, 10));

        assertEquals(1, page.getList().size(), "应当只有一条会话");
        AgentChatSessionDTO session = page.getList().get(0);
        assertEquals(WRITTEN_INSTANT, session.getCreatedAtTimestamp(),
                "会话时间戳必须是写入时的绝对时刻；偏 8 小时说明又在用 LocalDateTime 自己贴时区");
        assertEquals(WALL_CLOCK_IN_SHANGHAI, session.getCreatedAt(),
                "兼容字段要保持旧语义：+08 连接时区下读出的墙钟时间");
    }

    @Test
    @DisplayName("最近消息时间相同的会话按会话 ID 排序，翻页不会重复或遗漏")
    void tiedSessionTimestampsHaveStablePageOrder() {
        String agentId = uniqueId("agent");
        for (String sessionId : List.of("b", "a", "c")) {
            insertMessage(agentId, agentId + sessionId, WRITTEN_INSTANT);
        }
        insertMessage(agentId, agentId + "d", WRITTEN_INSTANT - 1);

        for (int page = 1; page <= 2; page++) {
            PageData<AgentChatSessionDTO> result = agentChatHistoryService.getSessionListByAgentId(
                    Map.of("agentId", agentId, Constant.PAGE, page, Constant.LIMIT, 2));
            assertEquals(4, result.getTotal());
            assertEquals(page == 1 ? List.of(agentId + "c", agentId + "b") : List.of(agentId + "a", agentId + "d"),
                    result.getList().stream().map(AgentChatSessionDTO::getSessionId).toList());
        }
    }

    @Test
    @Transactional(propagation = Propagation.NOT_SUPPORTED)
    @DisplayName("查询总数后新增会话，不会挤掉原本在末页的记录")
    void countAndRowsSeeTheSameSessions() {
        String agentId = uniqueId("agent");
        List<InnerInterceptor> original = new ArrayList<>(mybatis.getInterceptors());
        try {
            insertMessage(agentId, agentId + "a", WRITTEN_INSTANT);
            insertMessage(agentId, agentId + "b", WRITTEN_INSTANT + 1);
            // 分页插件已查完总数，执行列表查询前用另一条数据库连接提交新会话。
            mybatis.addInnerInterceptor(new InnerInterceptor() {
                @Override
                public void beforeQuery(Executor executor, MappedStatement statement, Object parameter,
                        RowBounds bounds, ResultHandler handler, BoundSql sql) {
                    if (statement.getId().endsWith(".selectSessionPage")
                            && parameter instanceof Map<?, ?> params && agentId.equals(params.get("agentId"))) {
                        CompletableFuture.runAsync(() -> insertMessage(agentId, agentId + "c", WRITTEN_INSTANT + 2))
                                .join();
                    }
                }
            });
            PageData<AgentChatSessionDTO> result = agentChatHistoryService.getSessionListByAgentId(
                    Map.of("agentId", agentId, Constant.PAGE, 1, Constant.LIMIT, 2));
            assertEquals(3, jdbc.queryForObject(
                    "SELECT COUNT(*) FROM ai_agent_chat_history WHERE agent_id = ?", Integer.class, agentId));
            assertEquals(2, result.getTotal());
            assertEquals(List.of(agentId + "b", agentId + "a"),
                    result.getList().stream().map(AgentChatSessionDTO::getSessionId).toList());
        } finally {
            mybatis.setInterceptors(original);
            jdbc.update("DELETE FROM ai_agent_chat_history WHERE agent_id = ?", agentId);
        }
    }

    @Test
    @DisplayName("消息时间戳等于写入时刻，与会话时间同源")
    void messageTimestampPointsToWrittenInstant() {
        String agentId = uniqueId("agent");
        String sessionId = uniqueId("session");
        insertMessage(agentId, sessionId, WRITTEN_INSTANT);

        List<AgentChatHistoryDTO> messages = agentChatHistoryService.getChatHistoryBySessionId(agentId, sessionId);

        assertEquals(1, messages.size(), "应当只有一条消息");
        assertEquals(WRITTEN_INSTANT, messages.get(0).getCreatedAtTimestamp());
        assertEquals(WRITTEN_INSTANT, messages.get(0).getCreatedAt().getTime(),
                "兼容字段要保持旧语义：与库里的绝对时刻一致");
    }

    /** 用 setTimestamp 写入，等于模拟应用侧按连接时区写库 */
    private void insertMessage(String agentId, String sessionId, long instant) {
        Timestamp timestamp = new Timestamp(instant);
        jdbc.update("INSERT INTO ai_agent_chat_history"
                + " (mac_address, agent_id, session_id, chat_type, content, created_at, updated_at)"
                + " VALUES (?, ?, ?, ?, ?, ?, ?)",
                "aa:bb:cc:dd:ee:ff", agentId, sessionId, 1, "时区回归测试", timestamp, timestamp);
    }

    private static String uniqueId(String prefix) {
        return prefix + "-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12);
    }

    /** 把连接串里的 serverTimezone 换成指定值，没有该参数就追加 */
    static String withServerTimezone(String url, String zone) {
        if (url.contains("serverTimezone=")) {
            return url.replaceAll("serverTimezone=[^&]*", "serverTimezone=" + zone);
        }
        String separator = url.contains("?") ? "&" : "?";
        return url + separator + "serverTimezone=" + zone;
    }
}
