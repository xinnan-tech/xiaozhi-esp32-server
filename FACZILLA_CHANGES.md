# FacZilla Custom Changes

This document tracks all custom modifications made to the upstream xiaozhi-esp32-server codebase for the ChatBuddy independent product.

---

## Release v0.6.0 — Agent Knowledge Base / Client Context / Notification (design, 2026-12-31)

Design-only release: three new ChatBuddy agent capabilities approved by David (2026-12-31, "All approved").
No runtime code changes in this release; the implementation work packages are in the AI-coder action plan.

| Capability | Design summary |
|---|---|
| 1. Agent knowledge base (RAG + LLM Wiki) | Per-agent/per-template binding to RAG datasets and an approval-gated wiki (`cb_wiki_*`, `cb_agent_knowledge`, `cb_knowledge_trace`); automatic retrieval (top-k <= 4, pinned <= 600 tokens, retrieved <= 1200 tokens) injected into the system prompt with citations; approved-only content; grounding fallback when no chunk passes `min_score` |
| 2. Agent client context (one agent per case) | `cb_agent_case` (agent <-> case 1:1) + versioned `cb_client_context` JSON + `cb_context_access` audit; field sensitivity (public / clinical->needs consent / restricted->never in prompt); projection <= 400 tokens; GuidePro stays the system of record in W-0631 mode |
| 3. Agent notifications (SMS / WhatsApp / Email / Push) | New `chatbuddy-notify` service on 127.0.0.1:8104; events -> policy (consent, quiet hours 22:00-08:00 HKT, 3/day rate limit, 10-min dedupe, retry backoff, 5-min ack escalation) -> outbox -> channel adapters; crisis notifications carry metadata only (case ref, severity, time, helplines), never transcripts |

Files added:

- `docs/design/chatbuddy-agent-features-2026-12-31/01-design-chatbuddy-agent-kb-context-notify.md` — full design (data model, flows, acceptance criteria)
- `docs/design/chatbuddy-agent-features-2026-12-31/02-ai-coder-action-plan.md` — work packages WP-1.0..WP-4.3, milestones M1-M4 (27-39 person-days), guardrails
- `docs/design/chatbuddy-agent-features-2026-12-31/chatbuddy-agent-features-architecture.html` — architecture diagram

Milestones: M1 knowledge base -> M2 client context -> M3 notifications -> M4 W-0631 connectors, all behind feature flags `cb.feature.knowledge` / `cb.feature.context` / `cb.feature.notify` (default off).

---

## Summary

| File | Change Type | Description |
|------|-------------|-------------|
| `core/providers/asr/openai.py` | Modified | Added `language` parameter support for multilingual ASR |
| `core/providers/asr/opencc_postprocess.py` | Added | OpenCC Simplified-to-Traditional Chinese conversion module |
| `README.md` | Modified | Rebranded as ChatBuddy by FacZilla with attribution |

---

## Detailed Changes

### 1. ASR Language Parameter Support (`openai.py`)

**File**: `main/xiaozhi-server/core/providers/asr/openai.py`

**Change**: Added `language` configuration parameter to support multilingual ASR models (Qwen3-ASR).

**Reason**: Upstream only supported single-language ASR. FacZilla requires:
- Cantonese (zh-HK)
- Mandarin (zh-CN)
- English (en)
- Filipino (fil)
- Indonesian (id)
- Vietnamese (vi)

**Implementation**:
```python
# In __init__
self.language = config.get("language", "auto")

# In speech_to_text
if self.language and self.language != "auto":
    data["language"] = self.language
elif self.language == "auto":
    # Let the model auto-detect language (Qwen3-ASR feature)
    pass
```

**Usage**: Configure in `ai_model_config` table:
```json
{
  "provider": "openai",
  "model_name": "Qwen3-ASR-1.7B",
  "language": "auto"  // or "zh-HK", "en", etc.
}
```

---

### 2. OpenCC Post-Processing Module (`opencc_postprocess.py`)

**File**: `main/xiaozhi-server/core/providers/asr/opencc_postprocess.py` (NEW)

**Change**: Added Simplified-to-Traditional Chinese conversion for ASR output.

**Reason**: Qwen3-ASR models sometimes output Simplified Chinese even for Cantonese/Mandarin audio. FacZilla users expect Traditional Chinese output consistently.

**Key Functions**:
- `convert_s2t(text)`: Convert Simplified to Traditional
- `postprocess_asr_output(text, enable_s2t=True)`: Main post-processing entry point
- `enhance_cantonese(text)`: Optional Cantonese colloquial phrase mapping
- `postprocess_asr_output_cantonese(text)`: Full pipeline (S2T + Cantonese enhancement)

