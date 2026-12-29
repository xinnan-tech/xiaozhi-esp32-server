-- 更新ai_model_provider的fields字段，将type为dict的改为string
update ai_model_provider set fields = replace(fields::text, '"type": "dict"', '"type": "string"')::jsonb where id not in ('SYSTEM_LLM_fastgpt', 'SYSTEM_TTS_custom');
update ai_model_provider set fields = replace(fields::text, '"type":"dict"', '"type": "string"')::jsonb where id not in ('SYSTEM_LLM_fastgpt', 'SYSTEM_TTS_custom');
