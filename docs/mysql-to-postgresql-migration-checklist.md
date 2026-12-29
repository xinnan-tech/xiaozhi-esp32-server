# MySQL 替换为 PostgreSQL 改造清单（评审定稿）

| 项目 | 内容 |
|---|---|
| 版本 | v0.3（2026-12-29 按方案实施，见第 11 节实施记录） |
| 日期 | 2026-12-28（初稿）/ 2026-12-29（评审回填、按方案实施） |
| 代码基线 | `E:/workspace/ai/xiaozhi-esp32-server` |
| 范围 | `main/manager-api` 数据层 + Liquibase + 集成测试/CI + Docker 编排 + 文档 |
| 状态 | 已评审并实施：D-01 ~ D-07 全部拍板，分支 `feature/postgresql-migration` |

---

## 0. 评审要点（先看这里）

1. **改造范围**：只有 `manager-api` 直连 MySQL；`xiaozhi-server`（Python）、`manager-web`、`manager-mobile` 不涉及数据库改动。RAGFlow、voiceprint-api 仍只支持 MySQL，本次**暂不集成**，不随之切库（D-07）。
2. **7 个决策已拍板**：D-01=A 双轨、D-02=A ICU 排序规则、D-03=A `jsonb`、D-04=A `timestamp without time zone` + `TimeZone`、D-05=**无存量数据不导入**、D-06=A PG 触发器、D-07=**暂不集成** RAGFlow/voiceprint。详见第 3 节。
3. **★ 因 D-05 / D-07，本次范围大幅缩小**：不做存量数据迁移（第 4.4 节、第 6 节 Runbook 整体不适用）、不做双工具数据校验；不再保留 MySQL 容器（`docker-compose_all.yml` 直接换 PG，不留兼容分支），目标库是**全新空库，由 Liquibase 全量初始化**。
3. **工作量集中点**：114 个 Liquibase SQL 脚本，其中 31 个含 DDL、21 个使用 MySQL JSON 函数（含 `JSON_TABLE`/`JSON_SEARCH`/`JSON_ARRAYAGG`）、8 个使用 `SET @` 动态 SQL、23 个含 `\"` 转义字符串、34 个文件有 343 条无列名 `INSERT ... VALUES`。
4. **应用侧改动很小**：pom 换驱动、2 个 yml、1 个分页配置、5 个 Mapper XML 局部修复、1 处 Java 查询改写，以及 22 处 `.like()` 改为显式排序规则的 `ILIKE`（`PgLike`，D-02 实施要求，见第 11 节）；其余 SQL 基本兼容。
5. **最大行为变化**是大小写敏感性（MySQL `utf8mb4_unicode_ci` → PG 默认区分大小写）和 `DATETIME` 时区语义，必须靠 D-02/D-04 方案 + 回归测试兜底。
6. **实施时对 D-02 的修正**：PostgreSQL 的库级默认排序规则恒为确定性（`DEFAULT_COLLATION_OID` 不允许非确定性），`CREATE DATABASE ... LOCALE_PROVIDER icu ICU_LOCALE 'und-u-ks-level2'` 并不会让库默认比较不区分大小写；且 `LIKE/ILIKE`、`replace()` 等 substring 搜索函数不支持非确定性排序规则。最终落地方式见第 11.1 节。

---

## 1. 目标与非目标

### 1.1 目标

- `manager-api` 的数据存储、Liquibase 建表/初始化、集成测试、Docker 全模块部署全部切换到 PostgreSQL。
- 对外 HTTP 接口、返回结构、业务行为保持不变。
- 已有 MySQL 存量数据可完整迁移，校验可量化，切库失败可回滚。

### 1.2 非目标

- 不改 `xiaozhi-server`、`manager-web`、`manager-mobile` 代码（隐私政策页面已写 `MySQL/PostgreSQL`，无需修改）。
- 不更换 MyBatis-Plus / Druid / Liquibase 技术栈。
- 不迁移、也暂不集成 RAGFlow、voiceprint-api（D-07）。
- 不做分库分表、读写分离等架构调整。

---

## 2. 现状基线（代码实测）

| 项 | 实测结果 | 关键位置 |
|---|---|---|
| 驱动 | `com.mysql:mysql-connector-j` | `manager-api/pom.xml:163-167` |
| 数据源 | `com.mysql.cj.jdbc.Driver`，`jdbc:mysql://127.0.0.1:3306/xiaozhi_esp32_server?...serverTimezone=UTC...` | `application-dev.yml:13-17` |
| MyBatis-Plus | 分页拦截器未指定 `DbType`；`id-type: ASSIGN_ID`；`jdbc-type-for-null: 'null'` | `MybatisPlusConfig.java:27`、`application.yml:55,62` |
| Mapper XML | 20 个 | `src/main/resources/mapper/**` |
| 内联 SQL | 1 处 `@Select`（`ORDER BY d.id DESC LIMIT 1`，PG 可用） | `AgentDao.java:28-33` |
| Service 动态 SQL | 多处 `QueryWrapper.like()`、`.last("LIMIT 1")` | 见 4.2 |
| 建表脚本 | 114 个，全部登记在 `db.changelog-master.yaml`；114/114 一一对应，无缺失 | `src/main/resources/db/changelog/` |
| DDL 脚本 | 31 个（`CREATE/ALTER/DROP TABLE`、索引） | 附录 A |
| MySQL JSON 函数 | 21 个脚本 | 附录 B |
| 动态 SQL | 8 个脚本（`SET @` + `PREPARE/EXECUTE`） | 附录 C |
| `\"` 转义字符串 | 23 个文件、1392 处；`\n` 1 处（`202610291451.sql`） | 附录 D |
| 无列名 INSERT | 34 个文件、343 条 `INSERT INTO tbl VALUES (...)` | 附录 D |
| `ON UPDATE CURRENT_TIMESTAMP` | 4 处（`202505022134.sql:15`、`202604211515.sql:10,33`、`202605251426.sql:35`） | 附录 D |
| `AUTO_INCREMENT` | `ai_agent_chat_history.id`、`ai_agent_plugin_mapping.id` | `202505022134.sql:7`、`202505292203.sql:180` |
| `ENUM` | `ai_chat_message.role ENUM('user','assistant')`（该表后续迁移中会被删除，但前置脚本必须能执行） | `202503141346.sql:170` |
| 外键约束 | 0 个（无需担心数据迁移装载顺序） | 全部脚本 |
| 集成测试 | 4 个真连库测试 + 公共探测类 | `AgentChatTimestampIntegrationTest`、`DeviceTest`、`ModelConfigPersistenceTest`、`loginControllerTest`、`IntegrationTestEnvironment` |
| CI | GitHub Actions `mysql:8.0` service，3306 | `.github/workflows/test.yml:52-66` |
| 全模块编排 | `mysql:latest` 容器 + `SPRING_DATASOURCE_DRUID_URL` 等环境变量 | `main/xiaozhi-server/docker-compose_all.yml:48-51,58-77` |
| 部署脚本 | 容器名列表、compose 文件升级逻辑 | `docker-setup.sh:140-200` |
| 文档 | 开发环境、部署步骤、MySQL 说明 | `manager-api/README.md`、`docs/Deployment_all.md`、`main/README.md`、`main/README_en.md`、`README.md`、`docs/ragflow-integration.md`、`docs/voiceprint-integration.md` |

---

## 3. 技术决策（已评审：2026-12-29）

