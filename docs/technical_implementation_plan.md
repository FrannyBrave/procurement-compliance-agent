# ProcureAI — Phase 1 Technical Implementation Plan

This document translates the ProcureAI project brief and [Business Requirements & AI Feasibility Assessment](business_requirements_and_feasibility.md) into a concrete engineering plan that **extends** (never rebuilds) the existing repository on branch `feature/enterprise-procureai`. Detailed Phase 3 operational metrics, financial exposure deduplication, retry policies, and security controls are documented in [Operational Monitoring, Reliability & Security Architecture](monitoring_reliability_and_security.md).

---

## 1. Gap Analysis: Existing Baseline vs. Enterprise Brief

| Workstream | Already Built (Verified in Phase 0) | Gaps to Close | Priority |
|---|---|---|---|
| **A. Requirements & Feasibility** | `README.md` design rationale and guardrails overview | Formal business requirements, stakeholder profiles, feasibility & hybrid-AI rationale, acceptance criteria | **Essential** *(Completed in Phase 1)* |
| **B. Streamlit Application** | 4-tab UI (`Ask`, `Audit`, `Review queue`, `Evals`), offline demo replay, charts, CSV export of findings, draft email trigger | Executive Overview dashboard; validated CSV ingestion + templates + diagnostics; safe audit scope/policy selector; persistent audit history; persistent human review (reviewer ID, timestamp, notes) preserving immutable AI findings; downloadable business-ready reports; fix `use_container_width` deprecation warnings & 1280px metric/button truncation | **Essential** *(Phase 2)* |
| **C. Operational Monitoring & Reliability** | `RunResult` JSON files written to `runs/`; cost/token/duration/tool-call fields captured per run | Persistent operational SQLite store; business-facing Monitoring dashboard (real execution metrics, live vs. demo split, escalation rate, substantiated scope/SQL-row counts, error breakdown); secret redaction in logs; explicit handling for rate limits, API timeouts, DB errors, malformed input, interrupted runs | **Essential** *(Phase 3)* |
| **D. Business Impact & ROI Benchmark** | Ground truth (`data/answers/ground_truth.csv`), offline scorer (`evals/run_eval.py`) | Reproducible manual benchmark protocol (data package without answer-key leakage, policy checklist, timer procedure, recording template); post-manual AI comparison script; transparent ROI model distinguishing simulated exposure vs. realized savings | **Essential** *(Phase 4)* |
| **E. Testing & UAT** | 32 passing offline unit tests across 5 test files | New offline tests for validation, malformed files, ops storage, immutable findings, review ledger, metrics, reports, error/API-failure mocks, DB/answer-key isolation, demo/live separation, budget enforcement; developer UAT matrix + owner UAT checklist | **Essential** *(Phases 2–4)* |
| **F. Security & Governance** | 3-layer read-only SQLite guard, deterministic verifier, draft-only emails, answer-key isolation | Harden `.gitignore` (`.env.*`, `.streamlit/secrets.toml`, `state/`, `*.key`, `*.pem`); secret-redacting logger; untrusted input/prompt-injection guardrails & governance doc; explicit `pydantic` & runtime reproducibility review | **Essential** *(Phase 3 & 6)* |
| **G. Deployment** | `AGENT_DISABLE_LIVE` flag in `agent/config.py`, `results/demo_*.json` | `.streamlit/config.toml`, deployment compatibility review, public demo cost-protection guard, reproducible hosting setup, live hosted demo verification | **Essential** *(Phase 5)* |
| **H. User Enablement & Handover** | Quick run commands in `README.md` and `CLAUDE.md` | Quick-start & user guide, troubleshooting, human review SOP, FAQ, training outline, proposed 30-day adoption plan, operational ownership & incident runbook | **Essential** *(Phase 6)* |
| **I. Portfolio Presentation** | Existing `README.md` with baseline eval results | Rebrand to **ProcureAI**, fresh screenshots, verified deployment link, benchmark/ROI summary, concise recruiter/interviewer navigation | **Essential** *(Phase 7)* |

---

## 2. Proposed Application Architecture

ProcureAI preserves `agent/` as the core, strictly read-only compliance engine and adds a lightweight, pure-Python `services/` layer (no new external frameworks or databases) to manage operational persistence, validated ingestion, metrics, reporting, and security hygiene.

