-- 智能体表添加小模型ID字段
ALTER TABLE ai_agent ADD COLUMN IF NOT EXISTS slm_model_id varchar(255) COLLATE ci_ai;
COMMENT ON COLUMN ai_agent.slm_model_id IS '小模型ID';

-- 创建聊天标题表
DROP TABLE IF EXISTS ai_agent_chat_title;
CREATE TABLE ai_agent_chat_title (
    id varchar(32) COLLATE ci_ai NOT NULL,
    session_id varchar(255) COLLATE ci_ai NOT NULL,
    title varchar(255) COLLATE ci_ai DEFAULT NULL,
    created_at timestamp(0) without time zone DEFAULT NULL,
    updated_at timestamp(0) without time zone DEFAULT NULL,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_chat_title IS '智能体聊天标题表';
COMMENT ON COLUMN ai_agent_chat_title.id IS '主键ID';
COMMENT ON COLUMN ai_agent_chat_title.session_id IS '会话ID';
COMMENT ON COLUMN ai_agent_chat_title.title IS '聊天标题';
COMMENT ON COLUMN ai_agent_chat_title.created_at IS '创建时间';
COMMENT ON COLUMN ai_agent_chat_title.updated_at IS '更新时间';
CREATE INDEX idx_chat_title_session_id ON ai_agent_chat_title (session_id);
