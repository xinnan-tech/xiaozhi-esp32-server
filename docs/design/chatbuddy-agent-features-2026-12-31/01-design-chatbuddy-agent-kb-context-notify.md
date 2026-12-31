# ChatBuddy Agent 三大功能設計（v1.0 · 只設計，未寫程）

日期：2026-12-31 ｜ Owner：chatbuddy-mgr ｜ 狀態：**設計稿，等 David 批（§7 有 5 個決定）**
範圍：① Agent／Agent Template 知識庫（RAG ＋ LLM Wiki）② Agent 客戶 Context（每個 agent = 一位社工）③ Agent 通知（SMS／WhatsApp／Email／Push）

---

## 0. 一句總結

三個功能都係圍繞同一件事：**令「一個 agent」由「一份設定」變成「一個個案嘅社工」**——有佢嘅知識（approved 知識庫）、有佢嘅對象（客戶 context）、有佢嘅對外手（通知）。三者共用一套原則：

- **真相同時只有一個系統記錄**。W-0631 模式下，GuidePro platform（:8000）係 case／consent／service user 嘅 system of record；ChatBuddy 只持有 read-only projection + session snapshot，唔可以變成第二個 PII 資料庫。
- **只准 approved 內容入 prompt**；retrieval 與注入全程留 trace，可審計。
- **consent-gated**：冇 consent 嘅欄位／收件人，一律唔入 prompt、唔發通知。
- **fail-closed**：知識庫掛、通知渠道掛 → 退回安全行為（講「我未有資料」／留 in-app 通知），唔可以亂講或者靜靜失敗。

---

## 1. 現況（2026-12-31 實測，全部工具查過）

| 項目 | 現況 | 缺口 |
|---|---|---|
| xiaozhi 生產棧 | 4 容器 Up；WS **8101**、智控台 **8102**、vision **8103**；image `local-0.9.9` / `web_0.9.9` | — |
| 知識庫（管理面） | DB 有 `ai_rag_dataset`、`ai_rag_knowledge_document`；manager-api 有 `/datasets` CRUD、documents、chunks、`/retrieval-test`；後端 `RAGFlowAdapter`（RAGFlow 9380 行緊） | 冇 agent ↔ dataset 嘅正式綁定模型（只有 `ai_agent_plugin_mapping` plugin 欄位） |
| 知識庫（對話面） | python `plugins_func/functions/search_from_ragflow.py` 存在，但（a）係 **全局** config（`plugins.search_from_ragflow`：base_url / api_key / dataset_ids），唔係 per-agent；（b）只係 LLM tool-call，**冇自動 pre-retrieval、冇 citation、冇 grounding fallback**；（c）config.yaml 內係註釋狀態 | 冇 per-agent 檢索、冇 trace、冇 approval gate、冇 wiki |
| Agent context | DB 有 `ai_agent_context_provider`（`context_providers` JSON）；python `core/utils/context_provider.py` 每 session GET provider URL（header `device-id`），把 `{code:0,data:{k:v}}` 以 `- **k：** v` 注入 system prompt；prompt 要有 `dynamic_context` 位 | 冇「客戶」資料模型、冇欄位敏感度、冇 consent、冇版本、冇 audit、冇 token 預算 |
| 通知 | ChatBuddy **完全冇**（0 table、0 code）。GuidePro crisis :8001 有 `notification_service.py`，email／sms／push 三個 `_send_*` 係 **TODO stub**；有 escalation／notification_log 模型。本機有 wa-bridge（WhatsApp Web bridge，:3000，lab only） | 要由頭起：template、outbox、delivery log、ack、retry、provider adapter |
| W-0631 兩層 | GuidePro 5 服務本機 healthy：platform :8000（cases／consents／audit／MFA）、crisis :8001、voice :8002、rag :8003（approved content workflow ＋ grounding check；embedding 仍係 hash 假向量）、device :8004 | RAG／crisis 唔准公開暴露；voice 未接 orchestrator |

---

## 2. Feature 1 — Agent 知識庫（RAG ＋ LLM Wiki）

### 2.1 概念：一個 agent 可以掛三種知識

| 種類 | 放咩 | 幾時用 | 儲存 |
|---|---|---|---|
| **RAG dataset** | 文件：治療手冊章節、研究文章、政策 | 開放式問答（top-k 語義檢索） | `ai_rag_dataset`（已存在，RAGFlow） |
| **LLM Wiki page** | 結構化 markdown：SOP、步驟清單、紅旗句、語氣指南、常見情境 | SOP 查詢／每 session 固定載入（pinned） | 新表 `cb_wiki_page`（v1 新） |
| **Pinned snippet** | ≤300 tokens 嘅核心規則（例：「講到自傷即轉危機程序」） | **每次**都入 system prompt | wiki page ＋ `always_inject` 綁定 |

