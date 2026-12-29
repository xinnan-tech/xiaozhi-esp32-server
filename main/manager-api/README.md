本文档是开发类文档，如需部署小智服务端，[点击这里查看部署教程](../../README.md#%E9%83%A8%E7%BD%B2%E6%96%87%E6%A1%A3)

# 项目介绍

manager-api 该项目基于SpringBoot框架开发。

开发使用代码编辑器，导入项目时，选择`manager-api`文件夹作为项目目录

# 开发环境
JDK 17
Maven 3.8+
PostgreSQL 16+
Redis 5.0+
Vue 3.x

> 数据库已由 MySQL 8 切换为 PostgreSQL 16。库表结构与初始化数据由 Liquibase 在应用启动时自动执行
> `src/main/resources/db/changelog-pg/db.changelog-master-pg.yaml` 创建，无需手工建表；
> 连接账号需要具备在当前库创建排序规则的权限（首次启动会执行 `CREATE COLLATION ci_ai`，
> 用于保持 MySQL 时代不区分大小写/重音的文本比较语义）。
> 原 `src/main/resources/db/changelog/`（MySQL 版脚本）仅作历史保留，不再被应用加载。

# 接口文档
启动后打开：http://localhost:8002/xiaozhi/doc.html

# 跑测试
测试分两种：纯单元测试，和要真连 PostgreSQL、Redis 的集成测试（`DeviceTest`、`loginControllerTest`、`ModelConfigPersistenceTest`）。

集成测试需要先起好 PostgreSQL 16 和 Redis 8。没起的时候这类测试整类跳过，不会让构建变红，日志里会写明缺的是哪个依赖。CI 上不一样：依赖连不上就直接让构建失败，不许跳过，免得门禁被悄悄掏空。

本地用 Docker 起这两个依赖（账号与 `application-dev.yml` 的默认值一致）：

```bash
docker run -d --name xiaozhi-postgres -p 5432:5432 \
  -e POSTGRES_USER=root -e POSTGRES_PASSWORD=123456 \
  -e POSTGRES_DB=xiaozhi_esp32_server postgres:16
docker run -d --name xiaozhi-redis -p 6379:6379 redis:8.0
```

> 集成测试和首次启动会由 Liquibase 在空库里建表并创建排序规则 `ci_ai`，所以 `POSTGRES_USER` 需要是超级用户（默认的 `root` 就是）。
> 测试时若需调整连接时区，改连接串里的 `options=-c TimeZone=Asia/Shanghai`，见 `AgentChatTimestampIntegrationTest`。

跑全部测试：

```bash
mvn -B test -DskipTests=false
```

只想编译、不跑测试：

```bash
mvn -B package -DskipTests=true
```

