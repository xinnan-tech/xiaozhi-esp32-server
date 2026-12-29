-- Ollama LLM配置补充api_key占位值，走鉴权网关/Ollama Cloud时使用
UPDATE ai_model_config
SET config_json = jsonb_set(config_json, '{api_key}', to_jsonb(('ollama')::text))
WHERE id = 'LLM_OllamaLLM' AND (config_json -> 'api_key') IS NULL;

-- Ollama供应商追加api_key字段定义，password类型
UPDATE ai_model_provider
SET fields = (COALESCE(COALESCE(fields, jsonb_build_array()), '[]'::jsonb) || jsonb_build_array(jsonb_build_object('key', 'api_key', 'label', 'API密钥', 'type', 'password')))
WHERE id = 'SYSTEM_LLM_ollama'
  AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(fields) e WHERE e ->> 'key' = 'api_key');

-- 配置说明补充api_key条目
UPDATE ai_model_config
SET remark = CONCAT(remark, E'\n4. 走鉴权网关或使用Ollama Cloud时，需填写api_key')
WHERE id = 'LLM_OllamaLLM'
  AND remark IS NOT NULL AND remark COLLATE "und-x-icu" NOT ILIKE '%api_key%';
