# ProcureAI — Business Requirements & AI Feasibility Assessment

> **Portfolio Context Notice:** ProcureAI is an independent portfolio project built on synthetic procurement data for a fictional mid-market manufacturer (*Granite Ridge Manufacturing, Inc.*). All business stakeholder profiles, operational volumes, target SLAs, and organizational assumptions below are **simulated requirements** modeled on typical mid-market procurement operations—not an actual enterprise customer engagement.

---

## 1. Executive Summary & Business Opportunity

### 1.1 Business Problem
Mid-market procurement teams negotiate fixed unit prices, payment terms, exclusivity provisions, and volume rebates across supplier contracts, yet value routinely leaks during day-to-day purchasing and accounts payable execution:

1. **Price above contract** — Purchase orders (POs) are raised above contracted unit prices without a signed amendment.
2. **Off-contract (maverick) spend** — Requesters buy from non-contracted vendors in categories already covered by an active supplier agreement.
3. **Expired contract purchasing** — Buyers continue issuing POs against agreements past their expiration date without renewal.
4. **Invoice-to-PO mismatches** — Supplier invoices bill higher quantities or unit prices than the authorizing PO.
5. **Duplicate invoices** — Multiple invoices are submitted for the same PO and dollar amount.
6. **Missed volume rebates** — Quarterly spend exceeds contractual rebate thresholds, credit windows lapse, and rebates go uncollected.

### 1.2 Current Manual Review Process (Simulated Baseline)
In a typical mid-market procurement organization without automated compliance auditing:
- Category managers and AP analysts manually export PO, invoice, and credit tables to spreadsheets, then cross-reference each supplier's PDF/Word contract documents (which mix tables and prose).
- Checking six policy categories across hundreds of transactions and ten heterogeneous contracts takes hours per review cycle, so comprehensive audits are performed rarely—usually quarterly or reactively after budget overruns.
- Manual cross-referencing is prone to missed edge cases (e.g., differentiating non-contracted categories like consulting from true maverick spend, or tracking whether quarterly rebate credits are actually past due).

### 1.3 Proposed AI-Enabled Workflow
ProcureAI pairs an autonomous Claude compliance agent with deterministic Python verification and a human-in-the-loop review workbench:

```mermaid
flowchart LR
    subgraph Current["Manual Process (As-Is)"]
        M1[Export ERP CSVs] --> M2[Read PDF/Word Contracts]
        M2 --> M3[Spreadsheet VLOOKUPs]
        M3 --> M4[Ad-Hoc Email Disputes]
    end

    subgraph Future["ProcureAI Workflow (To-Be)"]
        U[Buyer / Analyst] --> IN[Validated CSV Ingestion<br/>or Baseline Read-Only DB]
        IN --> AG[Claude Compliance Agent<br/>Read-Only SQL + Contract Tools]
        AG --> VF{Deterministic Python<br/>Verifier}
        VF -->|Verified & Conf >= 0.8| AA[Auto-Accepted Finding<br/>Immutable Record]
        VF -->|Mismatch / Unverified / Low Conf| RQ[Human Review Queue<br/>Persistent Decisions + Notes]
        AA --> RPT[Audit Brief, CSV/MD Reports<br/>& Optional Draft Dispute Emails]
        RQ --> RPT
        AG -.-> MON[Operational Monitoring<br/>Cost, Latency, Escalation]
    end
```

---

## 2. Target Users & Stakeholders *(Simulated Requirements)*

| Role | Primary Goals | Interaction with ProcureAI |
|---|---|---|
| **Procurement Compliance Analyst / Category Manager** *(Primary User)* | Detect contract leakage across POs, invoices, and rebates; prioritize recovery actions with record-level proof. | Runs scoped or full audits, asks ad-hoc spend questions, uploads validated data batches, downloads audit briefs. |
| **Accounts Payable (AP) Lead** *(Secondary User)* | Catch duplicate invoices and invoice-to-PO overbilling before payment release; short-pay non-compliant invoices. | Reviews flagged invoice findings in the Review Queue, records Approve/Reject decisions and notes, uses draft dispute emails. |
| **Procurement Director / Finance Controller** *(Sponsor / Decision-Maker)* | Monitor overall compliance exposure, review backlog, audit cadence, and AI operating cost. | Uses the Executive Overview dashboard, downloads executive audit reports, reviews Operational Monitoring KPIs. |
| **AI / Platform Operations Owner** *(Technical Maintainer)* | Keep guardrails, budgets, prompt/model configs, and evaluation regressions healthy. | Monitors execution logs, error rates, token/API spend, and regression scores in the Evals and Monitoring tabs. |

---

## 3. Requirements Specification

