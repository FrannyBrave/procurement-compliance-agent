# Manual Procurement Compliance Review — Reviewer Instructions

## 1. Business Scenario
You are acting as a procurement compliance analyst for **Granite Ridge Manufacturing, Inc.** Management has asked you to audit a fresh batch of 2026 synthetic procurement records (**30 purchase orders, 31 invoices, and 2 supplier credits**) covering `2026-01-01` through the audit date `2026-09-30`.

Your goal is to identify every compliance violation across six standard procurement policies, estimate the dollar exposure for each finding, and record how long the manual review took.

---

## 2. Files Provided in This Folder (`benchmarks/manual_review/`)

| File | Purpose |
|---|---|
| `purchase_orders.csv` | 30 purchase orders raised between Jan 1 and Sep 30, 2026 |
| `invoices.csv` | 31 supplier invoices linked to those purchase orders |
| `credits.csv` | 2 supplier credit memos recorded in 2026 |
| `suppliers_and_contracts.csv` | Lookup table of suppliers, categories, contract dates, and rebate rules |
| `contract_terms_reference.md` | Plain-English contracted unit prices, term dates, and rebate calendar |
| `findings_template.csv` | Blank template where you record each issue you find |

**Important:** Please do **not** open `data/answers/` or run ProcureAI on this benchmark folder until after you submit your completed manual review.

---

## 3. Permitted Tools
- Any ordinary spreadsheet application (Microsoft Excel, Apple Numbers, or Google Sheets) — sorting, filtering, `SUM`, `VLOOKUP`/`XLOOKUP`, pivot tables, and a calculator are all permitted.
- **Not permitted for the manual benchmark:** SQL queries, Python scripts, Claude/AI assistants, or running ProcureAI.

---

## 4. The Six Compliance Policies (Plain-English Guide)

Record **one row per distinct issue** in `findings_template.csv` using the exact `issue_type` and `record_ids` format below:

| `issue_type` | What to Look For | `record_ids` Format | How to Calculate `estimated_exposure_usd` |
|---|---|---|---|
| `price_above_contract` | A PO with a `contract_id` whose `unit_price` is **higher** than the contracted price for that `item_code` in `contract_terms_reference.md`. | PO ID (e.g., `PO-70012`) | `(PO unit_price - contract unit_price) × quantity` |
| `off_contract` | A PO with **blank `contract_id`** (non-contracted supplier) in a category where **another supplier holds an active contract** on that `po_date`. *(Note: Categories with NO active contract, like Professional Services, are allowed and NOT violations.)* | PO ID (e.g., `PO-70015`) | Full PO `amount` |
| `expired_contract` | A PO that references a `contract_id` whose `po_date` falls **outside** that contract's `start_date`–`end_date` term. | PO ID (e.g., `PO-70022`) | Full PO `amount` |
| `invoice_po_mismatch` | An invoice whose `quantity` **or** `unit_price` differs from its matching PO (`po_id`). | Invoice ID (e.g., `INV-750014`) | `invoice amount - PO amount` |
| `duplicate_invoice` | Two or more invoices for the **same `po_id`, same `supplier_id`, and same `amount`** (even with different invoice IDs or dates). | Both Invoice IDs separated by semicolon (e.g., `INV-750010;INV-750031`) | Duplicated invoice `amount` (once per extra copy) |
| `missed_rebate` | A contract with a volume rebate where quarterly PO spend **exceeded** the quarterly threshold, the rebate credit is **past due** as of `2026-09-30` (>30 days after quarter end), AND no matching rebate credit appears in `credits.csv`. | `ContractID:YYYYQ#` (e.g., `C01:2026Q1`) | `(quarterly spend × rebate %) - any rebate credited` |

---

## 5. Step-by-Step Review Procedure (Target: ~25–35 Minutes)

1. **Start your timer** and record the exact start timestamp in the Timing Log below before opening the CSVs.
2. **Step A — Check PO Prices (`price_above_contract`):** Open `purchase_orders.csv` and `contract_terms_reference.md`. Filter to rows with a `contract_id` and compare each PO's `unit_price` against the contracted unit price for its `item_code`.
3. **Step B — Check Contract Dates (`expired_contract`):** For POs with a `contract_id`, verify `po_date` falls between that contract's `start_date` and `end_date`.
4. **Step C — Check Non-Contracted POs (`off_contract`):** Filter `purchase_orders.csv` to rows with a blank `contract_id`. Check whether another supplier held an active contract in that `category` on `po_date`.
5. **Step D — Match Invoices to POs (`invoice_po_mismatch`):** Open `invoices.csv` alongside `purchase_orders.csv`. Match each invoice's `po_id` to its PO and check whether `quantity` and `unit_price` match.
6. **Step E — Check for Duplicate Invoices (`duplicate_invoice`):** Sort `invoices.csv` by `po_id` (or use conditional formatting / `COUNTIF`) to spot any `po_id` billed more than once for the same amount.
7. **Step F — Check Quarterly Volume Rebates (`missed_rebate`):** For contracts with rebate clauses (`C01` and `C02`), sum PO `amount` by calendar quarter (`Q1`: Jan–Mar, `Q2`: Apr–Jun, `Q3`: Jul–Sep). For any quarter that exceeded the threshold AND is past due as of `2026-09-30`, check `credits.csv` to see if the rebate was credited.
8. **Final pass:** Review your completed `findings_template.csv` (mark `uncertain_flag` as `yes` for any item you are unsure about), **stop your timer**, and record your end time and any break duration.

---

## 6. Timing Log (Fill Out During Your Review)

- **Reviewer:** *(Your name / Portfolio Owner)*
- **Date:** `YYYY-MM-DD`
- **Start time:** `HH:MM`
- **End time:** `HH:MM`
- **Breaks / interruptions (minutes):** `0`
- **Total active review duration (minutes):** `___`
- **Spreadsheet tool used:** *(e.g., Excel / Google Sheets / Apple Numbers)*

---

## 7. Completion Criteria

Your manual benchmark is complete when:
1. All six policies have been checked across all 30 POs, 31 invoices, and 2 credits.
2. Every suspected issue (or `"none found"` if you believe a policy had zero issues) has been recorded in `findings_template.csv` with `issue_type`, `record_ids`, `estimated_exposure_usd`, and brief `evidence_notes`.
3. Your exact start time, end time, breaks, and total active duration are recorded.

When finished, paste or share your completed `findings_template.csv` rows and timing log in chat to begin **Phase 4B**.