| 编号 | 决策点 | 备选方案 | 建议 | 影响 | 评审结论 |
|---|---|---|---|---|---|
| D-01 | Liquibase 脚本组织 | **A. 双轨**：保留原 `db/changelog/*` 给 MySQL，新增 `db/changelog-pg/*` + 新 master，运行只走 PG<br>**B. 单轨**：原地把 114 个文件改成 PG 语法 | **A**（仍需同步上游时）；若确定不再合并上游则选 B，脚本少一半 | A：多一套目录；B：上游合并成本高 | **A · 双轨**（新增 `db/changelog-pg/*` + `db.changelog-master-pg.yaml`，原 MySQL 脚本保留不动） |
| D-02 | 大小写语义 | **A. 库级 ICU 非确定性排序规则**（`und-u-ks-level2`，接近 MySQL 不区分大小写）<br>**B. 关键列 `citext`**（`username`、`agent_code`、`agent_name` 等）<br>**C. 不改库、搜索改 `ILIKE`** | **A**（PG 16 `CREATE DATABASE ... LOCALE_PROVIDER icu ICU_LOCALE 'und-u-ks-level2'`）；若托管库不允许 ICU，则用 B + C 组合 | A 最接近原语义，改动最小；C 只解决搜索、唯一键仍变严格 | **A · ICU 非确定性排序规则**（**实施落地**：PG 的库默认 collation 恒为确定性，改为「所有文本列 `COLLATE ci_ai`」，`ci_ai` 由 Liquibase 首个 changeset 创建；等值/唯一约束/排序语义等价库级；`LIKE/ILIKE` 与 `replace()` 等需显式 `COLLATE "und-x-icu"`，见第 11.1 节） |
| D-03 | JSON 列类型 | **A. `jsonb`**<br>**B. `json`**（保留原文）<br>**C. `text`** | **A**，JDBC URL 加 `stringtype=unspecified`；若评审要求 JSON 文本逐字节不变则选 B | `jsonb` 会规范化键顺序/空格；应用只做解析和 DTO 比较，当前未发现原文比较 | **A · `jsonb`** + JDBC URL `stringtype=unspecified` |
| D-04 | 时区方案 | **A. `timestamp(3) without time zone` + 连接级 `TimeZone=Asia/Shanghai`**<br>**B. `timestamptz`** | **A** | A 保持 `TimestampToLongTypeHandler` 与 `AgentChatTimestampIntegrationTest` 现有语义；B 会改变墙钟读法 | **A · `timestamp(3) without time zone`** + 连接级 `TimeZone=Asia/Shanghai` |
| D-05 | 存量数据迁移 | **A. pgloader `data only`** 灌入 Liquibase 建好的 PG 表<br>**B. 自研导出/导入脚本** | **A** | 表结构由 Liquibase 控制，避免 pgloader 建出与实体不一致的结构 | **无存量数据，不导入**（跳过 pgloader 与全表比对；目标为全新空库，由 Liquibase 全量初始化） |
| D-06 | `ON UPDATE CURRENT_TIMESTAMP` | **A. PG 触发器统一维护 `updated_at/update_date`**<br>**B. 全部改为应用层 `FieldMetaObjectHandler` 填充** | **A + 对实体补 `FieldFill` 双保险** | 目前 `ai_agent_chat_history.updated_at` 等依赖数据库自动更新，实体未标注 `FieldFill` | **A · PG 触发器**（`set_updated_at()` + `BEFORE UPDATE` 触发器覆盖 4 处列；实体 `FieldFill` 仅作可选加固，不强制） |
| D-07 | 第三方共用 MySQL 容器 | **A. RAGFlow/voiceprint 单独起 MySQL**，PG 容器只服务小智<br>**B. 保留 MySQL 容器只给第三方用** | **A 或 B 均需产品确认**，不能直接删 MySQL 容器 | `docs/ragflow-integration.md`、`docs/voiceprint-integration.md` 明确写“共用智控台 MySQL” | **暂不集成**（不保留 MySQL 容器，编排中直接换 `postgres:16`；两篇集成文档加暂不集成提示，后续需要时各自单独起 MySQL） |

---

## 4. 详细改造清单

> 优先级：P0 = 必须随本次切换完成；P1 = 切换前应完成；P2 = 可随后续迭代。
> 每个条目验收标准默认包含“改造后单测/集成测试通过”。

### 4.1 阶段 1：驱动与配置（P0）

| 编号 | 位置 | 改造内容 | 验收标准 |
|---|---|---|---|
| DB-01 | `manager-api/pom.xml:163-167` | 删除 `mysql-connector-j`，加入 `org.postgresql:postgresql`（scope `runtime`，版本由 Spring Boot 3.4.3 BOM 管理） | `mvn dependency:tree` 无 MySQL 驱动；`mvn -DskipTests package` 成功 |
| DB-02 | `application-dev.yml:13-17` | 改 `org.postgresql.Driver` 与 `jdbc:postgresql://127.0.0.1:5432/xiaozhi_esp32_server?stringtype=unspecified&options=-c%20TimeZone%3DAsia%2FShanghai&connectTimeout=30&socketTimeout=30`；删除 `useUnicode`、`characterEncoding`、`serverTimezone`、`nullCatalogMeansCurrent` | 本地启动连 PG 成功，`SHOW timezone` 返回 `Asia/Shanghai` |
| DB-03 | `application-dev.yml:22-38` | Druid 连接池参数保留；新增 `validation-query: SELECT 1`（若未配置）；`wall` 当前未启用（无 `filters` 配置），无需处理 | 连接池启动无报错，慢 SQL 日志正常 |
| DB-04 | `MybatisPlusConfig.java:27` | `new PaginationInnerInterceptor(DbType.POSTGRE_SQL)` | 分页接口返回正确 total/limit，SQL 为 `LIMIT ? OFFSET ?` |
| DB-05 | `application.yml:62` | 验证 `jdbc-type-for-null: 'null'` 在 pgjdbc 下写入 `NULL` 的行为；异常时改 `'NULL'`/`'OTHER'` 或对可空字段显式 `jdbcType` | 新增/更新含空字段记录（如 `ai_agent` 可空列）不报 `无效的类型值` |
| DB-06 | `application.yml:55` | `id-type: ASSIGN_ID` 保留（雪花 ID 与库无关）；确认 `IdType.ASSIGN_UUID` 的 32 位字符串写入 `varchar(32)` 无问题 | 新建智能体/用户/设备等主键生成正常 |
| DB-07 | 代码中所有 `NOW()` | 可保留，但返回 `timestamptz`，依赖会话时区；统一改 `CURRENT_TIMESTAMP` 更明确（见 DB-14） | 所有时间字段写入/读取与现网一致（见第 7 节 V-04） |

### 4.2 阶段 2：应用 SQL / ORM 适配

