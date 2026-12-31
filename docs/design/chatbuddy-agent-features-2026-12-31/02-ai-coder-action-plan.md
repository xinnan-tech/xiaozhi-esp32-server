# ChatBuddy Agent 三大功能 — AI Coder 施工計劃（Action Plan）

日期：2026-12-31 ｜ 配套設計：`01-design-chatbuddy-agent-kb-context-notify.md` ｜ 狀態：**等 David 批設計先開工**
本文件係「施工單」：每個工作包（WP）寫明改邊個檔、點驗收、幾多人日。**呢個階段只准設計，唔准寫 code。**

---

## 0. 開工合約（必須遵守）

1. **分支**：喺 `~/workspace/chatbuddy-faczilla`（fork，origin `davidnghk/chatbuddy-faczilla`）開 `feat/cb-agent-kb-context-notify`。唔好直接 push main。
2. **唔准掂生產**：唔准改 `~/App/chatbuddy-server` 任何檔、唔准 `docker restart/compose up` 生產容器、唔准改 nginx、唔准改 DB schema 生產。要試就用 dev 容器／本機 MySQL 副本（`xiaozhi_esp32_server` dump 一份）。
3. **只加唔改**：DB 只用新表 + 新欄（要用 `202612081500.sql` 嗰種 `INFORMATION_SCHEMA` 檢查寫法，做到可重複執行）；唔改舊表欄位語意。
4. **Feature flag**：所有新路徑跟 `sys_params` key：`cb.feature.knowledge`、`cb.feature.context`、`cb.feature.notify`（預設 `false`）；關咗要 100% 同今日行為一樣。
5. **Secrets**：provider 金鑰只可以由 env / secret store 讀，唔准入 DB、唔准入 log、唔准入 git。
6. **PII**：`cb_client_context` 內容、通知內容唔准入 log；log 只准 id + hash。
7. **紅線**：`/api/rag`（:8003）同 crisis（:8001）唔准公開暴露；危機通知唔准含對話轉錄；唔准醫療聲明文案。
8. **GuidePro 214 tests 唔可以跌**（如果掂到 GuidePro repo）。
9. 每個 PR 要：實作 + 單元測試 + 對應 AC 測試指令 + 更新 `FACZILLA_CHANGES.md`。

---

## 1. Repo / 環境地圖

| 層 | 位置 | 技術 | 備註 |
|---|---|---|---|
| 後端 API | `main/manager-api`（Spring Boot，Java） | MyBatis-Plus、Flyway、Liquibase | 新 module 放 `xiaozhi/modules/` |
| 對話引擎 | `main/xiaozhi-server`（Python，FastAPI/WebSocket） | asyncio、plugins_func | WS 入口 `core/connection.py`；prompt `core/utils/prompt_manager.py`；context `core/utils/context_provider.py` |
| 智控台 | `main/manager-web`（Vue） | — | agent 詳情頁、知識庫頁、通知中心 |
| DB | MySQL `xiaozhi_esp32_server`（容器 `xiaozhi-esp32-server-db`） | 生產 dump 只可讀 | dev 用副本 |
| 通知服務（新） | `main/notify-service`（新 FastAPI，:8104） | 跟 `~/App/guidepro-crisis` 寫法 | 只綁 127.0.0.1 |
| 參考實作 | `~/App/guidepro-crisis`（notification_service.py：email/sms/push stub）、`~/App/guidepro-rag`（approval workflow、grounding） | — | 可以抄結構，唔好抄 hash embedding |
| 現有知識庫 | manager-api `xiaozhi/modules/knowledge/`（`/datasets` REST、`RAGFlowAdapter`）、`ai_rag_dataset`、`ai_rag_knowledge_document`；python `plugins_func/functions/search_from_ragflow.py`（全局 config，註釋狀態） | — | 新功能要 per-agent、自動檢索、trace |

**Flyway changelog 位置**：`main/manager-api/src/main/resources/db/changelog/`＋`db.changelog-master.yaml`（最後一條 = `202612081500`）。新檔名建議 `202701051200_cb_knowledge_wiki.sql` 等，並喺 master yaml append 新 changeSet。

