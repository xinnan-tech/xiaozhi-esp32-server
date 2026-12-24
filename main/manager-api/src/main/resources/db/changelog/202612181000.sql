INSERT INTO ai_model_provider
    (id, model_type, provider_code, name, fields, sort, creator, create_date, updater, update_date)
VALUES
    ('SYSTEM_PLUGIN_DYCLAW_KNOWLEDGE', 'Plugin', 'query_dyclaw_knowledge', 'DYCLAW 知识库查询', '[]', 100, 1, NOW(), 1, NOW());