| 编号 | 位置 | 现状/问题 | 改造内容 | 验收标准 | 优先级 |
|---|---|---|---|---|---|
| DB-10 | `mapper/sys/SysDictDataDao.xml:6` | ``AS `name```、``AS `key``` 反引号 | 改 `AS "name"`、`AS "key"` | 字典接口返回 `name/key` 字段正常 | P0 |
| DB-11 | `mapper/device/DeviceDao.xml:10` | `limit 0,1` 是 MySQL 语法 | 改 `LIMIT 1` | `getAllLastConnectedAtByAgentId` 返回最后连接时间 | P0 |
| DB-12 | `ModelConfigServiceImpl.java:531` | `.like("config_json", modelId)`；PG 无 `json/jsonb LIKE` 运算符 | 改 `.apply("config_json::text LIKE {0}", "%" + modelId + "%")`（若需不区分大小写用 `ILIKE`） | 意图识别配置引用校验：LLM 被引用时抛 `LLM_REFERENCED_BY_INTENT`，未引用可正常删除 | P0 |
| DB-13 | `mapper/agent/AiAgentChatHistoryDao.xml:12`、`mapper/knowledge/KnowledgeBaseDao.xml:13` | `jdbcType="TINYINT"` | 改 `jdbcType="SMALLINT"`，对应列改 `smallint` | 聊天记录/知识库查询映射正确 | P0 |
| DB-14 | `mapper/device/DeviceAddressBookDao.xml:14,20,26`、`mapper/knowledge/KnowledgeBaseDao.xml:32`、`mapper/security/SysUserTokenDao.xml:22` | 使用 `NOW()` | 保留或统一改 `CURRENT_TIMESTAMP`；需与 DB-02 会话时区一致 | 更新/过期时间比较正确，token 过期判断不提前/延后 8 小时 | P1 |
| DB-15 | 搜索类 `.like()`：`AgentTemplateController.java:75`、`AgentServiceImpl.java:237`、`DeviceServiceImpl.java:385,611`、`OtaServiceImpl.java:36`、`KnowledgeBaseServiceImpl.java:63`、`KnowledgeFilesServiceImpl.java:98`、`ModelConfigServiceImpl.java:61,73,103`、`ModelProviderServiceImpl.java:121,123`、`SysDictDataServiceImpl.java:62,63`、`SysDictTypeServiceImpl.java:60,61`、`SysParamsServiceImpl.java:62,64`、`SysUserServiceImpl.java:166`、`TimbreServiceImpl.java:63,131`、`VoiceCloneServiceImpl.java:68`；`mapper/agent/AgentTagDao.xml:36` | MySQL 默认不区分大小写，PG `LIKE` 区分大小写；**且文本列是非确定性排序规则 `ci_ai`，PG 的 `LIKE`/`ILIKE` 不支持非确定性排序规则（会直接报错）** | **实施**：新增 `PgLike.ilike(col)`（生成 `col COLLATE "und-x-icu" ILIKE {0}`）+ `PgLike.contains(v)`，22 处 `.like(...)` 全部改为 `.apply(PgLike.ilike(...), PgLike.contains(...))`（保留原 condition 重载）；`AgentTagDao.xml:36` 改为 `t.tag_name COLLATE "und-x-icu" ILIKE CONCAT(...)` | 搜索 `ABC` 可命中 `abc`；与现网抽样用例一致 | P0 |
| DB-16 | JSON 列与 TypeHandler：`AgentEntity`（`JacksonTypeHandler`）、`AgentContextProviderEntity`（`ContextProviderListTypeHandler`）、`AgentSnapshotEntity`（String）、`AgentPluginMapping.paramInfo`、`ModelProviderEntity.fields`、`ModelConfigEntity.configJson` | Java 侧全部 `setString` 写 JSON 列；PG 报 `column is of type jsonb but expression is of type character varying` | JDBC URL 加 `stringtype=unspecified`（推荐，做一次全局验证）；同时验证 `ContextProviderListTypeHandler.setNonNullParameter` 可写入；如果评审不接受全局参数，则改 `PGobject` 类型处理器 | `ModelConfigPersistenceTest`、`AgentSnapshotServiceImpl` 快照写入/读取、上下文源配置保存均通过 | P0 |
| DB-17 | `AgentChatHistoryEntity`（`IdType.AUTO`）、`ai_agent_chat_history`、`ai_agent_plugin_mapping` | PG 需 identity 列；`AUTO_INCREMENT` 改用 `GENERATED BY DEFAULT AS IDENTITY`；数据迁移后要 `setval` | 改表定义（见 5.2），迁移脚本重置序列；确认 `AgentPluginMapping` 用 `ASSIGN_ID` 不依赖自增 | 聊天消息写入返回自增 id 正常；迁移后新写入 id 不与存量冲突 | P0 |
| DB-18 | `ai_agent_chat_history.updated_at`、`ai_agent_correct_word_file.updated_at`、`ai_agent_correct_word_mapping.updated_at`、`ai_device_address_book.update_date`、`DeviceAddressBookDao` 手工 `NOW()` | MySQL 有 `ON UPDATE CURRENT_TIMESTAMP`，PG 不支持 | 按 D-06 结论：建 `BEFORE UPDATE` 触发器（`set_updated_at()`）覆盖 4 处列；实体 `FieldFill` 为可选加固（不强制）；保留 XML 中显式 `NOW()` 的位置改为 `CURRENT_TIMESTAMP` | 更新记录后 `updated_at` 自动变化且无 MySQL 语法报错 | P0 |
| DB-19 | `mapper/agent/AgentSnapshotDao.xml:85-93` | `DELETE ... WHERE id NOT IN (SELECT ... LIMIT #{keepLimit})` | PG 支持该写法，不做改写；补充集成验证（含 `keepLimit` 小于总数场景） | 快照保留数量正确 | P1 |
| DB-20 | `AgentDao.xml:selectByIdForUpdate`、`updateSnapshotFields` | `FOR UPDATE` 与 JSON 列更新 | `FOR UPDATE` 可用；`updateSnapshotFields` 中 JSON 参数走 `stringtype=unspecified` 验证 | 并发快照恢复不丢更新，JSON 字段更新后非空 | P1 |
| DB-21 | `AgentSnapshotServiceImplTest.java:1874,1957` | 断言 mapper XML 文本包含 `INSERT INTO ai_agent_snapshot`、`LIMIT #{keepLimit}` | 如果 DB-19 不改 XML 则无需改；若改 XML 需同步更新断言 | `mvn test` 该单测通过 | P1 |
| DB-22 | `AgentPluginMappingMapper.xml:31-43` | 标量子查询 `LIMIT 1` | PG 支持，不改；补一次查询验证 | 插件列表返回 `providerCode` 正确 | P2 |
| DB-23 | `ModelProviderDao.xml` SQL 末尾带 `;` | pgjdbc 单语句末尾分号可执行 | 建议顺手去掉分号，避免部分工具链报错 | 供应器字段查询正常 | P2 |

### 4.3 阶段 3：Liquibase 脚本迁移

| 编号 | 位置/文件 | 改造内容 | 验收标准 | 优先级 |
|---|---|---|---|---|
| DB-30 | `db/changelog/db.changelog-master.yaml`、`application.yml` | 按 D-01 落地：新增 `db/changelog-pg/db.changelog-master-pg.yaml` 与 `db/changelog-pg/*.sql`（共 115 个 changeset = 1 个排序规则 + 114 个原 changeset，id/author 与原 master 一致），配置 `spring.liquibase.change-log: classpath:db/changelog-pg/db.changelog-master-pg.yaml`；原 MySQL 目录与 master 保持不动 | 空 PG 库启动时 Liquibase 执行全部 changeset 成功；`DATABASECHANGELOG` 记录完整 | P0 |
| DB-31 | 31 个 DDL 脚本（附录 A） | 按第 5 节规则转换：去反引号、去 `ENGINE/CHARSET/COLLATE`、`COMMENT` 改 `COMMENT ON`、类型映射、`UNIQUE KEY/INDEX` 拆成独立 `CREATE INDEX`、去 `AFTER`、`MODIFY COLUMN` 改 `ALTER COLUMN TYPE`、去 `CONVERT TO CHARACTER SET`、`ENUM` 改 `varchar + CHECK`、`AUTO_INCREMENT` 改 identity、`JSON_OBJECT()` 默认值改 `'{}'::jsonb`、**所有文本列追加 `COLLATE ci_ai`（D-02）** | 全部脚本在空 PG 执行通过；`pg_dump --schema-only` 与预期表结构一致 | P0 |
| DB-32 | 8 个动态 SQL 脚本（附录 C） | `SET @sql = IF(...)` + `PREPARE/EXECUTE` 全部改写：加列用 `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`，加索引用 `CREATE INDEX IF NOT EXISTS`，插入配置用 `INSERT ... ON CONFLICT (id) DO NOTHING`；`202603091051.sql` 的 `UPDATE ... INNER JOIN` 改 `UPDATE ... FROM`；`202605251426.sql` 的 `JSON_SET/JSON_CONTAINS_PATH` 改写见 5.4 | 重复执行不报错（幂等）；目标列/配置存在 | P0 |
| DB-33 | 21 个 JSON 函数脚本（附录 B） | 按 5.4 改写为 `jsonb` 函数（`jsonb_set`、`->`/`->>`、`jsonb_array_elements`、`jsonb_agg`、`jsonb_build_object`、`jsonb_exists` 等）；`202601141645.sql`（`JSON_TABLE` + `JSON_ARRAYAGG` + `UPDATE JOIN`）与 `202610291451.sql`（`JSON_SEARCH`、`JSON_ARRAY_APPEND`）必须逐条数据核对 | 脚本执行后抽查 `ai_model_provider.fields`、`ai_model_config.config_json`、`sys_params.param_value` 与 MySQL 现网结果语义一致 | P0 |
| DB-34 | 23 个含 `\"` 的脚本 + `202610291451.sql` 的 `\n` | PG 默认 `standard_conforming_strings=on`：`\"` 会保留反斜杠导致 JSON 非法。批量将字符串内 `\"` 改为 `"`；`\n` 改 `E'\n'` 或真实换行；核对转义前后内容一致 | 所有初始化数据 JSON 列写入成功且可解析；`ai_model_config`/`ai_model_provider` 抽样内容与 MySQL 一致 | P0 |
| DB-35 | 重复执行 / 事务语句 | `202505292203.sql` 末尾 `COMMIT` 删除；检查所有脚本在 Liquibase 事务下无 `BEGIN/COMMIT/ROLLBACK`；保证 `CREATE INDEX IF NOT EXISTS` 幂等 | Liquibase 全量执行无 “cannot commit”/事务异常 | P0 |
| DB-36 | 34 个文件 343 条无列名 INSERT（附录 D） | MySQL `ADD COLUMN ... AFTER x` 的列位置在 PG 中变成表尾，可能导致无列名 INSERT 列顺序错位 | 迁移前用 MySQL `INFORMATION_SCHEMA.COLUMNS` 导出最终列顺序，与 PG 建表后列顺序逐表比对；对不一致表把相关 INSERT 改为显式列名 | 空库执行后每张表数据列值正确（抽样脚本执行前后行数与关键列比对） | P0 |
| DB-37 | 验证环节 | 准备一条 CI 任务/脚本：空 PG 16 启动 Liquibase → 对比 schema（表、列、类型、索引、唯一约束、默认值、注释）与 MySQL 8 最终结构 | 差异清单为 0 或每项有书面豁免说明 | P0 |
| DB-38 | 后续规范 | 在 `docs/` 增加《数据库变更规范（PostgreSQL）》：只允许写 PG SQL，禁止反引号/`ENGINE`/`TINYINT`/`JSON_*`；CI 加 lint 规则扫描 `changelog-pg` | 后续新增 changeset 自动拦截 MySQL 语法 | P1 |

