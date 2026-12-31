# CLAUDE.md — xiaozhi-server（语音网关）

[根目录](../../CLAUDE.md) > **main/xiaozhi-server**

> Python 实现的设备语音网关：接 WebSocket 连接，跑通 VAD → ASR → LLM → TTS 全链路，并统一调度 MCP / IoT / 本地插件等工具调用。

## 变更记录 (Changelog)

- 2026-12-08：首次生成。
- 2026-12-09：新增「核心会话状态机（ConnectionHandler 深入）」章节。
- 2026-12-13：新增「已知问题与上游修复进展」章节。

---

## 模块职责

- 监听设备 WebSocket 连接（默认 `ws://0.0.0.0:8000/xiaozhi/v1/`），维护每条连接独立的会话状态。
- 提供简单 OTA HTTP 接口（单服务部署模式）与视觉分析接口。
- 通过「工厂 + 目录约定」动态装配 VAD / ASR / LLM / TTS / Memory / Intent 组件，支持运行时热更新配置。
- 统一工具调用网关：本地插件函数、服务端 MCP、设备侧 IoT、设备侧 MCP、MCP 接入点五类执行器。
- 两种配置来源：本地 YAML（`config.yaml` + `data/.config.yaml` 覆盖），或从 manager-api 拉取（`read_config_from_api`）。

## 入口与启动

| 入口 | 说明 |
|---|---|
| `app.py` | 主入口。`asyncio.run(main())` → 加载配置 → 校验 ffmpeg → 生成 auth_key → 启动 WS 服务 / HTTP 服务 / GC 管理器 / stdin 监听 → 阻塞到 Ctrl-C |
| `core/websocket_server.py` | `WebSocketServer`：握手、`device-id` 提取（优先 header，回退 URL query）、token 认证、`ConnectionHandler` 生命周期、`update_config()` 热更新 |
| `core/http_server.py` | `SimpleHttpServer`：aiohttp 路由 `/xiaozhi/ota/*`、`/mcp/vision/explain` |
| `core/connection.py` | `ConnectionHandler`：单连接会话状态机（最核心的文件，约 1000+ 行） |
| `config/config_loader.py` | `load_config()` / `get_config_from_api_async()` / `merge_configs()`，带缓存 |
| `config/settings.py` | 配置文件存在性检查，检测「智控台配置 + 本地配置混用」并报错 |

启动命令：

```bash
cd main/xiaozhi-server
# 首次需准备配置文件
mkdir -p data && touch data/.config.yaml
python app.py
```

## 对外接口

### WebSocket（端口 8000）

| 路径 | 说明 |
|---|---|
| `ws://host:8000/xiaozhi/v1/` | 设备语音主通道。非 WebSocket 的普通 HTTP 请求会收到 `200 Server is running` |

握手约定：

- 设备标识：优先读 HTTP header `device-id`；没有则从 URL query `?device-id=xxx&client-id=yyy&authorization=zzz` 解析；两者都没有则回一句提示文本并关闭连接。
- 认证：`server.auth.enabled=true` 时校验 `Authorization: Bearer <token>`；`server.auth.allowed_devices` 白名单内的设备跳过校验。

消息类型（`core/handle/textMessageType.py` 枚举）：

| 类型 | Handler | 作用 |
|---|---|---|
| `hello` | `HelloTextMessageHandler` | 协商采样率、音频格式、欢迎语 |
| `abort` | `AbortTextMessageHandler` | 中断当前回复 |
| `listen` | `ListenTextMessageHandler` | 开启/关闭语音识别（auto / manual 模式） |
| `iot` | `IotTextMessageHandler` | 设备侧 IoT 消息 |
| `mcp` | `McpTextMessageHandler` | 设备侧 MCP 消息 |
| `server` | `ServerTextMessageHandler` | 服务端主动下发 |
| `ping` | `PingMessageHandler` | 心跳保活 |

分发链：`handleTextMessage()` → `TextMessageProcessor` → `TextMessageHandlerRegistry`（注册表模式，新增消息类型要同时改这三处）。

### HTTP（端口 8003）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/POST/OPTIONS | `/xiaozhi/ota/` | 简单 OTA 接口。**仅在 `read_config_from_api=false`（单服务部署）时注册** |
| GET/OPTIONS | `/xiaozhi/ota/download/{filename}` | 仅允许下载 `data/bin/*.bin` |
| GET/POST/OPTIONS | `/mcp/vision/explain` | 视觉分析接口（设备上传图片 → LLM 描述） |

### 对 manager-api 的出站调用

`config/manage_api_client.py` 封装，Python 侧向 Java 后端拉配置、报对话记录：

- `get_server_config()` / `get_agent_models()` / `get_correct_words()`
- `generate_and_save_chat_summary()` / `generate_and_save_chat_title()`
- `report()`（设备状态 / 对话上报）
- `lookup_address_book()`（通讯录）

异常约定：`DeviceNotFoundException`（设备未绑定）、`DeviceBindException`（绑定码流程）。

## 关键依赖与配置

### 依赖（`requirements.txt`）

固定版本的关键项及原因：

- `torch==2.2.2` / `torchaudio==2.2.2` / `numpy==1.26.4`：funasr 本地 ASR 的底座，**不要随意升级**。
- `transformers<5`：transformers 5.x 要求 torch>=2.6，与上面的 torch 2.2.2 冲突，会禁用 PyTorch 导致 `fun_local` 加载不了模型。
- `websockets==14.2`：cozepy 0.20.0 要求 websockets<15。
- `portalocker==3.2.0`：4.x 与 qdrant-client<1.20 的约束冲突（见 PR #3360 注释）。
- 其余可升级：`funasr==1.4.16`、`silero_vad==6.2.3`、`openai==2.8.1`、`mcp==2.3.0`、`mem0ai==2.2.1`、`sherpa_onnx==1.13.8` 等。

### 配置文件

| 文件 | 作用 |
|---|---|
| `config.yaml` | 默认配置模板（不要把密钥写进来） |
| `data/.config.yaml` | 用户覆盖配置，优先级高于 `config.yaml`；**不存在会直接抛 FileNotFoundError** |
| `config_from_api.yaml` | 智控台模式模板（复制成 `data/.config.yaml` 用） |
| `mcp_server_settings.json` | MCP 接入点配置 |
| `agent-base-prompt.txt` | 系统提示词模板 |

关键配置项（`config.yaml`）：

```yaml
server:
  ip: 0.0.0.0
  port: 8000            # WebSocket
  http_port: 8003       # HTTP / OTA
  websocket: ws://ip:port/xiaozhi/v1/   # 下发给设备的地址
  vision_explain: http://ip:port/mcp/vision/explain
  auth: { enabled: false, allowed_devices: [...] }
  mqtt_gateway: null
  mqtt_signature_key: null
  udp_gateway: null
log: { log_level: INFO, log_dir: tmp, log_file: server.log, data_dir: data }
close_connection_no_voice_time: 120   # 无语音多久断连（秒）
tts_timeout: 15
tool_call_timeout: 30
enable_wakeup_words_response_cache: true
enable_greeting: true
enable_stop_tts_notify: false
enable_websocket_ping: false
read_config_from_api: false           # true = 从 manager-api 拉配置
manager-api: { url: ..., secret: ... }
```

`auth_key` 优先级：`server.auth_key` > `manager-api.secret` > 自动生成 UUID（`app.py` 中若值为空或含「你」字则视为未配置）。

## 数据模型 / 组件架构

### Provider 装配（`core/utils/modules_initialize.py`）

`initialize_modules(logger, config, init_vad, init_asr, init_llm, init_tts, init_memory, init_intent)` 返回 `{"vad":…, "asr":…, "llm":…, "intent":…, "memory":…, "tts":…}`。

