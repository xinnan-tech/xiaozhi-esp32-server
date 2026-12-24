ALTER TABLE ai_agent_plugin_mapping ADD COLUMN dyclaw_password_ciphertext TEXT NULL;

UPDATE ai_model_provider
SET fields = '[{"key":"url","label":"URL","type":"string","default":"","description":"由管理员批准的 HTTPS 根地址"},{"key":"username","label":"用户名","type":"string","default":""},{"key":"password","label":"密码","type":"password","description":"留空保留原密码；首次配置或修改 URL、用户名时必须填写"},{"key":"knowledge_session_id","label":"知识库 Session ID","type":"string","default":"","description":"该智能体专用的知识库会话 UUID"}]'
WHERE id = 'SYSTEM_PLUGIN_DYCLAW_KNOWLEDGE';
