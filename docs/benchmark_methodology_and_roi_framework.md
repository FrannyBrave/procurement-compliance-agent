# ProcureAI — Business Impact Benchmark Methodology & ROI Framework

> **Status:** **Phase 4A Complete — Awaiting Phase 4B Actual Results.**  
> No manual review times, fresh live AI timings, or ROI outputs have been populated yet. All result cells below remain explicitly marked *Pending Phase 4B* until the portfolio owner completes the manual benchmark and authorizes the controlled live AI benchmark.

---

## 1. Benchmark Objective & Design

Measure a fair, reproducible, head-to-head comparison between:
1. **Manual Procurement Compliance Review** (human reviewer using ordinary spreadsheet software + plain-English contract terms reference), and
2. **AI-Assisted Procurement Compliance Review** (ProcureAI live Claude audit **plus** human review time to inspect, verify, and disposition AI findings).

### 1.1 Fresh Benchmark Dataset (Zero Prior-Knowledge Bias)
- Located in [benchmarks/manual_review/](file:///Users/admin/procurement-compliance-agent/benchmarks/manual_review/): **30 purchase orders**, **31 invoices**, **2 supplier credits**, and **10 supplier/contract reference entries** covering `2026-01-01` through `2026-09-30`.
- Anchored to existing Granite Ridge Manufacturing supplier and contract schemas so both manual spreadsheet review and ProcureAI evaluate the **exact same records, dates, contracts, and six compliance policies** (`price_above_contract`, `off_contract`, `expired_contract`, `invoice_po_mismatch`, `duplicate_invoice`, `missed_rebate`).
- Ground truth was generated independently and stored strictly inside the protected evaluation-answers boundary—inaccessible to both the AI agent and the manual reviewer until Phase 4B scoring.

### 1.2 Methodological Controls & Limitations
- **Order-effect control:** The portfolio owner completes and submits the manual benchmark **before** running or viewing any AI-generated findings on this dataset, preventing hindsight/anchoring bias on manual accuracy. (Potential reverse learning effect during the subsequent AI human-review step will be documented explicitly in Phase 4B.)
- **Total AI-assisted duration includes human review:** We explicitly measure `Total AI-Assisted Duration = AI Execution Duration + Post-AI Human Review Duration` (plus dataset upload/setup time reported separately). We never present raw LLM execution time alone as total workflow time.
- **Single-user simulation caveat:** This benchmark reflects a single-user portfolio simulation by a non-procurement practitioner on 63 synthetic transactions—it is **not** a formal multi-participant enterprise productivity study, and the manual reviewer's speed/accuracy is not claimed to represent an experienced corporate procurement auditor.

---

## 2. Measurement Plan (To Be Populated in Phase 4B)

### 2.1 Head-to-Head Benchmark Comparison Table

| Metric | Manual Review (Spreadsheet) | AI-Assisted Review (ProcureAI + Human Review) | Difference / Delta |
|---|---|---|---|
| Setup / Upload Duration (min) | *Pending Phase 4B* | *Pending Phase 4B* | *Pending* |
| Automated AI Execution Duration (min) | N/A | *Pending Phase 4B* | — |
| Human Review Duration (min) | *Pending Phase 4B* | *Pending Phase 4B* | *Pending* |
| **Total Workflow Duration (min)** | ***Pending Phase 4B*** | ***Pending Phase 4B*** | ***Pending*** |
| True Positives / False Positives / False Negatives | *Pending Phase 4B* | *Pending Phase 4B* | *Pending* |
| Precision / Recall / F1 | *Pending Phase 4B* | *Pending Phase 4B* | *Pending* |
| Verified Compliance Exposure Detected (USD) | *Pending Phase 4B* | *Pending Phase 4B* | *Pending* |
| Human Escalation Rate | N/A | *Pending Phase 4B* | — |
| Fresh Live API Cost (USD) | \$0.00 | *Pending Phase 4B* | *Pending* |
| Token Usage (In / Out / Cache Read) | N/A | *Pending Phase 4B* | — |
| Tool-Call Count / Execution Status | N/A | *Pending Phase 4B* | — |

---

## 3. Transparent Business Impact & ROI Model Framework

All calculations in Phase 4B will strictly separate **measured benchmark outcomes**, **explicit business assumptions**, **projected operational savings**, and **simulated compliance exposure** (never equating detected compliance exposure with guaranteed cash recovery).

### 3.1 Adjustable Business Assumptions *(Simulated Enterprise Parameters)*

| Parameter | Symbol | Default Assumed Value | Basis / Note |
|---|---|---|---|
| Audits per month | $A$ | `4` (weekly cadence) | Adjustable scenario parameter (also model `2`/mo and `8`/mo sensitivity) |
| Fully loaded analyst hourly cost | $R$ | `\$65.00 / hr` | Simulated US mid-market procurement analyst cost |
| Monthly hosting & light maintenance | $H$ | `\$0.00` (free demo) / `\$50.00` (small private host) | Modeled separately for local vs. hosted private deployment |
| Manual audit duration (hours) | $T_{\text{manual}}$ | *From Phase 4B measurement* | Measured directly on benchmark dataset |
| Total AI-assisted duration (hours) | $T_{\text{AI+human}}$ | *From Phase 4B measurement* | Measured `AI runtime + human review time` |
| API cost per audit (USD) | $C_{\text{API}}$ | *From Phase 4B fresh measurement* | Actual fresh Claude API cost on benchmark dataset |

### 3.2 Formulas

- **Time Saved per Audit (hours):** $\Delta T = T_{\text{manual}} - T_{\text{AI+human}}$
- **Percentage Time Savings:** $\%\Delta T = \frac{\Delta T}{T_{\text{manual}}} \times 100\%$
- **Relative Speedup:** $S = \frac{T_{\text{manual}}}{T_{\text{AI+human}}}$
- **Projected Monthly Labor Savings:** $L_{\text{mo}} = A \times \Delta T \times R$
- **Projected Monthly Operating Cost:** $O_{\text{mo}} = (A \times C_{\text{API}}) + H$
- **Projected Annual Net Operational Savings:** $N_{\text{yr}} = 12 \times (L_{\text{mo}} - O_{\text{mo}})$
- **Estimated Annual Operating ROI:** $\text{ROI} = \frac{N_{\text{yr}}}{12 \times O_{\text{mo}}} \times 100\%$ *(when $O_{\text{mo}} > 0$)*

### 3.3 Strict Financial Integrity Rule
- Operational ROI above is computed **exclusively from projected labor-time savings minus API/hosting costs**—never by counting simulated compliance exposure as realized revenue.
- Any compliance recovery value is presented strictly as a separate sensitivity note (e.g., *illustrative 25%–50% recovery rate on verified overcharges/duplicates*) labeled **Simulated Exposure — Not Realized Recovery**.
