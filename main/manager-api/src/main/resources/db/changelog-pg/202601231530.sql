-- 更新HuoshanDoubleStreamTTS供应器配置，将分散的参数改为JSON字典配置

-- 将 speech_rate, loudness_rate, pitch, emotion, emotion_scale 等参数整合为 audio_params, additions, mix_speaker 三个JSON字典
UPDATE ai_model_provider
SET fields = E'[\n  {"key": "ws_url", "type": "string", "label": "WebSocket地址"},\n  {"key": "appid", "type": "string", "label": "应用ID"},\n  {"key": "access_token", "type": "string", "label": "访问令牌"},\n  {"key": "resource_id", "type": "string", "label": "资源ID"},\n  {"key": "speaker", "type": "string", "label": "默认音色"},\n  {"key": "enable_ws_reuse", "type": "boolean", "label": "是否开启链接复用", "default": true},\n  {"key": "audio_params", "type": "dict", "label": "音频输出配置"},\n  {"key": "additions", "type": "dict", "label": "高级文本处理配置"},\n  {"key": "mix_speaker", "type": "dict", "label": "混音控制配置"}\n]'
WHERE id = 'SYSTEM_TTS_HSDSTTS';

-- 更新现有配置，将旧的分散参数迁移到新的JSON字典结构
UPDATE ai_model_config
SET config_json = jsonb_set(jsonb_set(jsonb_set(config_json, '{audio_params}', jsonb_build_object('speech_rate', CAST(COALESCE(NULLIF((config_json ->> 'speech_rate'), ''), '0') AS integer), 'loudness_rate', CAST(COALESCE(NULLIF((config_json ->> 'loudness_rate'), ''), '0') AS integer))), '{additions}', jsonb_build_object('aigc_metadata', jsonb_build_object(), 'cache_config', jsonb_build_object(), 'post_process', jsonb_build_object('pitch', CAST(COALESCE(NULLIF((config_json ->> 'pitch'), ''), '0') AS integer)))), '{mix_speaker}', jsonb_build_object())
WHERE id = 'TTS_HuoshanDoubleStreamTTS';

-- 删除旧的分散参数字段
UPDATE ai_model_config
SET config_json = (((((config_json - 'speech_rate') - 'loudness_rate') - 'pitch') - 'emotion') - 'emotion_scale')
WHERE id = 'TTS_HuoshanDoubleStreamTTS';

-- 更新文档链接和备注说明
UPDATE ai_model_config SET
doc_link = 'https://www.volcengine.com/docs/6561/1329505',
remark = E'火山引擎双向流式TTS配置说明：\n1. 访问 https://www.volcengine.com/ 注册并开通火山引擎账号\n2. 访问 https://console.volcengine.com/speech/service/10007 开通语音合成大模型，购买音色\n3. 在页面底部获取appid和access_token\n4. 资源ID固定为：volc.service_type.10029（大模型语音合成及混音）\n5. 链接复用：开启WebSocket连接复用，默认true减少链接损耗（注意：复用后设备处于聆听状态时空闲链接会占并发数）\n\n详细参数文档：https://www.volcengine.com/docs/6561/1329505\n【audio_params】音频输出配置 - 用户可自定义添加火山引擎支持的任何音频参数\n  - speech_rate: 语速(-50~100)，默认0\n  - loudness_rate: 音量(-50~100)，默认0\n  - emotion: 情感类型（仅部分音色支持），可选值：neutral、happy、sad、angry、fearful、disgusted、surprised\n  - emotion_scale: 情感强度(1~5)，默认4\n  示例：{"speech_rate": 10, "loudness_rate": 5, "emotion": "happy", "emotion_scale": 4}\n\n【additions】高级文本处理配置 - 用户可自定义添加火山引擎支持的任何高级参数\n  - post_process.pitch: 音高(-12~12)，默认0\n  - aigc_metadata: AIGC元数据配置\n  - cache_config: 缓存配置\n  示例：{"post_process": {"pitch": 2}, "aigc_metadata": {}, "cache_config": {}}\n\n【mix_speaker】混音控制配置 - 多音色混合（仅 TTS 1.0）\n  示例：\n    {"speakers": [\n      {"source_speaker": "zh_male_bvlazysheep","mix_factor": 0.3}, \n      {"source_speaker": "BV120_streaming","mix_factor": 0.3}, \n      {"source_speaker": "zh_male_ahu_conversation_wvae_bigtts","mix_factor": 0.4}\n    ]}\n\n注意：\n- 多情感音色参数（emotion、emotion_scale）仅部分音色支持\n- 相关音色列表：https://www.volcengine.com/docs/6561/1257544\n- 用户可根据火山引擎API文档自行添加更多参数\n- 混音功能主要适用于豆包语音合成模型1.0的音色，使用时需要将req_params.speaker设置为custom_mix_bigtts\n'
WHERE id = 'TTS_HuoshanDoubleStreamTTS';
