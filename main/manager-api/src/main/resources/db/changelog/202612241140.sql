-- 清理天气插件 SYSTEM_PLUGIN_WEATHER 内置的已失效和风天气凭据。
-- 按旧值的 SHA-256 指纹比对，只清仓库内置的失效值，管理员自填的凭据不受影响。
-- 清理范围：模型提供方字段默认值、已有智能体参数、sys_params 残留行；脚本可重复执行。

SET @weather_old_key_sha = 'e8322c694450ce7fcb7c6e7c37ad53c0fcb19540378a67be988ec47f6ab4c2f9';
SET @weather_old_host_sha = 'a4994d53b3e22b1dbf51de7b57842e34a1a7ddd222e7296b08080755a5b49cdf';

-- 模型提供方字段位置：仅当该项默认值仍等于内置旧值时取到
SET @weather_api_key_pos = (
    SELECT jt.`field_ord`
    FROM `ai_model_provider` p,
         JSON_TABLE(p.`fields`, '$[*]' COLUMNS (
             `field_ord` FOR ORDINALITY,
             `field_key` VARCHAR(64) PATH '$.key',
             `field_default` VARCHAR(1024) PATH '$.default'
         )) jt
    WHERE p.`id` = 'SYSTEM_PLUGIN_WEATHER'
      AND jt.`field_key` = 'api_key'
      AND SHA2(jt.`field_default`, 256) = @weather_old_key_sha
    LIMIT 1
);

SET @weather_api_host_pos = (
    SELECT jt.`field_ord`
    FROM `ai_model_provider` p,
         JSON_TABLE(p.`fields`, '$[*]' COLUMNS (
             `field_ord` FOR ORDINALITY,
             `field_key` VARCHAR(64) PATH '$.key',
             `field_default` VARCHAR(1024) PATH '$.default'
         )) jt
    WHERE p.`id` = 'SYSTEM_PLUGIN_WEATHER'
      AND jt.`field_key` = 'api_host'
      AND SHA2(jt.`field_default`, 256) = @weather_old_host_sha
    LIMIT 1
);

-- 清空默认值并更新字段名（两项各自独立更新）
UPDATE `ai_model_provider`
SET `fields` = JSON_SET(
    `fields`,
    CONCAT('$[', @weather_api_key_pos - 1, '].default'), '',
    CONCAT('$[', @weather_api_key_pos - 1, '].label'),
    '天气插件 API 密钥（到和风天气控制台 https://console.qweather.com/project?lang=zh 申请，创建应用时勾选 GeoAPI 城市查询、实时天气、7 天天气预报三项权限；仓库里的 docs/weather-integration.md 有申请步骤）'
)
WHERE `id` = 'SYSTEM_PLUGIN_WEATHER'
  AND @weather_api_key_pos IS NOT NULL;

UPDATE `ai_model_provider`
SET `fields` = JSON_SET(
    `fields`,
    CONCAT('$[', @weather_api_host_pos - 1, '].default'), '',
    CONCAT('$[', @weather_api_host_pos - 1, '].label'),
    '开发者 API Host（和风天气控制台「设置」https://console.qweather.com/setting?lang=zh 里查看，跟 API 密钥配套使用；仓库里的 docs/weather-integration.md 有申请步骤）'
)
WHERE `id` = 'SYSTEM_PLUGIN_WEATHER'
  AND @weather_api_host_pos IS NOT NULL;

-- 清空已有智能体参数中仍等于内置旧值的项
UPDATE `ai_agent_plugin_mapping`
SET `param_info` = JSON_SET(`param_info`, '$.api_key', '')
WHERE `plugin_id` = 'SYSTEM_PLUGIN_WEATHER'
  AND SHA2(JSON_UNQUOTE(JSON_EXTRACT(`param_info`, '$.api_key')), 256) = @weather_old_key_sha;

UPDATE `ai_agent_plugin_mapping`
SET `param_info` = JSON_SET(`param_info`, '$.api_host', '')
WHERE `plugin_id` = 'SYSTEM_PLUGIN_WEATHER'
  AND SHA2(JSON_UNQUOTE(JSON_EXTRACT(`param_info`, '$.api_host')), 256) = @weather_old_host_sha;

-- 兜底：清空 sys_params 中早期可能残留的旧凭据（见 202505292203.sql）
UPDATE `sys_params`
SET `param_value` = ''
WHERE `param_code` IN ('plugins.get_weather.api_key', 'plugins.get_weather.api_host')
  AND SHA2(`param_value`, 256) IN (@weather_old_key_sha, @weather_old_host_sha);
