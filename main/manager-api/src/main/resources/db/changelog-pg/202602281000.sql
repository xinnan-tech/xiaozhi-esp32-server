-- 标签表
CREATE TABLE IF NOT EXISTS ai_agent_tag (
    id varchar(32) COLLATE ci_ai NOT NULL,
    tag_name varchar(64) COLLATE ci_ai NOT NULL,
    sort integer DEFAULT 0 CHECK (sort >= 0),
    creator bigint,
    created_at timestamp(0) without time zone,
    updater bigint,
    updated_at timestamp(0) without time zone,
    deleted smallint DEFAULT 0,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_tag IS '智能体标签表';
COMMENT ON COLUMN ai_agent_tag.id IS '主键';
COMMENT ON COLUMN ai_agent_tag.tag_name IS '标签名称';
COMMENT ON COLUMN ai_agent_tag.sort IS '排序';
COMMENT ON COLUMN ai_agent_tag.creator IS '创建者';
COMMENT ON COLUMN ai_agent_tag.created_at IS '创建时间';
COMMENT ON COLUMN ai_agent_tag.updater IS '更新者';
COMMENT ON COLUMN ai_agent_tag.updated_at IS '更新时间';
COMMENT ON COLUMN ai_agent_tag.deleted IS '删除标记';
CREATE UNIQUE INDEX uk_tag_name ON ai_agent_tag (tag_name);
CREATE INDEX ai_agent_tag_idx_sort ON ai_agent_tag (sort);

-- 智能体标签关联表
CREATE TABLE IF NOT EXISTS ai_agent_tag_relation (
    id varchar(32) COLLATE ci_ai NOT NULL,
    agent_id varchar(32) COLLATE ci_ai NOT NULL,
    tag_id varchar(32) COLLATE ci_ai NOT NULL,
    creator bigint,
    created_at timestamp(0) without time zone,
    updater bigint,
    updated_at timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_tag_relation IS '智能体标签关联表';
COMMENT ON COLUMN ai_agent_tag_relation.id IS '主键';
COMMENT ON COLUMN ai_agent_tag_relation.agent_id IS '智能体ID';
COMMENT ON COLUMN ai_agent_tag_relation.tag_id IS '标签ID';
COMMENT ON COLUMN ai_agent_tag_relation.creator IS '创建者';
COMMENT ON COLUMN ai_agent_tag_relation.created_at IS '创建时间';
COMMENT ON COLUMN ai_agent_tag_relation.updater IS '更新者';
COMMENT ON COLUMN ai_agent_tag_relation.updated_at IS '更新时间';
CREATE UNIQUE INDEX uk_agent_tag ON ai_agent_tag_relation (agent_id, tag_id);
CREATE INDEX ai_agent_tag_relation_idx_agent_id ON ai_agent_tag_relation (agent_id);
CREATE INDEX idx_tag_id ON ai_agent_tag_relation (tag_id);
