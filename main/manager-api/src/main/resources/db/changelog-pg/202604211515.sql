-- 智能体替换词文件表
CREATE TABLE IF NOT EXISTS ai_agent_correct_word_file (
    id varchar(32) COLLATE ci_ai NOT NULL,
    file_name varchar(256) COLLATE ci_ai NOT NULL,
    word_count integer NOT NULL DEFAULT 0,
    content text COLLATE ci_ai,
    creator bigint DEFAULT NULL,
    created_at timestamp(0) without time zone DEFAULT CURRENT_TIMESTAMP,
    updater bigint DEFAULT NULL,
    updated_at timestamp(0) without time zone DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_correct_word_file IS '替换词文件';
COMMENT ON COLUMN ai_agent_correct_word_file.file_name IS '原始文件名';
COMMENT ON COLUMN ai_agent_correct_word_file.word_count IS '替换词数量';
COMMENT ON COLUMN ai_agent_correct_word_file.content IS '文件原始内容';
CREATE INDEX idx_creator ON ai_agent_correct_word_file (creator);
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_ai_agent_correct_word_file_updated_at
    BEFORE UPDATE ON ai_agent_correct_word_file
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 替换词词条表
CREATE TABLE IF NOT EXISTS ai_agent_correct_word_item (
    id varchar(32) COLLATE ci_ai NOT NULL,
    file_id varchar(32) COLLATE ci_ai NOT NULL,
    source_word varchar(128) COLLATE ci_ai NOT NULL,
    target_word varchar(128) COLLATE ci_ai NOT NULL,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_correct_word_item IS '替换词词条';
COMMENT ON COLUMN ai_agent_correct_word_item.file_id IS '所属文件ID';
COMMENT ON COLUMN ai_agent_correct_word_item.source_word IS '原词';
COMMENT ON COLUMN ai_agent_correct_word_item.target_word IS '替换词';
CREATE INDEX idx_file_id ON ai_agent_correct_word_item (file_id);

-- 智能体替换词文件关联表
CREATE TABLE IF NOT EXISTS ai_agent_correct_word_mapping (
    id varchar(32) COLLATE ci_ai NOT NULL,
    agent_id varchar(32) COLLATE ci_ai NOT NULL,
    file_id varchar(32) COLLATE ci_ai NOT NULL,
    creator bigint DEFAULT NULL,
    created_at timestamp(0) without time zone DEFAULT CURRENT_TIMESTAMP,
    updater bigint DEFAULT NULL,
    updated_at timestamp(0) without time zone DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_correct_word_mapping IS '智能体替换词文件关联';
CREATE UNIQUE INDEX uk_agent_file ON ai_agent_correct_word_mapping (agent_id, file_id);
CREATE INDEX ai_agent_correct_word_mapping_idx_agent_id ON ai_agent_correct_word_mapping (agent_id);
CREATE INDEX ai_agent_correct_word_mapping_idx_file_id ON ai_agent_correct_word_mapping (file_id);
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_ai_agent_correct_word_mapping_updated_at
    BEFORE UPDATE ON ai_agent_correct_word_mapping
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
