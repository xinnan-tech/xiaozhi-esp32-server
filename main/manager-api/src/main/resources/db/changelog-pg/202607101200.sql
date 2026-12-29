-- liquibase formatted sql


-- changeset tykechen:202607101200
ALTER TABLE ai_agent_snapshot ADD COLUMN redaction_version smallint NOT NULL DEFAULT 0 CHECK (redaction_version >= 0);
COMMENT ON COLUMN ai_agent_snapshot.redaction_version IS '快照脱敏规则版本';
CREATE INDEX idx_snapshot_redaction_version_id ON ai_agent_snapshot (redaction_version, id);
