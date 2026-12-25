# CLAUDE.md

> 本文件为 AI 协作上下文。人类可读的主文档在 `README.md` 与 `docs/`。
> 根目录只写全局视角；细节下沉到各模块的 `CLAUDE.md`。

## 变更记录 (Changelog)

- 2026-12-08：首次生成。完成全仓清点 + 5 个子模块扫描，产出根级架构说明与模块级 CLAUDE.md。
- 2026-12-09：扩充「文档地图」为覆盖 `docs/` 全部 30 篇指南的分类索引。

---

## 项目愿景

小智 AI 语音机器人**服务端**仓库（xiaozhi-esp32-server）。它为小智 AI 硬件（ESP32 固件端）提供后端能力：

- **语音链路网关**：设备连上来发 Opus 音频，服务端做 VAD 切分 → ASR 转写 → LLM 思考 → TTS 合成 → 回传音频，一轮对话在几百毫秒到数秒内完成。
- **管理后台（智控台）**：给运营/管理员用的 Web 与移动端后台，管理设备、智能体（Agent）、模型、音色、知识库、参数。
- **数字人测试台**：浏览器里模拟一台设备，联调整条语音链路。

一句话：**设备端（固件）+ 服务端（语音网关）+ 控制台（管理面）+ 数字人（测试面）** 四层协作。

---

## 架构总览

```mermaid
graph TD
    A["(根) xiaozhi-esp32-server<br/>编排层: Dockerfile / Makefile / docs"] --> B["main/xiaozhi-server<br/>Python 语音网关"]
    A --> C["main/manager-api<br/>Java 管理后端 API"]
    A --> D["main/manager-web<br/>Vue2 Web 控制台"]
    A --> E["main/manager-mobile<br/>uni-app 移动端控制台"]
    A --> F["main/digital-human<br/>数字人测试台 + 唤醒词运行时"]

    B --> B1["core/websocket_server.py<br/>WS :8000 /xiaozhi/v1/"]
    B --> B2["core/http_server.py<br/>HTTP :8003 OTA + 视觉分析"]
    B --> B3["core/connection.py<br/>ConnectionHandler 会话状态机"]
    B --> B4["core/providers/*<br/>ASR/LLM/TTS/VAD/Memory/Intent"]
    B --> B5["core/providers/tools/*<br/>统一工具调用"]
    B --> B6["plugins_func/functions/*<br/>本地插件函数"]

    C --> C1["modules/agent<br/>智能体"]
    C --> C2["modules/device<br/>设备 + OTA"]
    C --> C3["modules/model<br/>模型/供应商配置"]
    C --> C4["modules/knowledge<br/>知识库 RAG"]
    C --> C5["modules/security + sys<br/>鉴权 + 系统管理"]
    C --> C6["common<br/>CRUD 基类/Redis/XSS/加解密"]

    D --> D1["src/apis/module/*<br/>API 封装"]
    D --> D2["src/views/*<br/>页面"]
    D --> D3["src/components/*<br/>弹窗组件"]

    E --> E1["src/pages/*<br/>uni-app 页面"]
    E --> E2["src/api/* + src/http<br/>alova 请求层"]
    E --> E3["src/store/*<br/>Pinia"]

    F --> F1["js/core/*<br/>音频/网络/MCP"]
    F --> F2["wakeword_runtime/*<br/>本地唤醒词服务"]

    click B "./main/xiaozhi-server/CLAUDE.md" "查看语音网关模块"
    click C "./main/manager-api/CLAUDE.md" "查看管理后端 API 模块"
    click D "./main/manager-web/CLAUDE.md" "查看 Web 控制台模块"
    click E "./main/manager-mobile/CLAUDE.md" "查看移动端控制台模块"
    click F "./main/digital-human/CLAUDE.md" "查看数字人测试模块"
```

### 运行时数据流（关键路径）

```mermaid
sequenceDiagram
    participant D as 设备 / 数字人
    participant W as WebSocketServer
    participant C as ConnectionHandler
    participant P as Providers(VAD/ASR/LLM/TTS)
    participant M as manager-api

    D->>W: ws://host:8000/xiaozhi/v1/ (device-id 头)
    W->>W: AuthManager 校验 token（可选）
    W->>C: 新建 ConnectionHandler
    D->>C: hello 消息（采样率/音频格式）
    D->>C: 二进制 Opus 音频帧
    C->>P: VAD 切分 → ASR 转写
    C->>P: LLM 生成回复（流式）
    P->>C: TTS 分句音频
    C->>D: 回传 Opus 音频 + tts start/stop
    C->>M: 上报对话记录 / 拉取智能体配置
```

### 端口约定

| 端口 | 归属 | 用途 |
|---|---|---|
| 8000 | xiaozhi-server | WebSocket 语音网关 `/xiaozhi/v1/` |
| 8003 | xiaozhi-server | HTTP：OTA 接口 `/xiaozhi/ota/`、视觉分析 `/mcp/vision/explain` |
| 8001 | manager-web | 前端 dev server |
| 8002 | manager-api | 后端 API，context-path `/xiaozhi`（Swagger：`/xiaozhi/doc.html`） |
| 8006 | digital-human | 数字人测试页 `http://127.0.0.1:8006/index.html` |
| 9000 | manager-mobile | uni-app H5 dev server |

