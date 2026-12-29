-- PaddleSpeechTTS：智控台协议收敛为仅 websocket（与 xiaozhi-server 实现一致）
UPDATE ai_model_provider
SET fields = jsonb_build_array(jsonb_build_object('key', 'protocol', 'label', '协议类型', 'type', 'string', 'options', jsonb_build_array('websocket')), jsonb_build_object('key', 'url', 'label', '服务地址', 'type', 'string'), jsonb_build_object('key', 'spk_id', 'label', '音色', 'type', 'int'), jsonb_build_object('key', 'sample_rate', 'label', '采样率', 'type', 'float'), jsonb_build_object('key', 'speed', 'label', '语速', 'type', 'float'), jsonb_build_object('key', 'volume', 'label', '音量', 'type', 'float'), jsonb_build_object('key', 'save_path', 'label', '保存路径', 'type', 'string'))
WHERE id = 'SYSTEM_TTS_PaddleSpeechTTS';

UPDATE ai_model_config
SET remark = E'PaddleSpeechTTS 配置说明：\n1. PaddleSpeech 是百度飞桨开源的语音合成工具，支持本地离线部署和模型训练。paddlepaddle百度飞浆框架地址：https://www.paddlepaddle.org.cn/\n2. 当前仅支持 WebSocket 协议进行流式传输（参考部署文档：https://github.com/xinnan-tech/xiaozhi-esp32-server/blob/main/docs/paddlespeech-deploy.md）。\n3. 使用前要在本地部署 paddlespeech 服务，服务默认运行在 ws://127.0.0.1:8092/paddlespeech/tts/streaming\n4. 支持自定义发音人、语速、音量和采样率。\n'
WHERE id = 'TTS_PaddleSpeechTTS';
