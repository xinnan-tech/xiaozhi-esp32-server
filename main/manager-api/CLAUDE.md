# CLAUDE.md — manager-api（管理后端 API）

[根目录](../../CLAUDE.md) > **main/manager-api**

> Java Spring Boot 实现的智控台后端：设备管理、智能体（Agent）、模型/供应商配置、知识库、音色/声音克隆、系统参数与鉴权。

## 变更记录 (Changelog)

- 2026-12-08：首次生成。
- 2026-12-09：新增「鉴权链路深入（Shiro + OAuth2 风格 Token）」章节。
- 2026-12-13：新增「已知问题与上游修复进展」章节。

---

## 模块职责

- 对外提供 `/xiaozhi` context-path 下的全部 REST API（Swagger/Knife4j 文档：`http://localhost:8002/xiaozhi/doc.html`）。
- 管理设备台账、OTA 固件版本、MQTT 网关授权、通讯录。
- 管理智能体（Agent）：基础信息、标签、模板、聊天历史、语音快照（Snapshot）、上下文提供者、MCP 接入点、插件映射。
- 管理模型与供应商配置（ASR/LLM/TTS/VAD 各自的 endpoint 与 key）。
- 知识库（RAGFlow 等外部知识库适配）、替换词文件、音色、声音克隆。
- 系统侧：用户、角色、字典、参数、字典类型、服务端管理（向 Python 端广播动作）。
- 鉴权：Shiro + OAuth2 风格 token；另有一条给 Python 服务端用的 server-secret 通道。

## 入口与启动

| 入口 | 说明 |
|---|---|
| `src/main/java/xiaozhi/AdminApplication.java` | `@SpringBootApplication` 主类。启动后控制台打印 `http://localhost:8002/xiaozhi/doc.html` |
| `pom.xml` | Maven 配置。父 POM `spring-boot-starter-parent:3.4.3`，`java.version=21` |
| `src/main/resources/application.yml` | 主配置：端口 8002、context-path `/xiaozhi`、MyBatis-Plus、Redis、XSS、Knife4j |
| `src/main/resources/application-dev.yml` | dev profile：MySQL `jdbc:mysql://127.0.0.1:3306/xiaozhi_esp32_server`、Redis `127.0.0.1:6379` |

启动命令：

```bash
cd main/manager-api
mvn -B spring-boot:run
# 或打包
mvn -B package -DskipTests=true
```

**JDK 版本注意**：Lombok 1.18.36 在 JDK 27 下编译不过。构建用 **JDK 21**（Temurin 21）。

## 对外接口

所有接口都在 `/xiaozhi` 前缀下。控制器分两类：

### 业务 API（`modules/*/controller/`）

| 控制器 | 路径前缀 | 职责 |
|---|---|---|
| `AgentController` | `agent` | 智能体增删改查、列表、详情 |
| `AgentTemplateController` | `agent/template` | 智能体模板 |
| `AgentChatHistoryController` | `agent/chat-history` | 聊天历史、会话摘要 |
| `AgentSnapshotController` | `agent/snapshot` | 智能体快照的导出/导入（带脱敏） |
| `AgentVoicePrintController` | `agent/voice-print` | 声纹注册与识别 |
| `AgentMcpAccessPointController` | `agent/mcp-access-point` | MCP 接入点 |
| `DeviceController` | `device` | 设备列表、绑定、解绑、编辑、工具调用 |
| `OTAController` | `ota` | 固件版本管理 |
| `OTAMagController` | `otaMag` | 固件包上传（`/otaMag/upload`） |
| `ModelController` / `ModelProviderController` | `model` | 模型配置与供应商 |
| `KnowledgeBaseController` / `KnowledgeFilesController` | `knowledge` | 知识库与文件 |
| `TimbreController` | `timbre` | 音色管理 |
| `VoiceCloneController` / `VoiceResourceController` | `voiceClone` / `voiceResource` | 声音克隆与资源 |
| `CorrectWordController` | `correctWord` | 替换词文件 |
| `LoginController` | `login` / `user` | 登录、注册、短信、token 刷新、公开配置 |
| `AdminController` | `admin` | 管理员用户管理 |
| `SysParamsController` | `admin/params` | 系统参数（含 WebSocket 地址校验） |
| `SysDictDataController` / `SysDictTypeController` | `sys/dict` | 数据字典 |
| `ServerSideManageController` | `admin/server` | Ws 服务端列表、向 Python 端广播动作 |

### Python 服务端专用 API（`modules/config/controller/ConfigController.java`）

