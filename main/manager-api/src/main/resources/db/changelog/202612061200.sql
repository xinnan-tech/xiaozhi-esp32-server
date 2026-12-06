INSERT INTO ai_model_provider (id, model_type, provider_code, name, fields, sort)
SELECT 'SYSTEM_TTS_MimoTTS', 'TTS', 'mimo', '小米 MiMo 语音合成',
       JSON_ARRAY(
           JSON_OBJECT('key', 'api_key', 'type', 'string', 'label', 'API Key'),
           JSON_OBJECT('key', 'api_url', 'type', 'string', 'label', 'API 地址'),
           JSON_OBJECT('key', 'model', 'type', 'string', 'label', '模型'),
           JSON_OBJECT('key', 'voice', 'type', 'string', 'label', '默认音色'),
           JSON_OBJECT('key', 'style', 'type', 'string', 'label', '基础风格描述'),
           JSON_OBJECT('key', 'volume', 'type', 'number', 'label', '默认音量（0–100）', 'default', 50),
           JSON_OBJECT('key', 'output_dir', 'type', 'string', 'label', '输出目录')
       ), 20
WHERE NOT EXISTS (SELECT 1 FROM ai_model_provider WHERE id = 'SYSTEM_TTS_MimoTTS');

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled,
                             config_json, doc_link, remark, sort)
SELECT 'TTS_MimoTTS', 'TTS', 'MimoTTS', '小米 MiMo 语音合成', 0, 1,
       JSON_OBJECT(
           'type', 'mimo', 'api_key', '', 'api_url', 'https://api.xiaomimimo.com/v1/chat/completions',
           'model', 'mimo-v2.5-tts', 'voice', 'mimo_default', 'style', '',
           'volume', 50, 'output_dir', 'tmp/'
       ),
       'https://mimo.mi.com/docs/zh-CN/quick-start/usage-guide/audio/speech-synthesis-v2.5',
       '填入小米 MiMo API Key。在音色管理添加预置音色编码，或用声音描述设计音色。', 20
WHERE NOT EXISTS (SELECT 1 FROM ai_model_config WHERE id = 'TTS_MimoTTS');

INSERT INTO ai_tts_voice (id, tts_model_id, name, tts_voice, languages, sort)
SELECT 'TTS_MimoTTS0001', 'TTS_MimoTTS', 'MiMo 默认音色', 'mimo_default', '中文', 1
WHERE NOT EXISTS (SELECT 1 FROM ai_tts_voice WHERE id = 'TTS_MimoTTS0001');
