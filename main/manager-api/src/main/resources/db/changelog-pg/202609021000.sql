-- 阿里百炼流式 TTS 支持业务空间 WebSocket 地址
UPDATE ai_model_provider
SET fields = jsonb_build_array(jsonb_build_object('key', 'api_key', 'type', 'string', 'label', 'API密钥'), jsonb_build_object('key', 'ws_url', 'type', 'string', 'label', 'WebSocket地址（含Workspace ID）', 'default', 'wss://dashscope.aliyuncs.com/api-ws/v1/inference/'), jsonb_build_object('key', 'output_dir', 'type', 'string', 'label', '输出目录'), jsonb_build_object('key', 'model', 'type', 'string', 'label', '模型'), jsonb_build_object('key', 'voice', 'type', 'string', 'label', '音色'), jsonb_build_object('key', 'format', 'type', 'string', 'label', '音频格式'), jsonb_build_object('key', 'sample_rate', 'type', 'number', 'label', '采样率'), jsonb_build_object('key', 'volume', 'type', 'number', 'label', '音量'), jsonb_build_object('key', 'rate', 'type', 'number', 'label', '语速'), jsonb_build_object('key', 'pitch', 'type', 'number', 'label', '音调'))
WHERE id = 'SYSTEM_TTS_AliBLStreamTTS';

UPDATE ai_model_config
SET config_json = jsonb_set(config_json, '{ws_url}', to_jsonb(COALESCE(
        NULLIF((config_json ->> 'ws_url'), ''),
        'wss://dashscope.aliyuncs.com/api-ws/v1/inference/'
    )))
WHERE id = 'TTS_AliBLStreamTTS';

UPDATE ai_model_config
SET remark = E'阿里百炼流式 TTS 配置说明：\n1. API密钥填写当前业务空间可用的 DashScope API Key\n2. 公有模式可使用 wss://dashscope.aliyuncs.com/api-ws/v1/inference/\n3. 华北2（北京）业务空间填写 wss://<WorkspaceId>.cn-beijing.maas.aliyuncs.com/api-ws/v1/inference\n4. 新加坡业务空间填写 wss://<WorkspaceId>.ap-southeast-1.maas.aliyuncs.com/api-ws/v1/inference\n5. 将 <WorkspaceId> 替换为真实业务空间 ID；仅支持阿里云官方 WSS 推理地址\n6. 支持 CosyVoice 流式合成及音量、语速、音调配置'
WHERE id = 'TTS_AliBLStreamTTS';