路径前缀 `config`，供 `main/xiaozhi-server` 拉配置：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `config/server-base` | 取服务端基础配置 |
| POST | `config/agent-models` | 按 macAddress + selectedModule 取智能体模型配置 |
| POST | `config/correct-words` | 按 macAddress 取替换词 |

### 统一响应格式

`common/utils/Result.java`：

```java
Result<T> { code, msg, data }   // code=0 或 "success" 表示成功；401 表示登录失效
```

分页用 `common/page/PageData.java`，分页参数常量在 `common/constant/Constant.java`（`page`、`limit`、`orderField`、`order`）。

### 权限模型

Shiro：方法级注解 `@RequiresPermissions("sys:role:superAdmin")` 表示仅超级管理员。超级管理员枚举见 `modules/sys/enums/SuperAdminEnum.java`。

WebSocket 地址校验见 `modules/sys/utils/WebSocketValidator.java`：

- `validateUrlFormat()`：正则 `^wss?://[\w.-]+(?:\.[\w.-]+)*(?::\d+)?(?:/[\w.-]*)*$`
- `testConnection()`：服务器侧发起连接测试，5 秒超时。**失败只告警不拦截**（服务器连不上不代表设备连不上），由调用方决定是否允许保存。

## 关键依赖与配置

`pom.xml` 关键依赖：

| 依赖 | 版本 | 用途 |
|---|---|---|
| `spring-boot-starter-parent` | 3.4.3 | 框架基线 |
| `shiro-core / shiro-spring / shiro-web` | 2.0.2（jakarta） | 鉴权 |
| `mybatis-plus-spring-boot3-starter` | 3.5.17 | ORM |
| `liquibase-core` | 4.20.0 | 数据库迁移 |
| `druid-spring-boot-3-starter` | 1.2.20 | 连接池 |
| `knife4j-openapi3-jakarta` | 4.6.0 | API 文档 |
| `springdoc-openapi-starter-webmvc-ui` | 2.8.8 | OpenAPI |
| `bcprov-jdk18on` | 1.78 | SM2 加密 |
| `easy-captcha` | 1.6.2 | 图形验证码 |
| `aliyun-sms`（dysmsapi20170525） | 4.1.0 | 短信 |
| `hutool-all` | 5.8.46 | 工具库 |
| `jsoup` | 1.22.2 | HTML 解析 |
| `guava` | 33.6.0-jre | 集合工具 |
| `okio` | 3.4.0 | 安全版本（修 GHSA-w33c-445m-f8w7） |

Maven 仓库已配阿里云 nexus 镜像。

数据库迁移：`src/main/resources/db/changelog/YYYYMMDDHHMM.sql`（约 120 个文件，按时间戳命名）。**新增迁移只加新文件，不改历史文件。**

## 数据模型

### 业务模块（`modules/`）

| 模块 | 关键实体 | 职责 |
|---|---|---|
| `agent` | `AgentEntity`、`AgentTemplateEntity`、`AgentTagEntity`、`AgentTagRelationEntity`、`AgentSnapshotEntity`、`AgentChatHistoryEntity`、`AgentChatTitleEntity`、`AgentChatAudioEntity`、`AgentVoicePrintEntity`、`AgentContextProviderEntity`、`AgentPluginMapping`、`AgentCorrectWordMappingEntity` | 智能体全生命周期 |
| `device` | `DeviceEntity`、`OtaEntity`、`DeviceAddressBookEntity` | 设备台账、固件、通讯录 |
| `model` | `ModelConfigEntity`、`ModelProviderEntity` | 模型与供应商配置 |
| `knowledge` | `KnowledgeBaseEntity`、`DocumentEntity` | 知识库与文档分块 |
| `timbre` | `TimbreEntity` | 音色 |
| `voiceclone` | `VoiceCloneEntity` | 声音克隆任务 |
| `correctword` | `CorrectWordFileEntity`、`CorrectWordItemEntity` | 替换词 |
| `sys` | `SysUserEntity`、`SysParamsEntity`、`SysDictTypeEntity`、`SysDictDataEntity` | 用户、参数、字典 |
| `security` | `SysUserTokenEntity` | token 持久化 |
| `config` | 无独立实体 | 面向 Python 端的配置出口 |
| `llm` | 无独立实体 | `LLMService` / `OpenAIStyleLLMServiceImpl`，对外提供 OpenAI 风格接口 |

### 通用层（`common/`）