每个 kind 有自己的工厂（`core/utils/asr.py`、`llm.py`、`tts.py`、`vad.py`、`memory.py`、`intent.py`），**按目录约定动态 import**：

```python
# core/utils/llm.py
def create_instance(class_name, *args, **kwargs):
    if os.path.exists(os.path.join('core','providers','llm', class_name, f'{class_name}.py')):
        lib_name = f'core.providers.llm.{class_name}.{class_name}'
        ...
        return sys.modules[lib_name].LLMProvider(*args, **kwargs)
    raise ValueError(f"不支持的LLM类型: {class_name}")
```

> **新增 provider 的规则**：目录名 = 类名 = 文件名，且类要继承对应 Base（如 `LLMProvider` / `ASRProvider` / `TTSProviderBase`）。
> 注意 LLM 是 `<name>/<name>.py` 两层目录；ASR 是 `<name>.py` 单层文件。TTS 同 ASR。

### Provider 清单

| Kind | 位置 | 已实现 |
|---|---|---|
| ASR | `core/providers/asr/` | aliyun、aliyun_stream、aliyunbl_stream、baidu、doubao、doubao_stream、fun_local、fun_server、openai、qwen3_asr_flash、sherpa_onnx_local、tencent、vosk、xunfei_stream |
| LLM | `core/providers/llm/` | AliBL、xinference、ollama、openai、dify、fastgpt、gemini、homeassistant、coze；`system_prompt.py` 负责提示词组装 |
| TTS | `core/providers/tts/` | aliyun、aliyun_stream、alibl_stream、cozecn、custom、default、doubao、edge、fishspeech、gpt_sovits_v2/v3、huoshan_double_stream、index_stream、minimax_httpstream、openai、paddle_speech、siliconflow、tencent、xunfei_stream |
| VAD | `core/providers/vad/` | silero（+ base） |
| Memory | `core/providers/memory/` | mem0ai、mem_local_short、mem_report_only、nomem、powermem |
| Intent | `core/providers/intent/` | function_call、intent_llm、nointent |
| VLLM | `core/providers/vllm/` | openai（+ base） |

### 工具调用（`core/providers/tools/`）

`UnifiedToolHandler` 持有一个 `ToolManager`，注册 5 个执行器：

| ToolType | 执行器 | 场景 |
|---|---|---|
| `SERVER_PLUGIN` | `server_plugins/plugin_executor.py` | 本地 Python 函数（`plugins_func/functions/`） |
| `SERVER_MCP` | `server_mcp/mcp_executor.py` | 服务端作为 MCP client 连外部 MCP server |
| `DEVICE_IOT` | `device_iot/iot_executor.py` | 控制设备端 IoT 外设 |
| `DEVICE_MCP` | `device_mcp/mcp_executor.py` | 设备自己实现的 MCP 方法 |
| `MCP_ENDPOINT` | `mcp_endpoint/mcp_endpoint_executor.py` | 小智云 MCP 接入点（`/mcp/` → `/call/` 转换） |

`plugins_func/register.py` 定义 `ToolType`（NONE/WAIT/CHANGE_SYS_PROMPT/SYSTEM_CTL/IOT_CTL/MCP_CLIENT）、`Action`（ERROR/NOTFOUND/NONE/RESPONSE/REQLLM/RECORD）、`ActionResponse`、`FunctionItem`、`DeviceTypeRegistry`。

### 本地插件函数（`plugins_func/functions/`）

`get_weather`、`get_time`、`get_news_from_chinanews`、`get_news_from_newsnow`、`web_search`、`play_music`、`change_role`、`call_device`、`handle_exit_intent`、`search_from_ragflow`、`hass_init`、`hass_state`、`hass_play_music`。

`plugins_func/loadplugins.py: auto_import_modules("plugins_func.functions")` 自动扫描导入；`connection.py` 导入时会调用一次。

### 其它重要工具模块（`core/utils/`）

| 文件 | 职责 |
|---|---|
| `util.py` | 通用工具：ffmpeg PATH 覆盖（线程安全引用计数）、JSON 提取、敏感信息过滤、VAD/ASR 更新检测 |
| `dialogue.py` | `Message` / `Dialogue` 会话消息结构 |
| `prompt_manager.py` | 系统提示词组装与热更新 |
| `output_counter.py` | 设备输出计数（用于配额） |
| `gc_manager.py` | 全局 GC 管理器（5 分钟一次） |
| `cache/` | `cache_manager` + 策略（LRU 等），配置缓存走这里 |
| `voiceprint_provider.py` | 声纹识别接入，`UNKNOWN_SPEAKER_NAME` |
| `context_provider.py` | 上下文提供者（对接 manager-api 的 context provider） |
| `textUtils.py` | 文本清洗（含 MarkdownCleaner、思考标签过滤） |

## 测试与质量

```bash
cd main/xiaozhi-server
python -m pytest -x -q          # pyproject.toml 已配 testpaths=["tests"], asyncio_mode=auto
```

测试布局（`tests/`）：

| 路径 | 覆盖点 |
|---|---|
| `tests/config/test_config_loader.py`、`test_provider_endpoints.py`、`test_provider_registry.py` | 配置加载与 provider 注册表 |
| `tests/core/handle/test_wakeup_response.py` | 唤醒词响应 |
| `tests/core/providers/asr/test_lang_tag_filter.py` | ASR 语言标签过滤 |
| `tests/core/providers/tools/test_plugin_executor_offload.py`、`test_mcp_endpoint_speaker.py` | 工具执行器 |
| `tests/core/providers/llm/`、`tts/` | 思考标签过滤、流式重试、引用安全分句 |
| `tests/core/utils/` | current_time、dialogue、output_counter、textUtils、markdown_cleaner、voiceprint、instance_creators、check_model_key |
| `tests/plugins_func/` | 天气新闻插件、web_search、hass 初始化、插件加载 |
| `tests/test_smoke.py`、`test_memory.py`、`test_rag.py`、`test_stt.py`、`test_llm.py`、`test_tts.py`、`test_manage_api_client_lifecycle.py` | 冒烟与模块级用例 |

> 部分用例依赖 torch / funasr 等重依赖；不装的情况下可先跑 `tests/core/utils` 与 `tests/config` 这类纯 Python 子集。

## 常见问题 (FAQ)

**Q：启动报「找不到 data/.config.yaml 文件」**
A：`config/settings.py` 强制要求该文件存在。先 `mkdir -p data && touch data/.config.yaml`，再按需往里写覆盖项。

**Q：提示「您的配置文件好像既包含智控台的配置又包含本地配置」**
A：`data/.config.yaml` 里既写了 `manager-api.url`（触发智控台模式）又写了 `selected_module`（本地模式字段）。二选一：要么删掉 `selected_module`，要么删掉 `manager-api.url`。

**Q：新增一种 LLM / TTS 供应商**
A：在 `core/providers/<kind>/` 下建**同名目录 + 同名文件**，实现继承对应 Base 的 Provider 类，然后在 `config.yaml` 的 `selected_module` + `<KIND>` 段配置 `type: <name>`。不要改工厂代码。

**Q：设备连上没声音**
A：依次查 `server.websocket` 地址是否与实际可达地址一致（Docker/公网部署时 localhost 不通）、`selected_module` 是否包含 `TTS`、TTS 供应商密钥是否配置、`tts_timeout` 是否过短。

**Q：怎么热更新配置而不重启**
A：manager-api 的 `/admin/server/emit-action` 会通知 Python 端调 `WebSocketServer.update_config()`，重新拉配置并重建组件（VAD/ASR 类型变化时才会真正换实例）。

**Q：`websockets` 报 handshake failed 日志刷屏**
A：已在 `core/websocket_server.py` 用 `SuppressInvalidHandshakeFilter` 过滤无效握手噪声，属正常现象。

## 相关文件清单

