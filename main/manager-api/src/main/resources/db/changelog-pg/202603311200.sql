-- 修改聊天内容字段类型
ALTER TABLE ai_agent_chat_history ALTER COLUMN content TYPE text COLLATE ci_ai;
COMMENT ON COLUMN ai_agent_chat_history.content IS '聊天内容';