| 包 | 内容 |
|---|---|
| `dao` / `entity` | `BaseDao`、`BaseEntity`（MyBatis-Plus 基础） |
| `service` | `BaseService`、`CrudService` + `BaseServiceImpl`、`CrudServiceImpl` |
| `page` | `PageData<T>`、`TokenDTO` |
| `redis` | `RedisConfig`、`RedisKeys`、`RedisUtils`、`common/aspect/RedisAspect` |
| `xss` | `XssConfig`、`XssFilter`、`SqlFilter`、`XssUtils` |
| `validator` | `ValidatorUtils`、`AssertUtils` + 分组 `AddGroup`/`UpdateGroup`/`DefaultGroup` |
| `utils` | `Result`、`ResultUtils`、`JsonUtils`、`AESUtils`、`SM2Utils`、`SensitiveDataUtils`、`TreeUtils`、`DateUtils` 等 |
| `interceptor` | `DataFilterInterceptor` + `DataScope`（数据权限过滤） |
| `config` | `MybatisPlusConfig`、`RestTemplateConfig`、`AsyncConfig`、`SwaggerConfig` |

### 知识库适配（`modules/knowledge/rag/`）

`KnowledgeBaseAdapter` 接口 + `KnowledgeBaseAdapterFactory` 工厂 + `impl/RAGFlowAdapter` 实现 + `RAGFlowClient` 客户端。`task/DocumentStatusSyncTask` 负责异步同步文档状态。

## 测试与质量

```bash
cd main/manager-api
mvn -B test -DskipTests=false          # 全量
mvn -B package -DskipTests=true        # 只编译
bash scripts/check-integration-tests.sh  # 守卫：集成测试没被静默跳过
```

测试布局（`src/test/java/xiaozhi/`）：

| 路径 | 覆盖点 |
|---|---|
| `common/redis/RedisSerializationTest` | Redis 序列化 |
| `common/service/impl/BaseServiceImplTest` | CRUD 基类 |
| `common/utils/AESUtilsTest`、`JsonUtilsTest`、`SensitiveDataUtilsTest` | 加解密/JSON/脱敏 |
| `modules/agent/dto/AgentUpdateDTOTest` | DTO 校验 |
| `modules/agent/service/impl/AgentSnapshotServiceImplTest`、`AgentSnapshotRedactionRunnerTest` | 快照与脱敏 |
| `modules/agent/typehandler/ContextProviderListTypeHandlerTest` | TypeHandler |
| `modules/config/service/impl/ConfigServiceImplTest` | 配置出口 |
| `modules/correctword/service/impl/CorrectWordFileServiceImplTest` | 替换词 |
| `modules/device/**` | `DeviceControllerTest`、`DeviceServiceImplTest`、`DeviceAddressBookServiceImplTest`、`DeviceAutoUpdateTest`、`DeviceTimeSerializationTest`、`MqttGatewayAuthorizationTest` |
| `modules/knowledge/rag/KnowledgeBaseAdapterFactoryTest` | RAG 适配工厂 |
| `modules/model/service/impl/ModelConfigServiceImplTest`、`ModelConfigPersistenceTest` | 模型配置 |
| `modules/security/config/ShiroConfigTest` | Shiro 配置 |
| `modules/sys/**` | `loginControllerTest`、`SysParamsServiceImplTest`、`SysDictDataServiceImplTest`、`SysParamsControllerWebSocketValidationTest` |
| `modules/timbre/service/impl/TimbreServiceImplTest` | 音色 |
| `testsupport/IntegrationTestEnvironment` | 集成测试环境（需真 MySQL + Redis） |

> 集成测试（`DeviceTest`、`loginControllerTest`、`ModelConfigPersistenceTest`）需要 MySQL 8 + Redis 8。本地缺依赖时整类跳过；CI 上缺依赖必须失败。

## 常见问题 (FAQ)

**Q：构建报 Lombok 相关编译错误**
A：JDK 版本过高。Lombok 1.18.36 不支持 JDK 27，改用 JDK 21。

**Q：想加一个新业务模块**
A：在 `modules/` 下建目录，按 `controller / service / service.impl / dao / entity / dto / vo` 分层。Service 继承 `BaseService` 或 `CrudService`，DAO 继承 `BaseDao`，返回 `Result<T>`。

**Q：接口 404**
A：注意 context-path 是 `/xiaozhi`，实际路径为 `/xiaozhi/<controller前缀>/<方法>`。前端 `getServiceUrl()` 返回 `/xiaozhi` 并拼在 URL 里。

**Q：改了表结构怎么同步**
A：新增 `src/main/resources/db/changelog/<时间戳>.sql`。Liquibase 会按文件名排序执行。

