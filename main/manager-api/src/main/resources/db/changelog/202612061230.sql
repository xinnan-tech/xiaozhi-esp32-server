INSERT INTO ai_model_provider (id, model_type, provider_code, name, fields, sort,
                               creator, create_date, updater, update_date)
SELECT 'SYSTEM_PLUGIN_RANDOM_JOKE', 'Plugin', 'random_joke', '随机笑话',
       JSON_ARRAY(
           JSON_OBJECT('key', 'jokes', 'type', 'array', 'label', '预置笑话（每行一个）', 'default', JSON_ARRAY()),
           JSON_OBJECT('key', 'llm_probability', 'type', 'number', 'label', 'LLM 即兴概率（%）',
                       'default', 20, 'min', 0, 'max', 100),
           JSON_OBJECT('key', 'description', 'type', 'string', 'label', '工具描述',
                       'default', '用户明确要求讲笑话、冷笑话或逗乐时调用，如「讲个笑话」「講個笑話畀我聽」「Tell me a joke」「ジョークを聞かせて」「농담 하나 해 주세요」。')
       ),
       40, 0, NOW(), 0, NOW()
WHERE NOT EXISTS (SELECT 1 FROM ai_model_provider WHERE id = 'SYSTEM_PLUGIN_RANDOM_JOKE');
