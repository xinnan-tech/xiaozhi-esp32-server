# CLAUDE.md — manager-mobile（移动端控制台）

[根目录](../../CLAUDE.md) > **main/manager-mobile**

> uni-app（Vue 3 + TypeScript）移动端管理后台，可打包成 App、H5、小程序。

## 变更记录 (Changelog)

- 2026-12-08：首次生成。
- 2026-12-09：新增「页面实现范式（新增页面前先看这节）」章节。

---

## 模块职责

- 移动形态的智控台：智能体编辑（基础信息、模型源、语速音调、功能工具）、设备管理、设备配网（WiFi / 超声波）、聊天记录查看、声纹管理、系统设置。
- 与 `manager-api` 通信的 alova 请求层，含 token 鉴权与自动刷新。
- 多端适配：App（Android/iOS/Harmony）、H5、各家小程序。

## 入口与启动

| 入口 | 说明 |
|---|---|
| `src/main.ts` | 应用入口 |
| `src/App.vue` | 根组件 |
| `src/pages.json` | 页面路由表 + tabBar + easycom 规则 |
| `src/router/interceptor.ts` | 路由拦截（登录态） |
| `src/http/request/alova.ts` | alova 请求实例（鉴权、刷新、语言头） |
| `vite.config.ts` | Vite + uni 插件链 |
| `manifest.config.ts` / `pages.config.ts` | uni-app manifest / pages 生成配置 |
| `eslint.config.mjs` | `@uni-helper/eslint-config` + unocss + vue |

启动命令：

```bash
cd main/manager-mobile
pnpm install                # 必须用 pnpm（有 preinstall only-allow pnpm）
pnpm dev:h5                 # H5
pnpm dev:app                # App
pnpm dev:mp-weixin          # 微信小程序
pnpm build:h5 / build:app / build:mp-weixin
pnpm type-check             # vue-tsc --noEmit
pnpm lint / lint:fix
```

## 对外接口

后端基址来自 `env/` 目录的环境变量（**注意不是根目录 `.env`**）：

| 变量 | 说明 |
|---|---|
| `VITE_SERVER_BASEURL` | 后端地址，如 `http://host:8002/xiaozhi` |
| `VITE_APP_PORT` | dev server 端口（默认 9000） |
| `VITE_APP_PUBLIC_BASE` | H5 路由 base |
| `VITE_LOGIN_URL` | 登录页路径 |
| `VITE_UPLOAD_BASEURL` | 上传地址（`/otaMag/upload`） |
| `VITE_APP_PROXY` / `VITE_APP_PROXY_PREFIX` | H5 开发时是否走 Vite 代理及前缀 |
| `VITE_DELETE_CONSOLE` | 构建时是否删 console |

环境文件：`env/.env`、`env/.env.development`、`env/.env.production`、`env/.env.test`。

API 层（`src/api/`）：

| 文件 | 覆盖 |
|---|---|
| `auth.ts` | 登录、注册、忘记密码、token 刷新 |
| `agent/agent.ts` + `agent/types.ts` | 智能体列表/详情/保存/标签/快照 |
| `device/device.ts` + `device/index.ts` + `device/types.ts` | 设备列表、详情、解绑、时间格式化 |
| `chat-history/chat-history.ts` + `index.ts` + `types.ts` | 聊天记录列表与详情 |
| `voiceprint/voiceprint.ts` + `index.ts` + `types.ts` | 声纹管理 |

请求层（`src/http/request/alova.ts`）：

- `createAlova({ baseURL: getEnvBaseUrl(), timeout: 5000, statesHook: VueHook })`
- `createServerTokenAuthentication` 处理 token 注入与过期刷新；401 时 `uni.reLaunch` 到登录页。
- `beforeRequest` 里对 H5 动态刷新 baseURL（用户可在设置里改服务器地址）。
- `Accept-Language` 由 `langMap` 把 `zh_CN`/`en`/`zh_TW`/`de`/`vi`/`pt_BR` 转成标准格式。

## 关键依赖与配置

`package.json`：

| 依赖 | 版本 | 说明 |
|---|---|---|
| `@dcloudio/uni-app` 及各平台子包 | 3.0.0-4060620250520001 | uni-app 运行时（版本号必须全平台对齐） |
| `vue` | ^3.4.21 | Vue 3 |
| `pinia` | 2.0.36 | 状态管理 |
| `alova` + `@alova/adapter-uniapp` | ^3.3.3 / ^2.0.14 | 请求库 |
| `@tanstack/vue-query` | ^5.62.16 | 服务端状态 |
| `wot-design-uni` | ^1.9.1 | UI 组件库 |
| `z-paging` | 2.8.7 | 上拉分页 |
| `dayjs` | 1.11.10 | 时间 |
| `sm-crypto` | 0.5.8 | SM2 加密 |
| `unocss` | 65.4.2 | 原子化 CSS |
| `vue-tsc` | ^2.2.10 | 类型检查 |
| `openapi-ts-request` | ^1.1.2 | 从 OpenAPI 生成请求代码 |

