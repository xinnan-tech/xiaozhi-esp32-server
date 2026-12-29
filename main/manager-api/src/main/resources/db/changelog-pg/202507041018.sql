DROP TABLE IF EXISTS ai_agent_voice_print;

CREATE TABLE ai_agent_voice_print (
    id varchar(32) COLLATE ci_ai NOT NULL,
    agent_id varchar(32) COLLATE ci_ai NOT NULL,
    source_name varchar(50) COLLATE ci_ai NOT NULL,
    introduce varchar(200) COLLATE ci_ai,
    create_date timestamp(0) without time zone,
    creator bigint,
    update_date timestamp(0) without time zone,
    updater bigint,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_voice_print IS '智能体声纹表';
COMMENT ON COLUMN ai_agent_voice_print.id IS '声纹ID';
COMMENT ON COLUMN ai_agent_voice_print.agent_id IS '关联的智能体ID';
COMMENT ON COLUMN ai_agent_voice_print.source_name IS '声纹来源的人的姓名';
COMMENT ON COLUMN ai_agent_voice_print.introduce IS '描述声纹来源的这个人';
COMMENT ON COLUMN ai_agent_voice_print.create_date IS '创建时间';
COMMENT ON COLUMN ai_agent_voice_print.creator IS '创建者';
COMMENT ON COLUMN ai_agent_voice_print.update_date IS '修改时间';
COMMENT ON COLUMN ai_agent_voice_print.updater IS '修改者';