> Nginx（`docs/docker/nginx.conf`）把 8002 端口的 `/xiaozhi/` 反代到 manager-api 的 8003，静态资源指向 manager-web 构建产物。

---

## 模块索引

| 模块 | 路径 | 语言 / 技术栈 | 一句话职责 |
|---|---|---|---|
| **语音网关** | `main/xiaozhi-server` | Python 3.10/3.11 · FastAPI/WebSocket · loguru | 设备连接、VAD/ASR/LLM/TTS 编排、工具调用、插件函数 |
| **管理后端 API** | `main/manager-api` | Java 21 · Spring Boot 3.4 · MyBatis-Plus · Shiro · Liquibase | 智控台 REST API，设备/智能体/模型/知识库/鉴权/系统参数 |
| **Web 控制台** | `main/manager-web` | Vue 2.6 · Element UI · Vuex · vue-cli 5 | 桌面浏览器管理后台 |
| **移动端控制台** | `main/manager-mobile` | uni-app · Vue 3 · TS · Pinia · pnpm | App / H5 / 小程序形态的移动管理端 |
| **数字人测试台** | `main/digital-human` | 原生 JS ES Module · Python 唤醒词运行时 | 浏览器内模拟设备 + Live2D 形象 + 本地唤醒词服务 |
| **文档** | `docs` | Markdown | 部署、集成、FAQ、多语言 README |
| **编排** | 根目录 | Dockerfile ×3 · Makefile · docker-setup.sh | 镜像构建、一键部署、跨模块测试入口 |

各模块详情见其目录下的 `CLAUDE.md`（顶部有面包屑导航）。

---

## 运行与开发

### 顶层命令

```bash
make help          # 查看可用目标
make test          # = test-fast：python + java + web 三套单测
make test-python   # cd main/xiaozhi-server && python -m pytest -x -q
make test-java     # cd main/manager-api && mvn -B -q test -DfailIfNoTests=false
make test-web      # cd main/manager-web && npm ci && npm test
```

### 各模块启动

```bash
# 语音网关（需要先建 data/.config.yaml）
cd main/xiaozhi-server && python app.py

# 管理后端（需 MySQL 8 + Redis）
cd main/manager-api && mvn -B spring-boot:run   # http://localhost:8002/xiaozhi/doc.html

# Web 控制台
cd main/manager-web && npm install && npm run serve   # http://localhost:8001

# 移动端
cd main/manager-mobile && pnpm install && pnpm dev:h5

# 数字人测试台
cd main/digital-human && pip install -r wakeword_runtime/requirements.txt && python start.py
```

### Docker

- `Dockerfile-server` → 语音网关镜像（基于 `Dockerfile-server-base` 预装 torch/funasr 等大依赖）
- `Dockerfile-web` → 三阶段构建：manager-web 静态产物 + manager-api JAR + Nginx，暴露 8002
- CI：`.github/workflows/docker-image.yml` 在打 `v*.*.*` tag 时推 `ghcr.io/xinnan-tech/xiaozhi-esp32-server:{server,web}_latest`，支持 amd64/arm64

---

## 测试策略

| 模块 | 框架 | 位置 | 说明 |
|---|---|---|---|
| 语音网关 | pytest（asyncio_mode=auto） | `main/xiaozhi-server/tests/` | 纯单测 + 少量 mock；不装 torch/funasr 时也能跑大部分 |
| 管理后端 | JUnit 5 + Mockito + Spring Boot Test | `main/manager-api/src/test/java/` | 分纯单测与需真连 MySQL/Redis 的集成测试（`DeviceTest`、`loginControllerTest`、`ModelConfigPersistenceTest`）；`scripts/check-integration-tests.sh` 守卫集成测试没被静默跳过 |
| Web 控制台 | Vitest + `node --test` | `main/manager-web/tests/`、`src/**/*.test.mjs` | `npm test` = contract 测试 + vitest 单测 |
| 移动端 | `node --test` | `src/pages/**/*.test.mjs` | 纯工具函数契约测试，无 e2e |
| 数字人 | 无自动化测试 | — | 靠浏览器手工联调 |

---

## 编码规范（全局）

