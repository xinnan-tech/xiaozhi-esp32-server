# CLAUDE.md — manager-web（Web 控制台）

[根目录](../../CLAUDE.md) > **main/manager-web**

> Vue 2 桌面端管理后台：设备、智能体、模型、参数、知识库、音色、OTA 等全部管理界面。

## 变更记录 (Changelog)

- 2026-12-08：首次生成。
- 2026-12-09：新增「前端实现范式（API 层重试 / 页面层 / 与移动端差异）」章节。

---

## 模块职责

- 桌面浏览器端的智控台。设备管理、智能体配置（含快照、标签、模板、上下文提供者、MCP 接入点）、模型/供应商管理、系统参数、字典、替换词、通讯录、知识库、音色/声音克隆、OTA 固件、用户管理。
- 对后端 `manager-api` 的 HTTP 调用封装（`src/apis/`）。
- 6 语言国际化（zh_CN / zh_TW / en / de / vi / pt_BR）。
- 内置一个静态「表情生成器」（`public/generator/`），带字体与 emoji 资源。

## 入口与启动

| 入口 | 说明 |
|---|---|
| `src/main.js` | Vue 应用入口 |
| `src/App.vue` | 根组件 |
| `src/router/index.js` | 路由表 + 守卫（无 token 强制跳登录，重复导航刷新） |
| `src/store/index.js` | Vuex：`token` / `userInfo` / `pubConfig` |
| `src/apis/api.js` | API 聚合入口，导出各业务模块 |
| `src/apis/httpRequest.js` | 请求封装（链式 API、token 注入、静默刷新） |
| `vue.config.js` | 构建配置：dev server 8001，代理 `/xiaozhi` → `http://127.0.0.1:8002` |
| `vitest.config.js` | Vitest 配置：jsdom，include `tests/**/*.test.{js,mjs}`，coverage 仅统计 `src/utils/**` 与 `src/store/**` |

启动命令：

```bash
cd main/manager-web
npm install
npm run serve     # http://localhost:8001
npm run build     # 产物 dist/
```

## 对外接口

前端 → `manager-api`（基址来自环境变量 `VUE_APP_API_BASE_URL`，值为 `/xiaozhi`）。

| 环境 | 文件 | 内容 |
|---|---|---|
| 开发 | `.env.development` | `VUE_APP_API_BASE_URL=/xiaozhi`、`VUE_APP_H5_URL=`（跳转移动端 H5） |
| 生产 | `.env.production` | `VUE_APP_API_BASE_URL=/xiaozhi`、`VUE_APP_PUBLIC_PATH=/`、`VUE_APP_USE_CDN=false` |

API 封装模块（`src/apis/module/`）：`agent.js`、`device.js`、`model.js`、`timbre.js`、`voiceClone.js`、`voiceResource.js`、`knowledgeBase.js`、`correctWord.js`、`addressBook.js`、`dict.js`、`ota.js`、`user.js`、`admin.js`。

请求层约定（`src/apis/httpRequest.js`）：

```js
RequestService.sendRequest()
    .url(`${getServiceUrl()}/agent/list`)
    .method('GET')
    .success(res => { ... })
    .fail(res => { ... })
    .networkFail(res => { ... })
```

- 自动注入 `Authorization: Bearer <token>`（token 从 Vuex `getToken` 取）。
- 自动注入 `Accept-Language`（`zh_CN` → `zh-CN`，`en` → `en-US`）。
- **静默刷新**：token 距过期不足 1 小时时，先调 `POST /user/refresh` 换新 token 再发原请求；单飞锁（`refreshPromise`）防并发重复刷新。
- 错误码 `401` → 清 auth 并跳登录。

## 关键依赖与配置

`package.json`：

| 依赖 | 版本 | 说明 |
|---|---|---|
| `vue` | ^2.6.14 | Vue 2 Options API（非 Vue 3） |
| `element-ui` | ^2.15.14 | UI 组件库 |
| `vue-router` | ^3.6.5 | 路由 |
| `vuex` | ^3.6.2 | 状态 |
| `flyio` | ^0.6.14 | HTTP 客户端 |
| `vue-i18n` | ^8.28.2 | 国际化 |
| `opus-decoder` / `opus-recorder` | ^0.7.7 / ^8.0.5 | 音频录制与解码（聊天记录回放） |
| `highlight.js` | ^11.12.0 | 代码高亮 |
| `sm-crypto` | ^0.5.8 | SM2 加密（与后端 SM2Utils 对应） |
| `@vue/cli-service` | ~5.0.0 | 构建工具（Vue CLI，非 Vite） |