```
app.py                        主入口
config.yaml / config_from_api.yaml / mcp_server_settings.json / agent-base-prompt.txt
requirements.txt / pyproject.toml
docker-compose.yml / docker-compose_all.yml
performance_tester.py         性能压测脚本
config/                       logger / settings / config_loader / manage_api_client
core/
  websocket_server.py  http_server.py  connection.py  auth.py
  api/               ota_handler / vision_handler / base_handler
  handle/            textHandle / textMessageProcessor / textMessageHandlerRegistry
                     textMessageType / abortHandle / helloHandle / sendAudioHandle
                     reportHandle / textHandler/*
  providers/         asr llm tts vad memory intent vllm tools
  utils/             util / dialogue / prompt_manager / cache / gc_manager / ...
plugins_func/        register.py / loadplugins.py / functions/*
tests/                pytest 用例
```

## 核心会话状态机（ConnectionHandler 深入）

`core/connection.py`（1867 行）是整个语音网关的单连接会话状态机。下面是逐行读完后提炼的事实，行号均为真实位置。

### 1. 类的职责划分

`ConnectionHandler` 由 `WebSocketServer._handle_connection`（`core/websocket_server.py:121`）创建，每条 WS 连接一个实例，构造参数为 `(config, _vad, _asr, _llm, _memory, _intent, server)`。

**公开方法**

| 方法 | 行号 | 职责 | 返回值 |
|---|---|---|---|
| `handle_connection(ws)` | `core/connection.py:203` | 连接主入口：抓 IP/headers、起后台任务、跑 `async for` 收包循环 | None |
| `handle_restart(message)` | `core/connection.py:558` | 回 `server` 成功包后 `subprocess.Popen` 重启 `app.py` 并 `os._exit(0)` | None |
| `chat(query, depth=0, speaker=None)` | `core/connection.py:1057` | **同步**方法（跑在 executor 线程里）。跑 LLM 流式生成、投递 TTS、执行工具调用、递归回灌 | True / None（LLM 异常时 None） |
| `chat_and_close(text)` | `core/connection.py:1724` | 调 `chat` 后置 `close_after_chat=True` | None |
| `clearSpeakStatus()` | `core/connection.py:1554` | 置 `client_is_speaking=False` | None |
| `close(ws=None)` | `core/connection.py:1558` | 资源清理：VAD/Opus/TTS/ASR 释放、取消任务、清队列、关 WS、关线程池 | None |
| `clear_queues()` | `core/connection.py:1677` | 清 `tts_text_queue` / `tts_audio_queue` / `report_queue`，重置流控器 | None |
| `reset_audio_states()` | `core/connection.py:1707` | 清 VAD + ASR 的所有音频缓冲与标志位 | None |
| `change_system_prompt(prompt)` | `core/connection.py:1052` | 写 `self.prompt` 并同步到 `dialogue` 的 system 消息 | None |

**主要属性分组**

| 组 | 字段 | 行号 |
|---|---|---|
| 连接身份 | `session_id`(uuid4)、`device_id`、`client_ip`、`headers`、`websocket`、`server` | `core/connection.py:92-106` |
| 绑定 | `need_bind`、`bind_completed_event`(asyncio.Event)、`bind_code`、`bind_prompt_interval=60` | `core/connection.py:96-100` |
| 客户端状态 | `client_abort`、`client_is_speaking`、`client_listen_mode`("auto"/"manual")、`client_aec` | `core/connection.py:116-119` |
| 音频 | `audio_format="opus"`、`sample_rate`、`client_audio_buffer`、`client_have_voice`、`client_voice_window`(deque maxlen=5)、`vad_last_voice_time`、`client_voice_stop`、`last_is_voice` | `core/connection.py:112-154` |
| ASR | `asr_audio`(list)、`asr_audio_queue`(queue.Queue)、`current_speaker`、`introduced_speakers`、`system_introduced_speakers` | `core/connection.py:159-163` |
| LLM/对话 | `dialogue`(Dialogue)、`intent_type`、`load_function_plugin`、`func_handler`、`prompt_manager` | `core/connection.py:166-196` |
| TTS | `sentence_id`、`tts_MessageText` | `core/connection.py:169-171` |
| 线程 | `loop`、`stop_event`(threading.Event)、`executor`(ThreadPoolExecutor max_workers=5)、`report_queue`、`report_thread` | `core/connection.py:122-128` |
| 组件 | `vad`、`asr`、`tts`、`llm`、`memory`、`intent`、`voiceprint_provider` | `core/connection.py:134-144` |
| 超时/退出 | `cmd_exit`、`close_after_chat`、`timeout_seconds`、`timeout_task`、`features`、`calling`、`incoming_call` | `core/connection.py:177-201` |

### 2. 会话生命周期与状态机

```mermaid
stateDiagram-v2
    [*] --> 建立连接: websocket_server._handle_connection
    建立连接 --> 等待初始化: create_task(_background_initialize)
    等待初始化 --> 已就绪: bind_completed_event.set()
    已就绪 --> 监听中: 收到 hello
    监听中 --> 收音频: 收到 Opus 帧
    收音频 --> VAD判定: is_vad(PCM)
    VAD判定 --> 收音频: 无语音
    VAD判定 --> 缓冲PCM: 检测到语音
    缓冲PCM --> 缓冲PCM: 静音 &lt; min_silence_duration_ms
    缓冲PCM --> ASR识别: client_voice_stop=True
    ASR识别 --> LLM生成: startToChat
    LLM生成 --> TTS合成: 分句入队 tts_text_queue
    TTS生成 --> 工具调用: 检测到 tool_call
    工具调用 --> LLM生成: Action.REQLLM 递归 depth+1
    工具调用 --> TTS合成: Action.RESPONSE 直接播报
    TTS合成 --> 监听中: tts stop
    监听中 --> 被打断: abort / client_abort=True
    被打断 --> 监听中: 清队列
    监听中 --> 断开: 超时 / WS 关闭
    断开 --> [*]: save_memory + close
```

**关键状态字段的读写点**

| 字段 | 写 | 读 |
|---|---|---|
| `client_listen_mode` | `core/handle/textHandler/listenMessageHandler.py:31`（listen 消息的 `mode`） | `core/providers/vad/silero.py:57`、`core/providers/asr/base.py:63`、`core/handle/receiveAudioHandle.py:29,89` |
| `client_abort` | `core/handle/abortHandle.py:13`（置 True）；`core/handle/receiveAudioHandle.py:103,123,137`、`core/handle/helloHandle.py:118`、`core/handle/intentHandler.py:103,152`（置 False） | `core/connection.py:1172`（中断 LLM 流）、`core/handle/sendAudioHandle.py:221,245`（中断发音频）、`core/providers/tts/base.py:373,432` |
| `client_is_speaking` | `core/handle/sendAudioHandle.py:346`（置 True）、`core/connection.py:1554`（置 False） | `core/handle/receiveAudioHandle.py:29,89`（决定是否自动打断） |
| `client_voice_stop` | `core/providers/vad/silero.py:109`（静音超阈值）、`core/handle/textHandler/listenMessageHandler.py:43`（listen stop） | `core/providers/asr/base.py:76`（非流式触发识别） |
| `client_have_voice` | `core/providers/vad/silero.py:111` | `core/providers/vad/silero.py:106`、`core/providers/asr/base.py:71` |
| `sentence_id` | `core/connection.py:1068`（chat 顶层）、`core/handle/intentHandler.py:48`、`core/handle/helloHandle.py:121`、`core/handle/textHandler/listenMessageHandler.py:75` | `core/handle/sendAudioHandle.py:21,34,181,198,293,306`（过滤旧句）、`core/providers/tts/base.py:378` |
| `asr_audio_queue` | `core/connection.py:383,409`（收包后 put PCM） | `core/providers/asr/base.py:47`（ASR 线程 get） |
| `last_activity_time` | `core/handle/receiveAudioHandle.py:110`、`core/handle/sendAudioHandle.py:224,248`、`core/handle/textHandler/pingMessageHandler.py:32` | `core/connection.py:1746`（超时判定）、`core/handle/receiveAudioHandle.py:114`（无语音判定） |
| `need_bind` | `core/connection.py:821,824,828`（拉配置失败） | `core/connection.py:361`、`core/handle/receiveAudioHandle.py:76` |
| `close_after_chat` | `core/handle/receiveAudioHandle.py:122,143`、`core/connection.py:1731`；`core/handle/abortHandle.py:12` 置 False | `core/handle/sendAudioHandle.py:52`（播完就关） |

