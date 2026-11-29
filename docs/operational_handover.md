# ProcureAI — Operational Handover & Runbook

> **Portfolio Context Notice:** The organizational ownership matrix, support SLAs, and maintenance cadences below represent a **proposed operational handover model** demonstrating how ProcureAI would transition from initial build to ongoing business and technical ownership.

---

## 1. Solution Overview & Component Map

ProcureAI combines a hand-written Claude agent loop (`agent/`) with deterministic code verification, a pure-Python application services layer (`services/`), and an 8-workflow Streamlit interface (`app.py`). See [technical_implementation_plan.md](technical_implementation_plan.md) for the full architecture diagram and [monitoring_reliability_and_security.md](monitoring_reliability_and_security.md) for metric definitions and security boundaries.

| Component | Path | Responsibility | Data Boundary |
|---|---|---|---|
| Compliance Engine | `agent/loop.py`, `tools.py`, `prompts.py`, `config.py` | Streaming Claude loop, centralized settings/budgets, bounded retries, strict tool schemas | Read-only via `agent/db.py` |
| Read-Only DB Guard | `agent/db.py` | 4-layer read-only SQLite guard (path/symlink checks, `mode=ro`, `guard_sql`, timeout/row cap) | `data/procurement.db` or isolated `procurement.db` snapshots only |
| Deterministic Verifier | `agent/verify.py` | Independent recomputation of all 6 compliance policies & exact dollar amounts | Read-only SQLite + `data/contracts/terms.json` |
| Contract Extraction | `agent/extract_terms.py` | Offline structured-output parser (`C*.md` → `terms.json`) + 108-field accuracy eval | Offline maintenance CLI |
| Ingestion & Pre-Check | `services/ingestion.py` | CSV schema/FK validation, templates, read-only snapshot builder, offline deterministic pre-check | Writes isolated `0o444` snapshots under `state/` |
| Operational Storage | `services/storage.py` | Persistent runs, immutable `findings`, append-only `review_decisions`, sanitized `operational_events` | `state/procureai_ops.db` (local) or `state/sessions/<id>/ops.db` (public demo) |
| Metrics & Exposure | `services/metrics.py` | Execution-mode-separated telemetry and gross vs. conservative overlap-adjusted exposure estimate | Reads `OpsStore` + read-only `invoices.po_id` |
| Reporting & Security | `services/reports.py`, `services/security.py` | Executive Markdown reports, formula-safe CSVs, secret redaction, path/ID validation | App layer only |
| User & MCP Surfaces | `app.py`, `mcp_server.py` | 8-workflow Streamlit UI; local stdio MCP server for read-only tool access | UI calls `services/` + `agent/`; MCP is strictly read-only |

---

## 2. Proposed Ownership Model *(Simulated Organizational Responsibilities)*

| Role | Proposed Responsibilities |
|---|---|
| **Business Owner (Procurement Operations Lead)** | Owns compliance policy definitions, human review SLA (`pending` backlog triage), supplier dispute sign-off, and quarterly scope reviews. |
| **Technical / AI Operations Owner** | Maintains Python dependencies, `agent/config.py` budgets/models, `.env` credential hygiene (private mode), offline regression tests, evaluation benchmarks, and cloud deployment health. |
| **Security & Audit Reviewer** | Periodically reviews `.gitignore`, `pip-audit` vulnerability scans, `operational_events` error trends, and read-only boundary regression tests. |

---

## 3. Configuration & Operating Modes

All tunable settings live centrally in [agent/config.py](../agent/config.py) and are configurable via environment variables (or Streamlit Community Cloud Secrets):

| Variable | Default | Purpose |
|---|---|---|
| `PROCUREAI_PUBLIC_DEMO` | unset (off) | Set to `1` for public hosted demos: disables live API calls server-side and isolates each visitor into session-scoped temporary storage. |
| `AGENT_DISABLE_LIVE` | unset (off) | Secondary server-side kill switch disabling live Claude execution. |

**Safety-flag semantics (both flags above):** read from environment variables *and* Streamlit secrets. `1`, `true`, `yes`, `on` (any case, surrounding spaces ignored; TOML `true`; integer `1`) enable the flag. `0`, `false`, `no`, `off`, empty, or unset leave it off. **Any other value is treated as enabled (fail-safe).** If either source enables the flag, it is enabled—a permissive value elsewhere cannot override it. Private local live mode requires both flags off and a valid `ANTHROPIC_API_KEY`.
| `ANTHROPIC_API_KEY` | *(unset)* | Required **only** in private local/internal live mode; must NEVER be set in public hosted secrets or committed to Git. |
| `AGENT_MODEL` / `AGENT_EFFORT` | `claude-opus-5-5` / `medium` | Active Claude model and adaptive thinking effort. |
| `AGENT_MAX_TOOL_CALLS` / `AGENT_MAX_COST_USD` | `60` / `3.00` | Per-run tool-call limit (strict) and cost threshold (post-turn / pre-tool-call; in-flight + wrap-up turns may slightly exceed). |
| `AGENT_MAX_API_RETRIES` / `AGENT_API_TIMEOUT_S` | `2` / `90.0` | Bounded retry cap for transient errors (`429`/`5xx`/timeout/network) with SDK `max_retries=0`. |
| `PROCUREAI_MAX_UPLOAD_BYTES` / `ROWS` | `5 MB` / `10,000` | Upload safety bounds enforced in `services/ingestion.py`; `.streamlit/config.toml` sets `server.maxUploadSize = 5` (MB) so oversize files are refused before they are read. Change both together. |