Wiki 同 RAG 嘅分別：Wiki 係「人寫、要批、要版本、要 expiry」；RAG 係「文件灌入、向量檢索」。兩者都受 approval 管控。

### 2.2 資料模型（新表全部 `cb_` 前綴，放 `xiaozhi_esp32_server`）

```
cb_wiki_space    id, name, description, org_id, lang, status, created_at
cb_wiki_page     id, space_id, slug, title, body_md, tags(json), audience(json: role/phase/lang),
                 status ENUM(draft,in_review,approved,retired), current_version int,
                 effective_from, review_due_at, owner_id, approved_by, approved_at, timestamps
cb_wiki_page_ver page_id, version, body_md, status, author_id, diff_summary, created_at   -- PK(page_id, version)
cb_agent_knowledge  id, agent_id(NULL) | template_id(NULL), source_type ENUM(rag_dataset,wiki_space,wiki_page),
                 source_id, top_k int default 4, min_score decimal default 0.62,
                 always_inject bool default false, priority int, enabled bool, timestamps
cb_knowledge_trace  id, session_id, agent_id, turn_no, query, strategy, result_ids(json), top_score,
                 injected_tokens int, fallback bool, latency_ms, created_at
cb_knowledge_acl    page_id | space_id, org_id, role, phase   -- 可選：受眾限制
```

**綁定繼承**：`cb_agent_knowledge` 可以掛 `agent_id`（個別 agent）或 `template_id`（`ai_agent_template`）。由 template 開出嚟嘅 agent 自動繼承；個別 agent 可以再加／覆蓋（`enabled=false` 可以停某條 template 綁定）。

### 2.3 檢索同注入（對話流程）

```
session 開始
  └─ manager-api 回 agent config（含 cb_agent_knowledge）
       └─ xiaozhi-server 載入 always_inject 頁（去重、截斷 ≤600 tokens）→ 放 system prompt
每 turn（user text 到）
  ├─ (1) 決定要唔要檢索：always_inject 以外，有 rag_dataset / wiki_space 綁定 → 做
  ├─ (2) 並行：query rewrite（可選）→ 每個 binding 一次檢索
  │        RAGFlow adapter：/api/v1/retrieval（dataset_ids + min_score + top_k）
  │        Wiki adapter：標題／heading／BM25 關鍵詞命中（approved 版本 only）
  ├─ (3) 合併去重 → 取 top-k（上限 4 條 × ≤300 tokens = ≤1200 tokens）
  ├─ (4) 注入 prompt：
  │        「以下係已批准參考資料，只可以根據佢回答；唔肯定就講未查到家；唔可以自己作。
  │         [K1] <title> …snippet…（來源 id: …）」＋ 引用指示
  ├─ (5) 若 0 條過 min_score → fallback 句 + `fallback=true` 入 trace
  └─ (6) 寫 cb_knowledge_trace（每 turn 一行）
```

- **Token 預算**：pinned ≤600、retrieved ≤1200；超出按 priority 截斷。
- **On-demand tool**：保留 `search_from_ragflow` 式 function call（LLM 主動查），但改為 **per-agent**（agent 綁定嘅 dataset_ids），並且兩個方法共用同一個 connector。
- **Connector 介面**（W-0631 用）：`KnowledgeConnector.search(agent, query, filters) -> chunks[]`。
  - `LocalRAGFlowConnector`：ChatBuddy 自家 RAGFlow。
  - `GuideProRAGConnector`：POST `http://127.0.0.1:8003/api/rag/query`（approved content version + grounding check）—— W-0631 模式下**必須**用呢個，因為 SWD 批准內容同 org 隔離嘅權威在 GuidePro。
- **Grounding guard**：`min_score` 未過 → 固定廣東話句（「呢方面我手上未有經批准嘅資料，我幫你記低交俾社工跟進」），唔准填充。
- **引用**：回應可附 `[K1]`；智控台對話紀錄 hover 見到來源名／版本／分數。

### 2.4 智控台 UI

