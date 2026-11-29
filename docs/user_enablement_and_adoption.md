# ProcureAI — User Enablement Guide & Proposed 30-Day Adoption Plan

> **Portfolio Simulation Notice:** ProcureAI operates on synthetic procurement data for a fictional manufacturer (*Granite Ridge Manufacturing, Inc.*). The training outline, stakeholder onboarding schedule, and 30-day adoption plan in Section 7 represent a **proposed implementation plan** for a hypothetical mid-market rollout—not actual enterprise deployment or external user training.

---

## 1. Quick-Start Guide

### Public Demonstration Mode (Hosted or Local — Zero API Cost)
- **Hosted URL:** [https://procureai-compliance-demo.streamlit.app/](https://procureai-compliance-demo.streamlit.app/) *(verified live on Streamlit Community Cloud)*
- **Local Public Demo Launch:**
  ```bash
  PROCUREAI_PUBLIC_DEMO=1 .venv/bin/streamlit run app.py --server.port 8501
  ```
- Open **http://localhost:8501**. No Anthropic API key is required. Each visitor receives an isolated temporary session with full access to CSV template downloads, validated data ingestion, offline deterministic policy pre-checks, historical AI audit replay, human review decisions, operational monitoring, and report exports.

### Private Local Live AI Mode
1. Configure a valid `ANTHROPIC_API_KEY` inside local `.env` (`chmod 600 .env`, never committed).
2. Run `.venv/bin/streamlit run app.py` (without `PROCUREAI_PUBLIC_DEMO=1` or `AGENT_DISABLE_LIVE=1`).
3. Toggle **Offline / Demo mode** off in the sidebar to enable live Claude audits and Q&A with persistent local storage (`state/procureai_ops.db`).

---

## 2. Application User Guide (Eight Business Workflows)

| Sidebar View | Primary Users | What You Can Do |
|---|---|---|
| **1. Overview Dashboard** | Procurement Director, Finance Controller | View current compliance exposure (gross vs. overlap-adjusted estimate), pending human reviews, policy/supplier exposure charts, and recent runs. |
| **2. Data Ingestion** | Compliance Analyst, AP Analyst | Download blank CSV templates, load the built-in synthetic sample batch, or upload validated `purchase_orders.csv`, `invoices.csv`, and optional `credits.csv` into an isolated read-only snapshot. |
| **3. Compliance Audit** | Compliance Analyst, Internal Auditor | Configure a safe policy/supplier/date scope, run an **Offline Pre-Check** (always available, \$0 cost) or **Live Claude Audit** (private live mode only), inspect briefs/traces, and download reports. |
| **4. Ask (Spend Q&A)** | Category Manager, Analyst | Replay a saved Q&A session in demo mode, or ask ad-hoc spend/contract questions backed by SQL queries and record IDs in private live mode. |
| **5. Human Review Queue** | AP Lead, Category Manager | Filter findings (`Needs review`, `Pending only`, `All`), enter a self-declared reviewer identifier, record `approved` / `rejected` / `pending` decisions with notes, inspect the append-only decision trail, and draft supplier dispute emails (live mode, drafts only). |
| **6. Audit History** | Internal Auditor, Finance | Browse all persisted runs filtered by execution mode (`Live Claude AI`, `Offline Deterministic Pre-Check`, `Historical AI Demo Replay`), inspect findings, and download reports. |
| **7. Operational Monitoring** | Operations Owner, Director | Track real execution counts, success/failure rates, latency, token usage, live paid API spend (isolated from historical demo replay), review backlog, error categories, and metric definitions. |
| **8. Evaluations** | AI Operations Owner | Inspect historical ground-truth evaluation metrics (precision, recall, F1, Q&A accuracy, contract extraction accuracy)—strictly separated from live operational metrics and uploaded data. |

---

## 3. Data Preparation, Upload & Validation Guide

1. **Synthetic data only:** Never upload real, confidential, or personally identifiable procurement records into the public demonstration.
2. **Download templates first:** On **Data Ingestion**, open *Supported Schemas, Relational Rules & Templates* and download the blank CSV templates (`purchase_orders_template.csv`, `invoices_template.csv`, `credits_template.csv`).
3. **Required relational anchors:** Uploaded CSVs must reference existing baseline suppliers (`S01`–`S15`) and contracts (`C01`–`C10`, plus `data/contracts/terms.json`).
   - **Full batch (`POs + Invoices + Credits`):** Enables all **6** policies.
   - **POs + Invoices (no Credits):** Enables **5** policies (`missed_rebate` gated off).
   - **POs only:** Enables **3** PO policies (`price_above_contract`, `off_contract`, `expired_contract`).
   - **Invoices only:** Anchored to baseline POs; enables `invoice_po_mismatch` and `duplicate_invoice`.
4. **Validation rules:** UTF-8 CSV, max `5.0 MB` / `10,000` rows, exact required columns, valid `YYYY-MM-DD` dates, positive integers/floats, arithmetic check (`amount ≈ quantity × unit_price`), unique primary keys, and valid foreign keys. Any validation failure blocks snapshot creation and shows row-level diagnostics.

---

## 4. Interpreting Findings, Human Review & Report Downloads

- **Execution Mode Badges:** Always check the colored badge at the top of a run:
  - *Blue:* **Historical AI Demo Replay** (saved baseline run; not new API spend).
  - *Green:* **Offline Deterministic Policy Pre-Check** (rule-based check; no LLM call; `$0.00`).
  - *Amber:* **Live Claude AI Execution** (fresh Claude run in private live mode).
- **Verified Exposure vs. Recovered Cash:** Dollar figures represent **deterministically verified compliance exposure (dollars at risk)**—not guaranteed cash recovery. When findings overlap on the same PO/invoice/rebate records (directly or through shared records), ProcureAI reports both **Gross Verified Exposure** and a **conservative overlap-adjusted estimate**; the true figure lies between the two.
- **Human Review & Escalation SOP:**
  1. Any finding with `verification.status != "verified"` or `confidence < 0.80` automatically enters **Human Review Queue** as `pending`.
  2. Open **Human Review Queue**, select the target run, enter your name/initials (self-declared audit label; no SSO), inspect the immutable AI/verifier evidence, and record `approved` or `rejected` with supporting notes.
  3. Revisions append a new UTC-timestamped entry to the **Decision Audit Trail** without ever altering the original AI claim or deterministic verification result.
  4. **Never rely solely on auto-accepted findings for supplier disputes:** Confirm invoice payment status and written contract amendments in your ERP before contacting a supplier.
- **Downloading Reports:** Click **Download Report (.md)** for an executive Markdown brief (including metadata, exposure breakdown, findings table, and review audit trail) or **Download Findings (.csv)** for a formula-safe spreadsheet export.

---

## 5. Frequently Asked Questions (FAQ)

- **Why is "Run Live Claude Audit" disabled in the public demo?** To protect the project owner's credentials from unauthorized public API spend. Server-side guards enforce `PROCUREAI_PUBLIC_DEMO=1` and cannot be overridden in the UI.
- **Why does Operational Monitoring not show Precision and Recall?** Live runs do not have ground-truth answer keys. Precision, Recall, and F1 are reported exclusively on the **Evaluations** page where labeled synthetic benchmarks exist.
- **Why did my uploaded dataset disappear after reopening the public demo?** Public demo mode uses session-isolated temporary SQLite storage (which also resets on cloud container sleep/redeploy). Download your `.md` and `.csv` reports before closing a public demo session.
- **Can ProcureAI automatically email suppliers or edit our ERP?** No. Database access is strictly read-only, and supplier emails are saved strictly as drafts for human review.

---

## 6. Troubleshooting & Known Limitations

| Symptom | Likely Cause | Resolution |
|---|---|---|
| Upload rejected with `unknown supplier_id` or `unknown contract_id` | Uploaded CSV uses IDs outside baseline `S01`–`S15` / `C01`–`C10` | Map rows to existing baseline supplier/contract IDs (see Data Ingestion templates) or load the built-in synthetic sample batch. |
| `Missed rebate` policy unavailable on uploaded batch | `credits.csv` was omitted | Upload `credits.csv` alongside `purchase_orders.csv` and `invoices.csv`. |
| Live mode shows `No valid ANTHROPIC_API_KEY` locally | `.env` missing or still has `your_key_here` | Set a real key in local `.env` (`chmod 600 .env`) and restart Streamlit without `PROCUREAI_PUBLIC_DEMO=1`. |
| Run finished with `budget_exhausted` | Run reached configured `max_tool_calls` or `max_cost_usd` threshold | Review preserved partial findings and narrow the audit scope (by policy, supplier, or date range) for a follow-up sweep. |

**Known Limitations:** No SSO/RBAC authentication (reviewer IDs are self-declared); uploaded CSVs cannot introduce brand-new legal contract PDFs without offline term extraction; hosted free-tier SQLite storage is ephemeral; deterministic pre-checks do not interpret unstructured contract prose.

---

## 7. Proposed 30-Day Adoption Plan *(Simulated Portfolio Implementation Plan)*

> *This section outlines how a mid-market procurement organization could pilot and adopt ProcureAI. No actual enterprise rollout, user training, or organizational adoption has occurred.*

| Week | Phase | Proposed Activities | Suggested Owner | Proposed Success Signals |
|---|---|---|---|---|
| **Week 1** | Onboarding & Alignment | Stakeholder kickoff (Procurement Director, AP Lead, IT/Security); review compliance policy rules and escalation thresholds; run a 60-minute hands-on training workshop (demo overview → CSV upload → review queue SOP → report export). | Procurement Ops Lead + AI Engineer | Core pilot team (3–5 analysts) trained; review SOP agreed. |
| **Week 2** | Parallel Shadow Pilot | Run ProcureAI weekly on sanitized ERP CSV exports alongside existing manual checks; analysts disposition 100% of escalated findings in the Review Queue and log false-positive/edge-case notes. | Category Managers + AP Lead | Weekly audits executed cleanly; review backlog cleared within 48 hours; edge cases cataloged. |
| **Week 3** | Workflow Integration & Tuning | Incorporate pilot feedback into scope templates and prompt/policy documentation; validate report formatting with Finance/Internal Audit; review operational telemetry (cost, latency, escalation rate). | AI Ops Owner + Finance Controller | Stable per-audit cost & latency; executive report accepted by Finance. |
| **Week 4** | Go/No-Go & Handover | Present 30-day pilot findings, operational cost summary, and backlog of production hardening priorities (ERP export automation, SSO, managed Postgres) to leadership; formalize ongoing ownership. | Procurement Director + IT Lead | Formal decision on Phase 2 production investment or continued controlled cadence. |
