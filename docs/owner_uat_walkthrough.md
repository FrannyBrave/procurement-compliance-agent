# ProcureAI — Portfolio-Owner UAT Walkthrough

This concise walkthrough lets you personally validate ProcureAI from the perspective of a procurement or finance compliance user (~10–15 minutes, no API key required).

---

## 1. Launch the Application Locally

Open your terminal in `/Users/admin/procurement-compliance-agent` and run:

```bash
PROCUREAI_PUBLIC_DEMO=1 .venv/bin/streamlit run app.py --server.port 8501
```

Then open your browser to: **http://localhost:8501**

*(To test local persistent SQLite storage across restarts instead of session-isolated public demo mode, omit `PROCUREAI_PUBLIC_DEMO=1` and run `.venv/bin/streamlit run app.py`.)*

---

## 2. Seven Critical Business Workflows to Validate

### Workflow 1 — Executive Compliance Overview
- **Navigate to:** `Overview Dashboard` (default landing page).
- **Actions:** Inspect the sidebar badge (`Public Demo · Session-Isolated`), synthetic-data warning, 4 KPI metrics, both exposure charts, and the `Recent Runs` table.
- **Expected:** `$74,037.25` verified exposure, `26` findings, `1` pending review, `2` recorded runs, clean charts with no visual errors.

### Workflow 2 — Download Templates & Ingest Synthetic Sample Data
- **Navigate to:** `Data Ingestion`.
- **Actions:**
  1. Expand `Supported Schemas, Relational Rules & Templates` and download one CSV template (e.g., `purchase_orders_template.csv`).
  2. Under Option 1, click **Load Synthetic Sample Batch & Build Snapshot**.
- **Expected:** Template downloads cleanly with expected column headers; sample snapshot builds cleanly showing `8` Purchase Orders, `9` Invoices, `1` Credit, and all `6` supported policies.

### Workflow 3 — Test Invalid Upload Rejection
- **Navigate to:** `Data Ingestion` (Option 2 — `Upload Custom Synthetic CSV Files`).
- **Actions:** Upload a quick malformed CSV (or modify a copy of `purchase_orders_template.csv` to have an invalid date like `bad-date` or negative quantity `-3`) into `purchase_orders.csv` and click **Validate & Create Isolated Snapshot**.
- **Expected:** Clear row-level validation error message appears; no broken snapshot is created.

### Workflow 4 — Run Offline Deterministic Policy Pre-Check
- **Navigate to:** `Data Ingestion` (bottom button) or `Compliance Audit`.
- **Actions:** Ensure your sample batch is selected as the active dataset and click **Run Offline Deterministic Policy Pre-Check on Active Dataset** (or **Run Offline Pre-Check** on `Compliance Audit`).
- **Expected:** Completes immediately with **5 verified findings** (`$20,438.10` verified exposure), `$0.00` API cost, and green badge **Offline Deterministic Policy Pre-Check (No Live AI Call)**. Notice `Run Live Claude Audit` remains disabled in public demo mode.

### Workflow 5 — Human Review Decision & Immutability Check
- **Navigate to:** `Human Review Queue`.
- **Actions:**
  1. Select `audit-20261121-115710-e8bc` (the historical baseline audit).
  2. Enter your name/initials in **Reviewer identifier (self-declared, not SSO)**.
  3. On finding `F-026`, select `approved`, type a short note, and click **Record Decision**.
  4. Change the decision to `rejected`, type an updated note, and click **Record Decision** again.
  5. Expand **Decision Audit Trail**.
- **Expected:** Original AI/verifier fields (`verified`, `$1,886.20`, confidence `0.70`, initial `pending`) remain unchanged, while the audit trail preserves both timestamped decisions chronologically.

### Workflow 6 — Download Business Reports & Inspect Audit History
- **Navigate to:** `Audit History` (or `Compliance Audit`).
- **Actions:** Confirm both historical demo runs and your new pre-check run appear; click **Download Report (.md)** and **Download Findings (.csv)** and open both downloaded files locally.
- **Expected:** Markdown report clearly states execution mode, gross vs. deduplicated exposure, findings table, and review audit trail; CSV opens cleanly in a spreadsheet.

### Workflow 7 — Operational Monitoring & Session Isolation Check
- **Navigate to:** `Operational Monitoring` and `Evaluations`.
- **Actions:**
  1. On `Operational Monitoring`, confirm `Live Paid API Cost` is `$0.00` (separate from saved replay cost), inspect the `Breakdown by Execution Mode` table, and switch the filter to `Live Claude AI Execution` to confirm clean empty-state handling.
  2. On `Evaluations`, confirm historical ground-truth metrics remain untouched (`100% / 100%`, `3` runs, `10/10` Q&A).
  3. *(Optional session-isolation check)* Open a brand-new private/incognito window to `http://localhost:8501` and confirm your custom uploaded snapshot and `F-026` review decision do **not** appear in the second session.
- **Expected:** Zero errors, clear mode separation, and full isolation between independent public demo sessions.

---

## 3. Portfolio-Owner UAT Results *(Executed 2026-11-28 — Public Demo Mode)*

| Workflow | Status (`PASS` / `FAIL`) | Usability Notes / Defects Observed |
|---|---|---|
| 1. Executive Overview | **PASS** | Verified by portfolio owner; no defects reported. |
| 2. Templates & Sample Ingestion | **PASS** | Verified by portfolio owner; no defects reported. |
| 3. Invalid Upload Rejection | **PASS** | Verified by portfolio owner; no defects reported. |
| 4. Offline Deterministic Pre-Check | **PASS** | Verified by portfolio owner; no defects reported. |
| 5. Human Review & Immutability | **PASS** | Verified by portfolio owner; no defects reported. |
| 6. Report & CSV Downloads | **PASS** | Verified by portfolio owner; no defects reported. |
| 7. Monitoring, Evals & Isolation | **PASS** | Verified by portfolio owner; no defects reported. |

**Overall Portfolio-Owner UAT Outcome:** **7 / 7 PASS** (conducted locally on `2026-11-28` at `http://127.0.0.1:8501` in `PROCUREAI_PUBLIC_DEMO=1` mode; external enterprise customer UAT not performed).