- Agent 詳情頁新 tab **「知識庫」**：已綁 dataset／wiki space 列表、top_k／min_score、always_inject toggle、優先次序；**測試檢索**（重用 `/retrieval-test`，顯示每條分數）。
- 新頁 **「Wiki」**：space 列表 → page 列表（狀態 badge：草稿／審批中／已批准／已退役）→ markdown editor ＋ 預覽 ＋ 版本 diff ＋「提交審批」／「批准／退回」（角色限制）＋ `review_due_at` 提醒。
- 批准權：`owner` 提交、`clinical_reviewer`（或 admin）批；同一人唔可以自批（可配置）。

### 2.5 驗收（Acceptance）

| # | 條件 |
|---|---|
| AC-K1 | Agent 綁定一個 dataset，問一句只存在於該 dataset 嘅專有名詞 → 回答正確，並有 citation id |
| AC-K2 | `draft`／`in_review`／`retired` 版本 wiki page → 檢索 **0 命中**（3 個狀態各測一次） |
| AC-K3 | 20 條完全無關問題 → 全部回 fallback 句，0 條作答案；trace 20 條都 `fallback=true` |
| AC-K4 | 每 turn 有 `cb_knowledge_trace` 一行，含 query／result_ids／top_score／latency_ms |
| AC-K5 | 加檢索後首字延遲 p95 增幅 ≤150ms（top_k=4，本地 RAG） |
| AC-K6 | 注入 token 上限唔被突破（pinned≤600、retrieved≤1200，量 10 個 session） |
| AC-K7 | `enabled=false` 綁定 → 唔會檢索（trace 見 strategy=disabled） |
| AC-K8 | Agent A 嘅 dataset 唔會出現喺 Agent B 回應（跨 agent 隔離，10 次） |

---

## 3. Feature 2 — Agent 客戶 Context（每個 agent = 一位社工）

### 3.1 概念

- `ai_agent` 本身就係「一個角色」（prompt、voice、model、知識庫）。
- 新概念：**`cb_agent_case`** —— 把一個 agent 綁去一個服務個案。一個 case 對應一個 agent（1:1），即「呢個 agent 就係處理陳婆婆個案嘅社工」。
- **Client Context**（`cb_client_context`）係一個版本化嘅 JSON 文件：對象嘅年齡、健康、溝通偏好、風險、授權聯絡人、consent。**唔入 prompt 全份**——只出「projection」（allowlist 欄位、截斷、去識別化）。

### 3.2 資料模型

```
cb_agent_case      id, agent_id UNIQUE, case_ref varchar(64), org_id, client_ref varchar(64),
                   status ENUM(active,on_hold,closed), assigned_worker_id, context_version int,
                   created_by, created_at, updated_at, closed_at
cb_client_context  id, agent_id, version int, data json, sensitivity_map json,
                   updated_by, updated_at, change_note         -- PK(agent_id, version)，當前 = max(version)
cb_context_access  id, agent_id, session_id, requester, purpose, fields_used json,
                   content_hash varchar(64), created_at          -- 每次投影讀取一行；唔存內容本身
cb_notify_recipient id, agent_id, name, relation, channel, address, priority, consented bool,
                   consent_ref, active bool, created_at         -- Feature 3 共用
```

`data` JSON 建議 schema（欄位 + 敏感度）：

| 欄位 | 例 | 敏感度 | 入 prompt？ |
|---|---|---|---|
| `preferred_name` | 「陳婆婆」 | public | ✅ |
| `age_band` | `75-84`（唔存出生日期） | clinical | ✅ 講「七十幾歲」 |
| `gender` | f | public | ✅ |
| `language` | zh-HK | public | ✅ |
| `conditions` | `["糖尿病","聽力減弱"]` | clinical | ✅ 摘要（要 consent） |
| `medications` | `["Metformin"]` | clinical | ⚠️ 摘要（要 consent，唔講劑量） |
| `allergies` | `["青霉素"]` | clinical | ✅（安全相關） |
| `communication` | `{tone:"慢、短句", avoid_topics:["入院"], hearing:"弱"}` | clinical | ✅ |
| `risk_flags` | `["self_harm_history"]` | **restricted** | ❌（只可觸發規則／通知，唔可以講出嚟） |
| `important_dates` | `[{"label":"覆診","date":"2027-01-08"}]` | clinical | ✅ |
| `emergency_contacts` | 姓名＋電話 | **restricted** | ❌（只用於通知） |
| `consents` | `[{scope:"use_health_context",status:"given",expires:"2027-06-30"}]` | — | 控制開關 |
| `worker` | social worker 名 | public | ✅ |