Requirements are classified by priority: **Essential** (Phase 2–6 core), **Desirable** (included if scope permits without risking quality), and **Future Enhancement** (explicitly deferred beyond this portfolio release).

### 3.1 Functional Requirements

| ID | Requirement | Priority | Baseline Status |
|---|---|---|---|
| FR-01 | Ad-hoc natural-language procurement Q&A with evidence-backed record IDs and visible tool traces. | Essential | Existing (`Ask` tab) |
| FR-02 | Full compliance audit across all 6 policy categories with deterministic verification and executive Markdown brief. | Essential | Existing (`Audit` tab) |
| FR-03 | Executive compliance overview dashboard communicating verified exposure, review backlog, and execution mode. | Essential | **New (Phase 2)** |
| FR-04 | Validated CSV ingestion for transactional batches compatible with existing supplier/contract schemas, with downloadable templates and clear validation diagnostics. | Essential | **New (Phase 2)** |
| FR-05 | Safe selection of supported audit scopes (subset of the 6 verified policy types and optional supplier/date filters). | Essential | **New (Phase 2)** |
| FR-06 | Persistent audit run history surviving browser refreshes and app restarts (in local/persistent deployments). | Essential | **New (Phase 2)** |
| FR-07 | Persistent human review queue capturing reviewer ID, timestamp, Approve/Reject decision, and notes without overwriting original AI findings or deterministic verification results. | Essential | **New (Phase 2)** |
| FR-08 | Business-ready downloadable audit reports (Markdown executive report + structured CSV findings export with review decisions). | Essential | **New (Phase 2)** |
| FR-09 | Explicit visual differentiation between live Claude execution and historical demo replay across all views. | Essential | **New (Phase 2)** |
| FR-10 | Persistent operational monitoring dashboard tracking actual execution metrics (runs, status, duration, cost, tokens, tool calls, exposure, escalations, errors). | Essential | **New (Phase 3)** |
| FR-11 | Draft-only supplier dispute email generation tied to verified/approved findings. | Essential | Existing (retained) |
| FR-12 | Read-only MCP server exposing procurement query and verification tools to external MCP clients. | Desirable | Existing (retained) |
| FR-13 | Offline deterministic policy pre-check on validated uploaded batches when live API mode is disabled. | Desirable | **Planned (Phase 2)** |
| FR-14 | Direct ERP/P2P connectors (SAP Ariba, Coupa), automated Slack/Teams alerts, multi-tenant SSO/RBAC, new legal contract PDF ingestion. | Future Enhancement | Out of scope |

### 3.2 Non-Functional Requirements

| ID | Category | Requirement | Priority |
|---|---|---|---|
| NFR-01 | **Data Safety** | AI agent SQL access remains strictly read-only via three independent layers (`mode=ro`, `PRAGMA query_only = ON`, `guard_sql()`). Writable operational storage is completely isolated from agent tools. | Essential |
| NFR-02 | **Eval Integrity** | Agent tools and ingestion workflows must never read `data/answers/`. | Essential |
| NFR-03 | **Verification Fidelity** | Every AI finding is re-computed deterministically in code (`agent/verify.py`); original AI and verifier outputs remain immutable after human review. | Essential |
| NFR-04 | **Cost & Runtime Guardrails** | Per-run limits enforced centrally in `agent/config.py` (60 tool calls, \$3.00 max cost, 40 max turns, 5s SQL timeout, 200-row SQL cap). Public hosted demo blocks unrestricted paid API calls. | Essential |
| NFR-05 | **Reliability & Error Handling** | Graceful, user-readable handling for invalid CSVs, DB errors, timeouts, API rate limits, API failures, and interrupted runs; secrets redacted from logs. | Essential |
| NFR-06 | **Observability Honesty** | Operational monitoring reports only substantiated execution metrics; precision/recall appear strictly in labeled Evals, never as live accuracy. | Essential |
| NFR-07 | **Testability** | Full offline unit and integration test suite runs with zero live API calls, preserving all 32 baseline tests. | Essential |
| NFR-08 | **Portability** | Runs cleanly on Python 3.14 (and standard 3.11+ runtimes) with minimal dependencies and reproducible setup. | Essential |

---

## 4. Technical Feasibility & Hybrid AI Architecture Rationale

### 4.1 Why Hybrid AI Reasoning + Deterministic Verification (Not LLM-Only)
Procurement compliance involves **two fundamentally different types of work**:

