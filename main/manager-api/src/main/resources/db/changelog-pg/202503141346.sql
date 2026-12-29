-- 模型供应器表
DROP TABLE IF EXISTS ai_model_provider;

CREATE TABLE ai_model_provider (
    id varchar(32) COLLATE ci_ai NOT NULL,
    model_type varchar(20) COLLATE ci_ai,
    provider_code varchar(50) COLLATE ci_ai,
    name varchar(50) COLLATE ci_ai,
    fields jsonb,
    sort integer DEFAULT 0 CHECK (sort >= 0),
    creator bigint,
    create_date timestamp(0) without time zone,
    updater bigint,
    update_date timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_model_provider IS '模型配置表';
COMMENT ON COLUMN ai_model_provider.id IS '主键';
COMMENT ON COLUMN ai_model_provider.model_type IS '模型类型(Memory/ASR/VAD/LLM/TTS)';
COMMENT ON COLUMN ai_model_provider.provider_code IS '供应器类型';
COMMENT ON COLUMN ai_model_provider.name IS '供应器名称';
COMMENT ON COLUMN ai_model_provider.fields IS '供应器字段列表(JSON格式)';
COMMENT ON COLUMN ai_model_provider.sort IS '排序';
COMMENT ON COLUMN ai_model_provider.creator IS '创建者';
COMMENT ON COLUMN ai_model_provider.create_date IS '创建时间';
COMMENT ON COLUMN ai_model_provider.updater IS '更新者';
COMMENT ON COLUMN ai_model_provider.update_date IS '更新时间';
CREATE INDEX idx_ai_model_provider_model_type ON ai_model_provider (model_type);
COMMENT ON INDEX idx_ai_model_provider_model_type IS '创建模型类型的索引，用于快速查找特定类型下的所有供应器信息';

-- 模型配置表
DROP TABLE IF EXISTS ai_model_config;

CREATE TABLE ai_model_config (
    id varchar(32) COLLATE ci_ai NOT NULL,
    model_type varchar(20) COLLATE ci_ai,
    model_code varchar(50) COLLATE ci_ai,
    model_name varchar(50) COLLATE ci_ai,
    is_default smallint DEFAULT 0,
    is_enabled smallint DEFAULT 0,
    config_json jsonb,
    doc_link varchar(200) COLLATE ci_ai,
    remark varchar(255) COLLATE ci_ai,
    sort integer DEFAULT 0 CHECK (sort >= 0),
    creator bigint,
    create_date timestamp(0) without time zone,
    updater bigint,
    update_date timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_model_config IS '模型配置表';
COMMENT ON COLUMN ai_model_config.id IS '主键';
COMMENT ON COLUMN ai_model_config.model_type IS '模型类型(Memory/ASR/VAD/LLM/TTS)';
COMMENT ON COLUMN ai_model_config.model_code IS '模型编码(如AliLLM、DoubaoTTS)';
COMMENT ON COLUMN ai_model_config.model_name IS '模型名称';
COMMENT ON COLUMN ai_model_config.is_default IS '是否默认配置(0否 1是)';
COMMENT ON COLUMN ai_model_config.is_enabled IS '是否启用';
COMMENT ON COLUMN ai_model_config.config_json IS '模型配置(JSON格式)';
COMMENT ON COLUMN ai_model_config.doc_link IS '官方文档链接';
COMMENT ON COLUMN ai_model_config.remark IS '备注';
COMMENT ON COLUMN ai_model_config.sort IS '排序';
COMMENT ON COLUMN ai_model_config.creator IS '创建者';
COMMENT ON COLUMN ai_model_config.create_date IS '创建时间';
COMMENT ON COLUMN ai_model_config.updater IS '更新者';
COMMENT ON COLUMN ai_model_config.update_date IS '更新时间';
CREATE INDEX idx_ai_model_config_model_type ON ai_model_config (model_type);
COMMENT ON INDEX idx_ai_model_config_model_type IS '创建模型类型的索引，用于快速查找特定类型下的所有配置信息';

-- TTS 音色表
DROP TABLE IF EXISTS ai_tts_voice;

CREATE TABLE ai_tts_voice (
    id varchar(32) COLLATE ci_ai NOT NULL,
    tts_model_id varchar(32) COLLATE ci_ai,
    name varchar(20) COLLATE ci_ai,
    tts_voice varchar(50) COLLATE ci_ai,
    languages varchar(50) COLLATE ci_ai,
    voice_demo varchar(500) COLLATE ci_ai DEFAULT NULL,
    remark varchar(255) COLLATE ci_ai,
    sort integer DEFAULT 0 CHECK (sort >= 0),
    creator bigint,
    create_date timestamp(0) without time zone,
    updater bigint,
    update_date timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_tts_voice IS 'TTS 音色表';
COMMENT ON COLUMN ai_tts_voice.id IS '主键';
COMMENT ON COLUMN ai_tts_voice.tts_model_id IS '对应 TTS 模型主键';
COMMENT ON COLUMN ai_tts_voice.name IS '音色名称';
COMMENT ON COLUMN ai_tts_voice.tts_voice IS '音色编码';
COMMENT ON COLUMN ai_tts_voice.languages IS '语言';
COMMENT ON COLUMN ai_tts_voice.voice_demo IS '音色 Demo';
COMMENT ON COLUMN ai_tts_voice.remark IS '备注';
COMMENT ON COLUMN ai_tts_voice.sort IS '排序';
COMMENT ON COLUMN ai_tts_voice.creator IS '创建者';
COMMENT ON COLUMN ai_tts_voice.create_date IS '创建时间';
COMMENT ON COLUMN ai_tts_voice.updater IS '更新者';
COMMENT ON COLUMN ai_tts_voice.update_date IS '更新时间';
CREATE INDEX idx_ai_tts_voice_tts_model_id ON ai_tts_voice (tts_model_id);
COMMENT ON INDEX idx_ai_tts_voice_tts_model_id IS '创建 TTS 模型主键的索引，用于快速查找对应模型的音色信息';

-- 智能体配置模板表
DROP TABLE IF EXISTS ai_agent_template;

CREATE TABLE ai_agent_template (
    id varchar(32) COLLATE ci_ai NOT NULL,
    agent_code varchar(36) COLLATE ci_ai,
    agent_name varchar(64) COLLATE ci_ai,
    asr_model_id varchar(32) COLLATE ci_ai,
    vad_model_id varchar(64) COLLATE ci_ai,
    llm_model_id varchar(32) COLLATE ci_ai,
    tts_model_id varchar(32) COLLATE ci_ai,
    tts_voice_id varchar(32) COLLATE ci_ai,
    mem_model_id varchar(32) COLLATE ci_ai,
    intent_model_id varchar(32) COLLATE ci_ai,
    system_prompt text COLLATE ci_ai,
    lang_code varchar(10) COLLATE ci_ai,
    language varchar(10) COLLATE ci_ai,
    sort integer DEFAULT 0 CHECK (sort >= 0),
    creator bigint,
    created_at timestamp(0) without time zone,
    updater bigint,
    updated_at timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent_template IS '智能体配置模板表';
COMMENT ON COLUMN ai_agent_template.id IS '智能体唯一标识';
COMMENT ON COLUMN ai_agent_template.agent_code IS '智能体编码';
COMMENT ON COLUMN ai_agent_template.agent_name IS '智能体名称';
COMMENT ON COLUMN ai_agent_template.asr_model_id IS '语音识别模型标识';
COMMENT ON COLUMN ai_agent_template.vad_model_id IS '语音活动检测标识';
COMMENT ON COLUMN ai_agent_template.llm_model_id IS '大语言模型标识';
COMMENT ON COLUMN ai_agent_template.tts_model_id IS '语音合成模型标识';
COMMENT ON COLUMN ai_agent_template.tts_voice_id IS '音色标识';
COMMENT ON COLUMN ai_agent_template.mem_model_id IS '记忆模型标识';
COMMENT ON COLUMN ai_agent_template.intent_model_id IS '意图模型标识';
COMMENT ON COLUMN ai_agent_template.system_prompt IS '角色设定参数';
COMMENT ON COLUMN ai_agent_template.lang_code IS '语言编码';
COMMENT ON COLUMN ai_agent_template.language IS '交互语种';
COMMENT ON COLUMN ai_agent_template.sort IS '排序权重';
COMMENT ON COLUMN ai_agent_template.creator IS '创建者 ID';
COMMENT ON COLUMN ai_agent_template.created_at IS '创建时间';
COMMENT ON COLUMN ai_agent_template.updater IS '更新者 ID';
COMMENT ON COLUMN ai_agent_template.updated_at IS '更新时间';

-- 智能体配置表
DROP TABLE IF EXISTS ai_agent;

CREATE TABLE ai_agent (
    id varchar(32) COLLATE ci_ai NOT NULL,
    user_id bigint,
    agent_code varchar(36) COLLATE ci_ai,
    agent_name varchar(64) COLLATE ci_ai,
    asr_model_id varchar(32) COLLATE ci_ai,
    vad_model_id varchar(64) COLLATE ci_ai,
    llm_model_id varchar(32) COLLATE ci_ai,
    tts_model_id varchar(32) COLLATE ci_ai,
    tts_voice_id varchar(32) COLLATE ci_ai,
    mem_model_id varchar(32) COLLATE ci_ai,
    intent_model_id varchar(32) COLLATE ci_ai,
    system_prompt text COLLATE ci_ai,
    lang_code varchar(10) COLLATE ci_ai,
    language varchar(10) COLLATE ci_ai,
    sort integer DEFAULT 0 CHECK (sort >= 0),
    creator bigint,
    created_at timestamp(0) without time zone,
    updater bigint,
    updated_at timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_agent IS '智能体配置表';
COMMENT ON COLUMN ai_agent.id IS '智能体唯一标识';
COMMENT ON COLUMN ai_agent.user_id IS '所属用户 ID';
COMMENT ON COLUMN ai_agent.agent_code IS '智能体编码';
COMMENT ON COLUMN ai_agent.agent_name IS '智能体名称';
COMMENT ON COLUMN ai_agent.asr_model_id IS '语音识别模型标识';
COMMENT ON COLUMN ai_agent.vad_model_id IS '语音活动检测标识';
COMMENT ON COLUMN ai_agent.llm_model_id IS '大语言模型标识';
COMMENT ON COLUMN ai_agent.tts_model_id IS '语音合成模型标识';
COMMENT ON COLUMN ai_agent.tts_voice_id IS '音色标识';
COMMENT ON COLUMN ai_agent.mem_model_id IS '记忆模型标识';
COMMENT ON COLUMN ai_agent.intent_model_id IS '意图模型标识';
COMMENT ON COLUMN ai_agent.system_prompt IS '角色设定参数';
COMMENT ON COLUMN ai_agent.lang_code IS '语言编码';
COMMENT ON COLUMN ai_agent.language IS '交互语种';
COMMENT ON COLUMN ai_agent.sort IS '排序权重';
COMMENT ON COLUMN ai_agent.creator IS '创建者 ID';
COMMENT ON COLUMN ai_agent.created_at IS '创建时间';
COMMENT ON COLUMN ai_agent.updater IS '更新者 ID';
COMMENT ON COLUMN ai_agent.updated_at IS '更新时间';
CREATE INDEX idx_ai_agent_user_id ON ai_agent (user_id);
COMMENT ON INDEX idx_ai_agent_user_id IS '创建用户的索引，用于快速查找用户下的智能体信息';

-- 设备信息表
DROP TABLE IF EXISTS ai_device;

CREATE TABLE ai_device (
    id varchar(32) COLLATE ci_ai NOT NULL,
    user_id bigint,
    mac_address varchar(50) COLLATE ci_ai,
    last_connected_at timestamp(0) without time zone,
    auto_update smallint DEFAULT 0 CHECK (auto_update >= 0),
    board varchar(50) COLLATE ci_ai,
    alias varchar(64) COLLATE ci_ai DEFAULT NULL,
    agent_id varchar(32) COLLATE ci_ai,
    app_version varchar(20) COLLATE ci_ai,
    sort integer DEFAULT 0 CHECK (sort >= 0),
    creator bigint,
    create_date timestamp(0) without time zone,
    updater bigint,
    update_date timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_device IS '设备信息表';
COMMENT ON COLUMN ai_device.id IS '设备唯一标识';
COMMENT ON COLUMN ai_device.user_id IS '关联用户 ID';
COMMENT ON COLUMN ai_device.mac_address IS 'MAC 地址';
COMMENT ON COLUMN ai_device.last_connected_at IS '最后连接时间';
COMMENT ON COLUMN ai_device.auto_update IS '自动更新开关(0 关闭/1 开启)';
COMMENT ON COLUMN ai_device.board IS '设备硬件型号';
COMMENT ON COLUMN ai_device.alias IS '设备别名';
COMMENT ON COLUMN ai_device.agent_id IS '智能体 ID';
COMMENT ON COLUMN ai_device.app_version IS '固件版本号';
COMMENT ON COLUMN ai_device.sort IS '排序';
COMMENT ON COLUMN ai_device.creator IS '创建者';
COMMENT ON COLUMN ai_device.create_date IS '创建时间';
COMMENT ON COLUMN ai_device.updater IS '更新者';
COMMENT ON COLUMN ai_device.update_date IS '更新时间';
CREATE INDEX idx_ai_device_created_at ON ai_device (mac_address);
COMMENT ON INDEX idx_ai_device_created_at IS '创建mac的索引，用于快速查找设备信息';

-- 声纹识别表
DROP TABLE IF EXISTS ai_voiceprint;

CREATE TABLE ai_voiceprint (
    id varchar(32) COLLATE ci_ai NOT NULL,
    name varchar(64) COLLATE ci_ai,
    user_id bigint,
    agent_id varchar(32) COLLATE ci_ai,
    agent_code varchar(36) COLLATE ci_ai,
    agent_name varchar(36) COLLATE ci_ai,
    description varchar(255) COLLATE ci_ai,
    embedding text COLLATE ci_ai,
    memory text COLLATE ci_ai,
    sort integer DEFAULT 0 CHECK (sort >= 0),
    creator bigint,
    created_at timestamp(0) without time zone,
    updater bigint,
    updated_at timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_voiceprint IS '声纹识别表';
COMMENT ON COLUMN ai_voiceprint.id IS '声纹唯一标识';
COMMENT ON COLUMN ai_voiceprint.name IS '声纹名称';
COMMENT ON COLUMN ai_voiceprint.user_id IS '用户 ID（关联用户表）';
COMMENT ON COLUMN ai_voiceprint.agent_id IS '关联智能体 ID';
COMMENT ON COLUMN ai_voiceprint.agent_code IS '关联智能体编码';
COMMENT ON COLUMN ai_voiceprint.agent_name IS '关联智能体名称';
COMMENT ON COLUMN ai_voiceprint.description IS '声纹描述';
COMMENT ON COLUMN ai_voiceprint.embedding IS '声纹特征向量（JSON 数组格式）';
COMMENT ON COLUMN ai_voiceprint.memory IS '关联记忆数据';
COMMENT ON COLUMN ai_voiceprint.sort IS '排序权重';
COMMENT ON COLUMN ai_voiceprint.creator IS '创建者 ID';
COMMENT ON COLUMN ai_voiceprint.created_at IS '创建时间';
COMMENT ON COLUMN ai_voiceprint.updater IS '更新者 ID';
COMMENT ON COLUMN ai_voiceprint.updated_at IS '更新时间';

-- 对话历史表
DROP TABLE IF EXISTS ai_chat_history;

CREATE TABLE ai_chat_history (
    id varchar(32) COLLATE ci_ai NOT NULL,
    user_id bigint,
    agent_id varchar(32) COLLATE ci_ai DEFAULT NULL,
    device_id varchar(32) COLLATE ci_ai DEFAULT NULL,
    message_count integer,
    creator bigint,
    create_date timestamp(0) without time zone,
    updater bigint,
    update_date timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_chat_history IS '对话历史表';
COMMENT ON COLUMN ai_chat_history.id IS '对话编号';
COMMENT ON COLUMN ai_chat_history.user_id IS '用户编号';
COMMENT ON COLUMN ai_chat_history.agent_id IS '聊天角色';
COMMENT ON COLUMN ai_chat_history.device_id IS '设备编号';
COMMENT ON COLUMN ai_chat_history.message_count IS '信息汇总';
COMMENT ON COLUMN ai_chat_history.creator IS '创建者';
COMMENT ON COLUMN ai_chat_history.create_date IS '创建时间';
COMMENT ON COLUMN ai_chat_history.updater IS '更新者';
COMMENT ON COLUMN ai_chat_history.update_date IS '更新时间';

-- 对话信息表
DROP TABLE IF EXISTS ai_chat_message;

CREATE TABLE ai_chat_message (
    id varchar(32) COLLATE ci_ai NOT NULL,
    user_id bigint,
    chat_id varchar(64) COLLATE ci_ai,
    role varchar(20) COLLATE ci_ai CHECK (role IN ('user', 'assistant')),
    content text COLLATE ci_ai,
    prompt_tokens integer DEFAULT 0 CHECK (prompt_tokens >= 0),
    total_tokens integer DEFAULT 0 CHECK (total_tokens >= 0),
    completion_tokens integer DEFAULT 0 CHECK (completion_tokens >= 0),
    prompt_ms integer DEFAULT 0 CHECK (prompt_ms >= 0),
    total_ms integer DEFAULT 0 CHECK (total_ms >= 0),
    completion_ms integer DEFAULT 0 CHECK (completion_ms >= 0),
    creator bigint,
    create_date timestamp(0) without time zone,
    updater bigint,
    update_date timestamp(0) without time zone,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ai_chat_message IS '对话信息表';
COMMENT ON COLUMN ai_chat_message.id IS '对话记录唯一标识';
COMMENT ON COLUMN ai_chat_message.user_id IS '用户唯一标识';
COMMENT ON COLUMN ai_chat_message.chat_id IS '对话历史 ID';
COMMENT ON COLUMN ai_chat_message.role IS '角色（用户或助理）';
COMMENT ON COLUMN ai_chat_message.content IS '对话内容';
COMMENT ON COLUMN ai_chat_message.prompt_tokens IS '提示令牌数';
COMMENT ON COLUMN ai_chat_message.total_tokens IS '总令牌数';
COMMENT ON COLUMN ai_chat_message.completion_tokens IS '完成令牌数';
COMMENT ON COLUMN ai_chat_message.prompt_ms IS '提示耗时（毫秒）';
COMMENT ON COLUMN ai_chat_message.total_ms IS '总耗时（毫秒）';
COMMENT ON COLUMN ai_chat_message.completion_ms IS '完成耗时（毫秒）';
COMMENT ON COLUMN ai_chat_message.creator IS '创建者';
COMMENT ON COLUMN ai_chat_message.create_date IS '创建时间';
COMMENT ON COLUMN ai_chat_message.updater IS '更新者';
COMMENT ON COLUMN ai_chat_message.update_date IS '更新时间';
CREATE INDEX idx_ai_chat_message_user_id_chat_id_role ON ai_chat_message (user_id, chat_id);
COMMENT ON INDEX idx_ai_chat_message_user_id_chat_id_role IS '用户 ID、聊天会话 ID 和角色的联合索引，用于快速检索对话记录';
CREATE INDEX idx_ai_chat_message_created_at ON ai_chat_message (create_date);
COMMENT ON INDEX idx_ai_chat_message_created_at IS '创建时间的索引，用于按时间排序或检索对话记录';
