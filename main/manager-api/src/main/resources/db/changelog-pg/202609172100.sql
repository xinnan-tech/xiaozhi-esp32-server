-- 联网搜索插件新增Serply搜索源
UPDATE ai_model_provider
SET fields = jsonb_set(fields, '{0,label}', to_jsonb(('搜索源：metaso / tavily / serply')::text))
WHERE id = 'SYSTEM_PLUGIN_WEB_SEARCH';
