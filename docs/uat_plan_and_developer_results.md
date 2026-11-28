# ProcureAI — User Acceptance Testing (UAT) Plan & Developer Results

> **Testing Scope Boundary:** This report records **Developer-Executed UAT** conducted locally on `2026-11-28` against `http://127.0.0.1:8501` in Public Demonstration Mode (`PROCUREAI_PUBLIC_DEMO=1`). It is distinct from automated offline unit tests (65 passing in `pytest`), Portfolio-Owner UAT (scheduled next via [owner_uat_walkthrough.md](owner_uat_walkthrough.md)), and external enterprise customer UAT (**not performed**).

---

## 1. Execution Summary

| Metric | Value |
|---|---|
| Execution Date | `2026-11-28` |
| Environment | Local macOS, Python `3.14.8` (`.venv`), Streamlit `1.67.0`, `PROCUREAI_PUBLIC_DEMO=1` |
| Total Scenarios | 17 (`UAT-01` – `UAT-17`) |
| Passed | **17** |
| Failed | **0** |
| Defects Found | 1 minor text nit (`DEF-001`, remediated), 1 responsive note (`DEF-002`, accepted) |
| Server/Console Errors | **0** Streamlit exceptions, **0** browser console errors, **0** HTTP `>= 400` responses |

---

## 2. UAT Matrix (Mapped to Business Requirements)

