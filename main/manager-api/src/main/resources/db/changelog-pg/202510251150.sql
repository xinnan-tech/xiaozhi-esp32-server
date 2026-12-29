-- 知识库表
DROP TABLE IF EXISTS ai_rag_dataset;

CREATE TABLE ai_rag_dataset (
    id varchar(32) COLLATE ci_ai NOT NULL,
    dataset_id varchar(64) COLLATE ci_ai NOT NULL,
    rag_model_id varchar(64) COLLATE ci_ai,
    name varchar(100) COLLATE ci_ai NOT NULL,
    description text COLLATE ci_ai,
    status smallint DEFAULT 1,
    creator bigint,
    created_at timestamp(0) without time zone,
    updater bigint,
    updated_at timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_rag_dataset IS '知识库表';
COMMENT ON COLUMN ai_rag_dataset.id IS '唯一标识';
COMMENT ON COLUMN ai_rag_dataset.dataset_id IS '知识库ID';
COMMENT ON COLUMN ai_rag_dataset.rag_model_id IS 'RAG模型配置ID';
COMMENT ON COLUMN ai_rag_dataset.name IS '知识库名称';
COMMENT ON COLUMN ai_rag_dataset.description IS '知识库描述';
COMMENT ON COLUMN ai_rag_dataset.status IS '状态：0停用 1启用';
COMMENT ON COLUMN ai_rag_dataset.creator IS '创建者';
COMMENT ON COLUMN ai_rag_dataset.created_at IS '创建时间';
COMMENT ON COLUMN ai_rag_dataset.updater IS '更新者';
COMMENT ON COLUMN ai_rag_dataset.updated_at IS '更新时间';
CREATE UNIQUE INDEX uk_dataset_id ON ai_rag_dataset (dataset_id);
CREATE INDEX idx_ai_rag_dataset_status ON ai_rag_dataset (status);
CREATE INDEX idx_ai_rag_dataset_creator ON ai_rag_dataset (creator);
CREATE INDEX idx_ai_rag_dataset_created_at ON ai_rag_dataset (created_at);
