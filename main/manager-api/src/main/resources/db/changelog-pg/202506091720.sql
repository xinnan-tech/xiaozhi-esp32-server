ALTER TABLE ai_tts_voice ADD COLUMN reference_audio varchar(500) COLLATE ci_ai DEFAULT NULL;
COMMENT ON COLUMN ai_tts_voice.reference_audio IS '参考音频路径';
ALTER TABLE ai_tts_voice ADD COLUMN reference_text varchar(500) COLLATE ci_ai DEFAULT NULL;
COMMENT ON COLUMN ai_tts_voice.reference_text IS '参考文本';