```mermaid
flowchart TB
    subgraph UI["Streamlit Application (app.py)"]
        T0[Overview Dashboard]
        T1[Data Ingestion]
        T2[Ask & Scoped Audit]
        T3[Review Queue]
        T4[Operational Monitoring]
        T5[Evals]
    end

    subgraph SVC["Application Services (services/)"]
        ING[ingestion.py<br/>Schema + FK Validation<br/>Templates & Snapshots]
        STO[storage.py<br/>Ops SQLite Persistence<br/>Immutable Findings + Review Ledger]
        MET[metrics.py<br/>Operational KPIs]
        RPT[reports.py<br/>Executive MD & CSV Reports]
        SEC[security.py<br/>Log Redaction & Live Gate]
    end

    subgraph CORE["Existing Compliance Engine (agent/ — Read-Only)"]
        LP[loop.py<br/>Claude Loop + Budgets + Error Handling]
        TL[tools.py<br/>7 Strict Tools]
        VF[verify.py<br/>Deterministic Code Verifier]
        DB[db.py<br/>3-Layer Read-Only SQLite Guard]
    end

    subgraph DATA["Isolated Data Boundaries"]
        RO1[(data/procurement.db<br/>Baseline Read-Only)]
        RO2[(state/uploads/&lt;id&gt;/procurement.db<br/>Validated Snapshot Read-Only)]
        DOC[data/contracts/*.md + terms.json]
        OPS[(state/procureai_ops.db<br/>Writable App State ONLY)]
        ANS[data/answers/<br/>Evals & Tests ONLY]
    end

    UI --> SVC
    UI --> LP
    LP --> TL --> DB
    TL --> VF --> DB
    TL --> DOC
    VF --> DOC
    DB -.->|mode=ro| RO1
    DB -.->|mode=ro| RO2
    ING -->|Build isolated RO snapshot| RO2
    STO <-->|Read/Write| OPS
    MET --> STO
    RPT --> STO
    T5 -->|Offline Scoring Only| ANS
```

### Architectural Invariants (Preserved from `CLAUDE.md`)
1. **Strict DB boundary:** `agent/db.py` never knows about `state/procureai_ops.db` or `data/answers/`. Any uploaded dataset snapshot is opened exclusively via `sqlite3.connect(f"file:{path}?mode=ro", uri=True)` + `PRAGMA query_only = ON` + `guard_sql()`.
2. **Minimal, backward-compatible `agent/` changes:**
   - `agent/config.py`: add `STATE_DIR`, `OPS_DB_PATH`, `UPLOADS_DIR`, and optional `LIVE_PASSCODE` / public-demo settings in one centralized file.
   - `agent/db.py` & `agent/verify.py`: add optional `db_path: Path | None = None` parameter (defaulting to `config.DB_PATH`) so all 32 existing tests and `mcp_server.py` work unchanged.
   - `agent/tools.py`: allow `RunState` to hold optional `db_path` and `allowed_issue_types`.
   - `agent/loop.py`: add explicit handling for `RateLimitError`, `APITimeoutError`, `KeyboardInterrupt` (`interrupted`), error sanitization, and optional `audit_scope` / `dataset_id` metadata on `RunResult`.
   - `agent/prompts.py`: keep `SYSTEM_PROMPT` stable (preserving Anthropic prompt caching) and inject scoped policy/filter instructions only in the user task message (`audit_task(scope=...)`).

---

## 3. Proposed Data Ingestion Strategy

### 3.1 Relational Dependency Analysis
Inspecting `data/*.csv` and `agent/verify.py` confirms:
- `purchase_orders` depends on `suppliers` (`supplier_id`) and optionally `contracts` (`contract_id`), and `price_above_contract` depends on `data/contracts/terms.json` (`item_code` → `unit_price`).
- `invoices` depends on `purchase_orders` (`po_id`) and `suppliers` (`supplier_id`).
- `credits` depends on `suppliers` (`supplier_id`) and `contracts` (`contract_id`) for `missed_rebate`.

Because of these dependencies, **arbitrary standalone CSVs cannot support all six policies accurately.**

### 3.2 Schema-Compatible Layered Ingestion Design (`services/ingestion.py`)
1. **Supported Input Mode:** Users can upload validated transactional CSVs anchored to the existing supplier & contract catalog (`suppliers` `S01`–`S15`, `contracts` `C01`–`C10`, `terms.json`):
   - **Full Transactional Batch:** `purchase_orders.csv` + `invoices.csv` + optional `credits.csv`.
   - **Purchase Orders Only:** `purchase_orders.csv` (enables PO-level checks: `price_above_contract`, `off_contract`, `expired_contract`; explicitly flags invoice & rebate checks as unavailable).
   - **Invoices Only (against baseline POs):** `invoices.csv` referencing existing baseline `po_id`s (enables `invoice_po_mismatch` and `duplicate_invoice`; explicitly flags PO/rebate checks as using baseline/excluded).
