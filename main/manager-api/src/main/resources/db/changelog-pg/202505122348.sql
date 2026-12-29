-- 添加总结记忆字段
ALTER TABLE ai_agent ADD COLUMN summary_memory text COLLATE ci_ai;
COMMENT ON COLUMN ai_agent.summary_memory IS '总结记忆';

ALTER TABLE ai_agent_template ADD COLUMN summary_memory text COLLATE ci_ai;
COMMENT ON COLUMN ai_agent_template.summary_memory IS '总结记忆';
