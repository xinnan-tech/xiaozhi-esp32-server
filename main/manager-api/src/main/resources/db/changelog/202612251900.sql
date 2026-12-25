-- 端到端实时语音模型（Realtime）供应器
DELETE FROM `ai_model_provider` WHERE `id` IN (
    'SYSTEM_Realtime_none',
    'SYSTEM_Realtime_gemini_live',
    'SYSTEM_Realtime_qwen_live',
    'SYSTEM_Realtime_openai_realtime'
);

INSERT INTO `ai_model_provider` (`id`, `model_type`, `provider_code`, `name`, `fields`, `sort`, `creator`, `create_date`, `updater`, `update_date`) VALUES
(
    'SYSTEM_Realtime_none',
    'Realtime',
    'none',
    '关闭实时语音（普通级联模式）',
    '[]',
    1, 1, NOW(), 1, NOW()
),
(
    'SYSTEM_Realtime_gemini_live',
    'Realtime',
    'gemini_live',
    'Gemini Live 实时语音',
    '[{"key":"api_key","label":"API密钥","type":"string"},{"key":"model_name","label":"模型名称","type":"string","default":"gemini-4-live"},{"key":"voice","label":"音色(Aoede/Puck/Charon/Kore/Fenrir/Zephyr)","type":"string","default":"Aoede"},{"key":"api_version","label":"API版本","type":"string","default":"v1alpha"},{"key":"enable_google_search","label":"开启Google联网搜索(需付费层)","type":"boolean","default":false},{"key":"enable_tools","label":"允许调用设备MCP与插件工具","type":"boolean","default":true},{"key":"http_proxy","label":"HTTP代理","type":"string"},{"key":"https_proxy","label":"HTTPS代理","type":"string"}]',
    2, 1, NOW(), 1, NOW()
),
(
    'SYSTEM_Realtime_openai_realtime',
    'Realtime',
    'openai_realtime',
    'OpenAI Realtime 兼容接口(OpenAI/智谱/千问)',
    '[{"key":"ws_url","label":"WebSocket地址","type":"string"},{"key":"api_key","label":"API密钥","type":"string"},{"key":"model_name","label":"模型名称","type":"string"},{"key":"voice","label":"音色","type":"string","default":"alloy"},{"key":"enable_tools","label":"允许调用设备MCP与插件工具","type":"boolean","default":true},{"key":"input_sample_rate","label":"上行采样率(Hz)","type":"number","default":24000},{"key":"output_sample_rate","label":"下行采样率(Hz)","type":"number","default":24000},{"key":"turn_detection_threshold","label":"VAD检测阈值(0-1)","type":"number","default":0.5},{"key":"silence_duration_ms","label":"静音断句时长(ms)","type":"number","default":500},{"key":"http_proxy","label":"HTTP代理","type":"string"}]',
    3, 1, NOW(), 1, NOW()
),
(
    'SYSTEM_Realtime_qwen_live',
    'Realtime',
    'qwen_live',
    '通义千问 Qwen-Audio-3.1-Live 全双工实时语音',
    '[{"key":"ws_url","label":"WebSocket地址","type":"string","default":"wss://dashscope.aliyuncs.com/api-ws/v1/realtime?model=qwen-audio-3.1-live"},{"key":"api_key","label":"阿里云百炼API密钥","type":"string"},{"key":"session_model","label":"会话模型名","type":"string","default":"qwen-audio-4.0-realtime-preview"},{"key":"voice","label":"音色(yunshu/zhixia/xiaoman/wanfeng)","type":"string","default":"yunshu"},{"key":"enable_tools","label":"允许调用设备MCP与插件工具","type":"boolean","default":true},{"key":"output_sample_rate","label":"下行采样率(Hz)","type":"number","default":24000},{"key":"http_proxy","label":"HTTP代理","type":"string"}]',
    4, 1, NOW(), 1, NOW()
);

-- 预置实时语音模型配置
DELETE FROM `ai_model_config` WHERE `id` IN (
    'Realtime_none',
    'Realtime_GeminiLive',
    'Realtime_QwenAudioLive',
    'Realtime_OpenAIRealtime',
    'Realtime_GLMRealtime',
    'Realtime_QwenOmniRealtime'
);