### 4.4 阶段 4：存量数据迁移（不适用 — D-05：无存量数据，不导入）

> **本阶段整体跳过。** 目标库为全新空库，表结构与初始化数据（`sys_params`、模型供应商等）全部由 `changelog-pg` 下的 Liquibase 脚本建立，不存在旧库数据需要搬运，也不涉及序列重置与双库比对。下表保留作为将来确有存量数据时的参考，本次不执行。

| 编号 | 内容 | 做法 | 验收标准 |
|---|---|---|---|
| ~~DB-50~~ | 迁移前数据体检 | 检查零点日期、非法 JSON、大小写重复唯一键（如 `sys_user.username`）、超长字段、特殊字符；备份 `mysqldump --single-transaction --hex-blob` | 体检报告无阻断项；备份可恢复 |
| DB-51 | 结构初始化 | 新 PG 库按 DB-30 跑 Liquibase 建全表 | `DATABASECHANGELOG` 最新 changeset 与代码一致 |
| ~~DB-52~~ | 数据灌入 | `pgloader --with "data only" ... mysql://... postgresql://...`；无外键约束无需关约束；记录各表耗时与行数 | 各表行数与 MySQL 一致（`COUNT(*)` 全表比对） |
| ~~DB-53~~ | 序列重置 | 对 identity 表执行 `setval(pg_get_serial_sequence(...), max(id), true)` | 新插入 id 连续且不冲突 |
| ~~DB-54~~ | 数据校验 | 行数、关键表抽样、JSON 可解析、时间字段 epoch 一致、`sys_params`/`ai_model_provider` 初始化数据语义一致 | 校验脚本全绿，差异为 0 |
| ~~DB-55~~ | 预演与回滚预案 | 用生产脱敏数据至少预演 2 次并计时；切库窗口、停写、DNS/配置切换步骤、回滚步骤（恢复旧镜像 + MySQL 备份） | 预演通过，回滚步骤有人实际演练过 |

### 4.5 阶段 5：测试与 CI

| 编号 | 位置 | 改造内容 | 验收标准 | 优先级 |
|---|---|---|---|---|
| DB-60 | `.github/workflows/test.yml:52-66` | `mysql:8.0` service 改 `postgres:16`，健康检查 `pg_isready -U root -d xiaozhi_esp32_server`，端口 5432；env 用 `POSTGRES_USER=root` / `POSTGRES_PASSWORD=123456` 与 `application-dev.yml` 默认值保持一致（root 同时是超级用户，可创建 `ci_ai` 排序规则） | CI `java` job 全绿 | P0 |
| DB-61 | `IntegrationTestEnvironment.java:23,52,98` | 提示文案“MySQL”→“PostgreSQL”；探测逻辑沿用 `DriverManager` | 本地缺依赖时正确跳过并输出 PG 文案；CI 缺失时构建红 | P1 |
| DB-62 | `AgentChatTimestampIntegrationTest.java:30,60,118-126` | `withServerTimezone` 改为 `withConnectionTimeZone`：替换/追加 `options=-c%20TimeZone%3D<zone>`（URL 编码）；注释改为 PostgreSQL | 该测试两条用例通过，时间戳不偏 8 小时 | P0 |
| DB-63 | `ModelConfigPersistenceTest.java:49` | 用 `JdbcTemplate` 写 `ai_model_provider.fields`（JSON 字符串） | 验证 `stringtype=unspecified` 生效，测试通过 | P0 |
| DB-64 | `DeviceTest`、`loginControllerTest` | 跑通现有断言；关注 `NOW()`、分页、唯一键冲突场景 | 4 个集成测试全部执行，无跳过 | P0 |
| DB-65 | `scripts/check-integration-tests.sh` | 注释“要连 MySQL 和 Redis”改 PostgreSQL；守卫逻辑不变 | 脚本输出 4 个测试均执行 | P2 |
| DB-66 | 本地开发命令 | `manager-api/README.md` 提供 `docker run postgres:16` 启动命令；确认 `Makefile` 无需改 | 按 README 从零可跑 `mvn test` | P1 |

### 4.6 阶段 6：部署、脚本与文档

| 编号 | 位置 | 改造内容 | 验收标准 | 优先级 |
|---|---|---|---|---|
| DB-70 | `main/xiaozhi-server/docker-compose_all.yml:48-51,58-77` | 依 D-05/D-07：**直接移除 `mysql` 服务**，DB 容器改 `postgres:16`：`POSTGRES_DB=xiaozhi_esp32_server`、`POSTGRES_USER=root`、`POSTGRES_PASSWORD=123456`、`TZ=Asia/Shanghai`、`PGDATA=/var/lib/postgresql/data/pgdata`；排序规则由 Liquibase 首个 changeset 创建（无需 entrypoint 初始化 SQL，见第 11.1 节）；volume 改 `./postgres/data:/var/lib/postgresql/data`；healthcheck `pg_isready -U root -d xiaozhi_esp32_server`；web 侧 env 改 `SPRING_DATASOURCE_DRUID_URL=jdbc:postgresql://xiaozhi-esp32-server-db:5432/xiaozhi_esp32_server?stringtype=unspecified&options=-c%20TimeZone%3DAsia%2FShanghai&connectTimeout=30&socketTimeout=30`；`depends_on` 保持条件健康 | `docker compose up -d` 全模块启动，智控台可登录、设备可接入 | P0 |
| DB-71 | `docker-setup.sh:140-200` | 容器名保留 `xiaozhi-esp32-server-db` 以免脚本大改；镜像改 `postgres:16`；不再创建/挂载 `./mysql/data`；升级说明提示旧 `./mysql/data` 不再读取（D-05：无存量数据需迁移，如需保留请自行备份） | 全新安装成功；老用户升级有明确告警 | P1 |
| DB-72 | `docs/Deployment_all.md:230-245` | “安装MySQL数据库”改 PostgreSQL：创建库/用户（含 ICU 排序规则建库语句）、`docker run postgres:16` 命令、环境变量示例 | 按文档从零部署成功 | P1 |
| DB-73 | `main/README.md`、`main/README_en.md` | MySQL 技术栈描述改 PostgreSQL（第 50、187、475、557、562、578 行等） | 文档无过期 MySQL 描述 | P1 |
| DB-74 | `README.md` | 部署章节/架构图若出现 MySQL 同步更新；RAGFlow/voiceprint 相关说明标注“暂不集成” | 与实现一致 | P2 |
| DB-75 | `docs/ragflow-integration.md`、`docs/voiceprint-integration.md` | 依 D-07：两篇顶部标注“**暂不集成**，本次切换不提供共用数据库；如需启用请在外部单独部署 MySQL 并自行配置”，删除/改写“共用智控台 MySQL”的引导与端口示例 | 文档不再引导用户共用已不存在的 MySQL 服务 | P1 |
| DB-76 | `manager-api/README.md` | 开发环境 MySQL 8.0+ 改 PostgreSQL 16+；集成测试启动命令改 `docker run postgres:16`；测试说明文案更新 | 文档可执行 | P1 |
| DB-77 | 发布说明 / 升级指南 | 依 D-05/D-07：写明不提供 MySQL→PG 数据迁移工具；全新部署即可；旧 `./mysql/data` 不再读取；不集成 RAGFlow/voiceprint；如需回退使用旧版本镜像 | 发布前评审确认 | P1 |

---

## 5. PostgreSQL 转换规则与示例

### 5.1 数据类型映射

