package xiaozhi.modules.agent.service.impl;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import java.io.InputStream;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.util.List;
import java.util.Map;

import com.baomidou.mybatisplus.core.MybatisConfiguration;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.apache.ibatis.builder.xml.XMLMapperBuilder;
import org.apache.ibatis.mapping.ResultMapping;
import org.apache.ibatis.type.JdbcType;
import org.apache.ibatis.type.TypeHandler;
import org.junit.jupiter.api.Test;
import xiaozhi.modules.agent.Enums.AgentSnapshotField;
import xiaozhi.modules.agent.dto.AgentSnapshotDataDTO;
import xiaozhi.modules.agent.dto.AgentUpdateDTO;
import xiaozhi.modules.agent.entity.AgentEntity;

class SharedMcpSettingsTest {
    private final ObjectMapper json = new ObjectMapper();

    @Test
    void rejectsBadInputWithoutCoercingToolNames() throws Exception {
        for (String bad : List.of("{\"huiyu\":[1]}", "{\"huiyu\":[\" \" ]}", "{\"\":[]}", "{\"huiyu\":false}")) {
            String payload = "{\"mcpServerDisabledTools\":" + bad + "}";
            assertThrows(com.fasterxml.jackson.core.JsonProcessingException.class,
                    () -> json.readValue(payload, AgentUpdateDTO.class));
            assertThrows(com.fasterxml.jackson.core.JsonProcessingException.class,
                    () -> json.readValue(payload, AgentSnapshotDataDTO.class));
        }
        assertNull(json.readValue("{}", AgentUpdateDTO.class).getMcpServerDisabledTools());
        assertNull(json.readValue("{\"mcpServerDisabledTools\":null}", AgentUpdateDTO.class).getMcpServerDisabledTools());
        assertEquals(Map.of(), json.readValue("{\"mcpServerDisabledTools\":{}}", AgentUpdateDTO.class).getMcpServerDisabledTools());
    }

    @Test
    void restoringLegacySnapshotPreservesPolicyButExplicitEmptyClearsIt() throws Exception {
        AgentEntity role = new AgentEntity();
        var policy = Map.of("huiyu", List.of("emergency_call"));
        role.setMcpServerDisabledTools(policy);
        AgentSnapshotField.MCP_SERVER_DISABLED_TOOLS.applyTo(role, json.readValue("{}", AgentSnapshotDataDTO.class));
        assertEquals(policy, role.getMcpServerDisabledTools());
        AgentSnapshotField.MCP_SERVER_DISABLED_TOOLS.applyTo(role,
                json.readValue("{\"mcpServerDisabledTools\":{}}", AgentSnapshotDataDTO.class));
        assertEquals(Map.of(), role.getMcpServerDisabledTools());
    }

    @Test
    @SuppressWarnings("unchecked")
    void mapperReadsTheRolePolicyAsAnObjectAndWritesAnExplicitEmptyObject() throws Exception {
        String resource = "mapper/agent/AgentDao.xml";
        var config = new MybatisConfiguration();
        try (InputStream stream = getClass().getClassLoader().getResourceAsStream(resource)) {
            new XMLMapperBuilder(stream, config, resource, config.getSqlFragments()).parse();
        }
        String namespace = "xiaozhi.modules.agent.dao.AgentDao.";
        ResultMapping field = config.getResultMap(namespace + "AgentInfoMap").getResultMappings().stream()
                .filter(m -> "mcpServerDisabledTools".equals(m.getProperty())).findFirst().orElseThrow();
        var rs = mock(ResultSet.class);
        when(rs.getString(field.getColumn())).thenReturn("{\"huiyu\":[\"emergency_call\"]}");
        assertEquals(Map.of("huiyu", List.of("emergency_call")), field.getTypeHandler().getResult(rs, field.getColumn()));
        var role = new AgentEntity();
        role.setMcpServerDisabledTools(Map.of());
        var sql = config.getMappedStatement(namespace + "updateSnapshotFields").getBoundSql(Map.of("agent", role));
        assertTrue(sql.getSql().contains("mcp_server_disabled_tools = ?"));
        var param = sql.getParameterMappings().stream().filter(m -> "agent.mcpServerDisabledTools".equals(m.getProperty())).findFirst().orElseThrow();
        var ps = mock(PreparedStatement.class);
        ((TypeHandler<Object>)param.getTypeHandler()).setParameter(ps, 1, role.getMcpServerDisabledTools(), JdbcType.VARCHAR);
        verify(ps).setString(1, "{}");
    }
}