INSERT INTO `ai_model_config` (`id`, `model_type`, `model_code`, `model_name`, `is_default`, `is_enabled`, `config_json`, `doc_link`, `remark`, `sort`) VALUES
(
    'Realtime_none',
    'Realtime',
    'Realtime_none',
    '不使用实时语音(走普通级联模式)',
    1, 1,
    '{"type": "none"}',
    NULL,
    '默认选项：使用传统的 VAD + ASR + LLM + TTS 级联对话模式。',
    1
),
(
    'Realtime_GeminiLive',
    'Realtime',
    'GeminiLiveRealtime',
    'Google Gemini Live 实时语音',
    0, 1,
    '{"type": "gemini_live", "api_key": "你的api_key", "model_name": "gemini-4-live", "voice": "Aoede", "api_version": "v1alpha", "enable_google_search": false, "enable_tools": true, "http_proxy": "", "https_proxy": ""}',
    'https://aistudio.google.com/apikey',
    'Google Gemini Live 端到端实时语音模型：\n1. 访问 https://aistudio.google.com/apikey 获取 API Key\n2. 免费层请保持 enable_google_search 为 false\n3. 选中后将自动跳过 VAD / ASR / TTS，直连端到端实时语音',
    2
),
(
    'Realtime_OpenAIRealtime',
    'Realtime',
    'OpenAIRealtime',
    'OpenAI Realtime 实时语音',
    0, 1,
    '{"type": "openai_realtime", "ws_url": "wss://api.openai.com/v1/realtime?model=gpt-4o-realtime-preview", "api_key": "你的api_key", "model_name": "gpt-4o-realtime-preview", "voice": "alloy", "enable_tools": true, "input_sample_rate": 24000, "output_sample_rate": 24000, "turn_detection_threshold": 0.5, "silence_duration_ms": 500, "http_proxy": ""}',
    'https://platform.openai.com/api-keys',
    'OpenAI Realtime API 端到端实时语音模型。',
    3
),
(
    'Realtime_GLMRealtime',
    'Realtime',
    'GLMRealtime',
    '智谱 GLM-Realtime 实时语音',
    0, 1,
    '{"type": "openai_realtime", "ws_url": "wss://open.bigmodel.cn/api/paas/v4/realtime", "api_key": "你的api_key", "model_name": "glm-realtime-flash", "voice": "tongtong", "enable_tools": true, "input_sample_rate": 16000, "output_sample_rate": 24000, "turn_detection_threshold": 0.5, "silence_duration_ms": 500, "http_proxy": ""}',
    'https://bigmodel.cn/usercenter/proj-mgmt/apikeys',
    '智谱 GLM-Realtime 端到端实时语音（国内直连免代理，兼容 OpenAI Realtime 协议）。',
    4
),
(
    'Realtime_QwenOmniRealtime',
    'Realtime',
    'QwenOmniRealtime',
    '通义千问 Qwen-Omni 实时语音',
    0, 1,
    '{"type": "openai_realtime", "ws_url": "wss://dashscope.aliyuncs.com/api-ws/v1/realtime?model=qwen-omni-turbo-realtime", "api_key": "你的api_key", "model_name": "qwen-omni-turbo-realtime", "voice": "Chelsie", "enable_tools": true, "input_sample_rate": 16000, "output_sample_rate": 24000, "turn_detection_threshold": 0.5, "silence_duration_ms": 500, "http_proxy": ""}',
    'https://bailian.console.aliyun.com/?apiKey=1#/api-key',
    '阿里云百炼 Qwen-Omni-Realtime 端到端实时语音（国内直连免代理）。',
    5
),
(
    'Realtime_QwenAudioLive',
    'Realtime',
    'QwenAudioLive',
    '通义千问 Qwen-Audio-3.1-Live 全双工语音',
    0, 1,
    '{"type": "qwen_live", "ws_url": "wss://dashscope.aliyuncs.com/api-ws/v1/realtime?model=qwen-audio-3.1-live", "api_key": "你的api_key", "session_model": "qwen-audio-4.0-realtime-preview", "voice": "yunshu", "enable_tools": true, "output_sample_rate": 24000, "http_proxy": ""}',
    'https://bailian.console.aliyun.com/?apiKey=1#/api-key',
    '阿里云百炼 Qwen-Audio-3.1-Live 全双工端到端实时语音（国内直连免代理、原生 duplex 双工模式）。',
    6
);

-- 智能体表增加 realtime_model_id 字段（幂等）
SET @col_agent_rt = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'ai_agent' AND COLUMN_NAME = 'realtime_model_id');
SET @sql_agent_rt = IF(@col_agent_rt = 0, 'ALTER TABLE `ai_agent` ADD COLUMN `realtime_model_id` VARCHAR(32) NULL DEFAULT ''Realtime_none'' COMMENT ''实时语音模型标识'' AFTER `vllm_model_id`', 'SELECT ''Column ai_agent.realtime_model_id already exists'' AS msg');
PREPARE stmt_agent_rt FROM @sql_agent_rt; EXECUTE stmt_agent_rt; DEALLOCATE PREPARE stmt_agent_rt;

-- 智能体模板表增加 realtime_model_id 字段（幂等）
SET @col_tpl_rt = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'ai_agent_template' AND COLUMN_NAME = 'realtime_model_id');
SET @sql_tpl_rt = IF(@col_tpl_rt = 0, 'ALTER TABLE `ai_agent_template` ADD COLUMN `realtime_model_id` VARCHAR(32) NULL DEFAULT ''Realtime_none'' COMMENT ''实时语音模型标识'' AFTER `vllm_model_id`', 'SELECT ''Column ai_agent_template.realtime_model_id already exists'' AS msg');
PREPARE stmt_tpl_rt FROM @sql_tpl_rt; EXECUTE stmt_tpl_rt; DEALLOCATE PREPARE stmt_tpl_rt;
