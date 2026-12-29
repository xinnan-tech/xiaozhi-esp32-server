-- liquibase formatted sql


-- changeset xiaozhi:202512041515
CREATE TABLE ai_agent_context_provider (
    id varchar(32) COLLATE ci_ai NOT NULL,
    agent_id varchar(32) COLLATE ci_ai NOT NULL,
    context_providers jsonb,
    creator bigint,
    created_at timestamp(0) without time zone,
    updater bigint,
    updated_at timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_context_provider IS '智能体上下文源配置表';
COMMENT ON COLUMN ai_agent_context_provider.id IS '主键';
COMMENT ON COLUMN ai_agent_context_provider.agent_id IS '智能体ID';
COMMENT ON COLUMN ai_agent_context_provider.context_providers IS '上下文源配置';
COMMENT ON COLUMN ai_agent_context_provider.creator IS '创建者';
COMMENT ON COLUMN ai_agent_context_provider.created_at IS '创建时间';
COMMENT ON COLUMN ai_agent_context_provider.updater IS '更新者';
COMMENT ON COLUMN ai_agent_context_provider.updated_at IS '更新时间';
CREATE INDEX idx_agent_id ON ai_agent_context_provider (agent_id);