**Q：怎么让 Python 端重新加载配置**
A：`POST /xiaozhi/admin/server/emit-action`，会通过 WebSocket 广播给 Python 端触发 `update_config()`。

## 相关文件清单

```
pom.xml / README.md / scripts/check-integration-tests.sh
src/main/java/xiaozhi/
  AdminApplication.java
  common/      通用层（dao/service/redis/xss/utils/validator/...）
  modules/     agent device model knowledge timbre voiceclone correctword
               security sys config llm
src/main/resources/
  application.yml / application-dev.yml
  db/changelog/*.sql
  mapper/**/*.xml
  i18n/messages*.properties / validation*.properties
src/test/java/xiaozhi/  测试
src/test/resources/application.yml
```

## 鉴权链路深入（Shiro + OAuth2 风格 Token）

### 请求链路总览

```mermaid
sequenceDiagram
    participant C as 客户端<br/>(web / mobile / Python 端)
    participant F as DelegatingFilterProxy<br/>shiroFilter
    participant OF as Oauth2Filter<br/>或 ServerSecretFilter
    participant R as Oauth2Realm
    participant DB as MySQL<br/>sys_user_token / sys_user
    participant A as AuthorizationAttribute<br/>SourceAdvisor

    C->>F: HTTP + Authorization: Bearer token
    F->>OF: 按 filterChainDefinitionMap 匹配
    alt 命中 anon 名单
        OF-->>C: 直接放行
    else 命中 server 名单(/config/** 等)
        OF->>DB: sysParamsService.getValue("server.secret")
        OF->>OF: serverSecret.equals(token)
        OF-->>C: 不匹配则 401
    else 其余路径（全部剩余 URL）
        OF->>OF: isAccessAllowed()==false → executeLogin
        OF->>R: doGetAuthenticationInfo
        R->>DB: getByToken → sys_user_token
        R->>DB: getUser → sys_user
        R-->>OF: SimpleAuthenticationInfo(UserDetail, token)
        OF-->>F: 认证通过
        F->>A: 方法上的 @RequiresPermissions
        A->>R: doGetAuthorizationInfo
        R-->>A: {sys:role:normal} 或 {superAdmin, normal}
        A-->>C: 业务响应
    end
```

Shiro filter 由 `FilterConfig.java:17-26` 以 `DelegatingFilterProxy("shiroFilter")` 注册，URL 覆盖 `/*`，order 为 `Integer.MAX_VALUE - 1`（排在业务 filter 之后）。

### 三类 filter 与路径名单

`ShiroConfig.java:78-103` 用 `LinkedHashMap` 定义链，**按插入顺序首次匹配生效**，`/**` 放在最后。

| 名单 | 路径 | 行号 |
|---|---|---|
| `anon`（放行） | `/ota/**`、`/otaMag/download/**`、`/webjars/**`、`/druid/**`、`/v3/api-docs/**`、`/doc.html`、`/favicon.ico` | `ShiroConfig.java:79-85` |
| `anon`（放行） | `/user/captcha`、`/user/smsVerification`、`/user/login`、`/user/refresh`、`/user/pub-config`、`/user/register`、`/user/retrieve-password` | `ShiroConfig.java:86-92` |
| `server`（服务间密钥） | `/config/**`、`/device/address-book/call`、`/agent/chat-history/report`、`/agent/chat-summary/**`、`/agent/chat-title/**` | `ShiroConfig.java:94-99` |
| `anon`（放行） | `/agent/chat-history/download/**`、`/agent/play/**`、`/voiceClone/play/**` | `ShiroConfig.java:97,100,101` |
| `oauth2`（默认） | `/**` | `ShiroConfig.java:102` |

> 注意 `/user/info`、`/user/change-password` **不在** anon 名单，需要 oauth2。

### Token 生命周期