1. **Unstructured interpretation & investigative planning (best suited to LLMs):**
   - Contracts vary in structure (tables vs. prose, extra non-renewal clauses, rebate rules). Structured-output extraction (`agent/extract_terms.py`) already achieved **100% accuracy across 108 fields** on the baseline contracts.
   - Deciding which SQL queries to run, joining spend against contract terms, noticing traps (e.g., Q3 rebates not yet due on 2026-09-30, or Professional Services having no active contract), surfacing genuine ambiguities (e.g., PO date vs. invoice date for rebate qualification), and writing clear buyer-ready briefs require flexible reasoning.
2. **Exact financial calculation & existence validation (best suited to deterministic code):**
   - LLMs can hallucinate record IDs, miscalculate floating-point sums across dozens of rows, or misapply boundary conditions (`<=` vs. `<`, 30-day credit windows).
   - Running `agent/verify.py` synchronously inside `record_finding` guarantees that every finding's record IDs actually exist in SQLite, every policy condition holds, and every dollar figure is computed from source records. When a mismatch occurs (`amount_mismatch` or `not_supported`), the agent receives structured feedback and can self-correct; unresolved or low-confidence (`< 0.8`) items automatically route to the human review queue.

### 4.2 Historical Feasibility Evidence (Baseline Benchmarks)
Verified offline against saved baseline artifacts (`results/eval_20261121_120857.json`, `results/extraction_eval.json`):
- **Historical Audit Evals (3 runs, Claude Opus 5.5, medium effort):** 100% precision, 100% recall, 1.00 F1 (26/26 planted issues, \$74,037.25 verified simulated exposure, 0 false positives, 0 claimed-amount discrepancies).
- **Historical Cost & Latency:** Mean \$0.44 per full audit (range \$0.42–\$0.47), mean 117.3s (range 114.1–119.0s), mean 47 tool calls.
- **Historical Q&A Eval:** 10/10 exact-answer accuracy (mean \$0.074, 18.4s per question).
- **Historical Extraction Eval:** 108/108 fields (100%).

*Caveat:* Perfect historical scores on the 26-issue baseline establish a strong regression floor, not a guarantee of 100% accuracy on noisier real-world enterprise ERP data (fuzzy supplier names, credit notes, partial deliveries, price escalation clauses).

---

## 5. Data & Integration Requirements

### 5.1 Relational Data Model & Dependencies
ProcureAI operates over five interrelated tables plus extracted contract terms:

| Entity | Primary Key | Foreign / Relational Dependencies | Required For Policies |
|---|---|---|---|
| `suppliers` | `supplier_id` | Referenced by `contracts`, `purchase_orders`, `invoices`, `credits` | Supplier names, maverick checks |
| `contracts` | `contract_id` | `supplier_id` → `suppliers`; 1:1 with `data/contracts/<id>.md` & `terms.json` | `price_above_contract`, `off_contract`, `expired_contract`, `missed_rebate` |
| `terms.json` | `contract_id` | Item prices (`item_code`, `unit_price`) and rebate rules (`percent`, `quarterly_threshold_usd`) | `price_above_contract`, `missed_rebate` |
| `purchase_orders` | `po_id` | `supplier_id` → `suppliers`; optional `contract_id` → `contracts` | All 6 policies (direct or via invoice join) |
| `invoices` | `invoice_id` | `po_id` → `purchase_orders`; `supplier_id` → `suppliers` | `invoice_po_mismatch`, `duplicate_invoice` |
| `credits` | `credit_id` | `supplier_id` → `suppliers`; `contract_id` → `contracts` | `missed_rebate` |

### 5.2 Ingestion & Isolation Constraints
- Standalone, arbitrary CSVs **cannot** be audited across all six policies without relational anchors (e.g., an `invoices.csv` without matching POs cannot check `invoice_po_mismatch`; a `purchase_orders.csv` referencing unknown contract IDs cannot check `price_above_contract`).
- Uploaded CSV batches are validated for schema, types, dates, arithmetic consistency (`amount ≈ quantity × unit_price`), and foreign-key compatibility against the existing supplier/contract catalog, then compiled into an **isolated read-only SQLite snapshot** (`state/uploads/<dataset_id>/procurement.db`).
- Writable operational state (`state/procureai_ops.db`) is strictly separated from both the baseline and uploaded procurement databases.

---

## 6. Security, Governance & Human Oversight

- **Least-privilege data access:** Agent SQL tools can only read procurement SQLite files; they have zero write access to `procurement.db` or `procureai_ops.db` and zero filesystem access to `data/answers/`.
- **Human-in-the-loop escalation:** Findings with `verification.status != "verified"` or `confidence < 0.8` enter the Review Queue as `pending`. Human reviewers record `approved` or `rejected` decisions with reviewer ID, timestamp, and notes in an append-only ledger; original AI findings and verifier calculations are never altered.
- **No autonomous external actions:** Supplier dispute communications are saved as drafts only; no email/SMTP or ERP write integration exists.
- **Public deployment protection:** Publicly hosted demonstrations default to offline/demo mode (`AGENT_DISABLE_LIVE=1`) so external visitors cannot trigger paid Anthropic API calls using owner credentials.
- **Secret hygiene:** `.env` and local secret patterns are gitignored; operational logs redact API keys and credential patterns before persistence.