### 3. 关键异步协作点

代码里同时存在 **asyncio 事件循环** 与 **线程池** 两套并发原语，跨边界靠 `asyncio.run_coroutine_threadsafe` 与 `asyncio.create_task` 桥接。

| 机制 | 位置 | 说明 |
|---|---|---|
| `asyncio.create_task` | `core/connection.py:237`（`_check_timeout`）、`:240`（`_check_aec_cache_expiry`）、`:250`（`_background_initialize`）、`:346`（`check_bind_device`） | 连接级长驻后台任务 |
| `asyncio.run_coroutine_threadsafe` | `core/connection.py:611,641`（开 TTS/ASR 通道）、`:1050`（`func_handler._initialize()`）、`:1119`（查记忆）、`:1219`（取情绪）、`:1353`（执行工具） | **从 executor 线程跳回事件循环**并 `.result()` 阻塞等待 |
| `ThreadPoolExecutor(max_workers=5)` | `core/connection.py:124` | 三处共用：`self.executor.submit(self._initialize_components)`（`:796`）、`conn.executor.submit(conn.chat, ...)`（`core/handle/receiveAudioHandle.py:105`）、`conn.executor.submit(process_function_call)`（`core/handle/intentHandler.py:225`） |
| `asyncio.to_thread` | `core/providers/asr/fun_local.py:84`（FunASR 推理）、`core/handle/helloHandle.py:162`（TTS 合成） | 重 CPU 计算挪出事件循环 |
| 独立线程 | `asr_text_priority_thread`（`core/providers/asr/base.py:44`）、`tts_text_priority_thread` + `_audio_play_priority_thread`（`core/providers/tts/base.py:369,413`）、`_report_worker`（`core/connection.py:1520`） | 组件内部的消费线程 |
| `queue.Queue` | `asr_audio_queue`、`report_queue`、`tts_text_queue`、`tts_audio_queue` | 跨线程/跨协程的音频与上报管道 |

**取消语义**

- `close()`（`core/connection.py:1558`）会 `cancel()` 并 `await` `timeout_task` 与 `_aec_cache_cleanup_task`（`:1581-1596`）。
- `close()` 由 `_check_timeout` 自己触发时（`core/connection.py:1753`），此时 `self.timeout_task` **就是当前任务**。`close()` 里的 `self.timeout_task.cancel()` + `await self.timeout_task` 会命中「任务 await 自己」的路径——实测在 3.12/3.13/3.14 上表现为先抛 `CancelledError`（被 `:1585` 捕获），因此 `close()` 仍能走到 `ws.close()`，但这条路径依赖 CPython 的具体行为，属于脆弱点。
- `client_abort` 是**协作式取消**：不发 `Task.cancel()`，而是置标志位，由 LLM 流循环（`core/connection.py:1172`）、TTS 消费线程（`core/providers/tts/base.py:373,432`）、发音频协程（`core/handle/sendAudioHandle.py:221,245`）各自检查后退出。

### 4. 音频格式与采样率处理

**上行（设备 → 服务端）**

1. WS 二进制帧 → `core/connection.py:381` `_decode_opus_packet()`
2. 每连接一个 Opus 解码器：`opuslib_next.Decoder(16000, 1)`（`core/connection.py:556`），`decode(opus_packet, 960)` —— **固定 16 kHz 单声道，960 样本/帧 = 60 ms**
3. 解出的 PCM 进 `asr_audio_queue`（`core/connection.py:383`），由 ASR 线程取出后跑 VAD → ASR
4. VAD（`core/providers/vad/silero.py`）内部也按 **512 样本（32 ms）** 切块，`sr` 硬编码 16000（`core/providers/vad/silero.py:80`），状态存在连接的 `_vad_state` / `_vad_context` 上
5. ASR 侧 WAV 封装同样写死 16000 Hz（`core/providers/asr/base.py:209`）

**下行（服务端 → 设备）**

- TTS 输出采样率由 `conn.sample_rate` 决定，取自 `config["xiaozhi"]["audio_params"]["sample_rate"]`（`core/connection.py:246`），默认 **24000**（`config.yaml:95`）
- Opus 编码器按 `conn.sample_rate` 建（`core/providers/tts/base.py:308-313`，60 ms/帧），TTS 原始 WAV 用 ffmpeg/pydub 转帧率（`core/utils/util.py:304,406`）——**下行做了重采样，上行没有**
- 发送按 60 ms/帧节奏由 `AudioRateController` 控速（`core/utils/audioRateController.py`），前 2 帧直接发（`PRE_BUFFER_COUNT`，`core/handle/sendAudioHandle.py:16`）
- MQTT 网关模式下额外包 16 字节头（type/len/seq/timestamp/opuslen，`core/handle/sendAudioHandle.py:104-113`）

**hello 协商的实际行为**：`helloHandle` 把客户端的 `audio_params` 原样写回 `conn.welcome_msg["audio_params"]`（`core/handle/helloHandle.py:55`），但 **`conn.sample_rate` 并不随之更新**——它只在连接建立时从服务端配置读一次（`core/connection.py:246`）。上行解码又硬编码 16 kHz。所以「采样率协商」在代码里其实没闭环：下行采样率由服务端配置决定，上行由解码器写死。

### 5. 工具调用流程

```
LLM 流式产出 (content, tools_call)
   └─ core/connection.py:1171  for response in llm_responses
        ├─ _merge_tool_calls()          core/connection.py:1841  按 index 合并分片
        ├─ direct_answer 虚拟工具        core/connection.py:1193-1212  流式抽 response 送 TTS
        └─ 收流结束后判定 tool_call_flag  core/connection.py:1256
             ├─ 文本协议兜底: extract_json_from_string()  core/connection.py:1260
             └─ 逐个 tool_call:
                  ├─ enqueue_tool_report()                core/connection.py:1351
                  ├─ run_coroutine_threadsafe(
                  │     func_handler.handle_llm_function_call(...))  core/connection.py:1353
                  │     └─ UnifiedToolHandler.handle_llm_function_call  core/providers/tools/unified_tool_handler.py:139
                  │          └─ ToolManager.execute_tool  core/providers/tools/unified_tool_manager.py:76
                  │               └─ 按 ToolType 分派到 5 个 executor
                  └─ future.result(timeout=tool_call_timeout)  core/connection.py:1368
                       └─ _handle_function_result()          core/connection.py:1412
                            ├─ Action.RESPONSE/NOTFOUND/ERROR → 直接播报 + 写对话历史
                            ├─ Action.RECORD  → 写完整 tool_calls/tool/assistant 三段式，不回头调 LLM
                            └─ Action.REQLLM  → 写 assistant(tool_calls)+tool(result)，再 chat(None, depth+1) 递归
```

要点：

