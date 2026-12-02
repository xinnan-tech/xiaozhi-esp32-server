package xiaozhi.modules.agent.controller;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import xiaozhi.modules.agent.dto.AgentChatSessionDTO;
import xiaozhi.modules.security.config.WebMvcConfig;

@DisplayName("聊天时间在 JSON 中的输出形态")
class AgentChatTimeOutputTest {

    /** 真实时刻 2026-07-10T13:21:42Z，即北京时间 21:21:42 */
    private static final Instant INSTANT = Instant.parse("2026-07-10T13:21:42Z");
    private static final long EPOCH_MILLIS = INSTANT.toEpochMilli();
    private static final ZoneId DISPLAY_ZONE = ZoneId.of("Asia/Shanghai");

    @Test
    @DisplayName("会话 DTO：时间戳序列化为字符串，兼容字段保持旧墙钟文本")
    void sessionPayloadKeepsBothFields() {
        AgentChatSessionDTO session = new AgentChatSessionDTO();
        session.setCreatedAtTimestamp(EPOCH_MILLIS);
        session.setCreatedAt(LocalDateTime.ofInstant(INSTANT, DISPLAY_ZONE));

        JsonNode payload = objectMapper().valueToTree(session);

        assertTrue(payload.path("createdAtTimestamp").isTextual(), "Long 时间戳必须序列化为字符串");
        assertEquals(EPOCH_MILLIS, Long.parseLong(payload.path("createdAtTimestamp").asText()));
        assertEquals("2026-07-10 21:21:42", payload.path("createdAt").asText(),
                "兼容字段必须保持旧契约，否则旧客户端时间会变样");
    }

    @Test
    @DisplayName("会话 DTO：时间缺失时两个字段都为空，不变成 1970")
    void sessionPayloadKeepsNulls() {
        JsonNode payload = objectMapper().valueToTree(new AgentChatSessionDTO());

        assertTrue(payload.path("createdAtTimestamp").isNull());
        assertTrue(payload.path("createdAt").isNull());
    }

    private ObjectMapper objectMapper() {
        return new WebMvcConfig().jackson2HttpMessageConverter().getObjectMapper();
    }
}
