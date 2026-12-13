package xiaozhi.modules.config.service.impl;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.anyBoolean;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import xiaozhi.common.constant.Constant;
import xiaozhi.common.redis.RedisUtils;
import xiaozhi.modules.agent.dao.AgentVoicePrintDao;
import xiaozhi.modules.agent.service.AgentContextProviderService;
import xiaozhi.modules.agent.service.AgentMcpAccessPointService;
import xiaozhi.modules.agent.service.AgentPluginMappingService;
import xiaozhi.modules.agent.service.AgentService;
import xiaozhi.modules.agent.service.AgentTemplateService;
import xiaozhi.modules.agent.vo.AgentInfoVO;
import xiaozhi.modules.correctword.service.CorrectWordFileService;
import xiaozhi.modules.device.entity.DeviceEntity;
import xiaozhi.modules.device.service.DeviceService;
import xiaozhi.modules.model.service.ModelConfigService;
import xiaozhi.modules.sys.service.SysParamsService;
import xiaozhi.modules.timbre.service.TimbreService;
import xiaozhi.modules.voiceclone.service.VoiceCloneService;

@ExtendWith(MockitoExtension.class)
class ConfigServiceImplGetAgentModelsDisabledToolsTest {

    private static final String MAC = "00:11:22:33:44:55";
    private static final String AGENT_ID = "agent-id";

    @Mock
    private SysParamsService sysParamsService;
    @Mock
    private DeviceService deviceService;
    @Mock
    private ModelConfigService modelConfigService;
    @Mock
    private AgentService agentService;
    @Mock
    private AgentTemplateService agentTemplateService;
    @Mock
    private RedisUtils redisUtils;
    @Mock
    private TimbreService timbreService;
    @Mock
    private AgentPluginMappingService agentPluginMappingService;
    @Mock
    private AgentMcpAccessPointService agentMcpAccessPointService;
    @Mock
    private AgentContextProviderService agentContextProviderService;
    @Mock
    private VoiceCloneService cloneVoiceService;
    @Mock
    private AgentVoicePrintDao agentVoicePrintDao;
    @Mock
    private CorrectWordFileService correctWordFileService;

    @InjectMocks
    private ConfigServiceImpl configService;

    private AgentInfoVO stubAgent() {
        AgentInfoVO agent = new AgentInfoVO();
        agent.setId(AGENT_ID);
        agent.setAgentName("agent");
        // 跳过插件参数块
        agent.setIntentModelId("Intent_nointent");
        return agent;
    }

    private void stubCommonPath(AgentInfoVO agent) {
        when(redisUtils.get(anyString())).thenReturn(null);
        DeviceEntity device = new DeviceEntity();
        device.setAgentId(AGENT_ID);
        when(deviceService.getDeviceByMacAddress(MAC)).thenReturn(device);
        when(agentService.getAgentByIdForServerAccess(AGENT_ID)).thenReturn(agent);
        when(sysParamsService.getValue("device_max_output_size", true)).thenReturn("500");
        when(sysParamsService.getValue(Constant.SERVER_VOICE_PRINT, true)).thenReturn("null");
        when(agentMcpAccessPointService.getAgentMcpAccessAddress(AGENT_ID))
                .thenReturn("ws://127.0.0.1:8000/mcp/?token=t");
    }

    @Test
    void deliversDisabledToolsAlongsideMcpEndpoint() {
        AgentInfoVO agent = stubAgent();
        agent.setMcpEndpointDisabledTools(List.of("emergency_call"));
        agent.setMcpServerDisabledTools(Map.of("huiyu", List.of("call")));
        stubCommonPath(agent);

        Map<String, Object> result = configService.getAgentModels(MAC, Map.of());

        assertEquals(List.of("emergency_call"), result.get("mcp_endpoint_disabled_tools"));
        assertEquals(Map.of("huiyu", List.of("call")), result.get("mcp_server_disabled_tools"));
        assertTrue(((String) result.get("mcp_endpoint")).contains("/call/"));
    }

    @Test
    void deliversEmptyListWhenNoneDisabled() {
        AgentInfoVO agent = stubAgent();
        stubCommonPath(agent);

        Map<String, Object> result = configService.getAgentModels(MAC, Map.of());

        assertEquals(List.of(), result.get("mcp_endpoint_disabled_tools"));
        assertEquals(Map.of(), result.get("mcp_server_disabled_tools"));
    }
}