- **Python（xiaozhi-server）**：4 空格缩进；日志统一用 `config/logger.py` 的 `setup_logging()` + `logger.bind(tag=TAG)`；类型标注用 `typing`；provider 用「工厂 + 文件名约定」模式（`core/utils/<kind>.py:create_instance` 按 `core/providers/<kind>/<name>/<name>.py` 动态导入），新增 provider 必须同名目录+文件。
- **Java（manager-api）**：包名 `xiaozhi.modules.<模块>`；每模块按 `controller / service / service.impl / dao / entity / dto / vo` 分层；DAO 继承 `BaseDao`，Service 继承 `BaseService`/`CrudService`；统一返回 `Result<T>`，分页用 `PageData<T>`；校验用 `ValidatorUtils.validateEntity` + 分组注解（AddGroup/UpdateGroup/DefaultGroup）；权限用 Shiro `@RequiresPermissions`。
- **Vue（manager-web）**：Vue 2 Options API + Vuex；请求统一走 `src/apis/httpRequest.js` 的 `sendRequest()` 链式 API；i18n key 在 6 个语言包（zh_CN/zh_TW/en/de/vi/pt_BR）里必须齐全，用 `npm run check:i18n` 校验。
- **Vue/uni-app（manager-mobile）**：Vue 3 `<script setup>` + Pinia；请求统一走 `src/http/request/alova.ts`；环境变量在 `env/` 目录（不是根 `.env`）；类型用 `vue-tsc --noEmit` 校验。
- **命名**：目录/文件大小写跟随既有约定（Python 模块多为 snake_case，Java 全小写包 + PascalCase 类）。
- **注释语言**：中文为主，与现有代码保持一致。

---

## AI 使用指引

1. **先定位再动手**：跨模块问题先读根级本文件 → 进入对应模块 `CLAUDE.md` → 再定位到具体文件。
2. **改协议先看 `core/handle/textMessageType.py` 与 `core/handle/textHandler/`**：设备消息类型是枚举 + 注册表模式，新增消息类型要同时改枚举、handler 类、注册表。
3. **加 provider 别手写注册**：ASR/LLM/TTS/VAD/Memory/Intent 各有 `create_instance` 工厂，认准「目录名 = 类名 = 文件名」约定。
4. **数据库改动走 Liquibase**：在 `src/main/resources/db/changelog/` 新增 `YYYYMMDDHHMM.sql`，不要改历史文件。
5. **不要改动生成物**：`.claude/`（本文件所在目录本身已被 `.gitignore` 忽略，但内容需保持可用）、`main/manager-api/target/`、`main/manager-web/node_modules/`、`main/xiaozhi-server/data/`。
6. **不要碰 `.spec-workflow/`**：那是规格模板目录，与代码无关。
7. **中文回复**：所有面向用户的说明用简体中文。
8. **提交前跑对应模块测试**：至少 `make test` 中与你改动模块相关的那一项。

---

## 文档地图

`docs/` 下共 30 篇指南，按主题分组：

| 主题 | 文档 |
|---|---|
| **部署** | `Deployment.md`（Docker + 单模块两种路径）、`Deployment_all.md`（全模块：MySQL/Redis/manager-api/manager-web 一体化）、`docker-build.md`、`all-in-one-digital-human-setup.md`（数字人一体机，含 Openbox/浏览器/唤醒词） |
| **固件与 OTA** | `firmware-build.md`（编译打包烧录）、`firmware-setting.md`（配网与版本确认）、`ota-upgrade-guide.md`（固件命名规则与公网地址配置） |
| **第三方能力集成** | `ragflow-integration.md`（知识库）、`voiceprint-integration.md`（声纹注册与识别）、`powermem-integration.md`（长期记忆，含通义千问/智谱/OpenAI/OceanBase 多后端）、`context-provider-integration.md`（上下文提供者，含 Mock 测试服务）、`homeassistant-integration.md`（HA 三种接法：内置调用/作为 LLM 工具/MCP 服务）、`mqtt-gateway-integration.md`（MQTT+UDP 接入）、`mcp-endpoint-integration.md` 与 `mcp-endpoint-enable.md`（MCP 接入点）、`mcp-vision-integration.md`（视觉模型）、`mcp-get-device-info.md` |
| **语音能力** | `index-stream-integration.md`（IndexTTS，含 PyTorch 2.8.0 与权重转换）、`fish-speech-integration.md`、`paddlespeech-deploy.md`（provider 已内置）、`huoshan-streamTTS-voice-cloning.md`（火山引擎音色克隆） |
| **设备功能** | `device-call-guide.md`（设备间呼叫：通讯录权限、呼叫工具、MQTT 网关）、`websocket-ping-guide.md`（心跳保活消息格式与开启方式） |
| **插件与搜索** | `newsnow_plugin_config.md`（新闻源配置格式）、`web-search-integration.md`（秘塔/Tavily/Serply/Outcrawl/SpecStream 五种）、`weather-integration.md`（和风天气） |
| **账号与运维** | `ali-sms-integration.md`（阿里云短信）、`dev-ops-integration.md`（三模块自动编译运行）、`performance_tester.md`、`contributor_open_letter.md` |
| **数字人与唤醒词** | `digital-human-wakeword.md`（sherpa-onnx 唤醒词模型下载与配置） |
| **其它** | `FAQ.md`（13 条高频问题）、`docs/readme/README_{en,de,es,vi,pt_BR}.md`（多语言 README） |

> 文档多为「外部服务 + 配置项」型指南，涉及第三方服务时先确认其当前版本的端口与鉴权方式——文档里的命令可能已过期。
