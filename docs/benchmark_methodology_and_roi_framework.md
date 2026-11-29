# ProcureAI — Live AI Evaluation & Evidence-Based Business Impact Assessment

> **Scope & Transparency Notice:**  
> A manual procurement benchmark dataset, reviewer instructions, and formatted Excel workbook ([benchmarks/manual_review/](../benchmarks/manual_review/)) were prepared in Phase 4A and are retained as optional supporting artifacts. The personal manual review exercise was **not executed** under the revised Phase 4B scope.  
> Accordingly, this assessment reports **actual measured fresh live AI evaluation results** (accuracy, runtime, cost, tokens, tool calls, reliability, and operational integration), preserves **historical baseline results separately**, and presents an **illustrative, scenario-based ROI model** built on explicitly labeled hypothetical manual durations and business assumptions—not measured human time savings or realized enterprise outcomes.

---

## 1. Fresh Live AI Evaluation Results (`2026-11-28`)

Executed live against the Claude API (`claude-opus-5-5`, effort `medium`) on the author-constructed 63-row synthetic benchmark dataset (built by the project author around the same six policies; the agent never had access to its answer key) (`30` POs, `31` invoices, `2` credits, `6` compliance policies as of `2026-09-30`), compiled into an isolated read-only SQLite snapshot (`ds-20261128-174748-c40fd7`). The AI agent had zero access to the independently established benchmark ground truth (`data/answers/benchmark_v1_truth.csv`).

Source artifact: [results/fresh_benchmark_eval_20261128.json](../results/fresh_benchmark_eval_20261128.json)

**Offline reproduction:** `python evals/run_eval.py --reproduce` rebuilds this snapshot from the committed CSVs in [benchmarks/manual_review/](../benchmarks/manual_review/), re-verifies every saved finding from data, and rescores it against `data/answers/benchmark_v1_truth.csv` (no API calls). Result: 10/10 detected, 10/10 verified, 10/10 exact amounts, `$23,936.00`—identical to the recorded score.

### 1.1 Controlled Live Audit (`audit-20261128-174748-c75f`)

| Metric | Measured Fresh Result |
|---|---|
| Execution Status | `completed` (`0` retries, `0` errors) |
| Audit Scope | `63` transactional records (`30` POs, `31` invoices, `2` credits) across all `6` policies |
| AI Execution Duration | **`64.0s`** *(automated runtime only — excludes downstream human review)* |
| Actual API Cost | **`$0.2384`** |
| Token Usage | `14` uncached input · `45,408` cache read · `6,680` output |
| Tool Calls / Model Turns | `22` tool calls · `6` turns |
| Findings Detected / Verified | `10` detected · `10` deterministically verified (`0` claimed-amount discrepancies) |
| True Positives / False Positives / False Negatives | `10` TP · `0` FP · `0` FN |
| **Precision / Recall / F1** | **`100.0%` / `100.0%` / `1.0000`** |
| Verified Simulated Exposure (Gross = Overlap-Adjusted) | **`$23,936.00`** (`0` transaction overlaps; matches planted `$23,936.00`) |
| Human Escalation Rate | **`0.0%`** (`0 / 10` escalated; all 10 verified with confidence `0.85`–`0.95`) |

**Per-Policy Breakdown (Fresh Live Audit):**

| Policy Type | Planted | Found | False Positives | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| `price_above_contract` | 2 | 2 | 0 | 100% | 100% |
| `off_contract` | 2 | 2 | 0 | 100% | 100% |
| `expired_contract` | 2 | 2 | 0 | 100% | 100% |
| `invoice_po_mismatch` | 2 | 2 | 0 | 100% | 100% |
| `duplicate_invoice` | 1 | 1 | 0 | 100% | 100% |
| `missed_rebate` | 1 | 1 | 0 | 100% | 100% |

**Notable Qualitative Observations:**
- Correctly avoided both compliant traps: excluded Apex `C01` Q3 2026 rebate (`$159,975` spend, due `2026-10-30`, not yet past due on `2026-09-30`) and excluded legitimate uncontracted Professional Services spend (`PO-70013`, `PO-70027`).
- Independently flagged a real commercial nuance in Section 5 of its audit brief: `PO-70020` was dated `2026-06-15` (Q2) but invoiced `2026-07-03` (Q3), alerting the buyer to confirm whether Northline counts Q2 rebate volume on PO dates or invoice dates.

### 1.2 Controlled Live Ask Q&A Sanity Check (`ask-20261128-174852-e24e`)

- **Question:** *"Which supplier had the largest dollar compliance exposure in this dataset, and which specific PO or invoice IDs explain it?"*
- **Configured Budget:** Deliberately constrained (`max_tool_calls = 20`, `max_cost_usd = $0.50`) to test guardrail behavior live.
- **Measured Result:** Correctly identified **Brightway Facility Services (`S04`)** with **`$11,900`** across `PO-70022` (`$9,400`, `INV-750022`) and `PO-70028` (`$2,500`, `INV-750028`), produced a full supplier breakdown, reached the `20` tool-call cap, gracefully transitioned to `tool_choice={"type": "none"}`, preserved all `7` verified findings recorded before the cap, and explicitly disclosed the 3 unrecorded items in its wrap-up (`status = "budget_exhausted"`, `46.5s`, **`$0.2188`**, `4` turns, `10` input / `22,231` cache-read / `5,889` output tokens).
- **Combined Phase 4B Live Spend (2 Runs):** **`$0.4572`** (within the `$0.30–$0.62` planning estimate).

---

## 2. Historical Baseline vs. Fresh Live Evaluation (Strictly Separated)