- `DIRECT_ANSWER_TOOL`（`core/connection.py:60-76`）是**虚拟工具**，只在 `depth == 0` 时注入（`core/connection.py:1109-1110`），作用是把「调不调工具」的二选一变成「调哪个」，防止小模型误触发真实工具。
- 工具是**并行发起**的（所有 future 先创建，再逐个 `future.result(timeout=...)`），但 timeout 是**每个工具各算一份**，总耗时上界 ≈ 工具数 × `tool_call_timeout`。
- 递归深度上限 `MAX_DEPTH = 5`（`core/connection.py:1082`），触顶后注入一条系统提示强制模型直接给最终答案，并禁用工具。
- 回灌 LLM 走 `dialogue.put(Message(role="assistant", tool_calls=...))` + `Message(role="tool", tool_call_id=...)`（`core/connection.py:1458-1516`）。
- `Dialogue._ensure_tool_calls_complete()`（`core/utils/dialogue.py:66`）会给被打断留下的悬空 `tool_calls` 补一条 `{"status":"interrupted"}` 的 tool 消息，防止大模型 API 报 400。

### 6. 设备配置拉取

`read_config_from_api = true` 时（`core/connection.py:102`），连接建立后由 `_background_initialize`（`:790`）异步拉取：

1. `_initialize_private_config_async()`（`core/connection.py:800`）调 `get_private_config_from_api(self.config, device-id, client-id)`（`config/config_loader.py:87`）
2. 该函数并发请求 manager-api 两个端点（`config/manage_api_client.py`）：
   - `get_agent_models()` → `POST /config/agent-models`（`:252`）
   - `get_correct_words()` → `POST /config/correct-words`（`:268`）
3. 返回码 `10041` → `DeviceNotFoundException`；`10042` → `DeviceBindException`（带 `bind_code`）。两者都置 `need_bind = True`（`:821-826`），此时 `_route_message` 会丢弃所有消息并周期性播报绑定提示（`core/connection.py:337-346`）。
4. 拉到的配置写回 `self.config`，再用 `initialize_modules(...)` 在线程池里重建组件（`core/connection.py:933-959`）。**只有 VAD/ASR 类型变化时才重建 VAD/ASR**（`check_vad_update` / `check_asr_update`，`core/utils/util.py:505,528`），LLM/TTS/Memory/Intent 每连接各建一份。
5. `self.max_output_size`、`chat_history_conf`、`mcp_endpoint`、`voiceprint`、`context_providers` 等也在这里回填（`core/connection.py:913-929`）。

`read_config_from_api = false` 时走本地 YAML，`_initialize_private_config_async` 直接 `bind_completed_event.set()` 返回（`core/connection.py:802-805`），组件由 `_initialize_components`（`:606`）从共享实例或本地配置装配。

**其它出站调用**：`generate_and_save_chat_title()`（`config/manage_api_client.py:286`）在断连时异步生成标题；`report()`（`:295`）上报对话记录（chatType 1=用户音频 / 2=智能体音频 / 3=工具调用）。

### 7. 打断 / 超时 / 心跳的判定条件

| 机制 | 阈值 / 条件 | 位置 |
|---|---|---|
| **服务端主动打断（barge-in）** | `client_is_speaking == True` 且 `client_listen_mode != "manual"` 且 VAD 检测到语音 → 调 `handleAbortMessage` | `core/handle/receiveAudioHandle.py:28-30`（AEC 模式）、`:89-90`（新语音开始） |
| **客户端打断** | 收到 `abort` 消息 → `client_abort = True` + 清队列 + 发 `tts stop` | `core/handle/abortHandle.py:9-20` |
| **无语音断连（一道）** | `now - last_activity_time > close_connection_no_voice_time`(默认 120s) → 播结束语 `end_prompt` | `core/handle/receiveAudioHandle.py:108-132` |
| **无语音断连（二道）** | `now - last_activity_time > timeout_seconds * 1000`，`timeout_seconds = close_connection_no_voice_time + 60`（默认 180s），每 10s 轮询 | `core/connection.py:184-186`、`core/connection.py:1735-1760` |
| **VAD 双阈值** | `threshold` 0.5 / `threshold_low` 0.3，落在中间则沿用 `last_is_voice` | `core/providers/vad/silero.py:89-94`、`config.yaml:614-615` |
| **VAD 语音窗口** | 最近 5 帧中 ≥3 帧判为有声音才算 `client_have_voice` | `core/providers/vad/silero.py:37,101-103` |
| **静音判定（说话结束）** | 静音时长 ≥ `min_silence_duration_ms`（配置 200ms，代码默认 1000ms）→ `client_voice_stop = True` | `core/providers/vad/silero.py:106-109`、`config.yaml:617` |
| **唤醒后抑制 VAD** | `just_woken_up` 为真时不判语音，2 秒后恢复 | `core/handle/receiveAudioHandle.py:21-26,37-40` |
| **ASR 最小音频量** | 累积 PCM > `1920 * 15` 字节（= 15 帧 × 60 ms）才触发非流式识别 | `core/providers/asr/base.py:79-80` |
| **工具调用超时** | `tool_call_timeout` 默认 30 秒，每个工具单独计时 | `core/connection.py:1362,1368` |
| **TTS 超时** | `tts_timeout` 默认 15 秒 | `core/providers/tts/base.py:40-42` |
| **心跳** | `enable_websocket_ping` 开启后才回 `pong`；`ping` 消息同时刷新 `last_activity_time` | `core/handle/textHandler/pingMessageHandler.py:24-46` |
| **WS 层 ping** | `websockets.serve(ping_interval=None)` —— 库级 ping 关闭，只靠应用层 | `core/websocket_server.py:81` |
| **AEC 缓存过期** | 120 秒过期，30 秒轮询 | `core/connection.py:1774,1782` |
| **绑定提示间隔** | 60 秒 | `core/connection.py:100,341` |
| **输出字数配额** | `max_output_size` 超限时播固定提示并断开 | `core/handle/receiveAudioHandle.py:81-86,135-143` |

### 8. 值得注意的坑

**并发 / 竞态**

1. **`self.sentence_id` 是跨线程共享的单一可变字段**。`chat()` 在 depth 0 写它（`core/connection.py:1068`），但 `tts_one_sentence` / `sendAudioMessage` / 流控器都在别的线程读它并做旧句过滤（`core/handle/sendAudioHandle.py:21,34,181`）。代码里已用局部 `current_sentence_id` 缓解（`core/connection.py:1059-1060`），但 `_handle_function_result` 里 `self.tts.store_tts_text(self.sentence_id, text)`（`:1429`）仍直接读共享属性，与前面的局部变量写法不一致。
2. **`self.executor` 只有一个、max_workers=5**，同时被组件初始化、chat、意图工具调用、上报四路共用（`core/connection.py:796`、`core/handle/receiveAudioHandle.py:105`、`core/handle/intentHandler.py:225`、`core/connection.py:1533`）。长耗时的 chat 会挤占上报线程。
3. **`close()` 会把 `self.executor` 置 None**（`core/connection.py:1668`），而 `_report_worker` 下一轮循环还会 `self.executor.submit(...)`（`:1533`）——有 `if self.executor is None: continue` 的保护（`:1530`），但 `close()` 与上报线程之间仍无同步。
4. **`close()` 由超时任务自身触发时会对当前任务自 cancel 并 await 自己**（`core/connection.py:1753` → `:1581-1586`），依赖 CPython 版本的具体行为。
5. **`_background_initialize` 与收包循环并行**（`core/connection.py:250` vs `:253`）。设备连上后立刻发音频时，`self.vad` / `self.asr` 可能还是 None，`_route_message` 会**静默丢弃**这些音频（`core/connection.py:371-372`）。
6. **`bind_completed_event` 用 1 秒超时轮询**（`core/connection.py:354`）：超时未拿到绑定状态就丢消息 + 播绑定提示，之后每条消息都重来一次。

**异常吞掉**

