-- 更新模型名称：qwen2.5-vl-3b-instruct 改为 qwen3.5-flash
UPDATE ai_model_config 
SET config_json = jsonb_set(config_json, '{model_name}', to_jsonb(('qwen3.5-flash')::text))
WHERE id = 'VLLM_QwenVLVLLM' 
AND (config_json ->> 'model_name') = 'qwen2.5-vl-3b-instruct';

-- 更新模型名称：qwen-turbo 改为 qwen-flash
UPDATE ai_model_config 
SET config_json = jsonb_set(config_json, '{model_name}', to_jsonb(('qwen-flash')::text))
WHERE id = 'LLM_AliLLM' 
AND (config_json ->> 'model_name') = 'qwen-turbo';

-- 更新备注：qwen-turbo 改为 qwen-flash
UPDATE ai_model_config 
SET remark = REPLACE(remark COLLATE "und-x-icu", 'qwen-turbo', 'qwen-flash')
WHERE id = 'LLM_AliLLM' 
AND remark COLLATE "und-x-icu" ILIKE '%qwen-turbo%';
