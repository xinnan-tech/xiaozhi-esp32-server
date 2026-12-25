# CLAUDE.md — digital-human（数字人测试台）

[根目录](../../CLAUDE.md) > **main/digital-human**

> 浏览器内模拟一台小智设备：采集麦克风音频 → Opus 编码 → 走 WebSocket 打到服务端，同时用 Live2D 形象与字幕展示服务端回传的语音。本地另带一个唤醒词运行时服务。

## 变更记录 (Changelog)

- 2026-12-08：首次生成。

---

## 模块职责

- **测试页**：提供可配置的测试页面（设备 MAC、名称、client-id、OTA 地址、WS 地址、唤醒词列表），把浏览器当成设备接入 `main/xiaozhi-server`。
- **前端交互**：Opus 录制/编码、音频播放、流上下文管理、WebSocket 连接、OTA 下发、MCP 工具注册、Live2D 形象渲染、UI 控制、后台预加载。
- **唤醒词运行时**（`wakeword_runtime/`）：独立的 Python 服务，做本地唤醒词检测，并通过事件桥（WebSocket）把「检测到唤醒词」事件推给浏览器。
- 提供 3 个 Live2D 角色资源（hiyori / natori）。

## 入口与启动

| 入口 | 说明 |
|---|---|
| `start.py` | Python 入口。启动 `TestRuntimeHttpServer`（静态页面 + 事件桥 WS）+ `TestRuntimeApplication`（唤醒词运行时） |
| `index.html` | 测试页面 |
| `js/app.js` | 前端主应用（ES Module，import 时带 `?v=0205` 版本戳） |
| `wakeword_runtime/runtime/app.py` | 唤醒词运行时应用（插件式：AudioPlugin + WakeWordPlugin） |
| `wakeword_runtime/runtime/http_server.py` | HTTP 服务（页面 + `/wakeword-ws` 事件桥 + `/health`） |

启动命令：

```bash
cd main/digital-human
pip install -r wakeword_runtime/requirements.txt
python start.py
```

访问地址：

| 地址 | 用途 |
|---|---|
| `http://127.0.0.1:8006/index.html` | 测试页面 |
| `ws://127.0.0.1:8006/wakeword-ws` | 唤醒词事件桥 |
| `http://127.0.0.1:8006/health` | 健康检查 |

## 对外接口

### 与 xiaozhi-server 的接口

| 方向 | 协议 | 说明 |
|---|---|---|
| 出站 | `GET {otaUrl}` | 拉取 OTA 配置（拿到 ws 地址、MQTT/UDP 网关等） |
| 出站 | `ws://{serverUrl}` | 语音主通道。连接时带 `device-id`（用 MAC）、`client-id` 头 |
| 出站 | MCP 接入点 | 注册/调用 MCP 工具 |

### 唤醒词事件桥（本模块内部）

`ws://127.0.0.1:8006/wakeword-ws`，事件类型（`wakeword_runtime/bridge/event_bridge.py` + `runtime/app.py` 的 `EventPublisher` 协议）：

| 事件 | 含义 |
|---|---|
| `publish_service_ready()` | 唤醒词服务就绪 |
| `publish_service_stopping()` | 服务停止 |
| `publish_detected(wake_word)` | 检测到唤醒词 |

前端监听入口：`js/core/network/wakeword-bridge.js`（`startWakewordBridgeListener()`，在 `app.js` 初始化时调用）。

### MCP 工具（`js/config/default-mcp-tools.json` + `js/core/mcp/tools.js`）

`initMcpTools()` 注册本地 MCP 工具，供 LLM 侧调用（对齐服务端的 `MCP_ENDPOINT` 工具类型）。

## 关键依赖与配置

### 前端（无构建步骤，原生 ES Module）

用 `<script type="module">` 直接加载，无 npm/webpack 打包。关键库在 `js/` 下：

| 库 | 位置 | 说明 |
|---|---|---|
| libopus | `js/utils/libopus.js` | Opus 编解码 WASM/asm.js 实现 |
| Live2D Cubism | `js/live2d/live2d.js` + `live2dcubismcore.min.js` + `cubism4.min.js` + `pixi.js` | 形象渲染 |
| 业务代码 | `js/core/**`、`js/ui/**`、`js/utils/**` | 音频/网络/MCP/UI |

> 改前端文件后要同步更新 import 里的 `?v=0205` 版本戳，否则浏览器缓存旧文件。

### 唤醒词运行时（`wakeword_runtime/requirements.txt`）

基于 sherpa-onnx 的 KWS。模型目录默认 `models/`（被 `.gitignore` 忽略，需自行下载，见 `docs/digital-human-wakeword.md`）。

### 配置（`wakeword_runtime/config.json`）

```json
{
  "wakeword": { "enabled": true },
  "model_dir": "models",
  "audio": { "input_device": null, "sample_rate": 16000, "channels": 1 },
  "detector": {
    "num_threads": 4, "provider": "cpu", "max_active_paths": 2,
    "keywords_score": 1.8, "keywords_threshold": 0.1,
    "num_trailing_blanks": 1, "cooldown_seconds": 1.5
  },
  "logging": { "level": "INFO", "dir": "logs", "file": "wakeword-runtime.log" }
}
```

