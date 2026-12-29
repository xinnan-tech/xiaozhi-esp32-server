-- 批量清理 ai_model_provider 中的 sample_rate 字段定义
-- 原 MySQL 使用 JSON_TABLE + JSON_ARRAYAGG，这里改为 jsonb_array_elements + jsonb_agg
UPDATE ai_model_provider ap
SET fields = filtered.new_fields
FROM (
    SELECT ap2.id,
           jsonb_agg(jsonb_build_object('key', e ->> 'key', 'label', e ->> 'label', 'type', e ->> 'type')) AS new_fields
    FROM ai_model_provider ap2,
         jsonb_array_elements(
             CASE WHEN jsonb_typeof(ap2.fields) = 'array' THEN ap2.fields ELSE '[]'::jsonb END
         ) AS e
    WHERE ap2.model_type = 'TTS'
      AND (e ->> 'key') <> 'sample_rate'
    GROUP BY ap2.id
) filtered
WHERE ap.id = filtered.id;

-- 清理 config_json 顶层的 sample_rate
UPDATE ai_model_config
SET config_json = config_json - 'sample_rate'
WHERE model_type = 'TTS'
  AND (config_json -> 'sample_rate') IS NOT NULL;

-- 清理Minimax流式TTS的sample_rate参数（位于audio_setting内部）
UPDATE ai_model_config
SET config_json = jsonb_set(config_json, '{audio_setting}', (config_json -> 'audio_setting') - 'sample_rate')
WHERE id = 'TTS_MinimaxStreamTTS'
  AND (config_json #> '{audio_setting,sample_rate}') IS NOT NULL;