**欄位級規則**：`public` 可入；`clinical` 要對應 consent scope `given` 且未過期；`restricted` 永不入 prompt（prompt log grep = 0）。`emergency_contacts`、`risk_flags` 只可以由 Feature 3 notification 引擎讀。

### 3.3 注入方式（兩個路徑，分兩期）

**M2a（零 python 改動）**：用現有 `context_provider`。
- manager-api 新 endpoint：`GET /agent/context/projection?mac=…`（或 header `device-id`）→ 由 device 找 agent → 找 `cb_agent_case` → build projection → 回 `{code:0,data:{...}}`（data 係扁平 bullet 用字，例如 `"對象稱呼": "陳婆婆（七十幾歲）"`）。
- 智控台 agent 設定寫入 `context_providers: [{url: "http://127.0.0.1:8102/agent/context/projection"}]`（經 `ai_agent_context_provider`）。
- 限制：`device-id` 去 agent 係 device→agent 對應（現有邏輯），一個 device 綁一個 agent 就 OK；行得通但要驗。

**M2b（正式）**：xiaozhi-server `ContextDataProvider` 加 agent-aware 模式（取 connection 嘅 agent_id，帶 header `agent-id`）；加 5 分鐘 cache、timeout 800ms、失敗即跳過（fail-open 用返無 context 嘅 prompt，記 log）。
- Projection builder 規則：欄位 allowlist → 每欄 max 60 字 → 總 ≤400 tokens → 廣東話書面語 → 唔可以含電話／地址／ID → 如果 consent 過期即剔除。

### 3.4 W-0631 模式（GuidePro 係 source of truth）

- GuidePro platform `:8000` 已有 `cases`、`consents`、`service_users`、`audit_logs`、`staff_users`。
- ChatBuddy `cb_agent_case.client_ref` = GuidePro case id；`cb_client_context` 只係 **cache**（`source=guidepro`，`synced_at`），由兩個機制更新：(a) pull：sync job 每 5 分鐘比對 version；(b) push：GuidePro 改 case → webhook → 即時 invalidate。
- **Consent withdrawn** → 下一次投影立即剔除該 scope；已讀過嘅 trace 保留（hash 唔保留內容）。
- 讀取一律寫 `cb_context_access`，並可轉發 GuidePro `audit_logs`。
- 紅線：ChatBuddy 唔可以自己改 `cb_client_context`（當 `source=guidepro`），只可以讀；restricted 欄位喺 W-0631 模式下**根本唔 sync 入嚟**（留在 GuidePro；通知時由 GuidePro 提供 recipient）。

### 3.5 驗收

| # | 條件 |
|---|---|
| AC-C1 | 建立 case（陳婆婆，75-84，聽力弱，avoid「入院」，consent use_health_context=given）→ 對話時 prompt 見到 3 條 bullet（稱呼／年齡段／溝通風格），唔見 DOB／電話／地址 |
| AC-C2 | `risk_flags`、`emergency_contacts`：prompt log grep 命中 = **0**（10 個 session） |
| AC-C3 | consent 設 `withdrawn` → 下一個 session 唔再載入 health 欄位（trace 見 fields_used 減少） |
| AC-C4 | 冇 `cb_agent_case` 嘅 agent → 行為同而家 100% 一樣（回歸測試 20 條） |
| AC-C5 | projection ≤400 tokens；builder 單元測試覆蓋 3 種 consent 狀態 × 4 個敏感度 |
| AC-C6 | 每次讀取有 `cb_context_access` 一行（agent_id、session、fields_used、hash、ts） |
| AC-C7 | context API 逾時／500 → 對話照跑（無 context），log warning，唔可以 crash session |

---

## 4. Feature 3 — Agent 通知（SMS／WhatsApp／Email／Push）

### 4.1 概念

`chatbuddy-notify`：一個獨立 FastAPI 服務（:8104，只綁 127.0.0.1，唔經 nginx 出街），負責「事件 → 決定通知邊個／用咩渠道／發咩內容 → 送出 → 記帳 → 追認收」。

**四種觸發源**：

| 觸發 | 例 | 來源 |
|---|---|---|
| 危機升級 | 「我想死」→ 觸發危機程序 | W-0631：GuidePro crisis :8001；獨立模式：ChatBuddy 風險分類器 → event |
| 定時 | 覆診提醒（前一日）、每日問候、每週摘要 | notify scheduler（APScheduler，HKT） |
| Agent 主動 | 用戶講「幫我話俾阿女聽我今日好唔舒服」→ LLM tool `notify_caregiver` | xiaozhi-server function call → POST /events |
| 運維 | 送達失敗、渠道餘額不足 | notifier 自身 → ops channel |