| MySQL | PostgreSQL | 说明 |
|---|---|---|
| `BIGINT`/`INT`/`VARCHAR(n)`/`TEXT`/`DECIMAL`/`DOUBLE`/`FLOAT` | 同名 | `DECIMAL` → `numeric` 等价 |
| `TINYINT(1)` 且实体为 `Boolean` | `boolean` | 如 `has_permission`、`is_default`、`is_enabled`；默认值 `TRUE/FALSE` |
| 其余 `TINYINT`（含 `TINYINT(3)`） | `smallint` | 如 `chat_type`、`status`、`train_status` |
| `INT/BIGINT UNSIGNED` | `integer/bigint` + `CHECK (col >= 0)` | 去掉 `UNSIGNED`；需要时加约束 |
| `DATETIME` / `DATETIME(3)` | `timestamp(3) without time zone` | 保留原墙钟语义，不转 `timestamptz` |
| `LONGTEXT` / `MEDIUMTEXT` | `text` | 无长度限制 |
| `LONGBLOB` / `BLOB` | `bytea` | `ai_agent_chat_audio.audio`、`ai_voice_clone.voice` |
| `JSON`、`DEFAULT (JSON_OBJECT())` | `jsonb`、`DEFAULT '{}'::jsonb`（或 `json`） | 按 D-03 |
| `ENUM('user','assistant')` | `varchar(20)` + `CHECK (role IN ('user','assistant'))` | `202503141346.sql:170` |
| `AUTO_INCREMENT` | `GENERATED BY DEFAULT AS IDENTITY` | 主键列 |
| `ON UPDATE CURRENT_TIMESTAMP` | 触发器 | 见 5.5 |

### 5.2 DDL 语法映射

| MySQL 写法 | PostgreSQL 写法 |
|---|---|
| 反引号 `` `col` `` | 去掉或 `"col"`（统一小写标识符后可直接去反引号） |
| `ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 [COLLATE=...]` | 删除 |
| `COMMENT 'xxx'`（列/表内联） | 独立 `COMMENT ON COLUMN t.c IS 'xxx';` / `COMMENT ON TABLE t IS 'xxx';` |
| `UNIQUE KEY uk_x (a,b)` / `INDEX idx_x (a)` | `CREATE UNIQUE INDEX uk_x ON t (a,b);` / `CREATE INDEX idx_x ON t (a);`（或建表后统一创建） |
| `ALTER TABLE t MODIFY COLUMN c TYPE` | `ALTER TABLE t ALTER COLUMN c TYPE ...` |
| `ADD COLUMN c ... AFTER x` | 去掉 `AFTER x`（注意 DB-36 列顺序） |
| `ADD INDEX idx (c)` / `ADD UNIQUE INDEX`（含 `202512192245.sql`） | `CREATE [UNIQUE] INDEX IF NOT EXISTS ...` |
| `ALTER TABLE t CONVERT TO CHARACTER SET utf8mb4`（`202506161101.sql`） | 删除 |
| `ALTER TABLE t ADD COLUMN IF NOT EXISTS` | PG 原生支持，保留（需去掉 `AFTER` 与列内联 `COMMENT`） |
| `SET @col_exists = (...)` + `IF(...)` + `PREPARE/EXECUTE/DEALLOCATE` | 直接改写为幂等 DDL（见 5.3） |
| `SET @data_exists = (...)` + 条件 INSERT | `INSERT ... ON CONFLICT (id) DO NOTHING` |
| `UPDATE t1 JOIN (SELECT ...) t2 ON ... SET t1.c = t2.c` | `UPDATE t1 SET c = t2.c FROM (SELECT ...) t2 WHERE t1.id = t2.id` |
| `COMMIT;`（`202505292203.sql`） | 删除 |
| 字符串内 `\"`、`\n` | `\"` → `"`；`\n` → `E'\n'`（或真实换行） |
| `CAST(x AS JSON)` / `CAST(x AS CHAR)` / `CAST(x AS SIGNED)` | `x::jsonb` / `x::text` / `x::integer` |

### 5.3 动态 SQL 改写示例

`202602061650.sql`（列存在性判断 + 加列）：

```sql
-- MySQL: SET @col_exists = (SELECT COUNT(*) ...); SET @sql = IF(...); PREPARE ...
ALTER TABLE ai_agent ADD COLUMN IF NOT EXISTS tts_language varchar(50);
COMMENT ON COLUMN ai_agent.tts_language IS '音色语言';
ALTER TABLE ai_agent ADD COLUMN IF NOT EXISTS tts_volume integer;
-- tts_rate / tts_pitch 同理，ai_agent_template 重复一组
```

`202605121509.sql` / `202605251426.sql`（配置不存在才插入）：

```sql
INSERT INTO ai_model_provider (id, model_type, provider_code, name, fields, sort, creator, create_date, updater, update_date)
VALUES ('SYSTEM_PLUGIN_WEB_SEARCH', 'Plugin', 'web_search', '联网搜索', '[...]'::jsonb, 80, 1988490863118454785, '2026-05-11 17:15:35', 1988490863118454785, '2026-05-12 10:55:49')
ON CONFLICT (id) DO NOTHING;
```

`202603091051.sql`（回填 sort）：

```sql
ALTER TABLE ai_agent_tag_relation ADD COLUMN IF NOT EXISTS sort integer NOT NULL DEFAULT 0;
COMMENT ON COLUMN ai_agent_tag_relation.sort IS '排序';

UPDATE ai_agent_tag_relation r
SET sort = t.row_num
FROM (
    SELECT id, row_number() OVER (PARTITION BY agent_id ORDER BY created_at) AS row_num
    FROM ai_agent_tag_relation
) t
WHERE r.id = t.id
  AND r.sort = 0;
```

### 5.4 JSON 函数改写示例

| MySQL 函数 | PostgreSQL |
|---|---|
| `JSON_EXTRACT(j, '$.a')` / `j->'$.a'` | `j::jsonb -> 'a'`（文本值用 `->>`） |
| `JSON_UNQUOTE(JSON_EXTRACT(...))` | `->>` |
| `JSON_SET(j, '$.a', v)` | `jsonb_set(j::jsonb, '{a}', to_jsonb(v))` |
| `JSON_REMOVE(j, '$.a')` | `j::jsonb - 'a'` |
| `JSON_CONTAINS_PATH(j, 'one', '$.a')` | `jsonb_exists(j::jsonb, 'a')`（避免 `?` 与 JDBC 占位符冲突） |
| `JSON_ARRAYAGG(...)` + `JSON_TABLE` + `JSON_OBJECT` | `jsonb_agg(jsonb_build_object(...))` + `jsonb_array_elements` |
| `JSON_SEARCH(j, 'one', 'api_key', NULL, '$[*].key')` | `EXISTS (SELECT 1 FROM jsonb_array_elements(j::jsonb) e WHERE e->>'key' = 'api_key')` |
| `JSON_ARRAY_APPEND(j, '$', obj)` | `COALESCE(j::jsonb, '[]'::jsonb) \|\| jsonb_build_array(obj)` |

重点文件示例：

- `202512221117.sql`：
  ```sql
  UPDATE ai_model_config
  SET config_json = jsonb_set(config_json, '{end_window_size}', to_jsonb(200))
  WHERE id = 'ASR_DoubaoStreamASR'
    AND NOT (config_json ? 'end_window_size');
  ```
- `202605251426.sql`（菜单配置）：
  ```sql
  UPDATE sys_params
  SET param_value = jsonb_set(
        param_value::jsonb,
        '{addressBook}',
        jsonb_build_object(
          'name', 'feature.addressBook.name',
          'enabled', false,
          'description', 'feature.addressBook.description'
        )
      )::text
  WHERE param_code = 'system-web.menu'
    AND NOT jsonb_exists(param_value::jsonb, 'addressBook');
  ```
- `202601141645.sql`（高频复杂，需逐条核对）：
  ```sql
  UPDATE ai_model_provider ap
  SET fields = sub.new_fields
  FROM (
      SELECT p.id,
             jsonb_agg(jsonb_build_object('key', e->>'key', 'label', e->>'label', 'type', e->>'type')) AS new_fields
      FROM ai_model_provider p, jsonb_array_elements(p.fields) e
      WHERE p.model_type = 'TTS' AND e->>'key' <> 'sample_rate'
      GROUP BY p.id
  ) sub
  WHERE ap.id = sub.id;

  UPDATE ai_model_config
  SET config_json = config_json - 'sample_rate'
  WHERE model_type = 'TTS' AND config_json ? 'sample_rate';

  UPDATE ai_model_config
  SET config_json = jsonb_set(config_json, '{audio_setting}', (config_json->'audio_setting') - 'sample_rate')
  WHERE id = 'TTS_MinimaxStreamTTS'
    AND (config_json #> '{audio_setting}') ? 'sample_rate';
  ```
- `202601231530.sql`：`CAST(COALESCE(NULLIF(JSON_UNQUOTE(JSON_EXTRACT(j,'$.speech_rate')), ''), '0') AS SIGNED)` → `COALESCE(NULLIF(j->>'speech_rate', '')::integer, 0)`。
- `202610291451.sql`：`remark = remark || E'\n4. 走鉴权网关或使用Ollama Cloud时，需填写api_key'`；`fields` 追加用 `\|\| jsonb_build_array(...)` + `NOT EXISTS(jsonb_array_elements...)`。

