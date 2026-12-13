package xiaozhi.modules.agent.service.impl;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.CALLS_REAL_METHODS;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.Arrays;
import java.util.Locale;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.context.ApplicationContext;
import org.springframework.context.MessageSource;
import org.springframework.test.util.ReflectionTestUtils;

import xiaozhi.common.exception.RenException;
import xiaozhi.common.utils.SpringContextUtils;
import xiaozhi.modules.agent.dao.AgentDao;
import xiaozhi.modules.agent.service.AgentContextProviderService;
import xiaozhi.modules.agent.service.AgentService;
import xiaozhi.modules.agent.service.AgentSnapshotService;
import xiaozhi.modules.agent.vo.AgentInfoVO;
import xiaozhi.modules.correctword.service.CorrectWordFileService;

/**
 * 智能体归属校验的入口约定。
 *
 * <p>原先只有一个无 userId 的 {@code getAgentById(String)}，它会「有登录态才校验归属」——
 * 管理端一旦误用它，service 层就静默放行，防护只剩上游 Shiro filter 一层。
 * 现在把这个入口拆开：
 * <ul>
 *   <li>{@code getAgentById(id, userId)} —— 管理端专用，强制校验归属；</li>
 *   <li>{@code getAgentByIdForServerAccess(id)} —— 服务间链路专用，明确不校验归属。</li>
 * </ul>
 */
class AgentServiceOwnershipTest {

    /**
     * RenException 的消息走 MessageUtils，需要一个 messageSource bean；
     * 这里用 mock 顶上，不起 Spring 上下文。
     */
    @BeforeEach
    void setUp() {
        MessageSource messageSource = mock(MessageSource.class);
        when(messageSource.getMessage(anyString(), any(), any(Locale.class))).thenReturn("无权限");
        ApplicationContext context = mock(ApplicationContext.class);
        when(context.getBean("messageSource")).thenReturn(messageSource);
        SpringContextUtils.applicationContext = context;
    }

    private AgentServiceImpl serviceWithAgent(String agentId, Long ownerUserId) {
        AgentInfoVO agent = new AgentInfoVO();
        agent.setId(agentId);
        agent.setUserId(ownerUserId);

        AgentServiceImpl service = mock(AgentServiceImpl.class, CALLS_REAL_METHODS);
        AgentDao agentDao = mock(AgentDao.class);
        when(agentDao.selectAgentInfoById(agentId)).thenReturn(agent);

        ReflectionTestUtils.setField(service, "agentDao", agentDao);
        ReflectionTestUtils.setField(service, "agentContextProviderService",
                mock(AgentContextProviderService.class));
        ReflectionTestUtils.setField(service, "correctWordFileService",
                mock(CorrectWordFileService.class));
        ReflectionTestUtils.setField(service, "agentSnapshotService",
                mock(AgentSnapshotService.class));
        return service;
    }

    /**
     * 接口上不应再保留「不传 userId 就不校验归属」的重载。
     */
    @Test
    void serviceInterfaceHasNoUnauthenticatedLookupOverload() {
        assertFalse(
                Arrays.stream(AgentService.class.getMethods())
                        .anyMatch(m -> "getAgentById".equals(m.getName()) && m.getParameterCount() == 1),
                "AgentService 不应保留单参 getAgentById");
    }

    /**
     * 服务间入口必须是显式命名的，调用点一眼能看出它不校验归属。
     */
    @Test
    void serverAccessLookupIsExplicitlyNamed() {
        assertTrue(
                Arrays.stream(AgentService.class.getMethods())
                        .anyMatch(m -> "getAgentByIdForServerAccess".equals(m.getName())
                                && m.getParameterCount() == 1),
                "AgentService 应提供 getAgentByIdForServerAccess(String)");
    }

    /**
     * 管理端入口必须强制校验归属：非属主拿不到。
     */
    @Test
    void userScopedLookupRejectsNonOwner() {
        AgentServiceImpl service = serviceWithAgent("agent-1", 7L);

        assertThrows(RenException.class, () -> service.getAgentById("agent-1", 8L));
    }

    /**
     * 属主可以正常读取。
     */
    @Test
    void userScopedLookupAllowsOwner() {
        AgentServiceImpl service = serviceWithAgent("agent-1", 7L);

        assertNotNull(service.getAgentById("agent-1", 7L));
    }

    /**
     * 服务间入口不校验归属 —— 它的凭证由 server.secret 承担，
     * 这条链路（Python 端拉配置、生成聊天摘要/标题）没有用户登录态。
     */
    @Test
    void serverAccessLookupDoesNotCheckOwnership() {
        AgentServiceImpl service = serviceWithAgent("agent-1", 7L);

        assertNotNull(service.getAgentByIdForServerAccess("agent-1"));
    }
}