包管理器：`pnpm@10.10.0`（`packageManager` 字段锁定），Node >= 18，pnpm >= 7.30。

`patches/@dcloudio__uni-h5.patch`：对官方 uni-h5 的补丁。

## 数据模型 / 目录结构

```
src/
  main.ts  App.vue  pages.json  env.d.ts  typings.ts
  api/            agent/ device/ chat-history/ voiceprint/ auth.ts
  http/request/   alova.ts enum.ts types.ts
  hooks/          usePageAuth.ts useRequest.ts useUpload.ts（AutoImport 自动注入）
  store/          user.ts config.ts lang.ts provider.ts plugin.ts speedPitch.ts
  layouts/        default.vue tabbar.vue fg-tabbar/
  pages/          index agent chat-history device device-config
                  login register forgot-password settings voiceprint
  components/     custom-tabs/ secure-random-bridge/
  utils/          index.ts platform.ts toast.ts uploadFile.ts secure-random.ts
  i18n/           zh_CN zh_TW en de vi pt_BR + index.ts
  static/         图标、tabbar 图、默认头像
env/              .env .env.development .env.production .env.test
```

### 页面（`src/pages.json`）

| 页面 | 说明 |
|---|---|
| `pages/index/index` | 首页（tabBar） |
| `pages/agent/index` / `edit` / `provider` / `speedPitch` / `tools` | 智能体列表 / 编辑 / 模型源 / 语速音调 / 功能工具 |
| `pages/chat-history/index` / `detail` | 聊天记录 |
| `pages/device/index` | 设备管理 |
| `pages/device-config/index` + `components/` | 配网页（wifi-config / wifi-selector / ultrasonic-config） |
| `pages/voiceprint/index` | 声纹管理 |
| `pages/settings/index` | 系统设置 |
| `pages/login/index` / `register/index` / `forgot-password/index` | 认证 |
| `pages/login/privacy-policy-{zh,en}.vue` / `user-agreement-{zh,en}.vue` | 协议页 |
| `pages-sub/demo/index` | 分包示例页 |

tabBar 三项：`首页`（`pages/index/index`）、`配网`（`pages/device-config/index`）、`系统`（`pages/settings/index`）。

### Store（Pinia）

`user`（登录态与用户信息）、`config`（公共配置）、`lang`（当前语言）、`provider`（供应商列表）、`plugin`（插件/功能列表）、`speedPitch`（语速音调）。

## 测试与质量

```bash
cd main/manager-mobile
pnpm type-check   # vue-tsc --noEmit
pnpm lint
pnpm test:snapshot # node --test 四个 .mjs
```

测试（`node --test`，无 e2e）：

| 文件 | 覆盖 |
|---|---|
| `src/pages/agent/components/agentSnapshotUtils.test.mjs` | 快照工具函数 |
| `src/pages/agent/components/agentSnapshotContracts.test.mjs` | 快照契约 |
| `src/pages/agent/components/voicePreviewUtils.test.mjs` | 语音预览 |
| `src/pages/device/deviceTimeUtils.test.mjs` | 设备时间工具 |

## 常见问题 (FAQ)

**Q：环境变量改了不生效**
A：变量必须在 `env/` 目录（`vite.config.ts` 里 `envDir: './env'`），不是根目录 `.env`。改完重启 dev server。

**Q：怎么改后端地址**
A：`env/.env.development` 的 `VITE_SERVER_BASEURL`；运行时 H5 还可在「设置」页改，`beforeRequest` 会用最新 baseURL。

**Q：pnpm install 报 only-allow 错误**
A：必须用 pnpm（`preinstall: npx only-allow pnpm`）。用 npm 会被拦截。

**Q：新增页面步骤**
A：建 `src/pages/<组>/<页面>.vue`（写 route-block）→ `vite-plugin-uni-pages` 自动生成 `pages.json` → 需要时在 `src/api/<组>/` 加接口 → 6 个 i18n 语言包补 key。

**Q：uni-app 编译报错（vite:vue devToolsEnabled）**
A：`vite.config.ts` 里已内置 `fix-vite-plugin-vue` 插件禁用 devTools（绕开 dcloud 官方 issue #4952），不要删。

