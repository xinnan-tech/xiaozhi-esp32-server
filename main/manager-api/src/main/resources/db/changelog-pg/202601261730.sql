-- 更新小智参数中的默认采样率从 16000 改为 24000
UPDATE sys_params
SET param_value = E'{\n  "type": "hello",\n  "version": 1,\n  "transport": "websocket",\n  "audio_params": {\n    "format": "opus",\n    "sample_rate": 24000,\n    "channels": 1,\n    "frame_duration": 60\n  }\n}'
WHERE id = 309 AND param_code = 'xiaozhi';