---

## 2. 工作包（WP）

### M1 — Agent 知識庫（估 8–11 人日）

| WP | 內容 | 主要檔案 | 估 | 驗收（對應設計 AC） |
|---|---|---|---|---|
| **WP-1.0** | 準備：開分支、讀設計、dev DB 副本、跑一次現有 build＋測試做 baseline | — | 0.5 | `mvn -q -DskipTests package` OK；python `pytest` baseline 記錄 |
| **WP-1.1** | DB migration：`cb_wiki_space`、`cb_wiki_page`、`cb_wiki_page_ver`、`cb_agent_knowledge`、`cb_knowledge_trace`（＋索引：`agent_id`、`(space_id,slug)`、`session_id, created_at`） | `db/changelog/2027....sql` + master yaml | 1.0 | 空 DB 跑 migration 成功；重跑 idempotent；舊 DB 升級後舊表唔變 |
| **WP-1.2** | Java：`cbknowledge` module — wiki space/page CRUD、版本、提交／批准／退回、`review_due_at`；角色校驗（唔准自批）；DTO＋controller（路徑 `/cb/wiki/**`） | `xiaozhi/modules/cbknowledge/**` | 2.5 | AC-K2（未批 version 0 命中）；unit tests 覆蓋狀態機：draft→in_review→approved→retired |
| **WP-1.3** | Java：agent／template 知識綁定 CRUD（`/cb/agent/{id}/knowledge`、`/cb/template/{id}/knowledge`）；template 繼承邏輯；權重排序；`always_inject` 上限檢查（≤600 token 估） | `xiaozhi/modules/cbknowledge/**` + `AgentTemplateController` 加關聯 | 1.5 | AC-K7、AC-K8（跨 agent 隔離） |
| **WP-1.4** | Python：`core/providers/knowledge/` — `base.KnowledgeConnector`、`local_ragflow.py`、`wiki.py`、`retrieval.py`；喺 session 開始載入 pinned、每 turn 自動檢索（async、同時最多 1 個並行 timeout 300ms 放寬到 800ms）；prompt 注入（`dynamic_context` 同段）；改造 `search_from_ragflow.py` 用 per-agent dataset_ids（保留舊全局 config 做 fallback） | `main/xiaozhi-server/core/providers/knowledge/**`、`core/utils/prompt_manager.py`、`plugins_func/functions/search_from_ragflow.py`、`core/connection.py` | 3.0 | AC-K1、AC-K3、AC-K5（p95 增幅 ≤150ms）、AC-K6 |
| **WP-1.5** | Trace：每 turn 寫 `cb_knowledge_trace`（batching／異步，唔阻回應）；manager-api 查詢 endpoint `/cb/knowledge/trace?session_id=` | python + java | 1.0 | AC-K4；trace 寫入失敗唔影響對話（fail-open，記 warning） |
| **WP-1.6** | 智控台：agent 詳情新 tab「知識庫」（綁定列表、top_k/min_score、always_inject、測試檢索）；新頁「Wiki」（列表／編輯器／版本 diff／審批按鈕） | `main/manager-web/src/...`（跟現有 agent 頁寫法） | 2.0 | 手動 UI 測試：由建 page 到批准到對話引用，一條流程行完 |
| **WP-1.7** | 測試＋文件：AC-K1..K8 自動化 script（可重跑）；`docs/` 更新；demo fixture（一個「治療 SOP」wiki + 一份 PDF dataset） | `tests/`、docs | 1.0 | 全 AC 綠 |

### M2 — Agent 客戶 Context（估 6–9 人日）

