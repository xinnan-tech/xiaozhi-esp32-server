UPDATE ai_model_config
SET config_json = jsonb_set(config_json, '{model_name}', to_jsonb(('deepseek-v4-flash')::text))
WHERE id = 'LLM_DeepSeekLLM'
  AND (config_json ->> 'model_name') = 'deepseek-chat';
