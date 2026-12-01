# ProcureAI — Enterprise AI Procurement & Compliance Automation System

**An end-to-end AI procurement compliance platform combining Claude reasoning with deterministic financial verification, validated CSV ingestion, immutable audit records, human-in-the-loop review, and operational observability.**

## Quick product preview

![Executive compliance dashboard with synthetic procurement data.](docs/screenshots/01_overview_dashboard.png)

*Executive compliance dashboard with synthetic procurement data.*

### Architecture at a glance

```mermaid
flowchart LR
    U["Procurement analyst"] --> UI["Streamlit app"]
    UI --> D["Validated CSVs and read-only SQLite"]
    UI --> A["Audit engine: Claude agent or offline checks"]
    D --> A
    A --> V["Deterministic policy and financial verification"]
    V --> R["Human review and audit reports"]
    R --> O["Session-isolated operational records"]
```

*Public demo: historical AI replay and deterministic checks; live Claude requires private configuration.*


[![Live Demo](https://img.shields.io/badge/Live_Demo-Streamlit_Community_Cloud-1B4F72?style=for-the-badge)](https://procureai-compliance-demo.streamlit.app/)
[![Tests](https://img.shields.io/badge/Offline_Tests-124_Passing-1E5631?style=for-the-badge)](tests/)
[![Dependencies](https://img.shields.io/badge/pip--audit-0_Known_CVEs-1E5631?style=for-the-badge)](docs/dependency_security_assessment.md)

> **Live Public Demonstration:** **[https://procureai-compliance-demo.streamlit.app/](https://procureai-compliance-demo.streamlit.app/)**  
> Runs in server-enforced **Public Demonstration Mode** (`PROCUREAI_PUBLIC_DEMO=1`, \$0 API risk, session-isolated temporary storage). Visitors can load synthetic sample data, upload and validate custom CSVs, run offline deterministic policy pre-checks, inspect historical AI audit replay, record review decisions, explore operational monitoring, and export Markdown/CSV reports.
>
> **Portfolio Context:** ProcureAI is an independently engineered, deployed AI portfolio solution built entirely on synthetic procurement data for a fictional mid-market manufacturer (*Granite Ridge Manufacturing, Inc.*). It demonstrates the full AI implementation lifecycle—from business requirements and feasibility analysis through architecture, testing, live evaluation, deployment, monitoring, user enablement, and operational handover—and is not an actual enterprise client engagement. *(Evolved from [spend-classifier](https://github.com/FrannyBrave/spend-classifier) and an initial Claude agent prototype.)*

---

## Key Verified Achievements

| Area | Verified Evidence |
|---|---|
| **Historical AI Audit Eval** *(457-row baseline, 3 runs)* | **100% precision, 100% recall, 1.00 F1** (`26/26` planted issues, `$74,037.25` verified simulated exposure, `0` false positives), mean **\$0.44** and **117.3s** per audit · **10/10** Q&A · **100%** contract extraction (`108/108` fields) |
| **Fresh Live AI Audit Eval** *(63-row author-constructed synthetic dataset, answer key withheld from the agent, 1 run)* | **100% precision, 100% recall, 1.00 F1** (`10/10` planted issues, `$23,936.00` verified simulated exposure, `0` false positives / `0` false negatives), **64.0s**, **\$0.2384**, `22` tool calls |
| **Automated & User Testing** | **124/124** offline automated tests passing · **17/17** developer UAT scenarios passing · **7/7** portfolio-owner UAT workflows passing · **8/8** hosted application workflows verified |
| **Security & Dependency Hygiene** | **4-layer** read-only agent DB boundary · server-side live API blocking · public visitor session isolation · adversarial prompt-injection containment tests · **0 known CVEs** across `78` scanned packages (`pip-audit`) |

---

## Table of Contents

- [Business Problem & Target Users](#business-problem--target-users)
- [Application Capabilities & Eight Business Workflows](#application-capabilities--eight-business-workflows)
- [Application Screenshots](#application-screenshots)
- [System Architecture & Technology Stack](#system-architecture--technology-stack)
- [Hybrid AI & Deterministic Verification](#hybrid-ai--deterministic-verification)
- [Data Ingestion, Operational Storage & Human Oversight](#data-ingestion-operational-storage--human-oversight)
- [Operational Monitoring, Security & Reliability](#operational-monitoring-security--reliability)
- [Evaluation Results (Historical vs. Fresh Live)](#evaluation-results-historical-vs-fresh-live)
- [Testing, UAT & Business Impact Assessment](#testing-uat--business-impact-assessment)
- [Lifecycle Delivery: Enablement, Adoption & Handover](#lifecycle-delivery-enablement-adoption--handover)
- [Local Setup, Modes & MCP Integration](#local-setup-modes--mcp-integration)
- [Known Limitations](#known-limitations)
- [Supporting Documentation](#supporting-documentation)

---

## Business Problem & Target Users

Mid-market procurement teams negotiate fixed unit prices, exclusivity terms, and quarterly volume rebates across supplier contracts, yet compliance leakage routinely occurs across six failure modes:

1. **Price above contract (`price_above_contract`)** — POs priced above contracted item rates without a signed amendment.
2. **Off-contract / maverick spend (`off_contract`)** — Purchases from non-contracted suppliers in categories covered by an active agreement.
3. **Expired contract purchasing (`expired_contract`)** — POs issued against expired contracts lacking auto-renewal.
4. **Invoice-to-PO mismatch (`invoice_po_mismatch`)** — Supplier invoices exceeding PO quantity or unit price.
5. **Duplicate invoice (`duplicate_invoice`)** — Multiple invoices submitted for the same PO, supplier, and dollar amount.
6. **Missed volume rebate (`missed_rebate`)** — Quarterly spend exceeding contractual thresholds with past-due credits uncollected.

Cross-checking hundreds of POs, invoices, and credits against heterogeneous prose and table contracts is slow manually, so audits happen infrequently. ProcureAI is designed for four simulated mid-market personas: **Procurement Compliance Analysts / Category Managers**, **Accounts Payable Leads**, **Procurement Directors / Finance Controllers**, and **AI / Platform Operations Owners**.

---

## Application Capabilities & Eight Business Workflows

ProcureAI organizes compliance operations into eight sidebar workflows in [app.py](app.py):

| Workflow | Business Capability |
|---|---|
| **1. Overview Dashboard** | Executive KPIs (verified exposure, findings, pending reviews, recorded runs), policy & supplier charts, recent runs, and explicit execution-mode badges. |
| **2. Data Ingestion** | Downloadable CSV templates, one-click synthetic sample batch, schema/type/arithmetic/FK validation, isolated read-only SQLite snapshot creation, and explicit policy-compatibility gating. |
| **3. Compliance Audit** | Safe policy/supplier/date scope selection, **Offline Deterministic Policy Pre-Check** (always available, `$0.00`), **Live Claude AI Audit** (private live mode only), historical AI replay, charts, traces, and Markdown/CSV report downloads. |
| **4. Ask (Spend Q&A)** | Natural-language spend and contract Q&A backed by SQL evidence, record IDs, and expandable tool traces (historical demo replay in public mode; live Claude Q&A in private mode). |
| **5. Human Review Queue** | Escalation queue for unverified or low-confidence (`< 0.80`) findings, self-declared reviewer attribution, Approve/Reject/Pending decisions with notes, immutable original AI/verifier records, append-only decision audit trail, and draft-only supplier dispute emails (live mode). |
| **6. Audit History** | Persistent history of all runs filterable by execution mode (`Live Claude AI`, `Offline Deterministic Pre-Check`, `Historical AI Demo Replay`), with full inspection and report re-export. |
| **7. Operational Monitoring** | Centralized execution telemetry (`services/metrics.py`): run counts, success/failure/incomplete rates, duration, tokens, tool calls, review backlog, error categories, and strict separation of paid live API cost vs. historical demo replay cost. |
| **8. Evaluations** | Historical ground-truth benchmark results (precision, recall, F1, Q&A accuracy, contract extraction accuracy), strictly isolated from uploaded datasets and live operational metrics. |

---

## Application Screenshots

### Executive Overview & Compliance Audit
| Executive Compliance Overview | Compliance Audit (Offline Deterministic Pre-Check) |
|---|---|
| ![Executive Compliance Overview](docs/screenshots/01_overview_dashboard.png) | ![Compliance Audit Results](docs/screenshots/03_compliance_audit.png) |
| *Displays verified exposure (`$74,037.25`), review backlog, policy/supplier charts, and explicit `Public Demo` + `Historical AI Demo Replay` mode indicators.* | *Demonstrates schema-gated offline deterministic pre-checks (`5` verified findings, `$20,438.10`, `$0.00` API cost) alongside Markdown and formula-safe CSV exports.* |

### Human Review Queue & Operational Monitoring
| Human Review Queue (Immutable Findings + Audit Trail) | Operational Monitoring Dashboard |
|---|---|
| ![Human Review Queue](docs/screenshots/04_human_review_queue.png) | ![Operational Monitoring Dashboard](docs/screenshots/05_operational_monitoring.png) |
| *Preserves immutable original AI/verifier results side-by-side with an append-only human decision ledger (`reviewer_id`, UTC timestamp, notes).* | *Separates paid live API cost (`$0.00`) from historical demo replay (`$0.71`), breaks out metrics by execution mode without misleading blended averages, and charts run trends.* |

<details>
<summary><strong>View Additional Screenshots — Data Ingestion & Labeled Evaluations</strong></summary>

| Validated Procurement Data Ingestion | Labeled Ground-Truth Evaluations |
|---|---|
| ![Data Ingestion](docs/screenshots/02_data_ingestion.png) | ![Evaluations](docs/screenshots/06_evaluations.png) |
| *Isolated read-only snapshot summary (`8` POs, `9` invoices, `1` credit), supported policy gating, and one-click offline pre-check.* | *Historical labeled evaluation metrics (`100% / 100%` precision/recall across 3 runs, `10/10` Q&A, `100%` across 108 extracted contract fields).* |

</details>

---

## System Architecture & Technology Stack

```mermaid
flowchart TB
    subgraph UI["Streamlit Application (app.py — 8 Workflows)"]
        V1[Overview · Data Ingestion · Audit · Ask]
        V2[Human Review · History · Monitoring · Evals]
    end

    subgraph SVC["Application Services Layer (services/)"]
        ING[ingestion.py<br/>CSV Validation, Templates<br/>Snapshots & Pre-Checks]
        STO[storage.py<br/>Ops SQLite Store<br/>Session Isolation]
        MET[metrics.py<br/>Mode-Separated Telemetry<br/>Exposure Overlap Estimate]
        RPT[reports.py & security.py<br/>MD/CSV Reports, Sanitization<br/>Log Redaction & Live Gate]
    end

    subgraph CORE["Compliance Engine (agent/ — Strictly Read-Only)"]
        LP[loop.py<br/>Claude Loop, Budgets<br/>Bounded Retries]
        TL[tools.py<br/>7 Strict-Mode Tools]
        VF[verify.py<br/>Deterministic Code Verifier]
        DB[db.py<br/>4-Layer Read-Only SQL Guard]
    end

    subgraph DATA["Isolated Data Boundaries"]
        RO1[(data/procurement.db<br/>Baseline Read-Only)]
        RO2[(state/.../procurement.db<br/>Validated Snapshot RO)]
        DOC[data/contracts/*.md<br/>+ terms.json]
        OPS[(state/procureai_ops.db<br/>or session temp ops.db)]
        ANS[data/answers/<br/>Scoring & Tests ONLY]
    end

    UI --> SVC
    UI --> LP
    LP --> TL --> DB
    TL --> VF --> DB
    TL --> DOC
    VF --> DOC
    DB -.->|mode=ro| RO1
    DB -.->|mode=ro| RO2
    ING -->|Build 0o444 snapshot| RO2
    STO <-->|App Read/Write Only| OPS
    MET --> STO
    RPT --> STO
    V2 -.->|Offline Evals Only| ANS
```

- **AI & Orchestration:** Anthropic Python SDK (`anthropic>=2.12,<3`), `claude-opus-5-5` (adaptive thinking, ephemeral prompt caching, strict tool schemas, structured outputs via `pydantic>=2.10,<3`, server-side refusal fallback), hand-written loop with zero orchestration framework bloat.
- **Application & Data:** Python (`3.14.8` verified locally; running cleanly on Streamlit Community Cloud default runtime), SQLite, Streamlit (`>=1.67`), Pandas (`>=3.1`), `python-dotenv`, MCP SDK (`mcp>=2.3,<3`, local stdio server), `pytest>=9.2`.

---

## Hybrid AI & Deterministic Verification

ProcureAI separates **investigative reasoning** from **financial calculation**:

1. **Unstructured interpretation & investigative planning (Claude):** Contracts mix pricing tables and free-text prose (`data/contracts/C01.md`–`C10.md`). Structured-output extraction (`agent/extract_terms.py`) achieved **100% accuracy across 108 fields**. During audits, Claude plans SQL queries, distinguishes compliant traps (not-yet-due Q3 rebates, uncontracted Professional Services spend), surfaces commercial ambiguities (such as PO-date vs. invoice-date rebate qualification), and drafts buyer briefs.
2. **Exact financial & existence verification (deterministic Python in `agent/verify.py`):** Every `record_finding` call immediately re-checks record existence, policy conditions, and exact dollar math against SQLite and `terms.json`. Discrepancies (`amount_mismatch`, `not_supported`) return to the agent for self-correction; unverified or `< 0.80` confidence findings automatically route to the Human Review Queue.

---

## Data Ingestion, Operational Storage & Human Oversight

- **Schema-Anchored CSV Ingestion (`services/ingestion.py`):** Because all six policies depend on relational links across `suppliers`, `contracts`, `terms.json`, `purchase_orders`, `invoices`, and `credits`, uploaded CSVs are validated for UTF-8 encoding, size/row limits (`5 MB` / `10,000` rows), required columns, ISO dates, numeric bounds, arithmetic consistency (`amount ≈ qty × unit_price`), unique PKs, and foreign keys against baseline suppliers (`S01`–`S15`) and contracts (`C01`–`C10`). Validated uploads compile into isolated read-only SQLite snapshots (`chmod 0o444`) with explicit policy gating (6 policies for full batches, 5 without credits, 3 for PO-only, 2 for invoices-only).
- **Separated Writable Operational Storage (`services/storage.py`):** Application state lives outside `data/procurement.db`—in `state/procureai_ops.db` locally, or in session-isolated temporary directories (`state/sessions/<session_id>/`) under `PROCUREAI_PUBLIC_DEMO=1` so concurrent public visitors cannot see or alter one another's uploads, reviews, or runs.
- **Immutable Findings & Append-Only Review Ledger:** Original AI findings and deterministic verification results are written once to `findings` and never mutated. Human reviewers record `approved`, `rejected`, or `pending` decisions with self-declared reviewer identifiers, UTC timestamps, and notes in an append-only `review_decisions` ledger, exported cleanly into Markdown reports and formula-safe CSVs.

---

## Operational Monitoring, Security & Reliability

- **Operational Observability (`services/metrics.py`):** Tracks actual execution records across three strictly separated modes (`live`, `deterministic_precheck`, `historical_demo`). Paid live API cost never includes historical replay spend; heterogeneous modes are never blended into misleading duration/cost averages; precision/recall never appear as live operational metrics where ground truth is absent.
- **Financial Exposure Integrity (`analyze_exposure`):** Preserves every individual finding's verified amount and reports **Gross Verified Exposure** alongside a **conservative overlap-adjusted estimate**. Findings that share any PO, parent `po_id` (for invoices), or rebate key—directly or through a chain of shared records, including supersets and partial overlaps—form one overlap group counted at its largest single finding. This is labelled an *estimate*, not exact deduplication: it can understate exposure when findings in a group carry independent impacts (the true figure lies between the estimate and gross). Detected exposure is always distinguished from realized cash recovery.
- **Security & Reliability Controls:**
  - **4-layer agent DB guard (`agent/db.py`):** Blocks symlinks, `procureai_ops.db`/`ops.db`, `data/answers/`, non-`procurement.db` filenames, and cross-session snapshots outside `authorized_db_dir`, plus `mode=ro`, `PRAGMA query_only = ON`, `guard_sql()`, 5s timeout, and 200-row cap.
  - **Server-side live API guard (fail-safe):** `agent/config.py` reads `PROCUREAI_PUBLIC_DEMO` and `AGENT_DISABLE_LIVE` from env vars **and** `st.secrets`; `1/true/yes/on` (any case, TOML booleans included) enable them, `0/false/no/off`/unset leave them off, and any unrecognized value is treated as **enabled**. A restrictive value in either source cannot be overridden by a permissive value in the other. `agent/loop.py` raises `PermissionError` before any client is created when either flag is on or no valid API key is set—UI state cannot override it.
  - **Programmatic finding scope & attribution:** `record_finding` enforces the selected policies, suppliers, and date range against authoritative record data (PO date for PO policies, invoice date for invoice policies, quarter overlap for rebates), and the verifier marks a finding `not_supported` when its `supplier_id` is unknown or does not match the cited records. Read-only SQL queries themselves are not scope-filtered; only recorded findings are.
  - **Bounded retries & budgets:** Retries only transient `429`/`5xx`/timeout/network errors up to `MAX_API_RETRIES = 2` (with SDK `max_retries = 0` so retries never multiply), skips retries on `401`/`403` or budget exhaustion, and preserves partial verified findings on failure or interruption.
  - **Export & log hygiene:** Secret redaction in logs/errors, CSV formula neutralization (`=`, `+`, `-`, `@`), HTML/pipe escaping in Markdown reports, and untrusted-text prompt-injection advisories.

---

## Evaluation Results (Historical vs. Fresh Live)

> *Note: Datasets differ in size (`457` vs. `63` records), so execution durations are **not** compared as a speed improvement. High accuracy on synthetic datasets establishes a regression baseline, not a guarantee of universal accuracy on noisier enterprise ERP data. Evaluation answer keys committed under `data/answers/` are visible to anyone browsing this public repository and are strictly isolated from agent execution at runtime.*

### 1. Historical AI Baseline (`results/eval_20261121_120857.json`, `results/extraction_eval.json`)
- *Evidence types:* the 3-run figures below are **saved score summaries** (raw findings of those runs were not retained). The separately saved demo audit (`results/demo_audit.json`, a 4th run with the same model/effort) is **independently reproducible offline**: re-verified from data and rescored at 26/26, `$74,037.25`.
- **Full Audit (3 independent runs, 457-record baseline DB, `claude-opus-5-5`, effort `medium`):** **100% precision, 100% recall, 1.00 F1** in every run (`26/26` planted issues, `$74,037.25` verified simulated exposure, `0` false positives, `0` claimed-amount errors). Mean **\$0.44** (`$0.42–$0.47`), mean **117.3s** (`114.1–119.0s`), mean **47** tool calls (`44–49`).
- **Q&A Benchmark:** **10/10** exact-answer accuracy (mean `$0.074`, `18.4s`).
- **Contract Term Extraction:** **100%** accuracy across **108** evaluated fields (`$0.18` total for all 10 contracts).

### 2. Fresh Live AI Evaluation (`results/fresh_benchmark_eval_20261128.json`)
- **Controlled Live Audit (`audit-20261128-174748-c75f`, author-constructed 63-record synthetic benchmark whose answer key was never exposed to the agent, `claude-opus-5-5`, effort `medium`):** **100% precision, 100% recall, 1.00 F1** (`10/10` planted issues across all 6 policies, `$23,936.00` verified simulated exposure, `0` false positives, `0` false negatives, `0` claimed-amount errors, `0%` escalation rate), **64.0s**, **\$0.2384**, **22** tool calls, `6` turns (`14` input / `45,408` cache-read / `6,680` output tokens). Avoided both compliant traps and independently noted a PO-date vs. invoice-date rebate edge case (`PO-70020`).
- **Constrained Live Ask Sanity Check (`ask-20261128-174852-e24e`, `max_tool_calls=20`):** Correctly identified the top-exposure supplier (`Brightway Facility Services`, `$11,900`, `PO-70022` & `PO-70028`) and exercised the budget wrap-up guardrail live—ending with **`status = budget_exhausted`** (`46.5s`, `$0.2188`, `20` tool calls, `7` verified findings preserved, explicitly disclosing 3 unrecorded items). Combined Phase 4B live spend: **\$0.4572**.

### 3. Offline Reproduction (No API Calls)
```bash
python evals/run_eval.py --reproduce
```
Re-verifies every saved finding from data (ignoring saved verification results) and rescores it: the historical demo against `data/procurement.db`, and the fresh benchmark against a snapshot rebuilt from the committed CSVs in [benchmarks/manual_review/](benchmarks/manual_review/) via the normal ingestion path—no ignored local files required. It reports detection, *verified* detection (only `verified` findings count), and financial accuracy separately. Current result: historical demo 26/26 detected, 26/26 verified, 26/26 exact amounts (`$74,037.25`); fresh benchmark 10/10, 10/10, 10/10 (`$23,936.00`)—identical to the recorded figures.

---

## Testing, UAT & Business Impact Assessment

- **Offline Automated Regression Suite (`pytest`):** **124/124 passed** (`0` failed, `0` skipped, `0` errored, zero live API calls)—covering 32 original baseline tests, 34 enterprise-phase tests (CSV validation, snapshot isolation, deterministic pre-checks, immutable findings, append-only reviews, exposure overlap handling, execution-mode separation, API retry/failure mocks, adversarial prompt-injection containment, symlink/cross-session blocking, Streamlit secrets enforcement), and 58 final-review remediation tests (fail-safe flag parsing, overlap groups, supplier/date scope, per-run Ask findings, draft cost tracking, upload limit, offline benchmark reproduction).
- **User Acceptance Testing:** **17/17** developer-executed UAT scenarios passed ([docs/uat_plan_and_developer_results.md](docs/uat_plan_and_developer_results.md)) · **7/7** portfolio-owner UAT workflows passed ([docs/owner_uat_walkthrough.md](docs/owner_uat_walkthrough.md)) · **8/8** hosted Streamlit Community Cloud workflows verified (including cross-session isolation). *(No external enterprise customer UAT occurred.)*
- **Dependency Vulnerability Scan:** `pip-audit 2.10.1` scanned all **78** installed direct and transitive packages on `2026-11-28` with **0 known vulnerabilities reported** ([docs/dependency_security_assessment.md](docs/dependency_security_assessment.md)).
- **Business Impact & Illustrative ROI:** Because the optional manual review benchmark ([benchmarks/manual_review/](benchmarks/manual_review/)) was prepared as a reusable artifact but not executed, [docs/benchmark_methodology_and_roi_framework.md](docs/benchmark_methodology_and_roi_framework.md) pairs **measured technical metrics** (`100%` P/R/F1, `$0.24–$0.44`/audit) with an **illustrative scenario-based ROI model** built on explicitly hypothetical manual review durations (`30`–`240` min) and post-AI human review time—never claiming measured labor savings, realized cash recovery, or actual enterprise ROI.

---

## Lifecycle Delivery: Enablement, Adoption & Handover

Beyond application code, ProcureAI includes concise enterprise delivery artifacts ready for transition to business and technical owners:
- **Business Requirements & Feasibility:** Formal stakeholder profiles *(simulated)*, As-Is/To-Be workflows, prioritized FR/NFR matrix, hybrid AI rationale, and risk register ([docs/business_requirements_and_feasibility.md](docs/business_requirements_and_feasibility.md)).
- **User Enablement & Proposed 30-Day Adoption Plan:** Quick-start, 8-workflow user guide, validation/review SOPs, FAQ, troubleshooting, and a proposed 4-week pilot adoption roadmap *(simulated)* ([docs/user_enablement_and_adoption.md](docs/user_enablement_and_adoption.md)).
- **Operational Handover:** Component map, proposed ownership model, centralized config, weekly health checks, contract/policy update procedures, credential rotation, and incident response runbook ([docs/operational_handover.md](docs/operational_handover.md)).

---

## Local Setup, Modes & MCP Integration

### Quick Local Setup
```bash
git clone https://github.com/FrannyBrave/procurement-compliance-agent.git
cd procurement-compliance-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### Public Demo Mode vs. Private Live Mode
- **Public Demo Mode (zero API key, session-isolated temporary SQLite):**
  ```bash
  PROCUREAI_PUBLIC_DEMO=1 streamlit run app.py
  ```
- **Private Local Mode (persistent `state/procureai_ops.db`; live Claude API enabled when `.env` is configured):**
  ```bash
  cp .env.example .env && chmod 600 .env   # add your ANTHROPIC_API_KEY locally
  streamlit run app.py
  ```
- **CLI & Offline Tests:**
  ```bash
  pytest -q                                                # 124 offline tests, zero API calls
  python evals/run_eval.py --reproduce                     # offline re-verification + rescoring of both benchmarks
  python -m agent.loop ask "Which supplier overcharged us the most?"
  python -m agent.loop audit
  ```

### Local MCP Server (`mcp_server.py`)
Expose the 6 read-only procurement and verification tools (`describe_schema`, `run_sql`, `list_contracts`, `get_contract`, `get_contract_terms`, `check_finding`) to Claude Desktop or Claude Code via stdio:
```json
{
  "mcpServers": {
    "procurement-compliance": {
      "command": "/path/to/procurement-compliance-agent/.venv/bin/python",
      "args": ["/path/to/procurement-compliance-agent/mcp_server.py"]
    }
  }
}
```

---

## Known Limitations

- **Synthetic data scope:** Evaluation results reflect clean synthetic datasets (`457`-row baseline and `63`-row fresh batch) rather than noisy real-world ERP exports (fuzzy vendor names, partial deliveries, credit memos, price escalation clauses).
- **Schema-anchored CSV ingestion:** Uploaded batches must reference baseline suppliers (`S01`–`S15`) and contracts (`C01`–`C10`); UI upload of arbitrary new legal contract PDFs is out of scope.
- **No SSO / RBAC:** Reviewer identifiers are self-declared audit trail strings (explicitly labeled as non-authenticated).
- **Ephemeral cloud storage & local-only MCP:** Streamlit Community Cloud resets temporary session SQLite files on container sleep/redeploy (auto-re-seeds demo runs); `mcp_server.py` runs via local stdio only.
- **Post-turn cost threshold:** `max_cost_usd` is evaluated after each turn / before tool calls, so an in-flight streaming turn plus the final `tool_choice={"type": "none"}` wrap-up turn can slightly exceed the configured threshold.
- **Prompt-injection boundary:** Programmatic guards contain write/admin SQL, answer-key and cross-session access, out-of-scope finding recording (policy, supplier, date), supplier misattribution, and inflated amounts, but adversarial free-text could still degrade an LLM's narrative summary prose, and read-only queries are not scope-filtered.
- **Exposure overlap estimate:** The overlap-adjusted figure counts each group of overlapping findings at its largest finding; it is a conservative estimate, not exact economic deduplication.
- **Duplicate-invoice rule:** Two or more invoices for the same PO, supplier, and amount are flagged; legitimate split shipments of identical value would also be flagged and need human review.
- **Application-enforced immutability:** Findings are written once and no code path updates them, but this is not enforced by database triggers.
- **Evaluation scale:** One fresh live benchmark run on an author-constructed dataset; the three historical runs survive as score summaries only.
- **Upload limits:** 5 MB per file (Streamlit `server.maxUploadSize` and application validation) and 10,000 rows.

---

## Supporting Documentation

### Business Implementation
- [Business Requirements & AI Feasibility Assessment](docs/business_requirements_and_feasibility.md)
- [Live AI Evaluation & Business Impact / ROI Framework](docs/benchmark_methodology_and_roi_framework.md)
- [User Enablement Guide & Proposed 30-Day Adoption Plan](docs/user_enablement_and_adoption.md)
- [Operational Handover & Runbook](docs/operational_handover.md)

### Engineering
- [Technical Implementation Plan & Architecture](docs/technical_implementation_plan.md)
- [Operational Monitoring, Reliability & Security Architecture](docs/monitoring_reliability_and_security.md)
- [Deployment Guide (Streamlit Community Cloud)](docs/deployment.md)
- [Developer Conventions (`CLAUDE.md`)](CLAUDE.md)

### Quality Assurance
- [Historical Evaluation Results (`results/eval_20261121_120857.json`)](results/eval_20261121_120857.json) & [Fresh Live Evaluation Results (`results/fresh_benchmark_eval_20261128.json`)](results/fresh_benchmark_eval_20261128.json)
- [Developer-Executed UAT Plan & Results (17/17 Pass)](docs/uat_plan_and_developer_results.md)
- [Portfolio-Owner UAT Walkthrough & Results (7/7 Pass)](docs/owner_uat_walkthrough.md)
- [Dependency Security & Reproducibility Assessment](docs/dependency_security_assessment.md)

### Demonstration
- [Live Public Demonstration (Streamlit Community Cloud)](https://procureai-compliance-demo.streamlit.app/)
- [Application Screenshots (`docs/screenshots/`)](docs/screenshots/)
- [3–5 Minute Recruiter & Hiring-Manager Demonstration Script](docs/demo_script.md)
- [Optional Manual Procurement Benchmark Package (`benchmarks/manual_review/`)](benchmarks/manual_review/REVIEWER_INSTRUCTIONS.md)