| ID | Req ID | Business Scenario | Preconditions | Test Steps | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|---|---|---|
| **UAT-01** | FR-03, FR-09 | Access Executive Overview Dashboard | App running in `PROCUREAI_PUBLIC_DEMO=1` | Open `http://127.0.0.1:8501` | KPIs, policy/supplier charts, Recent Runs, and Public Demo badge render cleanly without truncation | `$74,037.25`, `26` findings, `1` pending, `2` runs, both Vega charts, and `Public Demo · Session-Isolated` badge rendered cleanly | **PASS** | Live browser check + host-verified screenshot |
| **UAT-02** | FR-04, FR-13 | Load built-in synthetic sample dataset | On Data Ingestion | Click `Load Synthetic Sample Batch & Build Snapshot` | Validated snapshot created (8 POs, 9 Invoices, 1 Credit, 6 supported policies) | Created `ds-20261128-163506-e1853f` (8 POs, 9 Invoices, 1 Credit, all 6 policies) | **PASS** | UI success banner & dataset metrics |
| **UAT-03** | FR-04 | Download procurement CSV templates | On Data Ingestion | Expand template section; download all 3 CSV templates | Valid header-only CSV files download for POs, Invoices, Credits | Downloaded `purchase_orders_template.csv` (120B), `invoices_template.csv` (69B), `credits_template.csv` (60B) | **PASS** | Verified browser downloads |
| **UAT-04** | FR-04, NFR-01 | Upload a valid custom procurement CSV | Valid 2-row PO CSV (`uat_valid_pos.csv`) | Upload into `purchase_orders.csv`, label `UAT Valid POs`, click `Validate & Create Isolated Snapshot` | Isolated snapshot created with 2 POs, 3 PO policies enabled, invoice/rebate policies gated off | Created `ds-20261128-163702-94f5e5` (2 POs, 0 Invoices/Credits); 3 PO policies enabled; 3 unavailable policies explained | **PASS** | Browser upload + UI diagnostics |
| **UAT-05** | FR-04, NFR-05 | Reject malformed / invalid procurement CSV | Invalid PO CSV (`uat_invalid_pos.csv` with bad date & negative qty) | Upload into `purchase_orders.csv`, submit | Row-level validation errors shown; no snapshot created | Rejected cleanly (`2 errors`: invalid ISO date, positive integer); active dataset unchanged | **PASS** | Validation alert + Operational Monitoring log |
| **UAT-06** | FR-13, NFR-03 | Execute offline deterministic policy pre-check | Active dataset `UAT Valid POs` | Click `Run Offline Deterministic Policy Pre-Check on Active Dataset` | Pre-check completes offline with deterministically verified findings and `$0.00` cost | Completed `precheck-20261128-163757-9689`: 2 verified findings (`$600` + `$299.80` = `$899.80`) | **PASS** | UI completion alert |
| **UAT-07** | FR-02, FR-09 | Inspect findings & supporting evidence | Pre-check run completed | Open `Compliance Audit`, inspect pre-check run | Badge distinguishes deterministic pre-check from live AI; charts, findings table, and brief render | Displayed `Offline Deterministic Policy Pre-Check (No Live AI Call)` badge, `$899.80`, `$0.00` cost, charts, table, summary | **PASS** | Browser inspection |
| **UAT-08** | FR-02, FR-09 | Review historical AI audit results | Seeded `demo_audit.json` | Select `audit-20261121-115710-e8bc` in `Compliance Audit` | `Historical AI Demo Replay` badge, 26 findings, `$74,037.25`, brief, and execution trace render | Confirmed badge, 26 findings, `$74,037.25`, `$0.48` saved cost, 43 tool calls, expandable trace | **PASS** | Browser inspection |
| **UAT-09** | FR-07 | Record and revise human review decisions | On `Human Review Queue` for `audit-20261121-115710-e8bc` | Set reviewer `Dev UAT`; record `approved` on `F-026`, then revise to `rejected` with notes | Both decisions persist with UTC timestamps; current status updates to `rejected` | Recorded `approved` (`22:39:34 UTC`), then `rejected` (`22:39:46 UTC`); queue updated to `1 rejected · 0 pending` | **PASS** | Browser inspection |
| **UAT-10** | FR-07, NFR-03 | Verify original findings remain immutable | After UAT-09 revision | Inspect `F-026` card and `Decision Audit Trail` | Original verified/claimed amounts, status, confidence, initial status unchanged; 2-row audit trail shown | Original `verified`, `$1,886.20`, confidence `0.70`, initial `pending` intact; audit trail showed both entries chronologically | **PASS** | Browser inspection + `tests/test_storage_and_reports.py` |
| **UAT-11** | FR-06 | Inspect persistent audit history | Multiple runs in session | Open `Audit History` and test execution-mode filters | All 3 runs listed; mode filter isolates each mode accurately | Listed all 3 runs; filtering by `Pre-Check` (1), `Historical Demo` (2), `Live` (0), `All` (3) worked cleanly | **PASS** | Browser inspection |
| **UAT-12** | FR-10, NFR-06 | Review Operational Monitoring metrics | After uploads, pre-check, review | Open `Operational Monitoring`, expand metric definitions | Live Paid API Cost `$0.00` separate from `$0.71` saved replay; mode breakdown, charts, error log, definitions work | Confirmed `$0.00` live cost, `$0.71` saved replay delta, 3-mode table, `validation` incident count, 7 metric definitions | **PASS** | Browser inspection |
| **UAT-13** | FR-08 | Download executive audit report (`.md`) | Run selected in `Compliance Audit` | Click `Download Report (.md)` | Valid Markdown audit report downloads cleanly | Downloaded `precheck-20261128-163757-9689_report.md` (3,363 bytes, `text/markdown`) | **PASS** | Verified browser download |
| **UAT-14** | FR-08 | Export findings to CSV (`.csv`) | Run selected in `Compliance Audit` | Click `Download Findings (.csv)` | Valid formula-safe CSV downloads cleanly | Downloaded `precheck-20261128-163757-9689_findings.csv` (902 bytes, `text/csv`) | **PASS** | Verified browser download |
| **UAT-15** | NFR-04 | Verify public demo blocks paid API calls | `PROCUREAI_PUBLIC_DEMO=1` | Inspect sidebar and `Compliance Audit` live button | Live button disabled; sidebar explains server-side block | `Run Live Claude Audit` confirmed `disabled: true`; sidebar badge confirms server-side disable (+ `PermissionError` in unit tests) | **PASS** | Browser inspection + `tests/test_storage_and_reports.py` |
| **UAT-16** | NFR-01, NFR-04 | Verify independent public sessions are isolated | After Session 1 uploads & review edits | Open fresh browser tab at `http://127.0.0.1:8501` | New visitor sees clean baseline only (2 runs, 0 custom uploads, `F-026` still `pending`) | Fresh tab showed 2 runs, baseline dataset only, 0 custom datasets, `F-026` still `pending` | **PASS** | Second browser tab + `tests/test_reliability_and_security.py` |
| **UAT-17** | NFR-05 | Verify behavior following failures / empty states | On `Operational Monitoring` | Filter to `Live Claude AI Execution` (0 runs) and inspect UAT-05 validation log | Clean informative empty-state alert and sanitized error log; zero exceptions or secrets | Rendered clean empty-state banner and sanitized `WARNING` validation log with zero stack traces | **PASS** | Browser inspection |

---

## 3. Defects Identified & Remediation

| Defect ID | Severity | Description | Remediation & Retest |
|---|---|---|---|
| **DEF-001** | Minor (Cosmetic) | Operational event log message wrote `"1 validation errors"` (plural) when an invalid upload had exactly 1 error. | Fixed singular/plural formatting (`"error"` vs. `"errors"`) in [app.py](file:///Users/admin/procurement-compliance-agent/app.py); verified with full offline pytest regression suite (65/65 passing). |
| **DEF-002** | Low (Responsive) | Wide 10-column findings preview table in `Audit History` requires horizontal scrolling inside the table container at 1280×900 when the sidebar is expanded. | Accepted as standard wide-table behavior in Streamlit's interactive dataframe viewer; all columns remain accessible via scroll or CSV export. |