**Dependencies**: Requires `OpenCC` Python package:
```bash
pip install OpenCC
```

**Integration Point**: Call `postprocess_asr_output()` after ASR transcription, before returning to caller.

---

### 3. README Rebranding

**File**: `README.md`

**Change**: Added FacZilla branding section at the top with:
- Product name: ChatBuddy by FacZilla
- Attribution to upstream xiaozhi-esp32-server
- Key features list (multilingual ASR, OpenCC, etc.)
- Original MIT License attribution preserved

---

## Upstream Sync Strategy

To maintain this fork while benefiting from upstream improvements:

1. **Regular merges**: Monthly, check upstream for important fixes:
   ```bash
   git remote add upstream https://github.com/xinnan-tech/xiaozhi-esp32-server.git
   git fetch upstream
   git merge upstream/main
   ```

2. **Conflict resolution**: Custom changes are isolated in:
   - `openai.py` (language parameter)
   - `opencc_postprocess.py` (new file, no conflicts)
   - `README.md` (branding section)

3. **Testing**: After each merge, run ASR tests to verify:
   - Language parameter still works
   - OpenCC conversion still functions
   - No regression in transcription quality

---

## Deployment Notes

### Docker Build

When building Docker images, ensure OpenCC is installed:

```dockerfile
# In Dockerfile-server or requirements.txt
RUN pip install OpenCC
```

### Configuration

Add to your agent configuration:

```yaml
asr:
  provider: openai
  model_name: Qwen3-ASR-1.7B
  language: auto  # or specific language code
```

### Database

Insert model configs into `ai_model_config` table:

```sql
INSERT INTO ai_model_config (provider, model_name, language, ...) 
VALUES ('openai', 'Qwen3-ASR-1.7B', 'auto', ...);
```

---

## License

This fork retains the original MIT License from xiaozhi-esp32-server. See [LICENSE](LICENSE) file.

FacZilla custom changes are also released under MIT License.

---

## Contact

- **Maintainer**: David Ng (david.ng.hk@gmail.com)
- **Organization**: FacZilla
- **Repository**: https://github.com/davidnghk/chatbuddy-faczilla

---

**Last Updated**: 2026-12-22
---

## Upstream Sync Log

### 2026-12-22 — Synced upstream/main @ 1c119ce8 (post-v0.9.9)

- Merged 236 upstream commits since the 2026-09-11 sync point (6afc54a1): version bumps 0.9.7 → 0.9.8 → 0.9.9, TTS streaming/segmentation fixes, LLM thinking-block filtering (ThinkTagFilter), local ASR instance reuse, MCP per-agent tool controls, WebSocket ping keepalive docs, security fixes (SM2 CVE-2026-73567, whitelist route guard, silent token refresh), and a large test-suite expansion.
- Conflict: README.md badge block — resolved taking the upstream side (new Español badge); FacZilla branding header preserved.
- Verified: all FacZilla customizations intact (`openai.py` language param, `opencc_postprocess.py`); all 257 `.py` files pass `py_compile`.
- Branch: `sync/upstream-main-20261222`, then `main` fast-forwarded to the merge commit.

### 2026-12-22 — CI fixes (commit 1983fc95)

- **build.yml** (fork's "Build and Test ChatBuddy"): was failing instantly with 0 jobs on every run since it was added (468f2e53, 2026-12-21). Root cause: the multi-line `python -c` script in the "Validate OpenCC module" step had code lines at column 0, which terminated the YAML block scalar early — GitHub could not parse the workflow file at all. Fixed by making the validation single-line; also slimmed the install to `OpenCC` only (the module imports nothing else from the server package — full dependency install + test suite already run in `test.yml`), switched to Python 3.10 (matches upstream `test.yml` and the requirements.txt recommendation), and pointed the tag-build job at the repo-root `Dockerfile` (`main/xiaozhi-server/` has no Dockerfile). Verified: `OpenCC OK: 測試` on the runner.
- **build-base-image.yml / docker-image.yml**: both logged into ghcr.io with `secrets.TOKEN`, which was never set (repo secret list was empty) — login failed on every run. Switched to the built-in `secrets.GITHUB_TOKEN`; both workflows already declare `permissions: packages: write`, so no manual secret is needed. Login step verified passing on run 50966619608.
- All four workflows now pass `actionlint` cleanly.
