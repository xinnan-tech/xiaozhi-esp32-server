-- 统一规范ai_tts_voice语言类型数据
UPDATE ai_tts_voice
SET languages = CASE
    WHEN languages IN ('中文', '普通话','东北话','天津话','中文-北京口音','中文-青岛口音','中文-河南口音','中文-广西口音','辽宁','陕西','中文-四川口音','中文-台湾口音','中文-长沙口音') THEN '普通话'
    WHEN languages IN ('中文及中英文混合', '中文、英文', '中文、美式英语','中文-北京口音、英文','中文(东北)及中英文混合') THEN '普通话、英语'
    WHEN languages IN ('英式英文', '英式英语', '美式英语', '澳洲英语', '英文') THEN '英语'
    WHEN languages = '日语' THEN '日语'
    WHEN languages = '日语、西语' THEN '日语、西班牙语'
    WHEN languages = '韩语' THEN '韩语'
    WHEN languages IN ('粤语', '中文-广东口音') THEN '粤语'
    WHEN languages = '中文(粤语)及中英文混合' THEN '粤语、英语'
    WHEN languages = '粤语及粤英混合' THEN '粤语、英语'
    ELSE languages
END;

-- 添加音色语言、音量、语速、音调字段到 ai_agent 表（IF NOT EXISTS 等价原动态 SQL）
ALTER TABLE ai_agent ADD COLUMN IF NOT EXISTS tts_language varchar(50) COLLATE ci_ai;
COMMENT ON COLUMN ai_agent.tts_language IS '音色语言';
ALTER TABLE ai_agent ADD COLUMN IF NOT EXISTS tts_volume integer;
COMMENT ON COLUMN ai_agent.tts_volume IS 'TTS音量';
ALTER TABLE ai_agent ADD COLUMN IF NOT EXISTS tts_rate integer;
COMMENT ON COLUMN ai_agent.tts_rate IS 'TTS语速';
ALTER TABLE ai_agent ADD COLUMN IF NOT EXISTS tts_pitch integer;
COMMENT ON COLUMN ai_agent.tts_pitch IS 'TTS音调';

-- 添加音色语言、音量、语速、音调字段到 ai_agent_template 表
ALTER TABLE ai_agent_template ADD COLUMN IF NOT EXISTS tts_language varchar(50) COLLATE ci_ai;
COMMENT ON COLUMN ai_agent_template.tts_language IS '音色语言';
ALTER TABLE ai_agent_template ADD COLUMN IF NOT EXISTS tts_volume integer;
COMMENT ON COLUMN ai_agent_template.tts_volume IS 'TTS音量';
ALTER TABLE ai_agent_template ADD COLUMN IF NOT EXISTS tts_rate integer;
COMMENT ON COLUMN ai_agent_template.tts_rate IS 'TTS语速';
ALTER TABLE ai_agent_template ADD COLUMN IF NOT EXISTS tts_pitch integer;
COMMENT ON COLUMN ai_agent_template.tts_pitch IS 'TTS音调';