| 阶段 | 行为 | 位置 |
|---|---|---|
| 生成 | `UUID.randomUUID()` → MD5 → 32 位 hex（随机源为 `SecureRandom`，MD5 只作格式化） | `TokenGenerator.java:16-18,34-44` |
| 存储 | `sys_user_token` 表；`user_id` 与 `token` 各有 UNIQUE 索引 → **每用户最多一条 token** | `SysUserTokenServiceImpl.java:37-84`；DDL `db/changelog/202503141335.sql:23-32` |
| 有效期 | 12 小时（`EXPIRE = 3600 * 12` 秒） | `SysUserTokenServiceImpl.java:34` |
| 登录时 | 已有**未过期** token → 直接复用（不轮换）；已过期 → 重新生成 | `SysUserTokenServiceImpl.java:60-75` |
| 刷新 | `POST /user/refresh`（anon 名单），CAS 更新；`affected == 0` → `TOKEN_INVALID` | `SysUserTokenServiceImpl.java:88-114`；`mapper/security/SysUserTokenDao.xml:18-24` |
| 失效 | `logout()` / `changePassword()` → 把 `expire_date` 置为「当前时间 − 1 分钟」 | `SysUserTokenServiceImpl.java:134-147`；`mapper/security/SysUserTokenDao.xml:14-16` |
| 校验 | 每次请求查库比对 `expire_date` | `Oauth2Realm.java:80-84` |
| 载体 | 前端存 `localStorage['token'].token`，请求头 `Authorization: Bearer <token>` | `main/manager-web/src/apis/httpRequest.js:64,129` |
| 静默刷新 | 剩余 1 小时内，前端用单飞锁触发 refresh 再发请求 | `main/manager-web/src/apis/httpRequest.js:16-70,153` |

Redis **不参与** token 状态，全部状态在 MySQL。

### 关键类职责

| 类 | 职责 | 要点 |
|---|---|---|
| `Oauth2Filter` | 取 token、触发认证、失败返回 401 JSON | 只认 header 的 `Bearer ` 前缀，**不支持 query/cookie**（`:100-108`）；`isAccessAllowed` 恒返回 false（除 OPTIONS，`:47-53`）→ 每请求强制重认证 |
| `Oauth2Realm` | 认证 + 授权 | `supports` 仅接受 `Oauth2Token`（`:46-48`）；`status == null` → `DisabledAccountException`，`status == 0` → `LockedAccountException`（`:95-102`） |
| `Oauth2Token` | `AuthenticationToken` 载体 | `principal` 与 `credentials` 都是同一个 token 字符串 |
| `TokenGenerator` | token 生成 | `MD5(UUID.randomUUID())` → hex |
| `SysUserTokenServiceImpl` | token 的生成 / 刷新 / 失效 | 见上表 |
| `ShiroServiceImpl` | 两个 DAO 转发 | `getByToken` / `getUser` |
| `ServerSecretFilter` | 服务间密钥校验 | **手写 `equals` 比对**，不走 Shiro 认证（`:63-70`） |
| `ServerSecretToken` | `AuthenticationToken` 载体 | 同 `Oauth2Token` |
| `SecurityUser` | 取当前登录用户 | `SecurityUser.getUser()` / `getUserId()` |

### 权限模型：只有两档

`Oauth2Realm.doGetAuthorizationInfo`（`Oauth2Realm.java:54-70`）只发放两个权限码：

- `super_admin == 1` → 同时拥有 `sys:role:superAdmin` 与 `sys:role:normal`
- 否则 → 只有 `sys:role:normal`

全仓 `@RequiresPermissions` 的取值统计与之一致：`sys:role:normal` 72 处、`sys:role:superAdmin` 57 处，**没有第三种权限码**。因此这不是细粒度 RBAC，而是「超管 / 普通」二值模型——新增接口时只能用这两个码之一。

方法级注解生效的前提是 `AuthorizationAttributeSourceAdvisor` 已注册（`ShiroConfig.java:113-120`，`ROLE_INFRASTRUCTURE` + `@Lazy`）。

### ServerSecret 服务间通道

- 用途：Python 语音网关调用 manager-api 拉配置、上报对话、生成标题、发起设备呼叫。
- 密钥：系统参数 `server.secret`（`Constant.java:87`），经 `SysParamsService.getValue` 读取。
- Python 端：`Authorization: Bearer <secret>`（`main/xiaozhi-server/config/manage_api_client.py:82`）；url/secret 缺失或 secret 含「你」字样会直接抛异常拒绝启动（`manage_api_client.py:53-57`）。
- 首次部署须在「参数管理」页复制 `server.secret` 写入 `data/.config.yaml`（`main/xiaozhi-server/config_from_api.yaml:6-7`）。

### 密码与登录

- 密码存储：`PasswordUtils` → `BCryptPasswordEncoder`（`password/PasswordUtils.java:9,28-29`）。
- 传输：登录 / 注册 / 改密 / 找回密码均经 `Sm2DecryptUtil.decryptAndValidateCaptcha`（SM2 加密 + 图形验证码校验），见 `LoginController.java:96-97,135-136,220-221`。
- SM2 公钥从系统参数 `server.public_key` 经 `GET /user/pub-config` 下发（`LoginController.java:244-249`）。
- 登录失败统一抛 `ACCOUNT_PASSWORD_ERROR`，不区分「用户不存在」与「密码错误」（`LoginController.java:104-110`）——**这一点是正确的**，避免了用户枚举。