---

## 7. Implementation Effort, Risks & Expected Business Value

### 7.1 Implementation Effort (Weekend Portfolio Scope)
Focused across 7 incremental phases using the existing Python/SQLite/Streamlit stack with zero unnecessary frameworks:
- Phase 1: Requirements & Technical Planning (current)
- Phase 2: Streamlit UX, Validated Ingestion, Persistent History/Review, Report Export
- Phase 3: Operational Monitoring, Reliability & Security Hardening
- Phase 4: Expanded Automated Tests, Developer UAT & Manual vs. AI Benchmark
- Phase 5: Public Hosted Demo Deployment
- Phase 6–7: User Enablement, Operational Handover & GitHub Portfolio Finalization

### 7.2 Key Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Relational mismatch in uploaded CSVs causing misleading audit results | Medium | High | Strict schema + FK validation; explicit policy-compatibility gating; downloadable templates. |
| Ephemeral filesystem on free cloud hosting resetting SQLite ops history | High | Medium | Auto-seed historical demo runs on startup; document storage persistence limitation explicitly. |
| Public visitors triggering paid Anthropic API calls | High (if unprotected) | High | Enforce `AGENT_DISABLE_LIVE=1` on public deployment; add optional passcode gate if live mode is ever enabled. |
| Prompt injection via untrusted CSV text fields (`description`, `requester`, `reason`) | Medium | Medium | Read-only SQL + strict tool schemas + deterministic code verifier prevent data mutation or fabricated amounts; document residual risk and input sanitization. |
| Confusing simulated exposure with actual cash recovery | Medium | Medium | Separate *Verified Simulated Exposure* from *Realized Recovery* across UI, reports, and ROI model. |

### 7.3 Expected Business Value *(Clearly Distinguished)*
- **Simulated Compliance Exposure (baseline dataset):** \$74,037.25 across 26 planted issues. This represents **detected exposure**, not automatically recovered cash (actual recovery depends on supplier negotiation, invoice hold status, and credit collection).
- **Projected Operational Time Savings:** To be quantified empirically in Phase 4 via a controlled, reproducible comparison between manual human audit execution and total AI-assisted duration (`AI runtime + human review effort`).
- **Low Marginal Audit Cost:** Historical baseline cost is ~\$0.44 per full audit, making frequent (weekly/monthly) automated compliance sweeps economically viable compared to ad-hoc manual reviews.

---

## 8. Success Metrics, Acceptance Criteria & Scope Boundaries

### 8.1 Success Metrics
- **Regression quality:** 100% pass rate on all 32 baseline tests plus all new Phase 2–4 tests (offline, zero API calls).
- **Verification integrity:** 0 unverified findings auto-accepted; 100% preservation of original AI/verifier values after human review actions.
- **Operational observability:** 100% of executed/replayed runs logged to `procureai_ops.db` with substantiated metrics and zero credential leakage.
- **Benchmark validity:** Completed manual vs. AI-assisted comparison measuring total workflow time (including human review) and accuracy against ground truth.

### 8.2 Phase-Level Acceptance Criteria (Summary)
- **Workstream A (Done in Phase 1):** Complete, non-duplicative requirements & feasibility doc with simulated requirements explicitly labeled.
- **Workstream B–C (Phases 2–3):** Enhanced multi-view Streamlit app with validated CSV ingestion, persistent audit/review storage, report export, operational monitoring, and zero Streamlit deprecation warnings.
- **Workstream D–E (Phase 4):** Expanded offline test suite passing, developer UAT documented, manual benchmark protocol ready for owner execution without answer-key leakage.
- **Workstream F–I (Phases 5–7):** Hardened `.gitignore` and security documentation, verified hosted demo (or documented blocker), user enablement & handover package, and polished portfolio README.

### 8.3 Explicit Out-of-Scope Items
- Enterprise SSO / OAuth / multi-tenant RBAC
- Live ERP / P2P integrations (SAP Ariba, Coupa, NetSuite) or outbound email sending
- Distributed infrastructure (Kubernetes, external managed Postgres, Airflow/Temporal)
- Automated ingestion/parsing of arbitrary brand-new legal PDF/Word contracts via UI upload
- Claims of SOC 2 / ISO 27001 certification or external enterprise customer UAT