7. `chat()` 里 LLM 抛异常直接 `return None`（`core/connection.py:1160-1162`），**不发任何提示音**，设备侧只看到沉默。
8. `_initialize_components` 整段被一个 `try/except` 包住（`core/connection.py:656-657`），初始化失败只打一行日志，连接仍然留着但组件是空的。
9. `_decode_opus_packet` 解码失败只 `logger.debug` 并返回 None（`core/connection.py:549-551`），坏帧被静默丢弃。
10. `close()` 里 `ws.close()` 的异常被完全吞掉（`core/connection.py:1631-1633,1649-1651`）。
11. `_apply_aec` 失败返回**未处理的原始 PCM**（`core/connection.py:528-530`），等于 AEC 静默失效。

**逻辑 / 契约问题**

12. **上行采样率不协商**：解码器写死 16 kHz / 960 样本（`core/connection.py:556-547`），设备若按 hello 协商到的采样率发包，解码会错位。`conn.sample_rate` 只影响下行。
13. **`self.audio_buffer` 不存在**：`close()` 里 `if hasattr(self, "audio_buffer"): self.audio_buffer.clear()`（`core/connection.py:1577-1578`）——真实字段叫 `client_audio_buffer`（`:147`），这段清理是死代码。
14. **`self.tts_MessageText` 从未被使用**（`core/connection.py:171`），全仓仅此一处赋值。
15. **`calling` / `incoming_call` 是跨模块的隐式开关**，赋值点分散在插件函数与 listen 消息处理里，不看这两处会误判为死字段：
    - `conn.incoming_call = True` —— 收到设备来电指令 `[device_call]` 时标记接听模式（`core/handle/textHandler/listenMessageHandler.py:72`）；被 `plugins_func/functions/call_device.py:48` 的 `_is_answering()` 读取，决定呼叫接口是否带 `answer=true`。
    - `conn.calling = True` —— 插件 `call_device` 主动发起呼叫成功后置位（`plugins_func/functions/call_device.py:94`）；被 `core/handle/sendAudioHandle.py:50` 的 `if not conn.calling` 读取——通话中不发送 `tts stop`、不触发 `close_after_chat`，以维持 speaking 状态。
    - 两者都**只置 True、从不置 False**（`core/connection.py:199,201` 初始化为 False/None 后无复位路径），意味着一次来电/呼叫后，该连接后续的 TTS 收尾逻辑会永久改变。
16. **`_current_artifacts` 只有 getter 没有 setter**（`core/providers/asr/base.py:236-237`），`get_current_artifacts()` 必然抛 `AttributeError`。
17. **共享 VAD/ASR 实例的边界**：`websocket_server` 把 `_vad` / `_asr` 传给每个连接（`core/websocket_server.py:121-128`）。LOCAL 类型 ASR 走共享实例（`core/connection.py:760-766`），靠 `conn.asr_audio_queue` 隔离会话；但 `close()` 里的 `await self.asr.close()`（`core/connection.py:1657-1658`）会关掉**共享**实例，对其它连接有影响。
18. **`chat()` 里的 `run_coroutine_threadsafe(...).result()` 无超时**（`core/connection.py:1119-1122`，查记忆）——记忆服务卡住会挂死整个 chat 线程。
19. **文本协议 `<tool_call>` 标签要求「必须出现在输出最开头」**：兜底解析用 `content_arguments.startswith("<tool_call>")` 判断，而 `content_arguments` 是流式内容的累积串（`core/connection.py:1180,1182`）。模型只要在标签前多输出一个字符（思考前缀、Markdown 围栏、哪怕一个空格），兜底就完全失效、该轮工具调用被丢弃。system prompt 明确要求模型输出裸标签（`core/providers/llm/system_prompt.py:73`），两端约定一致。
    > 标签本身是**纯 ASCII**，文件里不含 U+200B（字节级校验：`connection.py` 与 `system_prompt.py` 中 U+200B 计数均为 0）。若在某些编辑器里看到零宽字符，是渲染层问题，不是源码。
20. **`_merge_tool_calls` 的 index 推断有歧义**（`core/connection.py:1848-1855`）：拿不到 `index` 时按「有无 function_name」猜，可能把不同工具的分片合到一起。
21. **对话历史会无限增长**：`Dialogue.dialogue` 是普通 list（`core/utils/dialogue.py:29`），`put()` 无上限，长会话下 `get_llm_dialogue_with_memory()` 每次都全量重建。
22. **`report_asr_enable` / `report_tts_enable` 直接等于 `read_config_from_api`**（`core/connection.py:130-131`），本地部署模式上报恒关。

## 流式 TTS 深入（TTSProviderBase 与两种接口形态）

`core/providers/tts/base.py`（726 行）是所有 TTS 供应商的基类；上层的分句、重试、Opus 编码、线程模型全在这里，各供应商只实现 `text_to_speak`。

### 接口形态

| 形态 | 实现 | 说明 |
|---|---|---|
| `DUAL_STREAM`（双流：文本流 + 音频流） | `aliyun_stream.py`、`alibl_stream.py`、`xunfei_stream.py`、`huoshan_double_stream.py` | 真正边生成边播，SSE/WS 增量返回 |
| `SINGLE_STREAM`（单流） | `index_stream.py` | 一次请求返回整段音频，按帧切分后推入队列 |
| `NON_STREAM` | `base.py` 及各传统实现（`edge`、`tencent`、`aliyun`、`doubao`、`fishspeech`…） | 落盘 wav 后再转码 |

> `minimax_httpstream.py` 虽然是流式实现，但**没有设置 `interface_type`**，继承基类的 `NON_STREAM`（`base.py:35`）。
> 更关键的是：**TTS 的 `interface_type` 全仓无人消费**——只有 ASR 的被读取（`core/connection.py:762` 判断 `LOCAL` 决定是否共享实例；`core/handle/textHandler/listenMessageHandler.py:44` 判断 `STREAM`）。TTS 这一侧目前是死元数据。

### 基类关键成员

| 成员 | 位置 | 说明 |
|---|---|---|
| `tts_text_queue` / `tts_audio_queue` | `base.py:43-44` | 两个 `queue.Queue`，文本进 → 音频出 |
| `tts_timeout` | `base.py:40-42` | 默认 15 秒，**必须是正的有限数**，否则构造即抛 `ValueError` |
| `correct_words` / `_correct_words_pattern` | `base.py:51-79` | 替换词映射 + 编译好的正则（key 长度降序，保证最长匹配优先） |
| `_reverse_words_pattern` / `_reverse_words_map` | `base.py:64-68` | 反向映射，把 TTS 返回的替换后文本还原为原文（字幕显示用） |
| `punctuations` / `first_sentence_punctuations` | `base.py:84-107` | 句末标点集；**第一句额外允许 `，~、` 逗号类切分**，后续句不允许 |
| `processed_chars` / `tts_text_buff` / `is_first_sentence` | `base.py:83,108-109` | 分句游标与缓冲区 |
| `_sentence_text_map` | `base.py:49,326-358` | `sentence_id → 字幕文本`，只保留最近 5 条防泄漏 |
| `opus_encoder` | `base.py:309-312` | `OpusEncoderUtils(sample_rate=conn.sample_rate, channels=1, frame_size_ms=60)` |

### 分句算法（`_get_segment_text`，`base.py:568-607`）

这是流式 TTS 音质与延迟的关键，也是最容易出 bug 的地方：

1. 取 `full_text[self.processed_chars:]` 作为待切段（`base.py:570-571`）。
2. 找**最早**的合法句末标点（`base.py:581-587`），跳过数字分隔符。
3. `_quote_safe_cut`（`base.py:524-566`）做引号安全切分：
   - 若候选点在**未闭合引号内**，顺延到下一个标点；
   - 候选点后的右引号与句末标点一并带走；
   - 前后配对引号（`「」`、`（）`…）用**计数差**判断闭合，同符引号（`"`）用**奇偶**判断（`base.py:549-559`）；
   - 右引号之后句子还在继续时也顺延；
   - 全部候选都不安全则返回 `-1`，**等更多文本**（流式下正常）。