### 4.2 資料模型

```
cb_notify_template  id, key, channel, lang, subject, body, placeholders json,
                    approval_status ENUM(draft,approved), provider_template_id, version, updated_at
cb_notify_event     id, type, source, agent_id, case_ref, severity, payload json, created_at, dedupe_key
cb_notify_recipient (見 §3.2) — priority: primary/backup/supervisor
cb_notify_outbox    id, event_id, recipient_id, channel, template_key, payload json, lang,
                    status ENUM(pending,sending,sent,delivered,failed,dead,suppressed),
                    attempts int, next_attempt_at, created_at, updated_at
cb_notify_delivery  id, outbox_id, provider, provider_msg_id, sent_at, delivered_at, error, cost decimal
cb_notify_ack       id, event_id, recipient_id, ack_at, method
```

### 4.3 渠道同 provider（建議）

| 渠道 | 建議 provider | 要留意 |
|---|---|---|
| **SMS** | Twilio（國際）或香港本地 SMS gateway（3HK／CMHK／本地供應商 bulk API） | 要申請 sender ID；每條約 HK$0.3–0.6（要報價確認，未量度）；只可以放短內容 |
| **WhatsApp** | Meta **WhatsApp Business Cloud API** | 商業主動訊息必須用 **已批 UTILITY template**；24 小時客服窗口內可自由回覆；本機 wa-bridge（:3000）只作 lab，唔建議生產 |
| **Email** | SMTP（現有郵箱）或 AWS SES／SendGrid | 要 SPF／DKIM／DMARC；給社工／院舍最穩；可附詳細內容（但危機通知仍然 metadata only） |
| **Push** | Web Push（VAPID）→ PWA；日後 FCM | 只可以推已安裝 PWA／app 嘅人；當輔助，唔當唯一 |
| **In-app** | 智控台「通知中心」＋ SSE | 永遠有；唔靠第三方 |

### 4.4 決策規則（policy engine，順序）

1. **收件人解析**：`cb_notify_recipient`（active、consented、有對應 channel）→ 按 priority 排。
2. **Consent 檢查**：無 consent / expired → `suppressed` + 記原因，唔退而求其次去其他渠道（除非 policy 設定）。
3. **內容組裝**：template（強制 placeholder 白名單）。**危機通知只准：個案參考編號、嚴重程度、時間、熱線**，**永不**含對話轉錄（跟 GuidePro FR-ESC-03）。
4. **Quiet hours**：22:00–08:00（HKT）只送 `severity=critical`；其他 hold 到 08:00。
5. **Rate limit**：每位收件人 3 條／日／渠道；同一 `dedupe_key` 10 分鐘內只送一次。
6. **Retry**：失敗 3 次（30s / 2m / 8m 指數退避）→ 轉 `dead` 並通知 ops。
7. **Ack 升級**：危機事件 5 分鐘無 ack → 通知 backup → 再 5 分鐘 → supervisor。
8. **Opt-out**：SMS／WhatsApp 每條附「回覆 STOP 取消」。

### 4.5 Agent 主動通知（tool call）安全邊界

- tool `notify_caregiver(message, recipient_hint?, urgency)`：只可以揀 allowlist 上嘅 recipient；`message` max 200 字；唔准包含 health 詳細（由 server 用 template 組裝）。
- 同一對話最多 1 次，要 **用戶明確確認**（「好呀，同阿女講」）先發。
- 唔准用嚟做 marketing／推銷。

### 4.6 W-0631 模式

- 危機觸發以 GuidePro crisis :8001 為準；ChatBuddy 只係其中一個 `event` 來源。notify 引擎可直接用 GuidePro `notification_service`（補返 3 個 stub）或由 `chatbuddy-notify` 做 delivery、GuidePro 做 policy／audit —— 建議**後者**（policy 在 GuidePro，落單在 notify），避免兩套 audit。

### 4.7 驗收