构建相关：

- `vue.config.js`：生产环境启用 Terser（`drop_console`）、gzip 压缩（>20KB）、Workbox Service Worker（`src/service-worker.js`）、CDN externals 开关、webpack filesystem cache。
- `babel.config.js`：babel 转译配置。
- `scripts/check-i18n.js`：校验 6 个语言包 key 一致性与重复 key。**改了 i18n 一定要跑 `npm run check:i18n`。**

## 数据模型 / 目录结构

```
src/
  main.js                应用入口
  App.vue                根组件
  router/index.js        路由表（~20 条）+ 登录守卫
  store/index.js         Vuex（token / userInfo / pubConfig）
  apis/
    api.js               聚合导出
    httpRequest.js       请求封装
    module/*.js          各业务 API
  views/                 页面（24 个）
  components/            通用组件（~40 个）
  utils/                 constant / index / format / date / featureManager
                         cacheViewer / deviceTime.mjs
  i18n/                  zh_CN zh_TW en de vi pt_BR + index.js
  service-worker.js / registerServiceWorker.js   PWA
public/generator/        静态表情生成器（字体、emoji、charsets）
```

### 页面清单（`src/views/`）

| 分类 | 页面 |
|---|---|
| 认证 | `login.vue`、`register.vue`、`retrievePassword.vue` |
| 首页 | `home.vue`、`roleConfig.vue` |
| 设备 | `DeviceManagement.vue`、`OtaManagement.vue`、`AddressBookManagement.vue` |
| 智能体 | `FeatureManagement.vue`（功能配置）、`AgentTemplateManagement.vue`、`TemplateQuickConfig.vue` |
| 模型 | `ModelConfig.vue`、`ProviderManagement.vue` |
| 知识库 | `KnowledgeBaseManagement.vue`、`KnowledgeBaseItem.vue` |
| 音色 | `VoicePrint.vue`、`VoiceResourceManagement.vue`、`VoiceCloneManagement.vue` |
| 系统 | `UserManagement.vue`、`ParamsManagement.vue`、`DictManagement.vue`、`ServerSideManager.vue`、`ReplacementWordManagement.vue` |

### 组件清单（`src/components/`，节选）

`DeviceItem`、`AddDeviceDialog`、`ManualAddDeviceDialog`、`AddModelDialog`、`ModelEditDialog`、`ProviderDialog`、`AgentSnapshotDialog`、`ChatHistoryDialog`、`ContextProviderDialog`、`KnowledgeBaseDialog`、`TtsModel`、`TtsAdvancedSettings`、`VoicePrintDialog`、`VoiceCloneDialog`、`VoiceResourceDialog`、`EditVoiceDialog`、`FunctionDialog`、`ParamDialog`、`DictDataDialog`、`DictTypeDialog`、`ReplacementWordDialog`、`AddressBookDialog`、`FirmwareDialog`、`AddWisdomBodyDialog`、`CacheViewer`、`AudioPlayer`、`MacAddressMask`、`CustomTable`、`CustomDialog`、`CustomPagination`、`CustomButton`、`ManualIcon`、`HeaderBar`、`ChangePasswordDialog`、`ViewPasswordDialog`、`VersionFooter`。

## 测试与质量

```bash
cd main/manager-web
npm run test           # = test:contract && test:unit
npm run test:contract  # node --test tests/*Contract.test.mjs
npm run test:unit      # vitest run
npm run test:snapshot  # node --test 两个 *.test.mjs
npm run check:i18n     # i18n key 一致性检查
```

测试位置：

| 位置 | 内容 |
|---|---|
| `tests/date.test.mjs`、`format.test.mjs` | 工具函数 |
| `tests/deviceTime.test.mjs`、`deviceTimeContract.test.mjs` | 设备时间格式与契约 |
| `tests/featureManager.test.mjs` | 功能开关管理 |
| `tests/modelAddDialog.test.mjs`、`modelEditDialog.test.mjs` | 模型弹窗逻辑 |
| `tests/timbreContract.test.mjs` | 音色契约 |
| `tests/frontendContract.test.mjs` | 前端整体契约 |
| `src/apis/module/agentSnapshotApi.test.mjs`、`src/components/agentSnapshotDisplayUtils.test.mjs` | 快照相关（Vitest） |

> Vitest 的 `include` 只覆盖 `tests/**`，`src/**` 下的 `.test.mjs` 走 `node --test`（`test:snapshot` 脚本），两者分工不同。

## 常见问题 (FAQ)