### 5.5 其它专门处理

1. **自增列**：`202505022134.sql` 的 `ai_agent_chat_history.id BIGINT AUTO_INCREMENT PRIMARY KEY` →
   `id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY`；`202505292203.sql` 的 `ai_agent_plugin_mapping.id` 同理。数据迁移后重置序列。
2. **`ON UPDATE CURRENT_TIMESTAMP`**：统一建函数与触发器（按 D-06）：
   ```sql
   CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
   BEGIN
       NEW.updated_at = CURRENT_TIMESTAMP;
       RETURN NEW;
   END;
   $$ LANGUAGE plpgsql;

   CREATE TRIGGER trg_ai_agent_chat_history_updated_at
   BEFORE UPDATE ON ai_agent_chat_history
   FOR EACH ROW EXECUTE FUNCTION set_updated_at();
   ```
   `ai_device_address_book` 的列名是 `update_date`，触发器或 XML 显式赋值二选一（现有 XML 已显式 `NOW()`，改 `CURRENT_TIMESTAMP` 即可，不重复建触发器）。
3. **JSON 默认值**：`snapshot_data JSON NOT NULL DEFAULT (JSON_OBJECT())` → `jsonb NOT NULL DEFAULT '{}'::jsonb`。
4. **JSON 写入参数**：所有 JSON 列在 JDBC URL `stringtype=unspecified` 下用 `setString` 直接写入；若未来改为 `PGobject` TypeHandler，可去掉该参数，但不能两者都不做。
5. **无列名 INSERT**：先完成 DB-36 列顺序核对；建议新写脚本一律显式列名。

### 5.6 连接串与时区

```yaml
spring:
  datasource:
    druid:
      driver-class-name: org.postgresql.Driver
      url: jdbc:postgresql://127.0.0.1:5432/xiaozhi_esp32_server?stringtype=unspecified&options=-c%20TimeZone%3DAsia%2FShanghai&connectTimeout=30&socketTimeout=30
```

- `TimeZone` 必须与现网 MySQL `serverTimezone`、业务墙钟预期一致；部署环境（911/UTC 主机）通过该参数固定会话时区。
- 验证命令：`SHOW timezone;`、`SELECT now();`、`SELECT CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai';`
- 集成测试 `AgentChatTimestampIntegrationTest` 必须验证：写入瞬间的 epoch 与读出 `createdAtTimestamp` 一致，且 `+08` 墙钟符合预期。

---

## 6. 存量数据迁移 Runbook（不适用 — D-05 保留作参考）

> **本次不执行**：D-05 已确认无存量数据、不导入，全新空库直接由 Liquibase 初始化。以下步骤仅作将来确有迁移需求时的存档参考。

1. **冻结与备份**
   ```bash
   mysqldump -h127.0.0.1 -uroot -p --single-transaction --hex-blob --routines --triggers \
     xiaozhi_esp32_server > backup_mysql_$(date +%Y%m%d%H%M).sql
   ```
2. **MySQL 侧体检**
   ```sql
   -- 零点日期（示例）
   SELECT COUNT(*) FROM ai_agent_chat_history WHERE created_at = '0000-00-00 00:00:00';
   -- JSON 合法性（按表检查 JSON 列）
   SELECT COUNT(*) FROM ai_agent_snapshot WHERE NOT JSON_VALID(snapshot_data);
   -- 大小写唯一键潜在冲突
   SELECT LOWER(username), COUNT(*) FROM sys_user GROUP BY LOWER(username) HAVING COUNT(*) > 1;
   ```
3. **PG 侧建结构**：按 DB-51 启动应用或执行 Liquibase，确认全部 changeset 成功。
4. **导入数据**（data only，目标表已存在）：
   ```bash
   pgloader --with "data only" --with "prefetch rows = 1000" \
     mysql://root:password@127.0.0.1:3306/xiaozhi_esp32_server \
     postgresql://xiaozhi:password@127.0.0.1:5432/xiaozhi_esp32_server
   ```
5. **重置序列**：
   ```sql
   SELECT setval(
     pg_get_serial_sequence('ai_agent_chat_history', 'id'),
     COALESCE(MAX(id), 1),
     MAX(id) IS NOT NULL
   ) FROM ai_agent_chat_history;
   -- ai_agent_plugin_mapping 同样处理（虽然当前使用 ASSIGN_ID）
   ```
6. **校验**：
   - 每张表 `COUNT(*)` 与 MySQL 一致；
   - 关键表（`sys_user`、`ai_agent`、`ai_agent_chat_history`、`ai_model_config`、`ai_agent_snapshot`、`sys_params`）抽样/哈希比对；
   - JSON 列全部可解析；
   - 时间列 epoch 比对（重点 `created_at`/`update_date`/`expire_date`）；
   - 搜索用例：`ABC` 能搜到 `abc`（验证 D-02 生效）。
7. **预演**：生产副本上至少完整演练 2 次，记录停写时长、导入时长、校验耗时。
8. **切换**：停写 → 最终增量备份/导入（若预演期间有增量）→ 校验 → 切应用配置/镜像 → 冒烟（登录、设备接入、智能体配置、聊天记录、OTA、音色、知识库）。
9. **回滚**：保留旧 MySQL 备份与旧版本镜像；回滚步骤 = 恢复旧容器/镜像 + 恢复 MySQL 备份 + 切回连接配置。切换窗口内不消费新数据（或明确接受窗口内新数据丢失），需评审确认。

---

## 7. 验证与验收矩阵

> 依 D-05（无存量数据，不导入）与 D-07（暂不集成第三方），**V-09、V-11 不适用**，本次不验收。

| 编号 | 场景 | 验证方法 | 通过标准 |
|---|---|---|---|
| V-01 | 空库首次部署 | 空 PG 16 执行全量 Liquibase + 应用启动 | 启动成功，无 SQL 错误 |
| V-02 | 接口回归 | 登录、设备管理、智能体增删改查、模型配置、音色、知识库、OTA、聊天记录、插件、标签 | 与 MySQL 现网行为一致 |
| V-03 | 搜索/大小写 | `ABC` 搜 `abc`；重复用户名判断；唯一键冲突 | 符合 D-02 选定语义（ICU 非确定性排序） |
| V-04 | 时间戳/时区 | `AgentChatTimestampIntegrationTest`；页面显示时间与现网一致 | 无 8 小时偏移 |
| V-05 | JSON 读写 | 模型配置保存、快照创建/恢复/脱敏、上下文源保存、插件参数保存 | 写入成功、读取解析正常、无类型转换错误 |
| V-06 | 自增与序列 | 全新库首次写入聊天记录、插件映射 | id 不冲突、连续递增 |
| V-07 | `updated_at` 自动更新 | 更新聊天记录/替换词文件/标签关系 | 更新时间自动变更（触发器生效） |
| V-08 | 并发与事务 | 智能体快照恢复并发（`FOR UPDATE`）、批量保存 | 数据一致、无死锁异常 |
| ~~V-09~~ | ~~存量数据~~ | ~~第 6 节校验脚本~~ | **不适用（D-05）** |
| V-10 | Docker 全模块 | `docker-compose_all.yml` 全新启动 | 智控台 8002 可访问，依赖健康 |
| ~~V-11~~ | ~~升级/回滚~~ | ~~老 MySQL 数据迁移演练、回滚演练~~ | **不适用（D-05：无存量数据，全新部署）** |
| V-12 | CI 门禁 | GitHub Actions `test` workflow | python/java/web 全部通过，4 个集成测试未跳过 |

---

## 8. 风险登记

