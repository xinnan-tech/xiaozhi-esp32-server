-- 更新现有的 get_news_from_newsnow 插件配置
UPDATE ai_model_provider 
SET fields = jsonb_build_array(jsonb_build_object('key', 'url', 'type', 'string', 'label', '接口地址', 'default', 'https://newsnow.busiyi.world/api/s?id='), jsonb_build_object('key', 'news_sources', 'type', 'string', 'label', '新闻源配置', 'default', '澎湃新闻;百度热搜;财联社'))
WHERE provider_code = 'get_news_from_newsnow' 
AND model_type = 'Plugin';
