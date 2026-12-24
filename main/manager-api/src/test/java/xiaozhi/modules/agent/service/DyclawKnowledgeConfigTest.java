package xiaozhi.modules.agent.service;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.util.Base64;
import java.util.HashMap;
import java.util.Map;

import org.junit.jupiter.api.Test;

import xiaozhi.common.exception.RenException;
import xiaozhi.common.utils.JsonUtils;
import xiaozhi.modules.agent.dto.AgentUpdateDTO;
import xiaozhi.modules.agent.entity.AgentPluginMapping;

class DyclawKnowledgeConfigTest {
    private static final String URL = "https://dyclaw.example.invalid";
    private static final String OTHER_URL = "https://second.example.invalid:8443";
    private static final String SESSION = "12345678-1234-4321-8234-123456789abc";
    private static final String OTHER_SESSION = "9a57ff6d-6cc9-4162-a381-da717dd8a58f";
    private final DyclawKnowledgeConfig config = new DyclawKnowledgeConfig(
            Base64.getEncoder().encodeToString(new byte[32]), URL + ", " + OTHER_URL);

    @Test
    void storesPasswordSeparatelyAndOnlyReceivesItOnTheWriteDto() {
        AgentUpdateDTO.FunctionInfo input = JsonUtils.parseObject("{\"dyclawPassword\":\"test-secret\"}",
                AgentUpdateDTO.FunctionInfo.class);
        AgentPluginMapping mapping = mapping("first");
        Map<String, Object> params = new HashMap<>(params(URL, "test-user", SESSION));
        params.put("password", "must-not-be-persisted");
        config.prepareSave(mapping, null, params, input.getDyclawPassword());
        assertEquals("test-secret", config.runtimeParams(mapping).get("password"));
        assertFalse(mapping.getParamInfo().contains("password"));
        assertFalse(mapping.getDyclawPasswordCiphertext().contains("test-secret"));
        assertFalse(JsonUtils.toJsonString(mapping).contains(mapping.getDyclawPasswordCiphertext()));
        assertFalse(mapping.toString().contains(mapping.getDyclawPasswordCiphertext()));
        assertFalse(JsonUtils.toJsonString(input).contains("test-secret"));
        assertFalse(input.toString().contains("test-secret"));
    }

    @Test
    void retainsAnExistingPasswordWhenOnlyTheSessionChangesAndReplacesItWhenEntered() {
        AgentPluginMapping first = mapping("first");
        config.prepareSave(first, null, params(URL, "test-user", SESSION), "first-secret");
        AgentPluginMapping updated = mapping("first");
        config.prepareSave(updated, first, params(URL + "/", "test-user", OTHER_SESSION), "");
        assertEquals(first.getDyclawPasswordCiphertext(), updated.getDyclawPasswordCiphertext());
        assertEquals("first-secret", config.runtimeParams(updated).get("password"));
        assertEquals(OTHER_SESSION, config.runtimeParams(updated).get("knowledge_session_id"));
        config.prepareSave(updated, first, params(URL, "test-user", OTHER_SESSION), "new-secret");
        assertNotEquals(first.getDyclawPasswordCiphertext(), updated.getDyclawPasswordCiphertext());
        assertEquals("new-secret", config.runtimeParams(updated).get("password"));
    }

    @Test
    void neverReusesCredentialsForAnotherAgentOrLoginOrigin() {
        AgentPluginMapping first = mapping("first");
        config.prepareSave(first, null, params(URL, "first-user", SESSION), "first-secret");
        AgentPluginMapping second = mapping("second");
        config.prepareSave(second, null, params(OTHER_URL, "second-user", OTHER_SESSION), "second-secret");
        assertEquals("second-user", config.runtimeParams(second).get("username"));
        assertEquals("second-secret", config.runtimeParams(second).get("password"));
        assertEquals(OTHER_SESSION, config.runtimeParams(second).get("knowledge_session_id"));
        assertThrows(RenException.class,
                () -> config.prepareSave(second, first, params(URL, "first-user", SESSION), null));
        assertThrows(RenException.class,
                () -> config.prepareSave(mapping("first"), first, params(OTHER_URL, "first-user", SESSION), null));
        assertNull(DyclawKnowledgeConfig.reusablePassword("first", params(URL, "different-user", SESSION), first));
        second.setParamInfo(first.getParamInfo());
        second.setDyclawPasswordCiphertext(first.getDyclawPasswordCiphertext());
        assertNull(config.runtimeParams(second).get("password"));
    }

    @Test
    void rejectsUnapprovedUrlsAndIncompleteConfiguration() {
        assertThrows(RenException.class, () -> config.prepareSave(mapping("first"), null,
                params("https://not-approved.invalid", "test-user", SESSION), "test-secret"));
        assertThrows(RenException.class, () -> config.prepareSave(mapping("first"), null,
                params(URL, "test-user", "invalid-session-id"), "test-secret"));
        assertThrows(RenException.class, () -> config.prepareSave(mapping("first"), null,
                params(URL, "test-user", SESSION), null));
    }

    private static Map<String, Object> params(String url, String username, String session) {
        return Map.of("url", url, "username", username, "knowledge_session_id", session);
    }

    private static AgentPluginMapping mapping(String agentId) {
        AgentPluginMapping mapping = new AgentPluginMapping();
        mapping.setAgentId(agentId);
        mapping.setPluginId(DyclawKnowledgeConfig.PLUGIN_ID);
        return mapping;
    }
}