### 本轮安全发现

| # | 级别 | 问题 | 位置 |
|---|---|---|---|
| 1 | 高 | **CORS 完全开放 + 回显 Origin + `allowCredentials(true)`**：`allowedOriginPatterns("*")` 配合 `allowCredentials(true)`；两个 Filter 在 401 响应里还手动回显请求的 `Origin` 头（`HttpContextUtils.getOrigin()` 直接取 header 不做校验）。任意站点可对本 API 发带凭据的跨域请求 | `WebMvcConfig.java:41-46`；`Oauth2Filter.java:65-66,83-84`；`ServerSecretFilter.java:78-79`；`common/utils/HttpContextUtils.java:68-71` |
| 2 | 高 | **`server.secret` 的默认值是字面量字符串 `'null'`**（不是空值）。若运维未在「参数管理」页改过，`Bearer null` 即可通过所有 `/config/**` 等服务间接口。部署流程靠文档约束，代码层无强制 | `db/changelog/202504112058.sql:25`；`ServerSecretFilter.java:64` |
| 3 | 中 | **敏感资源匿名可读**：语音播放、聊天历史下载、固件包下载都在 anon 名单 | `ShiroConfig.java:97,100,101,80` |
| 4 | 中 | **登录不轮换 token**：同一用户重复登录会复用旧 token（只续期 12 小时），旧 token 不失效 | `SysUserTokenServiceImpl.java:60-67` |
| 5 | 低 | 服务端密钥比较**非常量时间**（`String.equals`），理论上有计时侧信道 | `ServerSecretFilter.java:64` |
| 6 | 低 | **每个请求两次 DB 查询**：`isAccessAllowed` 恒 false，强制走 `doGetAuthenticationInfo` → 查 `sys_user_token` + 查 `sys_user`；无缓存、无 Session | `Oauth2Filter.java:47-53`；`Oauth2Realm.java:80,87` |
| 7 | 低 | `expire_date` 允许为 NULL，而 `Oauth2Realm` 直接 `getTime()` → 潜在 NPE | `Oauth2Realm.java:82`；DDL `db/changelog/202503141335.sql:27` |
| 8 | 低 | `onLoginFailure` 的空 catch 吞掉 IOException | `Oauth2Filter.java:91-92` |

本轮**未发现**硬编码的明文口令或真实密钥入库；`server.secret` 的值由运维在部署时写入系统参数表。

### 鉴权相关测试覆盖

| 测试 | 覆盖内容 |
|---|---|
| `modules/security/config/ShiroConfigTest` | 仅 Bean 装配契约：`shiroFilter` / `lifecycleBeanPostProcessor` / `AuthorizationAttributeSourceAdvisor` 是 static、`@Lazy` 生效、`ROLE_INFRASTRUCTURE` 角色 |
| `modules/sys/loginControllerTest` | 注册、短信验证码、找回密码（需真 MySQL + Redis） |

**缺口**：`Oauth2Filter`、`Oauth2Realm`、`ServerSecretFilter` 均无直接单测；token 的 create / refresh / logout / CAS 并发路径无测试。改动鉴权逻辑时需要手动验证。

## 智能体服务层深入（modules/agent/service/impl）

14 个实现类，约 4500 行。**没有统一的 `AgentServiceImpl` 基类约定**——按职责分为三类继承方式：

| 继承方式 | 使用者 | 特点 |
|---|---|---|
| `BaseServiceImpl<XxxDao, XxxEntity>` | `AgentServiceImpl`、`AgentSnapshotServiceImpl`、`AgentTagServiceImpl`、`AgentContextProviderServiceImpl` | MyBatis-Plus 标准基类 |
| `CrudRepository<XxxDao, XxxEntity>` | `AgentChatHistoryServiceImpl`、`AgentChatAudioServiceImpl`、`AgentVoicePrintServiceImpl`、`AgentPluginMappingServiceImpl`、`AgentTemplateServiceImpl` | 带泛型的仓储基类 |
| `implements XxxService`（无基类） | `AgentChatSummaryServiceImpl`、`AgentChatTitleServiceImpl`、`AgentMcpAccessPointServiceImpl` | 纯接口实现 |

### 数据级权限：超管 或 属主

这是本模块的核心安全模型，**与 `@RequiresPermissions` 的两档角色权限是叠加关系**：

```
方法级 @RequiresPermissions  →  角色门槛（超管 / 普通）
        ↓
service 层 requireAgentPermission  →  资源归属（超管 或 agent.userId == 当前用户）
```

