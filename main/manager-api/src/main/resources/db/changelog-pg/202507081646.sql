-- 智能体声纹添加新字段
ALTER TABLE ai_agent_voice_print ADD COLUMN audio_id varchar(32) COLLATE ci_ai NOT NULL;
COMMENT ON COLUMN ai_agent_voice_print.audio_id IS '音频ID';
