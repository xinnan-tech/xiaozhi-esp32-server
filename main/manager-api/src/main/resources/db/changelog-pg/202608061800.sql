UPDATE ai_model_config
SET config_json = jsonb_set(config_json, '{model_name}', to_jsonb(('doubao-seed-2-0-lite-260215')::text))
WHERE id = 'LLM_DoubaoLLM'
  AND (config_json ->> 'model_name') IN (
    'doubao-1-5-pro-32k-250115'
  );

UPDATE ai_model_config
SET remark = REPLACE(
    REPLACE(remark COLLATE "und-x-icu",
        '开通Doubao-1.5-pro服务',
        '开通 Doubao-Seed-2.0-Lite 服务'
    ),
    '当前建议使用doubao-1-5-pro-32k-250115',
    '当前建议使用 doubao-seed-2-0-lite-260215'
)
WHERE id = 'LLM_DoubaoLLM'
  AND (
    remark COLLATE "und-x-icu" ILIKE '%Doubao-1.5-pro%'
    OR remark COLLATE "und-x-icu" ILIKE '%doubao-1-5-pro-32k-250115%'
  );