2. **Validation Rules (fail-fast with row-level error reporting):**
   - File integrity: valid UTF-8 CSV, non-empty, size cap (e.g., 5 MB / 10,000 rows), formula-injection warning/sanitization check on display.
   - Required columns: exact header verification per table with clear missing/extra column messages.
   - Type & domain checks: non-empty IDs, valid ISO dates (`YYYY-MM-DD`), positive integer `quantity`, positive numeric `unit_price` and `amount`, arithmetic consistency `abs(amount - quantity * unit_price) <= max(0.05, 0.01 * amount)`, duplicate primary key detection (`po_id`, `invoice_id`, `credit_id`).
   - Referential integrity: `supplier_id` must exist in `suppliers`; non-empty `contract_id` must exist in `contracts`; `invoices.po_id` must exist in the batch's `purchase_orders` (or baseline POs in Invoices-Only mode).
3. **Downloadable Templates & Sample Files:**
   - Blank schema-compliant CSV templates (`purchase_orders_template.csv`, `invoices_template.csv`, `credits_template.csv`) + a small synthetic sample batch (generated deterministically without referencing `data/answers/`) downloadable directly from the UI.
4. **Isolated Snapshot Execution:**
   - Validated uploads compile into `state/uploads/<dataset_id>/procurement.db` (copying baseline `suppliers` and `contracts`, loading validated uploaded tables) and register in `procureai_ops.db`. Baseline `data/procurement.db` is never modified.
   - **Offline Deterministic Policy Pre-Check (Essential Phase 2 deliverable):** Users in offline/public demo mode can run deterministic policy pre-checks over a validated uploaded batch using `agent/verify.py` primitives (clearly tagged `execution_mode = "deterministic_precheck"` and never labeled as live AI), so public demo users get full end-to-end validation, pre-check findings, human review, and report downloads without an API key.
5. **Documented Limitation:** Uploading new legal contracts (`.md`/`.pdf`) with custom pricing/rebate clauses requires LLM contract extraction and is explicitly out of scope for CSV ingestion. Schema validation ensures structural and referential compatibility with `agent/verify.py`, not guaranteed perfection in compliance detection.

---

## 4. Proposed Operational Storage Strategy (`services/storage.py`)

Writable application state is strictly isolated from the read-only procurement dataset:
- **Local / Private Mode:** Persistent SQLite at **`state/procureai_ops.db`** (gitignored under `state/`), using Python's built-in `sqlite3` with `WAL` mode and foreign keys enabled.
- **Public Demonstration Mode (`PROCUREAI_PUBLIC_DEMO=1`):** Session-scoped temporary SQLite and upload snapshot directories under `state/sessions/<session_id>/` so concurrent public visitors cannot see or modify one another's uploaded datasets, review decisions, or operational logs (with automatic cleanup of stale sessions).

### 4.1 Schema Design

