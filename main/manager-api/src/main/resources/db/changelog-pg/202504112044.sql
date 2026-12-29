-- 本文件用于初始化模型配置数据，无需手动执行，在项目启动时会自动执行

-- -------------------------------------------------------

-- 初始化模型配置数据
DELETE FROM ai_model_config;

-- VAD模型配置
INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('VAD_SileroVAD', 'VAD', 'SileroVAD', '语音活动检测', 1, 1, '{"type": "silero", "model_dir": "models/snakers4_silero-vad", "threshold": 0.5, "min_silence_duration_ms": 700}', NULL, NULL, 1, NULL, NULL, NULL, NULL);

-- ASR模型配置
INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('ASR_FunASR', 'ASR', 'FunASR', 'FunASR语音识别', 1, 1, '{"type": "fun_local", "model_dir": "models/SenseVoiceSmall", "output_dir": "tmp/"}', NULL, NULL, 1, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('ASR_SherpaASR', 'ASR', 'SherpaASR', 'Sherpa语音识别', 0, 1, '{"type": "sherpa_onnx_local", "model_dir": "models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17", "output_dir": "tmp/"}', NULL, NULL, 2, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('ASR_DoubaoASR', 'ASR', 'DoubaoASR', '豆包语音识别', 0, 1, '{"type": "doubao", "appid": "", "access_token": "", "cluster": "volcengine_input_common", "output_dir": "tmp/"}', NULL, NULL, 3, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('ASR_TencentASR', 'ASR', 'TencentASR', '腾讯语音识别', 0, 1, '{"type": "tencent", "appid": "", "secret_id": "", "secret_key": "你的secret_key", "output_dir": "tmp/"}', NULL, NULL, 4, NULL, NULL, NULL, NULL);

-- LLM模型配置
INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_ChatGLMLLM', 'LLM', 'ChatGLMLLM', '智谱AI', 1, 1, '{"type": "openai", "model_name": "glm-4-flash", "base_url": "https://open.bigmodel.cn/api/paas/v4/", "api_key": "你的api_key"}', NULL, NULL, 1, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_OllamaLLM', 'LLM', 'OllamaLLM', 'Ollama本地模型', 0, 1, '{"type": "ollama", "model_name": "qwen2.5", "base_url": "http://localhost:11434"}', NULL, NULL, 2, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_AliLLM', 'LLM', 'AliLLM', '通义千问', 0, 1, '{"type": "openai", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "model_name": "qwen-turbo", "api_key": "你的api_key", "temperature": 0.7, "max_tokens": 500, "top_p": 1, "top_k": 50, "frequency_penalty": 0}', NULL, NULL, 3, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_AliAppLLM', 'LLM', 'AliAppLLM', '通义百炼', 0, 1, '{"type": "AliBL", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "app_id": "你的app_id", "api_key": "你的api_key", "is_no_prompt": true, "ali_memory_id": false}', NULL, NULL, 4, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_DoubaoLLM', 'LLM', 'DoubaoLLM', '豆包大模型', 0, 1, '{"type": "openai", "base_url": "https://ark.cn-beijing.volces.com/api/v3", "model_name": "doubao-pro-32k-functioncall-241028", "api_key": "你的api_key"}', NULL, NULL, 5, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_DeepSeekLLM', 'LLM', 'DeepSeekLLM', 'DeepSeek', 0, 1, '{"type": "openai", "model_name": "deepseek-chat", "base_url": "https://api.deepseek.com", "api_key": "你的api_key"}', NULL, NULL, 6, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_DifyLLM', 'LLM', 'DifyLLM', 'Dify', 0, 1, '{"type": "dify", "base_url": "https://api.dify.ai/v1", "api_key": "你的api_key", "mode": "chat-messages"}', NULL, NULL, 7, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_GeminiLLM', 'LLM', 'GeminiLLM', '谷歌Gemini', 0, 1, '{"type": "gemini", "api_key": "你的api_key", "model_name": "gemini-2.0-flash", "http_proxy": "", "https_proxy": ""}', NULL, NULL, 8, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_CozeLLM', 'LLM', 'CozeLLM', 'Coze', 0, 1, '{"type": "coze", "bot_id": "你的bot_id", "user_id": "你的user_id", "personal_access_token": "你的personal_access_token"}', NULL, NULL, 9, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_LMStudioLLM', 'LLM', 'LMStudioLLM', 'LM Studio', 0, 1, '{"type": "openai", "model_name": "deepseek-r1-distill-llama-8b@q4_k_m", "base_url": "http://localhost:1234/v1", "api_key": "lm-studio"}', NULL, NULL, 10, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_FastgptLLM', 'LLM', 'FastgptLLM', 'FastGPT', 0, 1, '{"type": "fastgpt", "base_url": "https://host/api/v1", "api_key": "fastgpt-xxx", "variables": {"k": "v", "k2": "v2"}}', NULL, NULL, 11, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_XinferenceLLM', 'LLM', 'XinferenceLLM', 'Xinference大模型', 0, 1, '{"type": "xinference", "model_name": "qwen2.5:72b-AWQ", "base_url": "http://localhost:9997"}', NULL, NULL, 12, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('LLM_XinferenceSmallLLM', 'LLM', 'XinferenceSmallLLM', 'Xinference小模型', 0, 1, '{"type": "xinference", "model_name": "qwen2.5:3b-AWQ", "base_url": "http://localhost:9997"}', NULL, NULL, 13, NULL, NULL, NULL, NULL);

-- TTS模型配置
INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_EdgeTTS', 'TTS', 'EdgeTTS', 'Edge语音合成', 1, 1, '{"type": "edge", "voice": "zh-CN-XiaoxiaoNeural", "output_dir": "tmp/"}', NULL, NULL, 1, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_DoubaoTTS', 'TTS', 'DoubaoTTS', '豆包语音合成', 0, 1, '{"type": "doubao", "api_url": "https://openspeech.bytedance.com/api/v1/tts", "voice": "BV001_streaming", "output_dir": "tmp/", "authorization": "Bearer;", "appid": "", "access_token": "", "cluster": "volcano_tts"}', NULL, NULL, 2, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_CosyVoiceSiliconflow', 'TTS', 'CosyVoiceSiliconflow', '硅基流动语音合成', 0, 1, '{"type": "siliconflow", "model": "FunAudioLLM/CosyVoice2-0.5B", "voice": "FunAudioLLM/CosyVoice2-0.5B:alex", "output_dir": "tmp/", "access_token": "", "response_format": "wav"}', NULL, NULL, 3, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_CozeCnTTS', 'TTS', 'CozeCnTTS', 'Coze中文语音合成', 0, 1, '{"type": "cozecn", "voice": "7426720361733046281", "output_dir": "tmp/", "access_token": "", "response_format": "wav"}', NULL, NULL, 4, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_FishSpeech', 'TTS', 'FishSpeech', 'FishSpeech语音合成', 0, 1, '{"type": "fishspeech", "output_dir": "tmp/", "response_format": "wav", "reference_id": null, "reference_audio": ["/tmp/test.wav"], "reference_text": ["你弄来这些吟词宴曲来看，还是这些混话来欺负我。"], "normalize": true, "max_new_tokens": 1024, "chunk_length": 200, "top_p": 0.7, "repetition_penalty": 1.2, "temperature": 0.7, "streaming": false, "use_memory_cache": "on", "seed": null, "channels": 1, "rate": 44100, "api_key": "", "api_url": "http://127.0.0.1:8080/v1/tts"}', NULL, NULL, 5, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_GPT_SOVITS_V2', 'TTS', 'GPT_SOVITS_V2', 'GPT-SoVITS V2', 0, 1, '{"type": "gpt_sovits_v2", "url": "http://127.0.0.1:9880/tts", "output_dir": "tmp/", "text_lang": "auto", "ref_audio_path": "caixukun.wav", "prompt_text": "", "prompt_lang": "zh", "top_k": 5, "top_p": 1, "temperature": 1, "text_split_method": "cut0", "batch_size": 1, "batch_threshold": 0.75, "split_bucket": true, "return_fragment": false, "speed_factor": 1.0, "streaming_mode": false, "seed": -1, "parallel_infer": true, "repetition_penalty": 1.35, "aux_ref_audio_paths": []}', NULL, NULL, 6, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_GPT_SOVITS_V3', 'TTS', 'GPT_SOVITS_V3', 'GPT-SoVITS V3', 0, 1, '{"type": "gpt_sovits_v3", "url": "http://127.0.0.1:9880", "output_dir": "tmp/", "text_language": "auto", "refer_wav_path": "caixukun.wav", "prompt_language": "zh", "prompt_text": "", "top_k": 15, "top_p": 1.0, "temperature": 1.0, "cut_punc": "", "speed": 1.0, "inp_refs": [], "sample_steps": 32, "if_sr": false}', NULL, NULL, 7, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_MinimaxTTS', 'TTS', 'MinimaxTTS', 'MiniMax语音合成', 0, 1, '{"type": "minimax", "output_dir": "tmp/", "group_id": "", "api_key": "你的api_key", "model": "speech-01-turbo", "voice_id": "female-shaonv"}', NULL, NULL, 8, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_AliyunTTS', 'TTS', 'AliyunTTS', '阿里云语音合成', 0, 1, '{"type": "aliyun", "output_dir": "tmp/", "appkey": "", "token": "", "voice": "xiaoyun", "access_key_id": "", "access_key_secret": ""}', NULL, NULL, 9, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_TTS302AI', 'TTS', 'TTS302AI', '302AI语音合成', 0, 1, '{"type": "doubao", "api_url": "https://api.302ai.cn/doubao/tts_hd", "authorization": "Bearer ", "voice": "zh_female_wanwanxiaohe_moon_bigtts", "output_dir": "tmp/", "access_token": ""}', NULL, NULL, 10, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_GizwitsTTS', 'TTS', 'GizwitsTTS', '机智云语音合成', 0, 1, '{"type": "doubao", "api_url": "https://bytedance.gizwitsapi.com/api/v1/tts", "authorization": "Bearer ", "voice": "zh_female_wanwanxiaohe_moon_bigtts", "output_dir": "tmp/", "access_token": ""}', NULL, NULL, 11, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_ACGNTTS', 'TTS', 'ACGNTTS', 'ACGN语音合成', 0, 1, '{"type": "ttson", "token": "", "voice_id": 1695, "speed_factor": 1, "pitch_factor": 0, "volume_change_dB": 0, "to_lang": "ZH", "url": "https://u95167-bd74-2aef8085.westx.seetacloud.com:8443/flashsummary/tts?token=", "format": "mp3", "output_dir": "tmp/", "emotion": 1}', NULL, NULL, 12, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_OpenAITTS', 'TTS', 'OpenAITTS', 'OpenAI语音合成', 0, 1, '{"type": "openai", "api_key": "你的api_key", "api_url": "https://api.openai.com/v1/audio/speech", "model": "tts-1", "voice": "onyx", "speed": 1, "output_dir": "tmp/"}', NULL, NULL, 13, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_CustomTTS', 'TTS', 'CustomTTS', '自定义语音合成', 0, 1, '{"type": "custom", "url": "http://127.0.0.1:9880/tts", "params": {}, "headers": {}, "format": "wav", "output_dir": "tmp/"}', NULL, NULL, 14, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('TTS_TencentTTS', 'TTS', 'TencentTTS', '腾讯语音合成', 0, 1, '{"type": "tencent", "appid": "", "secret_id": "", "secret_key": "", "region": "ap-guangzhou", "voice": "101001", "output_dir": "tmp/"}', NULL, NULL, 3, NULL, NULL, NULL, NULL);

-- Memory模型配置
INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('Memory_nomem', 'Memory', 'nomem', '无记忆', 1, 1, '{"type": "nomem"}', NULL, NULL, 1, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('Memory_mem_local_short', 'Memory', 'mem_local_short', '本地短期记忆', 0, 1, '{"type": "mem_local_short"}', NULL, NULL, 2, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('Memory_mem0ai', 'Memory', 'mem0ai', 'Mem0AI记忆', 0, 1, '{"type": "mem0ai", "api_key": "你的api_key"}', NULL, NULL, 3, NULL, NULL, NULL, NULL);

-- Intent模型配置
INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('Intent_nointent', 'Intent', 'nointent', '无意图识别', 1, 0, '{"type": "nointent"}', NULL, NULL, 1, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('Intent_intent_llm', 'Intent', 'intent_llm', 'LLM意图识别', 0, 1, '{"type": "intent_llm", "llm": "ChatGLMLLM"}', NULL, NULL, 2, NULL, NULL, NULL, NULL);

INSERT INTO ai_model_config (id, model_type, model_code, model_name, is_default, is_enabled, config_json, doc_link, remark, sort, creator, create_date, updater, update_date) VALUES ('Intent_function_call', 'Intent', 'function_call', '函数调用意图识别', 0, 1, '{"type": "function_call", "functions": ["change_role", "get_weather", "get_news", "play_music"]}', NULL, NULL, 3, NULL, NULL, NULL, NULL);
