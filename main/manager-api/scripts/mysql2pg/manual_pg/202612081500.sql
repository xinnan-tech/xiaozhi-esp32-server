-- 给智能体表新增MCP工具开关字段
ALTER TABLE ai_agent ADD COLUMN IF NOT EXISTS mcp_endpoint_disabled_tools jsonb;
COMMENT ON COLUMN ai_agent.mcp_endpoint_disabled_tools IS 'MCP接入点禁用的原始工具名数组；NULL或空数组表示不禁用';
ALTER TABLE ai_agent ADD COLUMN IF NOT EXISTS mcp_server_disabled_tools jsonb;
COMMENT ON COLUMN ai_agent.mcp_server_disabled_tools IS '共享MCP服务键到禁用工具原名数组的映射';