4. `_is_numeric_separator`（`base.py:509-522`）保证 `1,280`、`15：30` 不被切开；流式下分隔符后还没到字符时**先不切**，避免把 `1,280` 切成 `1`。
5. 切出的文本再经 `textUtils.get_string_no_punctuation_or_emoji` 去掉标点与 emoji（`base.py:596`）。

> 代码注释里明确记录了一个已知折衷（`base.py:500-502`）：`“`(U+201C) 在中文里是开引号、在德语 `„…“` 里是闭引号，计数法无法兼顾，德语句子的切分只能靠「不平衡就顺延」保守处理。

### 线程模型（两个消费线程）

| 线程 | 位置 | 职责 |
|---|---|---|
| `tts_text_priority_thread` | `base.py:369-411` | 从 `tts_text_queue` 取文本 → 分句 → 调 `to_tts_stream` → 音频帧推入 `tts_audio_queue` |
| `_audio_play_priority_thread` | `base.py:413-471` | 从 `tts_audio_queue` 取音频 → 投递 `sendAudioMessage` 协程 → 累积上报数据 |

跨线程回事件循环用 `asyncio.run_coroutine_threadsafe(sendAudioMessage(...), self.conn.loop).result()`（`base.py:460-464`）——**无超时**。

### 替换词的两套机制

| 机制 | 位置 | 覆盖范围 | 使用者 |
|---|---|---|---|
| 一次性整段正则 | `base.py:129-130,198-199` | 整句文本，跨分片也生效 | 所有非流式 + `index_stream` |
| 滑动窗口匹配 `_match_stream_text` | `base.py:664-719` | **跨分片**正确处理（`pending` 前缀缓冲 + 首字索引 `_words_by_first_char`） | 仅 `aliyun_stream:329`、`alibl_stream:224`、`xunfei_stream:250`、`huoshan_double_stream:402` |

`index_stream.py` 与 `minimax_httpstream.py` **不调用** `_match_stream_text`，跨分片的替换词在这两个供应商上可能漏匹配。

反向还原 `_restore_original_text`（`base.py:360-365`）只有 `huoshan_double_stream:545` 与 `alibl_stream:386` 在用。

### 本层值得注意的坑

| # | 问题 | 位置 |
|---|---|---|
| 1 | **`processed_chars` 越界，导致下一句开头被吞**：`_process_remaining_text_stream` 用 `self.processed_chars += len(full_text)`（应加 `len(remaining_text)`）。当一段文本没有句末标点结束时，最后一段走 remaining 路径，`processed_chars` 变为 `已切长度 + 全文长度`，越过全文末尾；下一句文本的前 N 个字符（N = 已切长度）被 `full_text[processed_chars:]` 整段跳过。已用等价代码复现验证 | `base.py:653`；`index_stream.py:87`；`minimax_httpstream.py` 同构 |
| 2 | **`index_stream` / `minimax_httpstream` 的 `tts_text_priority_thread` 缺 `sentence_id` 过滤与 `client_abort` 检查**：打断后队列里残留的旧句子文本仍会被合成并播报。其余 4 个覆写（`aliyun_stream`、`alibl_stream`、`xunfei_stream`、`huoshan_double_stream`）与基类都做了这两个检查 | `index_stream.py:39-74`；`minimax_httpstream.py:96` |
| 3 | **`index_stream.to_tts_single_stream` 的重试是死的**：`max_repeat_time = 5` 之后只调用一次 `text_to_speak`，没有循环，但失败日志仍打印「重试 N 次」并走到「语音生成失败」分支。基类 `to_tts_stream` 有真正的 `while` 循环 | `index_stream.py:93-119`（对比 `base.py:134,168`） |
| 4 | **`to_tts` 与 `to_tts_stream` 是两份近乎重复的实现**（约 130 行），修 bug 容易只改一处 | `base.py:124-192` vs `base.py:194-259` |
| 5 | `asyncio.run()` 在每个句子的 TTS 调用里**新建并销毁事件循环**（文本线程内） | `base.py:136,170,205,237`；`index_stream.py:101` |
| 6 | `sendAudioMessage` 的 `future.result()` **无超时**，发送协程卡住会挂死整个 TTS 播放线程 | `base.py:460-464` |
| 7 | `index_stream` 的 Opus 编码器**硬编码 24000 Hz**（接口返回 24 kHz），且 `open_audio_channels` 因「已有 encoder」不会覆盖（`base.py:309`）。若把 `conn.sample_rate` 配成非 24 k，该供应商下行编码率与配置不符 | `index_stream.py:32-34`；`base.py:309-312` |
| 8 | `handle_opus` 用 `getattr(self, 'current_sentence_id', None)`——该属性只在收到 `FIRST` 消息时赋值，其余时刻靠默认值兜底 | `base.py:117-119,380` |
| 9 | `TTSProviderBase.close()` 只清 `_sentence_text_map` 并关 `self.ws`（TTS 通常没有 ws），**不停止两个消费线程**——线程靠 `conn.stop_event` 退出 | `base.py:479-483` |

## 统一工具调用层深入（core/providers/tools）

工具系统分三层：**注册表（plugins_func/register.py）→ 统一管理器（ToolManager）→ 五类执行器（ToolExecutor）**。

### 分层结构

```mermaid
graph TD
    LLM["LLM 流式输出 tool_calls"] --> H["UnifiedToolHandler.handle_llm_function_call<br/>unified_tool_handler.py:139"]
    H --> M["ToolManager.execute_tool<br/>unified_tool_manager.py:76"]
    M --> S1["ServerPluginExecutor<br/>本地 Python 插件"]
    M --> S2["ServerMCPExecutor<br/>服务端 MCP 服务器"]
    M --> S3["DeviceIoTExecutor<br/>设备端 IoT"]
    M --> S4["DeviceMCPExecutor<br/>设备端 MCP"]
    M --> S5["MCPEndpointExecutor<br/>MCP 接入点"]
    S1 --> REG["all_function_registry<br/>plugins_func/register.py"]
    S2 --> MM["ServerMCPManager<br/>data/.mcp_server_settings.json"]
    S4 --> MC["conn.mcp_client"]
    S5 --> MEC["conn.mcp_endpoint_client"]
```

`UnifiedToolHandler.__init__`（`unified_tool_handler.py:22-52`）一次性创建并注册全部 5 个执行器；`_initialize`（`:57-79`）负责自动导入插件模块、初始化服务端 MCP、连接 MCP 接入点、注入 Home Assistant 设备到提示词。

### 五类工具对照表

| ToolType | 执行器 | 工具来源 | execute 返回的默认 Action |
|---|---|---|---|
| `SERVER_PLUGIN` | `server_plugins/plugin_executor.py` | `all_function_registry`（`@register_function` 装饰注册的本地函数） | 由插件自身返回 |
| `SERVER_MCP` | `server_mcp/mcp_executor.py` | `ServerMCPManager` 连接的外部 MCP 服务器（`data/.mcp_server_settings.json`） | `REQLLM`（`:42`） |
| `DEVICE_IOT` | `device_iot/iot_executor.py` | 设备上报的 IoT 描述符动态生成 | 查询 `RESPONSE`；控制 `REQLLM`（`:92`） |
| `DEVICE_MCP` | `device_mcp/mcp_executor.py` | `conn.mcp_client`（设备侧 MCP 服务） | `REQLLM`（`:61`） |
| `MCP_ENDPOINT` | `mcp_endpoint/mcp_endpoint_executor.py` | `conn.mcp_endpoint_client`（外部 MCP 接入点） | `REQLLM`（`:68`） |

### Action 与 FunctionType 语义

`plugins_func/register.py:25-36` 的 `Action` 决定工具执行后**是否再调一次 LLM**：

