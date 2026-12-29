-- 给声音克隆表添加语言字段
ALTER TABLE ai_voice_clone ADD COLUMN IF NOT EXISTS languages varchar(50) COLLATE ci_ai DEFAULT NULL;
COMMENT ON COLUMN ai_voice_clone.languages IS '语言';