| Table | Purpose | Key Integrity Guarantee |
|---|---|---|
| `audit_runs` | Persistent history of all runs (`live`, `historical_demo`, `deterministic_scan`) | Tracks `run_id`, timestamps, `execution_mode`, `mode`, `dataset_id`, `audit_scope_json`, `status`, `model`, `effort`, `duration_s`, `scope_records_count`, `sql_rows_returned`, `evaluated_records_count`, `evaluated_records_note`, `findings_count`, `verified_exposure_usd`, `escalated_count`, `escalation_rate`, `tool_calls`, `turns`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cost_usd`, sanitized `error_message`, `final_text`, `trace_json`, `drafts_json`. |
| `findings` | Immutable snapshot of AI findings + deterministic verifier outputs | `PRIMARY KEY (run_id, finding_id)`. Written once when a run is stored; **never updated by human review**. |
| `review_decisions` | Append-only audit trail of human reviewer decisions | `decision_id` PK, `(run_id, finding_id)` FK, `reviewer_id`, `decision` (`approved` \| `rejected` \| `pending`), `notes`, `decided_at` (UTC). Current status = latest row (or `findings.initial_review_status`). |
| `ingested_datasets` | Metadata for validated uploaded CSV batches | Tracks `dataset_id`, `label`, `created_at`, `files_json`, `row_counts_json`, `supported_policies_json`, `db_path`. |
| `operational_events` | Structured incident, validation, and runtime error log | Sanitized via `services/security.py` before insert; never stores secrets or raw credentials. |

### 4.2 Seeding Historical Demo Data & Metric Honesty
- On first startup (if `audit_runs` has no `historical_demo` entries), `storage.py` idempotently imports `results/demo_audit.json` and `results/demo_ask.json` tagged `execution_mode = "historical_demo"`, so demo mode immediately works with persistent review decisions and monitoring history while visually separated from `live` runs.
- **Transactions Evaluated Substantiation:**
  - `scope_records_count`: exact count of PO + invoice + credit rows within the selected dataset/scope.
  - `evaluated_records_count`: exact count of rows programmatically evaluated for `deterministic_scan`; for LLM SQL-agent runs, recorded as `NULL` with `sql_rows_returned` (exact sum of `row_count` across `run_sql` trace events) and an explicit label so source dataset size is never falsely claimed as agent-inspected row count.
- **No Live Precision/Recall Fabrication:** Monitoring displays operational execution KPIs only; precision/recall/F1 remain exclusively in the labeled `Evals` tab.

---

## 5. Preliminary Hosting Compatibility Assessment

| Criterion | Streamlit Community Cloud *(Recommended)* | Render (Free / Starter) | Hugging Face Spaces (Free CPU) |
|---|---|---|---|
| **Cost** | **\$0** | \$0 (free, sleeps) / \$7+/mo (persistent disk) | \$0 |
| **Python & Deps** | Supports Python 3.11–3.13/3.14 via app settings; installs `requirements.txt` natively | Custom Dockerfile supports exact `3.14.8` | Streamlit SDK or Dockerfile (`3.14.8`) |
| **SQLite Persistence** | Ephemeral across container restarts/sleep *(must document; auto-re-seeds demo runs)* | Ephemeral on free tier; persistent disk requires paid tier | Ephemeral on free tier |
| **MCP Server (`mcp_server.py`)** | Local stdio only — not exposed via web host *(documented)* | Local stdio only | Local stdio only |
| **Secrets Management** | Built-in encrypted Secrets UI (`st.secrets` / env) | Built-in env vars | Built-in Space Secrets |
| **Public API Cost Safety** | Deploy with `AGENT_DISABLE_LIVE=1` → **\$0 API risk** | Same | Same |
| **Setup Simplicity** | Simplest (direct GitHub branch connect) | Moderate (Dockerfile + service config) | Moderate (mirror repo to HF) |

**Selected Deployment Strategy:**
1. Primary hosted demonstration: **Streamlit Community Cloud** running in secure offline demo mode (`AGENT_DISABLE_LIVE=1`), supporting full demo replay, validated CSV upload + deterministic pre-check, persistent-within-session human review, operational monitoring, and report downloads with **zero public API cost risk**.
2. Add `.streamlit/config.toml` (clean theme, `gatherUsageStats = false`, headless-friendly settings), explicit `pydantic>=2.0` in `requirements.txt` (only if confirmed clean during Phase 3), and a clear deployment guide documenting ephemeral SQLite storage and local-only MCP stdio usage.

---

## 6. Prioritized Implementation Plan & Phase Acceptance Criteria

| Phase | Scope (Essential vs. Desirable) | Acceptance Criteria |
|---|---|---|
| **Phase 1 (Current)** | Gap analysis, technical plan, Business Requirements & Feasibility doc | Both docs committed/ready on `feature/enterprise-procureai`; clear sign-off before Phase 2 coding |
| **Phase 2: Application Engineering** | **Essential:** `services/storage.py`, `services/ingestion.py`, `services/reports.py`, `services/security.py`; minimal `agent/db.py`/`verify.py`/`tools.py` `db_path` + scope support; enhanced `app.py` (Overview, Data Ingestion + templates + offline deterministic pre-check, Ask & Scoped Audit, persistent Audit History & Review Queue with reviewer ID/timestamp/notes, MD/CSV report downloads, live/precheck/demo badges, public demo session isolation, fix deprecation warnings & 1280px layout). | All 32 baseline tests pass + new Phase 2 unit tests pass; Streamlit app verified in browser across all views with zero exceptions and zero `use_container_width` warnings; original AI findings proven immutable after review actions |
| **Phase 3: Monitoring, Reliability & Security** | **Essential:** `services/metrics.py`, `services/security.py`; Operational Monitoring tab with substantiated metrics & live/demo filter; `agent/loop.py` rate-limit/timeout/interrupt handling + error redaction; harden `.gitignore`; dependency reproducibility review. | All unit/error-mock/security tests pass; simulated API failure/rate-limit/malformed input logged cleanly with secrets redacted; monitoring dashboard verified in browser |
| **Phase 4: Testing & Business Impact** | **Essential:** Full regression suite + expanded automated test coverage (all 14 required test areas in Workstream E); Developer UAT plan & execution report + Owner UAT checklist; reproducible Manual Benchmark Protocol (hidden answer key, clean subset/data package, policy guide, timer & template); ROI model framework ready for actual manual results. | 100% offline test pass rate; Developer UAT completed with defects logged/resolved; Manual Benchmark Protocol validated leak-free and delivered for owner execution |
| **Phase 5: Deployment** | **Essential:** `.streamlit/config.toml`, public demo safety guard (`AGENT_DISABLE_LIVE=1`), deployment guide (`docs/deployment.md`), verify live hosted demo URL (or document blocker if user auth needed). | Reproducible deployment config verified; public demo cannot trigger paid Anthropic API calls; health check passes |
| **Phase 6: User Enablement & Handover** | **Essential:** Concise `docs/user_guide_and_enablement.md` (quick-start, user guide, troubleshooting, review SOP, FAQ, training outline, proposed 30-day adoption plan) and `docs/security_and_operations_handover.md` (security governance, ownership, maintenance, policy updates, incident/escalation runbook). | All Workstream F & H checklist items covered without duplication; simulated plans clearly labeled |
| **Phase 7: Portfolio Finalization** | **Essential:** Update `README.md` to **ProcureAI**, capture fresh screenshots, verify every metric/claim against actual artifacts, prepare demo script & Final Completion Report. | Every README claim traceable to verified artifacts; clean git history on `feature/enterprise-procureai`; ready for owner review/merge approval |

---

## 7. Significant Technical Trade-Offs

1. **Pure SQLite (`state/procureai_ops.db`) vs. External Database (Postgres/Supabase):**
   - *Choice:* Local SQLite with WAL mode.
   - *Trade-off:* Zero infrastructure cost, zero new dependencies, instant local portability, and full testability offline; however, free cloud containers (Streamlit Community Cloud) reset ephemeral filesystems on sleep/redeploy. Mitigated by auto-seeding demo runs on startup and explicitly documenting the storage limitation.
2. **Schema-Anchored Transactional CSV Ingestion vs. Arbitrary Schema Mapping / New Contract PDF Upload:**
   - *Choice:* Validate `purchase_orders.csv`, `invoices.csv`, and `credits.csv` against existing `suppliers` and `contracts`/`terms.json` into isolated read-only SQLite snapshots.
   - *Trade-off:* Ensures structural and referential compatibility with `agent/verify.py`'s deterministic checks without fabricating unverified rules (while recognizing schema validation does not guarantee perfect compliance detection on arbitrary real-world edge cases); new legal contract ingestion remains a documented future enhancement.
3. **Scoped Policy Prompting + Verifier Enforcement vs. Rewriting `SYSTEM_PROMPT` Dynamically:**
   - *Choice:* Keep `SYSTEM_PROMPT` static and pass selected policies/filters in the user task prompt, while enforcing scope in `record_finding` / reporting.
   - *Trade-off:* Preserves Anthropic ephemeral prompt cache hits across runs and keeps `agent/` changes minimal.
4. **Substantiated Scope & SQL-Row Metrics vs. Claiming "All Rows Evaluated" for LLM Runs:**
   - *Choice:* Report `Records in audit scope` and `SQL rows returned` separately for agent runs, and exact `Evaluated records` only for deterministic scans.
   - *Trade-off:* Slightly more nuanced KPI wording, but avoids overstating what an SQL-aggregating LLM actually inspected.
5. **Public Hosted Demo Locked to Offline Mode (`AGENT_DISABLE_LIVE=1`) vs. Live Public API:**
   - *Choice:* Lock public deployment to offline demo replay + validated CSV ingestion + deterministic scan + persistent-in-session review & reporting.
   - *Trade-off:* Public visitors cannot run live Claude queries without cloning locally with their own key, but eliminates uncontrolled API spend risk completely.