| Dimension | Historical Baseline (`results/eval_20261121_120857.json`) | Fresh Live Evaluation (`results/fresh_benchmark_eval_20261128.json`) |
|---|---|---|
| Evaluation Date | `2026-11-21` *(pre-enhancement baseline)* | `2026-11-28` *(enhanced ProcureAI platform)* |
| Dataset & Scope | Baseline DB (`457` records: 235 POs, 220 invoices, 2 credits) | Fresh uploaded benchmark snapshot (`63` records: 30 POs, 31 invoices, 2 credits) |
| Number of Audit Runs | 3 independent audit runs + 10 Q&A questions | 1 controlled live audit + 1 live Ask sanity check |
| Precision / Recall / F1 | `100%` / `100%` / `1.00` (all 3 runs, 26/26 issues) | `100%` / `100%` / `1.00` (10/10 issues) |
| Verified Simulated Exposure | `$74,037.25` | `$23,936.00` |
| Audit Duration (AI only) | Mean `117.3s` (range `114.1–119.0s`) | `64.0s` |
| Audit API Cost | Mean `$0.4408` (range `$0.4219–$0.4715`) | `$0.2384` |
| Tool Calls / Audit | Mean `47` (range `44–49`) | `22` |
| Operational Integration | CLI JSON trace only (`runs/`) | Persisted in `OpsStore` (`state/procureai_ops.db`), immutable findings, append-only review ledger, separated operational monitoring |

---

## 3. Evidence-Based Business Impact & Scenario-Based Illustrative ROI Model

### 3.1 Measured Technical & Operational Evidence
- **Deterministic reliability:** 100% precision and recall on both the historical 457-row baseline and the author-constructed 63-row live benchmark, with zero unverified dollar discrepancies reaching the buyer.
- **Low marginal AI cost:** `$0.24` per 63-row audit and `$0.44` mean per 457-row audit—well under `$1.00` per compliance sweep.
- **Governance & auditability:** Immutable original findings paired with an append-only human review decision ledger (`reviewer_id`, UTC timestamp, notes), formula-safe CSV export, executive Markdown reports, and execution-mode-separated operational monitoring.
- **Validated usability:** 65/65 offline automated tests, 17/17 developer UAT scenarios, and 7/7 portfolio-owner UAT workflows passing with 0 known dependency vulnerabilities (`pip-audit`).

### 3.2 Scenario-Based Illustrative Operational Savings Model *(Hypothetical Assumptions — Not Measured Human Results)*

> **Important Caveat:** Because the manual review exercise was not executed, manual durations and post-AI human review durations below are **explicitly hypothetical planning scenarios**, not measured productivity claims. AI execution time (`64s` / `117s`) is **never** treated as total end-to-end workflow time—every scenario includes hypothetical downstream human review time.

**Assumed Parameters (Adjustable):**
- **Audit cadence ($A$):** `4` audits / month (weekly compliance sweeps; `48` audits / year)
- **Fully loaded analyst cost ($R$):** `$65.00 / hr`
- **API cost per audit ($C_{\text{API}}$):** `$0.44` *(historical 457-row audit mean; `$0.24` on the smaller 63-row batch)*
- **Private hosting / light maintenance ($H$):** `$50.00 / mo` (`$600 / yr`)

| Scenario *(Hypothetical)* | Hypothetical Manual Audit Time ($T_{\text{manual}}$) | Hypothetical Total AI-Assisted Time ($T_{\text{AI+human}}$ = AI ~2m + Human Review) | Hypothetical Time Saved / Audit | Projected Annual Labor Value Saved ($48 \times \Delta T \times \$65$) | Projected Annual Operating Cost ($48 \times \$0.44 + \$600$) | Illustrative Net Annual Operational Savings |
|---|---:|---:|---:|---:|---:|---:|
| **Conservative** (small batch, 63 rows) | `30 min` (`0.50 hr`) | `10 min` (`0.17 hr`, incl. ~9m human review) | `20 min` | `$1,040` | `$621` | `$419 / yr` |
| **Moderate** (mid-size batch, ~450 rows) | `120 min` (`2.00 hr`) | `20 min` (`0.33 hr`, incl. ~18m human review) | `100 min` | `$5,200` | `$621` | `$4,579 / yr` |
| **Higher-Volume** (multi-plant monthly sweep) | `240 min` (`4.00 hr`) | `30 min` (`0.50 hr`, incl. ~28m human review) | `210 min` | `$10,920` | `$621` | `$10,299 / yr` |

### 3.3 Strict Separation of Simulated Compliance Exposure
- Baseline (`$74,037.25`) and fresh benchmark (`$23,936.00`) dollar totals represent **simulated compliance exposure detected**, **not** realized cash recovery or guaranteed financial savings.
- In a real enterprise setting, actual cash recovery would depend on whether duplicate or overbilled invoices were caught prior to payment release, supplier dispute resolution, and rebate contract interpretation—and is deliberately excluded from the operational ROI table above.

### 3.4 Known Limitations
- Single-run fresh live audit (`n = 1` on a 63-row synthetic dataset); larger multi-run benchmarks on noisier real-world ERP data (fuzzy vendor names, credit notes, partial receipts, escalation clauses) would be needed before production rollout.
- No measured human-vs-AI timing comparison was executed; all labor-savings scenarios above are illustrative.
- Per-run `max_cost_usd` is a post-turn / pre-tool-call threshold rather than an exact mid-stream hard cap (final spend can exceed the threshold by up to one in-flight turn plus the final `tool_choice={"type": "none"}` wrap-up turn).