| WP | 內容 | 主要檔案 | 估 | 驗收 |
|---|---|---|---|---|
| **WP-2.1** | DB：`cb_agent_case`、`cb_client_context`、`cb_context_access`、`cb_notify_recipient`（預留 Feature 3） | changelog | 1.0 | migration OK；UNIQUE(agent_id) on case |
| **WP-2.2** | Java `cbcontext` module：case 綁定 CRUD；context 版本寫入（每次改 → version+1）；**ProjectionBuilder**（allowlist、敏感度→consent 檢查、每欄 ≤60 字、總 ≤400 token、去識別：唔出電話／地址／ID；`restricted` 一律剔除）；`GET /agent/context/projection`（header/query `mac` 或 `agent-id`，回 `{code:0,data:{...}}` 供現有 context_provider 用）；每次讀寫 `cb_context_access` | `xiaozhi/modules/cbcontext/**` | 3.0 | AC-C1、AC-C2、AC-C3、AC-C5、AC-C6；builder 單元測試 ×(3 consent × 4 sensitivity) |
| **WP-2.3** | Python：`context_provider.py` 加 agent-aware（送 `agent-id` header、800ms timeout、5 分鐘 cache、失敗 fail-open）；智控台寫 `ai_agent_context_provider.context_providers` 指向新 endpoint | `core/utils/context_provider.py`、`prompt_manager.py` | 1.0 | AC-C4（冇 case 行為不變）、AC-C7（timeout/500 唔 crash） |
| **WP-2.4** | 智控台：agent 新 tab「客戶」— 綁 case、編輯 context 表單（按敏感度分欄、consent 開關）、版本歷史、access log 查閱 | manager-web | 2.0 | 手動流程：填 context → 改 consent → 見版本＋access log |
| **WP-2.5** | （W-0631 用，可以做後）GuidePro sync：source=guidepro 時唯讀；pull job（5 分鐘，比 version）＋ webhook invalidate；restricted 欄位唔 sync | java/notify | 2.0 | mock GuidePro API 測試：version 變 → cache 更新；consent withdrawn → 下一 session 剔除 |

### M3 — 通知（SMS／WhatsApp／Email／Push）（估 9–13 人日）

| WP | 內容 | 主要檔案 | 估 | 驗收 |
|---|---|---|---|---|
| **WP-3.1** | 新服務 `main/notify-service`（FastAPI，:8104，只 127.0.0.1）：SQLAlchemy models（`cb_notify_template/event/outbox/delivery/ack`，同一 MySQL 或獨立 schema）；Alembic migration；`/health`；`POST /events`；`/outbox`、`/deliveries` 查詢 | `main/notify-service/**` | 2.0 | `/health` 200；openapi 有 docs；docker-compose 只綁 127.0.0.1 |
| **WP-3.2** | Policy engine：recipient 解析（priority）、consent 檢查、template 組裝（placeholder 白名單）、quiet hours（22:00–08:00 HKT，critical 例外）、rate limit（3/日/收件人/渠道）、dedupe（10 分鐘 key）、retry 退避（30s/2m/8m）、ack 升級（5 分鐘）、opt-out | notify-service `app/policy/**` | 3.0 | AC-N2、AC-N3、AC-N5、AC-N7；單元測試用可控時鐘 |
| **WP-3.3** | Provider adapters（`app/channels/`）：`email_smtp.py`、`sms_twilio.py`、`whatsapp_cloud.py`、`webpush_vapid.py`、`inapp_sse.py`；統一介面 `send(msg) -> {provider_msg_id, status}`；test/mock 模式（唔使真金） | notify-service | 3.0 | AC-N1（test 環境）、AC-N8（secrets 全部 env）；每個 adapter 有 mock 測試 |
| **WP-3.4** | Events 來源：(a) xiaozhi-server tool `notify_caregiver`（allowlist、200 字、用戶確認、每對話 1 次）；(b) APScheduler 定時（覆診提醒／每日問候／週摘要，按 case 設定）；(c) ops 告警 | xiaozhi-server `plugins_func/functions/notify_caregiver.py`；notify scheduler | 2.0 | AC-N1、AC-N4；危機通知內容 regex 檢查（唔含 transcript） |
| **WP-3.5** | 智控台：通知中心（event 列表、outbox 狀態、delivery、ack、失敗原因）、template 管理＋測試發送 | manager-web | 2.0 | 手動：一鍵測試發送去自己 email/SMS |
| **WP-3.6** | WhatsApp 準備：Meta Business Cloud API 申請、UTILITY template 文案（中文）、Webhook 收 delivery/ack；SMS sender ID 申請文案（呢啲係行政，唔係 coding，但要跟） | docs + 設定 | 2.0 | template 獲批截圖／ID 記錄 |