| 编号 | 风险 | 影响 | 可能性 | 应对 |
|---|---|---|---|---|
| R-01 | 大小写排序规则变化 | 搜索漏结果、唯一键行为变化、登录/绑定异常 | 高 | D-02 决策（ICU 非确定性排序）；V-03 用例；初始化数据中 `sys_user.username` 等唯一键需大小写不冲突 |
| R-02 | 时区/时间语义偏移 | 聊天时间、token 过期、调度判断错 8 小时 | 中 | D-04；固定连接 `TimeZone`；`AgentChatTimestampIntegrationTest` |
| R-03 | JSON 写入失败 | 模型配置、快照、上下文源保存报错 | 高 | `stringtype=unspecified`；DB-16；V-05 |
| R-04 | 114 个脚本转换遗漏 | 启动失败或数据初始化错误 | 高 | DB-37 空库执行 + schema 对比；21 个 JSON 函数脚本逐条人工复核 |
| R-05 | 转义字符串 `\"`/`\n` | JSON 数据带反斜杠/非法，或换行变字面量 | 高 | DB-34 批量修正 + 空库执行后 JSON 列校验与解析测试 |
| R-06 | 无列名 INSERT 与 `AFTER` 列顺序错位 | 数据写错列且不报错 | 中 | DB-36 用 `INFORMATION_SCHEMA.COLUMNS` 对比列顺序 |
| R-07 | `ON UPDATE CURRENT_TIMESTAMP` 失效 | 更新时间不刷新，审计/同步异常 | 中 | D-06 触发器 + 应用填充；V-07 |
| R-08 | 第三方 RAGFlow/voiceprint 共用 MySQL | 切换后第三方功能不可用 | 中 | **已关闭**：D-07 暂不集成，不再保留/共用 MySQL 容器；DB-75 文档标注暂不集成 |
| R-09 | 老用户 Docker 升级丢数据 | 旧 `./mysql/data` 不再被读取 | 中 | D-05 已确认当前无存量数据；DB-71 升级脚本 + 发布说明提示旧 `./mysql/data` 不再读取、如需保留请自行备份 |
| R-10 | `jdbc-type-for-null` / Druid 连接池参数不兼容 | 空值写入或连接池异常 | 低 | DB-05 真库验证；必要时调整 MyBatis/Druid 配置 |
| R-11 | 性能回归 | 分页/模糊查询/JSON 查询变慢 | 低 | 分页指定 `DbType`；检查 `config_json` LIKE 性能（字段量小可接受）；慢 SQL 日志观察 |

---

## 9. 实施计划与产出物

| 阶段 | 内容 | 产出物 | 准出条件 |
|---|---|---|---|
| S0 评审 | 拍板 D-01 ~ D-07 | 评审记录（本清单勾选） | 7 项决策有结论 |
| S1 应用改造 | DB-01 ~ DB-23 | 代码改动 + 本地 PG 启动成功 | 应用可启动、分页/JSON/搜索验证通过 |
| S2 脚本迁移 | DB-30 ~ DB-38 | `changelog-pg` 全套脚本 + 转换脚本/校验脚本 | 空 PG 全量执行成功 + schema 对比通过 |
| S3 测试 CI | DB-60 ~ DB-66 | CI 配置、测试改造 | 4 个集成测试在 PG 上全绿 |
| S4 迁移预演 | **取消**（D-05：无存量数据，不导入） | — | 不适用，空库全量初始化由 S2 覆盖 |
| S5 部署文档 | DB-70 ~ DB-77 | compose、部署脚本、文档、发布说明 | 全新 Docker 部署验证通过 |
| S6 上线 | 全新部署 PG 空库 → 启动应用 → 冒烟观察 | 上线记录 | 无存量迁移；冒烟通过、观察期无异常 |

---

## 10. 附录：文件清单

### 附录 A：31 个 DDL 脚本（需按 5.1/5.2 转换）

```
202503141335.sql  202503141346.sql  202504112058.sql  202504251422.sql
202504291043.sql  202505022134.sql  202505111914.sql  202505122348.sql
202505292203.sql  202506010920.sql  202506091720.sql  202506161101.sql
202507041018.sql  202507081646.sql  202510071522.sql  202510251150.sql
202512041515.sql  202512192245.sql  202602051125.sql  202602061650.sql
202602281000.sql  202603091051.sql  202603101723.sql  202603111131.sql
202603311200.sql  202604011545.sql  202604211515.sql  202605251426.sql
202607071530.sql  202607101200.sql  202612081500.sql
```

### 附录 B：21 个使用 MySQL JSON 函数的脚本（需按 5.4 人工改写）

```
202505292203.sql  202506251620.sql  202512221117.sql  202512301430.sql
202601141645.sql  202601231530.sql  202602271137.sql  202604161357.sql
202604211700.sql  202605251426.sql  202607011405.sql  202607071530.sql
202607290930.sql  202608061030.sql  202608061800.sql  202609021000.sql
202609172100.sql  202610291451.sql  202610302051.sql  202611021200.sql
202611101200.sql
```

其中重点复核：`202601141645.sql`（`JSON_TABLE`/`JSON_ARRAYAGG`/`JSON_ARRAY`）、`202601231530.sql`（嵌套 `JSON_SET`/`JSON_UNQUOTE`/`CAST AS SIGNED`）、`202610291451.sql`（`JSON_SEARCH`/`JSON_ARRAY_APPEND`/`\n`）、`202605251426.sql`（`JSON_CONTAINS_PATH`/`CAST AS JSON`）、`202609021000.sql` / `202610291451.sql`（多函数组合）。

### 附录 C：8 个动态 SQL 脚本（`SET @` + `PREPARE/EXECUTE`）

```
202602061650.sql  202603091051.sql  202603101723.sql  202603111131.sql
202604011545.sql  202605121509.sql  202605251426.sql  202612081500.sql
```

### 附录 D：其他特殊处理文件

| 类别 | 文件 |
|---|---|
| `ON UPDATE CURRENT_TIMESTAMP` | `202505022134.sql:15`、`202604211515.sql:10,33`、`202605251426.sql:35` |
| `AUTO_INCREMENT` | `202505022134.sql:7`、`202505292203.sql:180` |
| `ENUM` | `202503141346.sql:170` |
| `COMMIT` | `202505292203.sql`（文件末尾） |
| `UPDATE ... INNER JOIN` | `202603091051.sql:9` |
| `CONVERT TO CHARACTER SET` | `202506161101.sql:1` |
| 含 `\"` 转义（23 个） | `202504112044` `202504151206` `202504181536` `202504221555` `202504291043` `202504301341` `202505081146` `202505271414` `202505292203` `202506010920` `202506031639` `202506032232` `202506051538` `202507071130` `202507071530` `202507101203` `202508081701` `202508271113` `202509161701` `202509191545` `202511131023` `202602051017` `202605121509` |
| 含 `\n` 转义 | `202610291451.sql` |
| 无列名 INSERT（34 个，343 条） | `202504092335` `202504112044` `202504151206` `202504181536` `202504221135` `202504221555` `202504291043` `202504301341` `202505081146` `202505271414` `202506010920` `202506031639` `202506032232` `202506051538` `202507071130` `202507071530` `202507101203` `202508081701` `202508131557` `202508271113` `202509051745` `202509091633` `202509161701` `202509191545` `202509220926` `202509220958` `202510250956` `202512301430` `202602051017` `202603231037` `202604201719` `202604211700` `202604300930` `202606261131` |

### 附录 E：20 个 Mapper XML 核对结果

| 文件 | 结论 |
|---|---|
| `agent/AiAgentChatHistoryDao.xml` | 改 `jdbcType` TINYINT→SMALLINT |
| `agent/AgentTagDao.xml` | `LIKE` 大小写按 D-02 处理（可改 `ILIKE`） |
| `device/DeviceDao.xml` | `limit 0,1` → `LIMIT 1` |
| `knowledge/KnowledgeBaseDao.xml` | 改 `jdbcType` TINYINT→SMALLINT；`updated_at = NOW()` 建议统一 `CURRENT_TIMESTAMP`（依赖 D-04 时区） |
| `sys/SysDictDataDao.xml` | 反引号别名改双引号 |
| `agent/AgentDao.xml` | 无需改（`LIMIT 1`、`FOR UPDATE` 均兼容）；JSON 列依赖 `stringtype=unspecified` |
| `agent/AgentPluginMappingMapper.xml` | 无需改（标量子查询 `LIMIT 1` 兼容） |
| `agent/AgentSnapshotDao.xml` | 无需改（`DELETE ... NOT IN (SELECT ... LIMIT)`、`CASE` 更新均兼容） |
| `agent/AgentTagRelationDao.xml` | 无需改 |
| `agent/AgentTemplateMapper.xml` | 无需改 |
| `agent/AgentCorrectWordMappingDao.xml` | 无需改 |
| `correctword/CorrectWordItemDao.xml` | 无需改 |
| `device/DeviceAddressBookDao.xml` | `NOW()` 建议统一 `CURRENT_TIMESTAMP`，依赖 D-04 时区 |
| `model/ModelConfigDao.xml` | 空文件，无需改 |
| `model/ModelProviderDao.xml` | 建议去掉 SQL 末尾分号 |
| `security/SysUserTokenDao.xml` | `NOW()` 统一/保留，依赖 D-04 时区 |
| `sys/SysDictTypeDao.xml` | 空文件，无需改 |
| `sys/SysParamsDao.xml` | 无需改 |
| `sys/SysUserDao.xml` | 空文件，无需改 |
| `voiceclone/VoiceCloneDao.xml` | 无需改 |