| 方法 | 位置 | 说明 |
|---|---|---|
| `isCurrentUserSuperAdmin()` | `AgentServiceImpl.java:136-139` | 从 `SecurityUser.getUser()` 取当前用户 |
| `hasAgentPermission(agent, userId)` | `AgentServiceImpl.java:148-158` | 超管 → true；否则 `userId.equals(agent.getUserId())` |
| `requireAgentPermission(...)` | `AgentServiceImpl.java:160-163` | 不通过则抛 `ErrorCode.NO_PERMISSION` |
| `hasDevicePermission` / `requireDevicePermission` | `AgentServiceImpl.java:165-175` | 设备侧同构 |

> **隐式契约**：`getAgentById(String id)` 内部调 `requireCurrentUserPermissionIfPresent`（`AgentServiceImpl.java:141-146`），而它在 `SecurityUser.getUserId()` 为 `null`（未登录）时**直接跳过归属校验**。也就是说未登录访问的防护**完全依赖 Shiro filter 层**（除 anon 名单外都要求 oauth2）。改动 anon 名单时必须一并考虑这条路径。

`getAgentById` 还会顺带补齐：记忆模型为「无记忆」时强制 `chatHistoryConf = IGNORE`、缺省 `chatHistoryConf = RECORD_TEXT_AUDIO`、上下文提供者、替换词文件 ID 列表、快照当前版本号（`AgentServiceImpl.java:99-117`）。

### 关键实现要点

| 类 | 要点 |
|---|---|
| `AgentServiceImpl`（719 行） | `getAgentById` 两个重载（带/不带 `userId`）；`updateAgentById` 三个重载，第三个多一个 `boolean createSnapshot` 控制是否留快照（`:347-361`）；`updateAgentMemoryByDeviceMacAddress`（`:546-560`）按设备 MAC 找智能体并改记忆；`createAgent`（`:592`）；`getUserAgents`（`:229`）带关键字与搜索类型过滤 |
| `AgentSnapshotServiceImpl`（1772 行） | 快照是最重的实现：`createSnapshot` / `page` / `getSnapshot` 均带 `@Transactional(rollbackFor = Exception.class)`；配合 `AgentSnapshotRedactionRunner` 做遗留数据脱敏 |
| `AgentSnapshotRedactionRunner`（59 行） | 实现 `SmartInitializingSingleton`：**启动即脱敏** legacy 快照；失败时**抛异常阻塞应用启动**（日志明写 "blocking application startup before it can accept traffic"）。另有 `@Scheduled` 补偿：初始延迟 5 秒、之后每 15 秒一次，用于滚动部署期间旧实例写入的未脱敏数据 |
| `AgentChatHistoryServiceImpl` | `deleteByAgentId(agentId, deleteAudio, deleteText)` 支持分别删除音频与文本（`:105-126`）；`isAudioOwnedByAgent`（`:206-209`）是**音频越权防线**，被声纹服务复用 |
| `AgentVoicePrintServiceImpl`（411 行） | 识别阈值 `RECOGNITION = 0.5`（`:58`）；调外部声纹服务三个端点：`POST /voiceprint/register`、`DELETE /voiceprint/{id}`、`POST /voiceprint/identify`；识别时把该智能体所有声纹 id 拼成逗号串作为 `speaker_ids`；**未注册任何声纹则直接返回 null，不发识别请求**（`:374-376`）；用 `TransactionTemplate` + 独立 `Executor` 分离事务与异步 |
| `AgentChatSummaryServiceImpl`（521 行） | 生成摘要与标题；优先用智能体配置的 SLM 模型（`getSlmModelId`，`:178`），没有则退回默认 LLM 配置（`getDefaultLLMConfig`，`:210`）；`generateSummaryFromMessages`（`:352`）做实际 LLM 调用；`getCurrentAgentMemory`（`:385`）把智能体记忆带入摘要 |
| `AgentTagServiceImpl` | `saveAgentTags(agentId, tagIds, tagNames)` 同时接受 id 与名称，按名去重（`:77-165`）；`deleteTag` 会级联清理关联表 |
| `AgentMcpAccessPointServiceImpl` | `getAgentMcpAccessAddress` / `getAgentMcpToolsList` 从 MCP 接入点拉工具清单；`getAgentMcpUrl(URI)`（`:210`）做地址拆分 |
| `AgentPluginMappingServiceImpl` | `agentPluginParamsByAgentId` 把智能体的插件映射与知识库、模型配置组装起来（`:39-99`） |
| `AgentTemplateServiceImpl` | `updateDefaultTemplateModelId`（`:46-81`）维护默认模板的模型绑定；`reorderTemplatesAfterDelete`（`:83-96`）删除后重排 sort 值 |
| `AgentChatTitleServiceImpl` | `saveOrUpdateTitle(sessionId, title)` 按会话 upsert 标题 |
| `AgentChatAudioServiceImpl` | `saveAudio` / `getAudio` 按 `audioId` 存取对话音频字节 |