### M4 — W-0631 連接器（估 4–6 人日，可後做）

| WP | 內容 | 估 | 驗收 |
|---|---|---|---|
| **WP-4.1** | `GuideProRAGConnector`：`POST http://127.0.0.1:8003/api/rag/query`；只接受 approved content version；grounding check 回應處理 | 2.0 | mock :8003 測試；grounding fail → fallback 句 |
| **WP-4.2** | context sync（見 WP-2.5）＋ crisis :8001 → `/events`（crisis event 帶 case_ref、severity） | 1.5 | mock crisis 事件 → notify primary → ack |
| **WP-4.3** | GuidePro `notification_service` 3 個 stub 改為 delegate 去 notify-service（唔好兩套 audit） | 1.5 | 214 tests 全綠；通知經 outbox 出 |

---

## 3. 里程碑同次序

```
M1 (WP-1.0 → 1.7)  ──► M2 (WP-2.1 → 2.4)  ──► M3 (WP-3.1 → 3.6)  ──► M4 (WP-4.1 → 4.3)
         │                     │
         └─ 可獨立發佈          └─ 之後先開 feature flag
```

| 里程碑 | 完成定義（DoD） | 交付物 |
|---|---|---|
| **M1** | AC-K1..K8 全綠；`cb.feature.knowledge=false` 時行為零變化；PR 已 review | 代碼＋migration＋UI＋AC script＋demo fixture |
| **M2** | AC-C1..C7 全綠（C7 用 proxy delay 測）；feature flag off 零變化 | 同上 |
| **M3** | AC-N1..N8 全綠（test provider 或 mock）；WhatsApp template 已提交 | 同上＋provider 設定文件 |
| **M4** | mock GuidePro 全綠；真 GuidePro 未接前唔開 flag | 同上 |

---

## 4. 常用指令（施工用）

```bash
# 分支
cd ~/workspace/chatbuddy-faczilla && git checkout -b feat/cb-agent-kb-context-notify

# Java 後端 build（要 Java 17+ / Maven）
cd main/manager-api && mvn -q -DskipTests package

# Python server 測試
cd main/xiaozhi-server && python -m pytest -q

# dev DB（唔准用生產）
docker run --rm -d --name cb-dev-db -e MYSQL_ROOT_PASSWORD=devpass -p 13306:3306 mysql:8
# 生產 schema 只可唯讀 dump 落 dev：
#   mysqldump --no-data ... > schema.sql（唔好抄 data）

# 驗證 migration 可重跑（跑兩次都要成功）
```

---

## 5. 風險同對策

| 風險 | 影響 | 對策 |
|---|---|---|
| 檢索拖慢首字 | 體驗 | timeout 800ms、top_k 上限、pinned 唔用檢索、量 p95（AC-K5） |
| PII 漏入 log／prompt | 合規 | allowlist builder、grep 測試（AC-C2）、log 只用 hash |
| RAGFlow 掛 | 回答變差 | fail-open → fallback 句；trace 記 fallback |
| 通知重複／風暴 | 收件人被騷擾 | dedupe＋rate limit＋quiet hours＋ack 停止升級 |
| WhatsApp template 被拒 | 渠道唔通 | email／in-app 先行；template 文案送審前人手核 |
| 改壞 0.9.9 現有行為 | 生產 | feature flag 預設 false；regression 20 條；唔掂生產容器 |

---

## 6. 唔做（Out of scope）

- 唔做新前端 app（PWA／ESP32 固件唔改）
- 唔做新款 LLM／embedding 模型訓練（用現有 bge-m3 / RAGFlow embedding）
- 唔做 marketing 自動發送
- 唔改 nginx、唔開新公開 port
- 唔改 `ai_agent` 舊欄位語意

---

## 7. 交俾 AI coder 前要 David 拍板（同設計 §7 一樣）

D1 先獨立版定 W-0631 版；D2 SMS／WhatsApp provider；D3 Wiki 審批人；D4 PII 存邊度；D5 保留期。
**未拍板前 coder 只可以做 WP-1.0（分支＋baseline）。**