**Q：新增页面要改哪些地方**
A：`src/views/<Page>.vue` 建组件 → `src/router/index.js` 加路由（记得加 `beforeEach` 守卫的匿名白名单判断）→ `src/apis/module/<x>.js` 加接口 → `src/i18n/*.js` 6 个语言包都加 key。

**Q：改了 i18n 怎么验证**
A：`npm run check:i18n`。它会扫描 6 个语言包，比对 key 集合并报告重复 key。

**Q：接口报 401 被踢登录**
A：`httpRequest.js` 的 `httpHandlerError` 里 code=401 会 `clearAuth()` + 跳登录。检查 token 过期或后端 `SysUserToken` 记录。

**Q：生产构建后静态资源路径不对**
A：看 `.env.production` 的 `VUE_APP_PUBLIC_PATH`，以及 Nginx 的 `root`/`try_files`（`docs/docker/nginx.conf`）。

**Q：怎么本地同时起前后端**
A：后端 `manager-api` 起在 8002，前端 `npm run serve` 起在 8001，`vue.config.js` 已配 `/xiaozhi` 代理转发，无需额外跨域配置。

## 相关文件清单

```
package.json / package-lock.json
vue.config.js / vitest.config.js / babel.config.js / jsconfig.json
.env / .env.development / .env.production / .npmrc
scripts/check-i18n.js
public/generator/**        静态表情生成器资源
src/{main.js,App.vue,router,store,apis,views,components,utils,i18n}
tests/*.test.mjs
```

## 前端实现范式（API 层重试 / 页面层 / 与移动端差异）

> 请求层本身（token 注入、静默刷新、401 跳转）见上文「对外接口 → 请求层约定」，本节只补它没覆盖的部分。

### API 层：回调式 + 自带重试

`src/apis/module/*.js` 每个文件**默认导出对象**，方法签名统一为 `(参数..., callback)`，**回调式**、不返回 Promise。

需要容错的接口在 `src/apis/module/agent.js:4-37` 自带重试工具：

| 常量 | 值 | 作用 |
|---|---|---|
| `CALLBACK_RETRY_LIMIT` | 10 | 最多重试 10 次 |
| `CALLBACK_RETRY_DELAY_MS` | 2000 | 每次间隔 2 秒 |
| `CALLBACK_RETRY_WINDOW_MS` | 20000 | 总时间窗口 20 秒 |

`retryCallbackRequest` 有两种模式：

- **传了 `onTerminalFailure`**：超过次数或超窗口后调 `RequestService.clearRequestTime()` 并触发终止回调（`:10-19`）。
- **没传 `onTerminalFailure`**：走 `RequestService.reAjaxFun(() => retry(retryCount + 1))`（`:6-9`），**没有次数与窗口上限**——后端持续 5xx 时这个请求会一直重试下去。新增需要重试的接口时**务必传 `onTerminalFailure`**。

`attachTerminalFailure` / `terminateCallbackRequest`（`:22-37`）负责在失败路径上清理请求时间戳，避免污染全局的请求时间记录。

### 页面层

- Vue 2 **Options API** + Element UI + Vuex；页面在 `src/views/`（11 个，最大的 `roleConfig.vue` 2419 行、`AddressBookManagement.vue` 1294 行、`KnowledgeBaseManagement.vue` 1286 行、`ParamsManagement.vue` 1064 行、`ModelConfig.vue` 986 行），弹窗在 `src/components/`（约 40 个，如 `AddDeviceDialog.vue`、`AgentSnapshotDialog.vue`、`ChatHistoryDialog.vue`）。
- i18n key 必须在 6 个语言包（`zh_CN`/`zh_TW`/`en`/`de`/`vi`/`pt_BR`）里齐全，改完跑 `npm run check:i18n`。
- 契约测试样板见 `src/apis/module/agentSnapshotApi.test.mjs`（`node --test`），单测用 Vitest。

### 与 manager-mobile 的范式差异（改代码时别混用）

| 维度 | manager-web | manager-mobile |
|---|---|---|
| HTTP 库 | Fly.js（`flyio`），手写链式 `.url().method().success().send()` | alova + `@alova/adapter-uniapp`，`createAlova({ baseURL })` |
| 异步风格 | 回调式 `callback(res)` | Promise / `await` |
| UI 库 | Element UI | wot-design-uni |
| 状态管理 | Vuex | Pinia |
| 组件语法 | Options API | `<script setup>` + `ref`/`computed` |
| 国际化 | vue-i18n 8 | `@/i18n` 的 `t()` |
| 提示组件 | `Message` / `this.$message` | `useMessage()`（wot-design-uni） |
