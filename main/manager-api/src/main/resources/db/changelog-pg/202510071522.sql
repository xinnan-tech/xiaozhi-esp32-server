-- 声音克隆表
DROP TABLE IF EXISTS ai_voice_clone;

CREATE TABLE ai_voice_clone (
    id varchar(32) COLLATE ci_ai NOT NULL,
    name varchar(64) COLLATE ci_ai,
    model_id varchar(32) COLLATE ci_ai,
    voice_id varchar(32) COLLATE ci_ai,
    user_id bigint,
    voice bytea,
    train_status smallint DEFAULT 0,
    train_error varchar(255) COLLATE ci_ai,
    creator bigint,
    create_date timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_voice_clone IS '声音克隆表';
COMMENT ON COLUMN ai_voice_clone.id IS '唯一标识';
COMMENT ON COLUMN ai_voice_clone.name IS '声音名称';
COMMENT ON COLUMN ai_voice_clone.model_id IS '模型id';
COMMENT ON COLUMN ai_voice_clone.voice_id IS '声音id';
COMMENT ON COLUMN ai_voice_clone.user_id IS '用户 ID（关联用户表）';
COMMENT ON COLUMN ai_voice_clone.voice IS '声音';
COMMENT ON COLUMN ai_voice_clone.train_status IS '训练状态：0待训练 1训练中 2训练成功 3训练失败';
COMMENT ON COLUMN ai_voice_clone.train_error IS '训练错误原因';
COMMENT ON COLUMN ai_voice_clone.creator IS '创建者 ID';
COMMENT ON COLUMN ai_voice_clone.create_date IS '创建时间';
CREATE INDEX idx_ai_voice_clone_user_id_model_id_train_status ON ai_voice_clone (model_id, user_id, train_status);
CREATE INDEX idx_ai_voice_clone_voice_id ON ai_voice_clone (voice_id);
CREATE INDEX idx_ai_voice_clone_user_id ON ai_voice_clone (user_id);
CREATE INDEX idx_ai_voice_clone_model_id_voice_id ON ai_voice_clone (model_id, voice_id);