**Q：类型报错但 `vue-tsc` 没跑**
A：CI/提交前必须跑 `pnpm type-check`；生成的 `auto-import.d.ts`、`uni-pages.d.ts` 是自动产物，不要手改（已在 eslint ignore 里）。

## 相关文件清单

```
package.json / pnpm-lock.yaml / pnpm-workspace.yaml
vite.config.ts / tsconfig.json / uno.config.ts / eslint.config.mjs
manifest.config.ts / pages.config.ts / index.html
.env 目录：.env .env.development .env.production .env.test
scripts/postupgrade.js / patches/@dcloudio__uni-h5.patch
src/{main.ts,App.vue,api,http,hooks,store,layouts,pages,components,utils,i18n,static}
```

## 页面实现范式（新增页面前先看这节）

> 请求层（alova、token、动态 baseURL）见上文「对外接口」，本节只讲页面内部怎么写。

### 基本形态：`<script setup>` + 组合式 API

以 `src/pages/agent/tools.vue`（609 行，功能工具配置页）为例，这是**最完整的一个范例页**：

```vue
<script setup lang="ts">
import { useMessage } from 'wot-design-uni/components/wd-message-box'
import { getMcpAddress, getMcpTools } from '@/api/agent/agent'
import { t } from '@/i18n'
import { usePluginStore } from '@/store'

const message = useMessage()          // 轻提示
const pluginStore = usePluginStore()  // Pinia

const segmentedList = ref<string[]>([t('agent.tools.notSelected'), t('agent.tools.selected')])
const currentSegmented = ref(t('agent.tools.notSelected'))
const notSelectedList = ref<any[]>([])
const selectedList = ref<any[]>([])

const allFunctions = computed(() => pluginStore.allFunctions)
const functions = computed(() => pluginStore.currentFunctions)
const agentId = computed(() => pluginStore.currentAgentId)
</script>
```

约定：

- **状态一律 `ref` / `computed`**，不写 `data()` / `methods`。
- **跨页面共享状态走 Pinia**，store 的字段在页面里用 `computed` 包一层再暴露（如 `pluginStore.allFunctions`）。
- **API 直接 `await`**，不需要回调包装：`const address = await getMcpAddress(agentId.value)`（`:72`）、`const tools = await getMcpTools(agentId.value)`（`:84`）。
- **提示用 `useMessage()`**（wot-design-uni），**文案用 `t()`**（`@/i18n`），键名按 `模块.子项.字段` 组织（如 `agent.tools.notSelected`）。

### 插件参数的三种编辑类型

功能工具的每个参数可能是三种形态，页面要分别处理（`tools.vue`）：

| 参数类型 | 处理函数 | 做法 |
|---|---|---|
| 普通标量 | `handleParamChange`（`:163`） | 直接赋值 |
| 数组 | `handleArrayChange`（`:178`） | 多行文本 → `value.split('\n').filter(Boolean)` |
| JSON | `handleJsonChange`（`:196`） | `JSON.parse(value)` 后回填 |

编辑中的原始文本用两个 `Record<string, string>` 缓存，避免每次输入都丢格式：`arrayTextCache` / `jsonTextCache`（`:31-32`）。

参数元数据的解析走 `normalizeFunctionParams`（`:34`），其中 `JSON.parse(paramInfo)` 有 try/catch 兜底。

### 本层值得注意的坑

| # | 问题 | 位置 |
|---|---|---|
| 1 | **`handleJsonChange` 的 `JSON.parse` 没有 try/catch**（`:199`）：用户在 JSON 编辑框里输入半截内容会直接抛异常，页面无提示。同类未保护的 `JSON.parse` 还出现在 `pages/chat-history/detail.vue:95,245`、`pages/agent/edit.vue:297,1074`、`pages/agent/components/AgentSnapshotPanel.vue:1070` | `src/pages/agent/tools.vue:196-199` |
| 2 | **深拷贝用 `JSON.parse(JSON.stringify(value))`**（`agent/edit.vue:243`）：对大对象是 O(n) 双重建，大数据量下有性能代价 | `src/pages/agent/edit.vue:243` |
| 3 | `pluginStore` 的字段在页面里**再包一层 `computed`**（`:16-18`）而不是直接解构 store——直接解构会丢失响应性，保持这个写法 | `src/pages/agent/tools.vue:16-18` |

### 与 manager-web 的差异

两端范式完全不同，**不要把 web 的写法搬到移动端**（反之亦然）：请求库 alova vs Fly.js、`await` vs 回调式、`<script setup>` vs Options API、Pinia vs Vuex、wot-design-uni vs Element UI。详见 `main/manager-web/CLAUDE.md` 的「与 manager-mobile 的范式差异」表。