> 注：实际为 20 个 Mapper XML；此前口头汇总的“21 个”以本清单为准。

### 附录 F：评审确认项（2026-12-29 已全部确认）

- [x] D-01 Liquibase 采用 **方案 A（双轨）**
- [x] D-02 大小写采用 **方案 A（ICU 非确定性排序规则）**
- [x] D-03 JSON 列采用 **方案 A（`jsonb` + `stringtype=unspecified`）**
- [x] D-04 时区采用 **方案 A（`timestamp(3) without time zone` + `TimeZone=Asia/Shanghai`）**
- [x] D-05 存量数据：**无存量数据，不导入**（跳过 pgloader 与数据比对；全新空库由 Liquibase 初始化）
- [x] D-06 `ON UPDATE CURRENT_TIMESTAMP` 采用 **方案 A（PG 触发器）**
- [x] D-07 RAGFlow/voiceprint：**暂不集成**（不保留 MySQL 容器）
- [x] 是否保留原 MySQL changelog 目录：**保留**（与 D-01 A 一致）
- [ ] 切换/上线窗口与观察期（新部署窗口，待定）

---

## 11. 实施记录（2026-12-29，分支 `feature/postgresql-migration`）

### 11.1 D-02 的最终落地方式（对评审结论的一处工程修正）

实测结论（PostgreSQL 16）：

1. **PG 的库级默认排序规则恒为确定性**：`CREATE DATABASE ... LOCALE_PROVIDER icu ICU_LOCALE 'und-u-ks-level2'` 只记录 ICU locale，
   库默认比较（`DEFAULT_COLLATION_OID`）仍按确定性处理，`'abc' = 'ABC'` 为 `false`；
   用 `CREATE DATABASE ... LC_COLLATE 'ci_ai'` 同样无效（`pg_locale.c` 对库默认 collation 硬编码 `deterministic = true`）。
   因此「库级非确定性排序规则」在 PG 中无法按字面实现。
2. **非确定性排序规则是逐列生效的**：`CREATE COLLATION ci_ai (provider = icu, locale = 'und-u-ks-level2', deterministic = false)`
   后，只有显式 `COLLATE ci_ai` 的列/表达式才是不区分大小写、不区分重音的。
3. **非确定性排序规则不支持模糊/子串操作**：`LIKE`、`ILIKE` 报 `LIKE/ILIKE 不支持非确定性排序规则`；
   `replace()/strpos()` 等报 `nondeterministic collations are not supported for substring searches`。

**最终方案（保持 D-02「不区分大小写」的目标语义不变）**：

| 环节 | 做法 |
|---|---|
| 排序规则定义 | `changelog-pg` 第一个 changeset `000000000000-pg-collation` 执行 `CREATE COLLATION IF NOT EXISTS ci_ai (provider = icu, locale = 'und-u-ks-level2', deterministic = false)`，先于所有建表脚本 |
| DDL | 转换器给**所有** `varchar/char/text` 列追加 `COLLATE ci_ai`（包括 `ALTER TABLE ADD COLUMN` / `MODIFY COLUMN`，手工脚本同步）；等值比较、`IN`、唯一索引/PK、`ORDER BY/GROUP BY/DISTINCT` 因此与 MySQL `*_ci` 一致 |
| 搜索（D-02 的副作用修复） | `LIKE/ILIKE` 统一显式切到确定性 ICU 排序规则：`col COLLATE "und-x-icu" ILIKE pattern`；应用侧新增 `xiaozhi.common.utils.PgLike`（`ilike(col)` / `contains(v)`），22 处 `.like()` 全改；`AgentTagDao.xml` 同步改 |
| 数据脚本中的 `replace()` | 转换器 `rewrite_like()` 同时处理 `REPLACE/STRPOS` 首参，补 `COLLATE "und-x-icu"`（MySQL 的 `REPLACE` 本就区分大小写，语义不变） |
| 部署要求 | 应用连接账号需能执行 `CREATE COLLATION`（docker/CI 用超级用户 `root` 已满足）；托管库如不允许，需 DBA 预建 `ci_ai` 后把首个 changeset 标记为已执行 |

### 11.2 已完成的改造

- **S1 应用改造**：`pom.xml` 换 `org.postgresql:postgresql`；`application-dev.yml` 换 `jdbc:postgresql://` + `stringtype=unspecified` + `options=-c%20TimeZone%3DAsia%2FShanghai`；`application.yml` 指向 `db/changelog-pg/db.changelog-master-pg.yaml`；`MybatisPlusConfig` 改 `DbType.POSTGRE_SQL`；5 个 Mapper XML（`SysDictDataDao`/`DeviceDao`/`AiAgentChatHistoryDao`/`KnowledgeBaseDao`/`AgentTagDao`/`DeviceAddressBookDao`/`SysUserTokenDao`）按清单修正；`ModelConfigServiceImpl:531` 与 22 处 `.like()` 按 11.1 改写。
- **S2 脚本迁移**：`main/manager-api/scripts/mysql2pg/`（`convert_changelog.py` + `manual_pg/` 10 个手工脚本）；产出 `src/main/resources/db/changelog-pg/` 115 个 SQL + `db.changelog-master-pg.yaml`（3 个含 `$$` 的文件带 `splitStatements: false`）。
- **S3 测试/CI**：`.github/workflows/test.yml` 的 `java` job 换 `postgres:16`（`POSTGRES_USER=root/123456`、`pg_isready`）；`IntegrationTestEnvironment` 文案改 PostgreSQL；`AgentChatTimestampIntegrationTest` 的 `withServerTimezone` 改 `withConnectionTimeZone`（改写/追加 `options=-c%20TimeZone%3D<zone>`）；`check-integration-tests.sh` 注释更新。
- **S5 部署/文档**：`docker-compose_all.yml` 去 MySQL 换 `postgres:16`（卷 `./postgres/data`、`PGDATA` 子目录、`pg_isready` healthy）；`docker-setup.sh` 升级提示旧 `./mysql/data` 不再使用；`docs/Deployment_all.md`、`main/manager-api/README.md`、`main/README.md`、`main/README_en.md`、`README.md`、`docs/ragflow-integration.md`、`docs/voiceprint-integration.md` 更新；新增 `docs/postgresql-upgrade-notes.md`。

### 11.3 验证结果（真实 PostgreSQL 16.14，空库全量执行）

| 项 | 结果 |
|---|---|
| Liquibase 全量执行 | `LIQUIBASE OK`，`databasechangelog` 115 条全部 `EXECUTED`（1 排序规则 + 114 原 changeset） |
| 表数量 | 30 张业务表（与 MySQL 基线一致） |
| 文本列排序规则 | 160 个文本列中 147 个为 `ci_ai`，其余 13 个为 Liquibase 自身元数据表 `databasechangelog*` |
| 初始化数据 | `ai_model_provider` 59 / `ai_model_config` 64 / `ai_tts_voice` 228 / `sys_params` 48，与基线一致；`LLM_OllamaLLM.config_json->>'api_key'='ollama'`、`LLM_DoubaoLLM` 名称被 `202608061800` 更新、`TTS_HuoshanDoubleStreamTTS` 旧字段迁移均通过 |
| 大小写语义 | `select count(*) from ai_model_provider where id = 'system_plugin_web_search'` 命中 1 行；插入小写重复 id 触发 `ai_model_provider_pkey` 唯一冲突（唯一约束大小写不敏感） |
| 模糊搜索 | `model_name COLLATE "und-x-icu" ILIKE '%豆包%'` 命中 6 行；`id COLLATE "und-x-icu" ILIKE 'system_plugin_%'` 命中 8 行 |
| 时区 | 连接 `options=-c TimeZone=Asia/Shanghai` 生效（`SHOW timezone` = `Asia/Shanghai`） |
| 编译 | `mvn -o -DskipTests compile` 通过 |

> 验证环境：本机 Docker 容器 `pgvector/pgvector:pg16`（端口 5432，库 `xiaozhi_esp32_server`，临时验证库用完已删除）。
> `mvn test` 里的 4 个集成测试本次未在本地跑（本机无 Redis）；由 CI `java` job 兜底，本地按 README 起 Redis 后可复跑。

### 11.4 后续项（未随本次实施）

- `DB-37`（MySQL↔PG schema 对比脚本）/ `DB-38`（PG 数据库变更规范与 changelog lint）留作后续迭代；
- `DB-77` 的发布说明本次先以 `docs/postgresql-upgrade-notes.md` 落地，正式发版时同步到 release note；
- RAGFlow / voiceprint 按 D-07 暂不集成，两篇文档已加顶部提示，代码未改。