| Action | code | 语义 |
|---|---|---|
| `ERROR` | -1 | 出错，`connection.py` 走错误播报 |
| `NOTFOUND` | 0 | 工具不存在 |
| `NONE` | 1 | 什么都不做 |
| `RESPONSE` | 2 | 直接把 `response` 播报给用户 |
| `REQLLM` | 3 | 把 `result` 写进对话历史，**递归再调一次 LLM** |
| `RECORD` | 4 | 只记录工具调用到历史，不调 LLM |

`plugins_func/register.py:9-23` 的 `FunctionType` 决定**是否给插件传 `conn`**：`NONE(1)` / `WAIT(2)` 不传，`CHANGE_SYS_PROMPT(3)` / `SYSTEM_CTL(4)` / `IOT_CTL(5)` 传。执行器据此分派（`server_plugins/plugin_executor.py:38`）。

### 工具描述的生成与缓存

- `ToolManager` 缓存两份数据：`_cached_tools`（`name → ToolDefinition`）与 `_cached_function_descriptions`（OpenAI 格式列表）；`register_executor` 与 `refresh_tools` 会清缓存（`unified_tool_manager.py:19-28,112-115`）。
- `get_function_descriptions` 返回**浅拷贝列表**（`:49-63`），防止调用方就地修改污染缓存。
- 插件工具的描述来自 `config["plugins"][函数名]["description"]`，并在 `get_tools` 时**就地改写全局注册表里的 `func_item.description`**（`plugin_executor.py:122-127`）。
- 插件名支持「模块名」写法：`_expand_plugin_names`（`plugin_executor.py:61-84`）把模块名展开为该模块下所有注册函数名。
- 强制包含的工具：`handle_exit_intent`、`get_lunar`（`plugin_executor.py:103`）。

### 同步插件的执行方式

`server_plugins/plugin_executor.py:15` 定义了**专用线程池** `_PLUGIN_POOL = ThreadPoolExecutor(max_workers=8)`，与 asyncio 默认池隔离（注释说明：默认池还被 DNS 解析、ASR、`initialize_modules` 占用，慢插件会拖垮协程的 DNS 解析）。

- 异步插件 → 直接 `await`（`:44-45`）
- 同步插件 → `run_in_executor(_PLUGIN_POOL, call)`（`:48`），并兼容「同步函数返回协程」的写法（`:50-51`）

### 本层值得注意的坑

| # | 问题 | 位置 |
|---|---|---|
| 1 | **MCP 工具名的 `mcp_` 前缀处理前后不一致**：`get_tools()` 注册的是**原始名**（`:66-70`），但 `execute()` 与 `has_tool()` 会**剥掉 `mcp_` 前缀**（`:36-38, 79-84`）；而下游 `ServerMCPManager.is_mcp_tool()` / `execute_tool()` 比对的又是**原始名**（`mcp_manager.py:105-113,122-132`）。因此当某个 MCP 服务器提供的工具名本身就以 `mcp_` 开头（如 `mcp_search`）时，注册名是 `mcp_search`、实际调用名变成 `search`，必然抛「工具 search 在任意MCP服务中未找到」。工具名不带该前缀时前缀逻辑是 no-op，所以问题不易暴露 | `server_mcp/mcp_executor.py:36-38,66-70,79-84`；`server_mcp/mcp_manager.py:105-132` |
| 2 | **插件描述被就地写进全局注册表**：`func_item.description` 是 `all_function_registry` 里的**共享对象**，`get_tools` 直接改它的 `function.description`（`plugin_executor.py:122-127`）。多连接场景下，A 连接改过的描述会影响 B 连接（配置不同的插件描述会互相覆盖） | `server_plugins/plugin_executor.py:120-127` |
| 3 | **IoT 工具的异常被完全吞掉**：`except Exception as e:` 分支里 `e` 未使用、不打日志，只返回 `arguments.get("response_failure", "操作失败")`。设备侧只能看到「操作失败」，服务端查不到原因 | `device_iot/iot_executor.py:98-100` |
| 4 | **工具名冲突只 warning 不阻断**：不同执行器注册同名工具时后者静默覆盖前者（`all_tools[name] = definition`） | `unified_tool_manager.py:40-42` |
| 5 | **用外部返回的字符串直接索引 `Action` 枚举**：`Action[resultJson["action"]]` —— MCP 返回 `{"action": "..."}` 时若不是合法枚举名会抛 `KeyError`（已被 `except Exception` 兜成 `Action.ERROR`，但错误原因丢失） | `device_mcp/mcp_executor.py:51-59`；`mcp_endpoint/mcp_endpoint_executor.py:58-66` |
| 6 | **`_combine_responses` 丢失子调用的 Action 语义**：多个工具并行调用时，只要有一个是 `REQLLM` 整体就变成 `REQLLM`，但 `RECORD` / `NONE` 的差异被抹平；任一 `ERROR` 则**丢弃其余全部成功结果** | `unified_tool_handler.py:187-218` |
| 7 | **IoT 工具名用下划线编码，解析有歧义**：`get_<设备>_<属性>` 用 `split("_", 2)`、`<设备>_<方法>` 用 `split("_", 1)`。设备名或属性名本身含下划线时会被拆错 | `device_iot/iot_executor.py:28-33,56-59` |
| 8 | **`ToolManager.get_all_tools()` 对单个执行器异常是「记录后继续」**：某个执行器取工具失败只打一条 error，其余执行器的工具照常返回（可用但会缺工具） | `unified_tool_manager.py:43-44` |
| 9 | 服务端 MCP 调用带**重试**（3 次、间隔 2 秒，失败时尝试重连），因此一次工具调用的最坏耗时约 6 秒以上，会顶满 `tool_call_timeout`（默认 30 秒） | `server_mcp/mcp_manager.py:119-120,135-144` |

## 已知问题与上游修复进展（2026-12-13）

本轮深挖定位的 3 项 xiaozhi-server 缺陷，均已提交上游 PR，本仓分支已就绪，等待上游合并：

| 缺陷 | 上游 | 状态 |
|---|---|---|
| TTS 分句游标越界：`_process_remaining_text_stream` 累加 `len(full_text)` 而非 `len(remaining_text)`，游标越过全文末尾，下一段文本开头被吞 | [PR #3616](https://github.com/xinnan-tech/xiaozhi-esp32-server/pull/3616) | OPEN，CI 全绿 |
| `index_stream` / `minimax_httpstream` 覆写的 `tts_text_priority_thread` 缺 `client_abort` + `sentence_id` 两道检查，打断后残留旧句仍被合成播报 | [PR #3618](https://github.com/xinnan-tech/xiaozhi-esp32-server/pull/3618) | OPEN，CI 全绿；已在 [PR #3557](https://github.com/xinnan-tech/xiaozhi-esp32-server/pull/3557) 下留言询问是否并入 |
| IoT 工具执行失败时异常被完全吞掉（`except Exception as e` 既不使用也不记录） | [PR #3617](https://github.com/xinnan-tech/xiaozhi-esp32-server/pull/3617) | OPEN，CI 全绿 |

| 上游 | 本仓分支 | 草稿 |
|---|---|---|
| #3616 | `fix/tts-segment-cursor-overflow` | `.pr-drafts/15-tts-segment-cursor-overflow.md` |
| #3617 | `fix/iot-tool-error-logging` | `.pr-drafts/16-iot-tool-error-logging.md` |
| #3618 | `fix/single-stream-tts-turn-filter` | `.pr-drafts/17-single-stream-tts-turn-filter.md` |

相关材料：`.pr-drafts/upstream-status-2026-12-12.md`（8 项缺陷的上游状态判定与修法）、`.pr-drafts/issue-triage.md`（上游未解决 issue 清单）。

> 上述 PR 上游合并后，本仓对应分支即可 rebase 丢弃；若上游改了同一处（如 #3557 也在改 `tts/base.py`），需 rebase 后再合。
