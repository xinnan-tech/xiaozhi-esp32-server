-- 增加一下ragflow返回的参数（创建/查询知识库时返回）
ALTER TABLE ai_rag_dataset ADD COLUMN IF NOT EXISTS tenant_id varchar(32) COLLATE ci_ai DEFAULT NULL;
COMMENT ON COLUMN ai_rag_dataset.tenant_id IS '租户ID';
ALTER TABLE ai_rag_dataset ADD COLUMN IF NOT EXISTS avatar text COLLATE ci_ai DEFAULT NULL;
COMMENT ON COLUMN ai_rag_dataset.avatar IS '知识库头像 (Base64)';
ALTER TABLE ai_rag_dataset ADD COLUMN IF NOT EXISTS embedding_model varchar(50) COLLATE ci_ai DEFAULT NULL;
COMMENT ON COLUMN ai_rag_dataset.embedding_model IS '嵌入模型名称';
ALTER TABLE ai_rag_dataset ADD COLUMN IF NOT EXISTS permission varchar(20) COLLATE ci_ai DEFAULT 'me';
COMMENT ON COLUMN ai_rag_dataset.permission IS '权限设置：me/team';
ALTER TABLE ai_rag_dataset ADD COLUMN IF NOT EXISTS chunk_method varchar(50) COLLATE ci_ai DEFAULT NULL;
COMMENT ON COLUMN ai_rag_dataset.chunk_method IS '分块方法';
ALTER TABLE ai_rag_dataset ADD COLUMN IF NOT EXISTS parser_config text COLLATE ci_ai DEFAULT NULL;
COMMENT ON COLUMN ai_rag_dataset.parser_config IS '解析器配置 (JSON)';
ALTER TABLE ai_rag_dataset ADD COLUMN IF NOT EXISTS chunk_count bigint DEFAULT 0;
COMMENT ON COLUMN ai_rag_dataset.chunk_count IS '分块总数';
ALTER TABLE ai_rag_dataset ADD COLUMN IF NOT EXISTS document_count bigint DEFAULT 0;
COMMENT ON COLUMN ai_rag_dataset.document_count IS '文档总数';
ALTER TABLE ai_rag_dataset ADD COLUMN IF NOT EXISTS token_num bigint DEFAULT 0;
COMMENT ON COLUMN ai_rag_dataset.token_num IS '总 Token 数';

-- 文档表 (Shadow DB for RAGFlow)
-- 留存一份文档id，把ragflow远端文档id和本地id关联起来（只是备份一份元信息链接，实际上文件内容的存储还是在ragflow）
DROP TABLE IF EXISTS ai_rag_knowledge_document;
CREATE TABLE ai_rag_knowledge_document (
    id varchar(36) COLLATE ci_ai NOT NULL,
    dataset_id varchar(36) COLLATE ci_ai NOT NULL,
    document_id varchar(64) COLLATE ci_ai NOT NULL,
    name varchar(255) COLLATE ci_ai DEFAULT NULL,
    size bigint DEFAULT NULL,
    type varchar(20) COLLATE ci_ai DEFAULT NULL,
    chunk_method varchar(50) COLLATE ci_ai DEFAULT NULL,
    parser_config text COLLATE ci_ai,
    status varchar(10) COLLATE ci_ai DEFAULT '1',
    run varchar(32) COLLATE ci_ai DEFAULT 'UNSTART',
    progress double precision DEFAULT 0,
    thumbnail text COLLATE ci_ai,
    process_duration double precision DEFAULT 0,
    meta_fields text COLLATE ci_ai,
    source_type varchar(32) COLLATE ci_ai DEFAULT 'local',
    error text COLLATE ci_ai,
    chunk_count integer DEFAULT 0,
    token_count bigint DEFAULT 0,
    enabled smallint DEFAULT 1,
    creator bigint DEFAULT NULL,
    created_at timestamp(0) without time zone DEFAULT NULL,
    updated_at timestamp(0) without time zone DEFAULT NULL,
    last_sync_at timestamp(0) without time zone DEFAULT NULL,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_rag_knowledge_document IS '知识库文档表';
COMMENT ON COLUMN ai_rag_knowledge_document.id IS '本地唯一ID';
COMMENT ON COLUMN ai_rag_knowledge_document.dataset_id IS '知识库ID (关联 ai_rag_dataset)';
COMMENT ON COLUMN ai_rag_knowledge_document.document_id IS 'RAGFlow文档ID (远程ID)';
COMMENT ON COLUMN ai_rag_knowledge_document.name IS '文档名称';
COMMENT ON COLUMN ai_rag_knowledge_document.size IS '文件大小(Bytes)';
COMMENT ON COLUMN ai_rag_knowledge_document.type IS '文件类型';
COMMENT ON COLUMN ai_rag_knowledge_document.chunk_method IS '分块方法';
COMMENT ON COLUMN ai_rag_knowledge_document.parser_config IS '解析配置(JSON)';
COMMENT ON COLUMN ai_rag_knowledge_document.status IS '可用状态 (1:启用 0:禁用)';
COMMENT ON COLUMN ai_rag_knowledge_document.run IS '运行状态 (UNSTART/RUNNING/CANCEL/DONE/FAIL)';
COMMENT ON COLUMN ai_rag_knowledge_document.progress IS '解析进度 (0.0 ~ 1.0)';
COMMENT ON COLUMN ai_rag_knowledge_document.thumbnail IS '缩略图 (Base64 或 URL)';
COMMENT ON COLUMN ai_rag_knowledge_document.process_duration IS '解析耗时 (单位: 秒)';
COMMENT ON COLUMN ai_rag_knowledge_document.meta_fields IS '自定义元数据 (JSON)';
COMMENT ON COLUMN ai_rag_knowledge_document.source_type IS '来源类型 (local, s3, url 等)';
COMMENT ON COLUMN ai_rag_knowledge_document.error IS '错误信息';
COMMENT ON COLUMN ai_rag_knowledge_document.chunk_count IS '分块数量';
COMMENT ON COLUMN ai_rag_knowledge_document.token_count IS 'Token数量';
COMMENT ON COLUMN ai_rag_knowledge_document.enabled IS '启用状态';
COMMENT ON COLUMN ai_rag_knowledge_document.creator IS '创建者';
COMMENT ON COLUMN ai_rag_knowledge_document.created_at IS '创建时间';
COMMENT ON COLUMN ai_rag_knowledge_document.updated_at IS '更新时间';
COMMENT ON COLUMN ai_rag_knowledge_document.last_sync_at IS '最后同步时间';
CREATE UNIQUE INDEX uk_doc_id ON ai_rag_knowledge_document (document_id);
CREATE INDEX idx_rag_doc_dataset_id ON ai_rag_knowledge_document (dataset_id);
CREATE INDEX idx_rag_doc_status ON ai_rag_knowledge_document (status);