| # | 條件 |
|---|---|
| AC-N1 | 危機 event → primary 收件人 5 分鐘內收到（test 環境各渠道一次），`cb_notify_delivery` 有 provider_msg_id |
| AC-N2 | 未 consent／未授權 recipient → `suppressed`，記原因；0 條訊息發出 |
| AC-N3 | 同一 dedupe_key POST 3 次 → 只出 1 條 outbox |
| AC-N4 | 危機通知內容 regex 檢查：唔含對話原文關鍵詞；只含 case_ref／severity／時間／熱線 |
| AC-N5 | 22:30 送非 critical → 狀態 `pending`，08:00 後送出（用可控時鐘測） |
| AC-N6 | 模擬 provider 失敗 3 次 → `dead` + ops 通知；第 2 次成功則唔再重試 |
| AC-N7 | 5 分鐘無 ack → backup 收到（可控時鐘）；ack 後停止升級 |
| AC-N8 | 渠道憑證全部來自環境變數／secret store，DB 同 log 0 個 secret |

---

## 5. 共通：改動清單（設計層）

| 層 | 改動 |
|---|---|
| DB（Flyway，manager-api） | 新 changelog：`cb_wiki_*`、`cb_agent_knowledge`、`cb_knowledge_trace`、`cb_agent_case`、`cb_client_context`、`cb_context_access`、`cb_notify_*`；全部新表，唔改舊表（除 `ai_agent_context_provider` 加 config 值） |
| manager-api（Java） | 新 module `cbknowledge`（wiki CRUD＋審批）、`cbcontext`（projection builder＋access log）、`agent knowledge` 綁定 CRUD；`AgentPluginMapping` 不動 |
| xiaozhi-server（Python） | 新 `core/providers/knowledge/`（connector + retrieval + prompt 注入 + trace）；`context_provider.py` 加 agent-aware；新 function `notify_caregiver` |
| chatbuddy-notify（新 FastAPI，:8104） | event API、policy engine、scheduler、provider adapters、outbox worker、ack webhook |
| 智控台（Vue，8002） | agent 頁新 tab：知識庫／客戶／通知；Wiki 管理頁；通知中心（log、template、測試發送） |
| nginx | **唔改**（notify 唔出街；智控台行現有 8102） |
| 安全 | PII 欄位入 prompt 前 allowlist；敏感欄位 DB 加密（AES-GCM，key 在 env）；log 唔可以出 PII；通知 template 白名單；全 audit |

---

## 6. 分期（建議次序）

| 期 | 內容 | 估人日 | 為何呢個次序 |
|---|---|---|---|
| **M1** | Feature 1 核心：agent 知識庫綁定＋per-agent 檢索＋trace＋wiki CRUD／審批＋智控台 tab | 8–11 | 最獨立、風險最低、即刻令回答更準；唔掂 PII |
| **M2** | Feature 2 核心：case 連結＋client context＋projection＋access log（M2a 零 python，M2b 完整） | 6–9 | 要 PII 治理，但唔涉及對外送訊息；係 Feature 3 嘅前置（recipient 名單、consent） |
| **M3** | Feature 3：notify service＋in-app 通知中心＋email＋SMS test provider＋WhatsApp template 申請＋policy／dedupe／ack | 9–13 | 最多外部依賴（sender ID、WhatsApp template 審批要等） |
| **M4** | W-0631 連接器：GuideProRAGConnector（:8003）、context sync／webhook、crisis :8001 → notify | 4–6 | 等 GuidePro voice／orchestrator 接通先值；唔阻 M1–M3 |

總計約 **27–39 人日**（AI coder 速度計另議）。每期獨立可上（feature flag `sys_params`：`cb.feature.knowledge`／`cb.feature.context`／`cb.feature.notify`）。

---

## 7. 等 David 拍板（5 個決定）

| # | 決定 | 我建議 |
|---|---|---|
| D1 | 先做獨立 ChatBuddy 版定 W-0631 版？ | **兩者同一設計，先 M1–M3 獨立版（唔依賴 GuidePro），M4 接 W-0631** |
| D2 | SMS／WhatsApp provider 揀邊間、邊個付費？ | 先開 Twilio trial ＋ Meta WhatsApp Cloud API（免費 tier）做 test；生產報價要確認 sender ID 成本（未量度） |
| D3 | Wiki 內容邊個批？ | 兩級：內容 owner 提交 ＋ clinical reviewer 批；唔准自批 |
| D4 | W-0631 模式下 PII 存唔存喺 xiaozhi DB？ | **唔存原始 PII**；只存 projection cache（無電話／地址／ID）＋hash audit；restricted 留 GuidePro |
| D5 | Access log／notification payload 保留幾耐？ | access log 2 年（審計），notification payload 90 日後只留 metadata，delivery log 1 年 |

> 紅色界線（唔使問）：唔准醫療聲明、唔准未批准內容入 prompt、危機通知唔含轉錄、RAG／crisis 服務唔公開暴露、改生產容器要 David 講「上得」。