---

## 4. Routine Operating Procedures & Health Checks

### Weekly / Pre-Release Health Check
1. **Run offline regression suite:** `.venv/bin/pytest -q` (verify 100% pass rate; zero API calls).
2. **Check dependency health & CVEs:** `.venv/bin/pip check` and `.venv/bin/pip-audit --format columns`.
3. **Review Operational Monitoring:** Inspect `Live Paid API Cost`, failed/incomplete run counts (`error`, `interrupted`, `budget_exhausted`), escalation rate, pending review backlog, and `Recent Sanitized Operational Events`.
4. **Verify baseline eval integrity:** `.venv/bin/python evals/run_eval.py --score results/demo_audit.json` (confirm `100%` precision/recall).

### Policy & Contract Update Procedure
1. Add or update contract Markdown files under `data/contracts/C*.md` and corresponding metadata in `data/contracts.csv` / `data/procurement.db`.
2. Re-extract structured terms into `data/contracts/terms.json`: `.venv/bin/python -m agent.extract_terms` (private live mode), then verify extraction accuracy (`--eval-only`).
3. If introducing a new compliance policy type, update `ISSUE_TYPES` and add a deterministic checker in `agent/verify.py`, add offline unit tests in `tests/test_verify.py`, update `services/ingestion.py` pre-check and `services/reports.py` labels, and rerun the full regression suite before deploying.

### Private Credential Rotation & Hygiene
- Store `ANTHROPIC_API_KEY` exclusively in local `.env` with `chmod 600 .env`.
- Rotate keys via the Anthropic Console, update `.env` locally, and verify `git status` never lists `.env`. Never paste keys into chat logs, issues, or Streamlit public secrets.

---

## 5. Incident Response, Troubleshooting & Recovery

| Incident | Detection Signal | Immediate Action | Escalation / Recovery |
|---|---|---|---|
| **API Auth Failure (401/403)** | `error_category="authentication"` in Monitoring (`0` retries) | Verify local `.env` key validity and Anthropic billing status. | Rotate key if compromised; verify `.env` not tracked in Git. |
| **API Rate Limit / Timeout (429/5xx)** | `rate_limit` or `timeout` in `operational_events` after 2 retries | Wait before retrying; inspect any preserved partial findings in Audit History. | Narrow audit scope (fewer policies/suppliers) or lower `AGENT_EFFORT` to `low`. |
| **Runaway Spend / Budget Exhausted** | `status="budget_exhausted"` or elevated `Live Paid API Cost` | Confirm `AGENT_MAX_TOOL_CALLS` and `AGENT_MAX_COST_USD` in `.env`; switch `AGENT_DISABLE_LIVE=1` if immediate halt needed. | Review trace tool counts; tighten scope before re-running. |
| **Corrupted Local `state/procureai_ops.db`** | Startup storage initialization error banner | Stop Streamlit, back up `state/procureai_ops.db`, remove corrupted file, and restart (demo runs auto-re-seed). | Inspect filesystem permissions; migrate to managed Postgres if multi-user persistence is later required. |
| **Suspected Prompt Injection in Upload** | `instruction-like patterns` warning on Data Ingestion | Confirm deterministic verification status on all findings; review evidence manually before action. | Preserve sample payload (redacted) as a new adversarial unit test in `tests/test_reliability_and_security.py`. |

---

## 6. Public Demo vs. Private Mode & Known Limitations

- **Public Demo (`PROCUREAI_PUBLIC_DEMO=1`):** Runs on Streamlit Community Cloud with **zero** Anthropic API key, session-isolated temporary SQLite under `state/sessions/<id>/`, ephemeral container storage (resets on container sleep/redeploy; auto-re-seeds historical demo runs), and no local stdio MCP exposure.
- **Private Local Mode:** Persists audit history, immutable findings, and human review decisions across restarts in `state/procureai_ops.db`, supports live Claude API audits/Q&A, and supports local MCP clients (`mcp_server.py`).
- **Known Limitations:** No enterprise SSO/RBAC; schema-anchored CSV ingestion requires existing supplier/contract IDs; `max_cost_usd` is a post-turn threshold; prompt-injection guards enforce tool/data/verification boundaries but cannot guarantee unaffected LLM prose quality on adversarial text.
- **Recommended Future Enhancements:** Managed Postgres for durable cloud persistence, enterprise SSO/RBAC for authenticated reviewer attribution, scheduled ERP export connectors (SAP Ariba/Coupa), PDF contract ingestion pipeline, and multi-model cost/quality comparisons (Opus vs. Sonnet vs. Haiku).