### 浏览器侧配置持久化

`js/config/manager.js` 用 localStorage 键保存测试配置：

| key | 内容 |
|---|---|
| `xz_tester_deviceMac` | 设备 MAC（首次访问随机生成，**作为 device-id 上报**） |
| `xz_tester_deviceName` | 设备名称 |
| `xz_tester_clientId` | client-id |
| `xz_tester_otaUrl` | OTA 接口地址 |
| `xz_tester_wsUrl` | WebSocket 地址 |
| `xz_tester_wakewordWsUrl` | 唤醒词事件桥地址 |
| `xz_tester_wakewordEnabled` | 是否启用唤醒词 |
| `xz_tester_wakewordList` | 唤醒词列表（换行分隔） |
| `xz_tester_emojiEnabled` | 是否显示 emoji |

默认唤醒词列表（`DEFAULT_WAKE_WORDS`）：你好小智 / 你好小志 / 小爱同学 / 你好小鑫 / 你好小新 / 小美同学 / 小龙小龙 / 喵喵同学 / 小滨小滨 / 小冰小冰 / 嘿你好呀。

## 数据模型 / 目录结构

```
start.py                    Python 入口
index.html                  测试页面
css/{index.css,bg.png}
js/
  app.js                    主应用（App 类：init / initLive2D / initCamera）
  config/
    manager.js              localStorage 配置读写
    default-mcp-tools.json  默认 MCP 工具定义
  core/
    audio/opus-codec.js     Opus 编解码封装
    audio/player.js         音频播放
    audio/recorder.js       麦克风采集
    audio/stream-context.js 流上下文
    network/websocket.js    WS 连接
    network/ota-connector.js OTA 拉取
    network/wakeword-bridge.js 唤醒词事件桥
    mcp/tools.js            MCP 工具注册
  live2d/                   Live2D / PIXI
  ui/controller.js          UI 控制
  ui/background-load.js     后台预加载
  utils/{logger,blocking-queue,libopus}.js
images/                     页面素材
resources/                  Live2D 角色资源（hiyori_pro_zh / natori_pro_zh）
wakeword_runtime/
  config.json               运行时配置
  config/{config_loader,logging_setup}.py
  core/{detector,detector_assets,microphone}.py
  plugins/{base,manager,audio,wake_word}.py
  bridge/event_bridge.py    事件桥
  runtime/{app,http_server}.py
  requirements.txt
```

### 唤醒词运行时架构

`TestRuntimeApplication`（`runtime/app.py`）通过 `PluginManager` 组装插件：

- `AudioPlugin`（`plugins/audio.py`）：麦克风采集
- `WakeWordPlugin`（`plugins/wake_word.py`）：sherpa-onnx KWS 检测

`wakeword.enabled=false` 时不注册这两个插件，页面仍可正常使用。

## 测试与质量

本模块**无自动化测试**，靠浏览器手工联调。相关文档：

- `main/digital-human/README.md`：开发文档（启动、目录说明）
- `docs/digital-human-wakeword.md`：唤醒词模型下载、配置与调试
- `docs/all-in-one-digital-human-setup.md`：一体机部署、Kiosk 全屏启动、开机自启

## 常见问题 (FAQ)

**Q：页面打开后连不上服务端**
A：检查测试页里的 OTA 地址与 WebSocket 地址。服务端地址应填可达的 IP（不能是 localhost）。服务端启动日志会打印 `Websocket地址是 ws://<ip>:8000/xiaozhi/v1/`。

**Q：麦克风不可用**
A：`js/core/audio/recorder.js` 的 `checkMicrophoneAvailability()` 会在非 localhost 的 http 页面下受限（浏览器安全策略），需要 https 或 localhost。

**Q：改了 JS 但页面没变化**
A：import 都带 `?v=0205` 缓存戳，改完要手动 bump 版本号；也可能是 Service Worker/浏览器缓存。

**Q：唤醒词一直不触发**
A：检查 `wakeword_runtime/models/` 是否已下载模型（被 gitignore，需按文档下载）；`config.json` 的 `keywords_score`/`keywords_threshold`；`audio.input_device` 是否为空导致用了默认设备。

**Q：Live2D 形象不显示**
A：检查 `resources/` 下角色目录是否完整（`.model3.json` / `.moc3` / 纹理），以及浏览器是否支持 WebGL。

**Q：服务端口能改吗**
A：8006 是 `wakeword_runtime/runtime/http_server.py` 里的默认值，改那里；`start.py` 启动时会打印实际地址。

## 相关文件清单

```
README.md / start.py / index.html
js/{app.js,config,core,live2d,ui,utils}
css/ / images/ / resources/
wakeword_runtime/{config.json,config,core,plugins,bridge,runtime,requirements.txt}
```