### 本层值得注意的坑

| # | 问题 | 位置 |
|---|---|---|
| 1 | **未登录时归属校验被跳过**（见上文「隐式契约」）——新增 anon 路径或绕过 filter 的调用方式会造成越权读 | `AgentServiceImpl.java:141-146` |
| 2 | **快照脱敏失败会阻塞整个应用启动**：`afterSingletonsInstantiated` 里 `redactLegacySnapshots()` 抛异常就直接向上抛，数据库不可用时服务起不来。补偿任务失败则只记日志、等下一轮 | `AgentSnapshotRedactionRunner.java:32-60` |
| 3 | **声纹识别的归属校验依赖 `isAudioOwnedByAgent`**，而 `getVoicePrintAudioWAV` 先查归属再取音频（`:270-291`）；若该校验被绕过即可用任意 `audioId` 注册声纹 | `AgentVoicePrintServiceImpl.java:270-278` |
| 4 | **声纹接口的鉴权头由配置拼装**（`getAuthorization(uri)`，`:256`），需确认配置项不是明文硬编码 | `AgentVoicePrintServiceImpl.java:222-268` |
| 5 | `AgentServiceImpl` 有 **3 个 `updateAgentById` 重载 + 2 个 `getAgentById` 重载**，参数组合容易混淆（`(dto)` / `(dto,userId)` / `(dto,boolean)`），其中 `boolean` 与 `Long` 重载在调用处需靠类型区分 | `AgentServiceImpl.java:347-361` |

## 已知问题与上游修复进展（2026-12-13）

本轮深挖定位的 3 项 manager-api 缺陷，均已提交上游，本仓分支已就绪：

| 缺陷 | 上游 | 状态 |
|---|---|---|
| CORS 全开：`allowedOriginPatterns("*")` + `allowCredentials(true)`，且两个鉴权 Filter 在 401 响应里无条件回显 `Origin`（任意站点可读 401 响应体） | [PR #3619](https://github.com/xinnan-tech/xiaozhi-esp32-server/pull/3619) | OPEN，CI 全绿 |
| 智能体归属校验：无 userId 的 `getAgentById(String)`「有登录态才校验归属」，管理端误用则 service 层静默放行 | [PR #3621](https://github.com/xinnan-tech/xiaozhi-esp32-server/pull/3621) | OPEN，CI 全绿 |
| `server.secret` 默认值是字面量 `'null'`（`isBlank("null")` 为 false → `Bearer null` 可通过服务间认证；`POST /config/server-base` 只需该 header 即返回供应商原始 api_key） | [issue #3620](https://github.com/xinnan-tech/xiaozhi-esp32-server/issues/3620) | 等维护者在「启动期生成 / 过滤期拒绝 / 改默认值+迁移」中定方向 |

| 上游 | 本仓分支 | 草稿 |
|---|---|---|
| #3619 | `fix/manager-api-cors-allowlist` | `.pr-drafts/18-manager-api-cors-allowlist.md` |
| #3621 | `refactor/manager-api-agent-ownership-entry` | `.pr-drafts/20-manager-api-agent-ownership-entry.md` |
| #3620 | —（待维护者定方向后再提） | `.pr-drafts/bodies/issue-server-secret-default.body.md` |

### ⚠️ 排查过的一个坑

「未登录就跳过归属校验」看起来是漏洞，但**不能简单收紧**：无 userId 的 `getAgentById` 有 6 处调用，**全部**在服务间链路（`/config/agent-models`、`/agent/chat-summary/*`、`/agent/chat-title/*`），而这些链路**没有用户登录态**，凭证由 `server.secret` 承担 —— 收紧会直接打断 Python 端拉配置与聊天摘要/标题。

管理端 `/agent/**` 下只有 `chat-history/download` 与 `play` 是 anon，两者都不走 `getAgentById`，其余路径都要过 oauth2 filter → **目前不存在可实际利用的越权路径**。PR #3621 的做法是**把隐式契约变显式**（拆成 `getAgentById(id,userId)` 与 `getAgentByIdForServerAccess(id)`），而不是改变判定。

相关材料：`.pr-drafts/upstream-status-2026-12-12.md`、`.pr-drafts/issue-triage.md`。
