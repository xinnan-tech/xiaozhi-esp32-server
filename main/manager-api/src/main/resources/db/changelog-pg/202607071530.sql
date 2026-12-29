-- liquibase formatted sql


-- changeset tykechen:202607071530
CREATE TABLE IF NOT EXISTS ai_agent_snapshot (
    id varchar(32) COLLATE ci_ai NOT NULL,
    agent_id varchar(32) COLLATE ci_ai NOT NULL,
    user_id bigint DEFAULT NULL,
    version_no integer NOT NULL CHECK (version_no >= 0),
    snapshot_data jsonb NOT NULL DEFAULT '{}'::jsonb,
    changed_fields jsonb DEFAULT NULL,
    source varchar(32) COLLATE ci_ai DEFAULT 'config',
    restore_from_snapshot_id varchar(32) COLLATE ci_ai DEFAULT NULL,
    restore_from_version_no integer DEFAULT NULL CHECK (restore_from_version_no >= 0),
    creator bigint DEFAULT NULL,
    created_at timestamp(0) without time zone DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_snapshot IS '智能体配置快照表';
COMMENT ON COLUMN ai_agent_snapshot.id IS '快照ID';
COMMENT ON COLUMN ai_agent_snapshot.agent_id IS '智能体ID';
COMMENT ON COLUMN ai_agent_snapshot.user_id IS '所属用户ID';
COMMENT ON COLUMN ai_agent_snapshot.version_no IS '版本号';
COMMENT ON COLUMN ai_agent_snapshot.snapshot_data IS '快照数据';
COMMENT ON COLUMN ai_agent_snapshot.changed_fields IS '变更字段';
COMMENT ON COLUMN ai_agent_snapshot.source IS '快照来源';
COMMENT ON COLUMN ai_agent_snapshot.restore_from_snapshot_id IS '恢复来源快照ID';
COMMENT ON COLUMN ai_agent_snapshot.restore_from_version_no IS '恢复来源版本号';
COMMENT ON COLUMN ai_agent_snapshot.creator IS '创建者';
COMMENT ON COLUMN ai_agent_snapshot.created_at IS '创建时间';
CREATE UNIQUE INDEX uk_agent_version ON ai_agent_snapshot (agent_id, version_no);
CREATE INDEX idx_agent_created_at ON ai_agent_snapshot (agent_id, created_at);
CREATE INDEX idx_snapshot_user_created_at ON ai_agent_snapshot (user_id, created_at);
