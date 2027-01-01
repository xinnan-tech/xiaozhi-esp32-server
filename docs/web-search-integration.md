# 联网搜索插件使用指南

## 功能简介

联网搜索插件 `web_search` 支持在对话过程中实时联网搜索信息并返回结果。可选择秘塔（Metaso）、Tavily、Serply、Outcrawl、SpecStream，单模块部署还可选择 Context.dev。

## API Key申请指南

各搜索源的特点：
- Tavily搜索：每个月1000次免费额度。
- 秘塔搜索：拥有较为优质的国内数据源。
- Serply搜索：返回谷歌搜索结果，注册赠送2500次免费额度，额度用完后需要付费。
- Outcrawl搜索：面向AI智能体的网页搜索接口，每月1000 credits免费额度。
- Context.dev搜索：可在搜索时限定来源域名，返回标题、摘要和可用的发布日期。
- SpecStream搜索：注册赠送10美元，每条结果带来源链接和摘要，有发布日期时一并返回；每1000次搜索5美元（每次最多10条结果）。

## API Key申请指南

### 方式一：使用秘塔搜索

- 访问 [秘塔搜索API](https://metaso.cn/search-api/api-keys)，注册并登录账号
- 在API密钥管理页面，点击"创建新的Key"
- 复制生成的API Key（以 `mk-` 为前缀），这是配置所需的关键信息

### 方式二：使用Tavily搜索

- 访问 [Tavily控制台](https://app.tavily.com/home)，注册并登录账号
- 在控制台中创建API Key
- 复制生成的API Key（以 `tvly-` 为前缀），这是配置所需的关键信息

### 方式三：使用Serply搜索

- 访问 [Serply](https://serply.io)，注册并登录账号
- 在控制台中创建API Key
- 复制生成的API Key，这是配置所需的关键信息
- 接口说明见 [Serply文档](https://serply.io/docs)

### 方式四：使用Outcrawl搜索

- 访问 [Outcrawl](https://outcrawl.ai)，注册并登录账号
- 在控制台中创建API Key
- 复制生成的API Key，这是配置所需的关键信息
- 接口说明见 [Outcrawl文档](https://outcrawl.ai/docs/search/overview)

### 方式五：使用SpecStream搜索

- 访问 [SpecStream](https://specstream.ai/signup?src=xiaozhi-esp32-server)，注册并登录账号
- 在工作区的 Agents & API 页面创建API Key
- 复制生成的API Key，这是配置所需的关键信息
- 接口说明见 [SpecStream文档](https://specstream.ai/search-api)

### 方式六：使用 Context.dev 搜索（仅单模块部署）

- 登录 [Context.dev 控制台](https://www.context.dev/dashboard/api-keys)，如无账号请先注册。
- 新建专用密钥并复制到 `data/.config.yaml`，不要提交密钥。
- 接口说明见 [Context.dev 搜索文档](https://docs.context.dev/api-reference/web-scraping/search)。

例如，为 ESP32 助手限定官方文档来源：

```yaml
plugins:
  web_search:
    provider: "contextdev"
    contextdev_api_key: ""  # 填入专用密钥，不复用其他搜索源的 api_key
    include_domains: ["espressif.com"]
    max_results: 3
```

仅调用搜索工具时向 Context.dev 发送查询词、结果数量（1 到 100）和可选的域名列表。
`include_domains` 可填写 1 到 100 个域名（不含协议和路径），也允许其子域名；不限制来源时请省略该项。
部署端控制此列表，模型无法修改。未配置密钥时不发送请求，失败时不自动重试或切换到其他搜索源。

## 配置方式

### 方式1. 使用智控台部署（推荐）

- 登录智控台
- 进入"配置角色"页面，选择要配置的智能体
- 点击"编辑功能"按钮，在右侧参数配置区域找到"联网搜索"插件
- 勾选"联网搜索"
- 填入搜索源（`metaso`、`tavily`、`serply`、`outcrawl`或`specstream`），并将对应的`API Key`填入配置项
- 保存配置，再保存智能体配置

### 方式2. 单模块xiaozhi-server部署

在 `data/.config.yaml` 中配置：

- 将搜索源填入 `provider`，可选值为 `metaso`、`tavily`、`serply`、`outcrawl`、`specstream` 或 `contextdev`
- 将申请到的API Key填入 `api_key`（`contextdev` 请按方式六填写 `contextdev_api_key`）

```yaml
plugins:
  web_search:
    provider: "metaso"
    api_key: "你的API Key"
```

如需自定义返回结果数量和工具描述，可额外配置 `max_results` 和 `description`：

```yaml
plugins:
  web_search:
    provider: "metaso"
    description: "联网搜索工具。当用户明确需要联网搜索问题时使用此工具。"
    max_results: 5
    api_key: "你的API Key"
```

同时在 `functions` 列表中确保已启用 `web_search`：

```yaml
plugins:
  functions:
    - web_search
```

配置完成后重启服务即可生效。
