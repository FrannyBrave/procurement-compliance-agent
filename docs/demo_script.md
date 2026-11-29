# ProcureAI — 3–5 Minute Portfolio Demonstration Script

*Audience: Technical recruiters, hiring managers, and AI engineering interviewers.*  
*Goal: Walk through ProcureAI from business problem → hybrid architecture → live demo → verified accuracy, monitoring, security, and operational handover in ~4 minutes.*

---

## Minute 0:00–0:45 — Business Problem & Hybrid Architecture Rationale
> "Mid-market procurement teams negotiate fixed prices, exclusivity clauses, and volume rebates across supplier contracts, yet value leaks silently through overpriced POs, maverick off-contract spend, expired contracts, mismatched or duplicate invoices, and unclaimed rebates. Manually cross-checking hundreds of transactions against heterogeneous prose and table contracts is slow, so audits rarely happen.
>
> **ProcureAI** solves this with a **hybrid AI + deterministic verification architecture**: Claude Opus 5.5 plans read-only SQL queries, interprets contract terms, catches traps like not-yet-due rebates, and writes buyer-ready briefs—while deterministic Python code (`agent/verify.py`) independently recomputes every single finding and dollar figure directly from SQLite before anyone sees it. The LLM proposes; deterministic code is the source of truth for numbers."

## Minute 0:45–2:15 — Live Walkthrough of the 8-Workflow Business App
1. **Overview Dashboard:**
   > "The app is organized around procurement, finance, and internal audit workflows—starting with an Executive Overview showing verified compliance exposure, review backlog, and policy/supplier breakdowns. Notice the explicit badge distinguishing **Historical AI Demo Replay** from **Offline Deterministic Pre-Check** and **Private Live AI**, plus a clear note that verified exposure is dollars at risk—not automatically recovered cash."
2. **Data Ingestion & Offline Deterministic Pre-Check:**
   > "In Data Ingestion, users can download schema-compliant CSV templates or load a synthetic sample batch. Uploads go through strict schema, data-type, arithmetic, and foreign-key validation against our supplier and contract master data, compiling into an isolated read-only SQLite snapshot without ever modifying the baseline DB. Public demo visitors can run an **Offline Deterministic Policy Pre-Check** right away at \$0 API cost—catching 5 verified anomalies totaling \$20,438.10—while live Claude execution stays locked server-side so public visitors can never trigger paid API calls."
3. **Human Review Queue & Audit Trail:**
   > "Anything unverified or below 0.80 confidence routes to the Human Review Queue. Reviewers record Approve/Reject decisions with notes and UTC timestamps in an **append-only ledger**, while the original AI finding and deterministic verification record stay 100% immutable in a separate operational SQLite database—and both flow into downloadable Markdown reports and formula-safe CSV exports."

## Minute 2:15–3:30 — Verified Evaluations, Operational Monitoring & Security
1. **Evaluations vs. Operational Monitoring:**
   > "I strictly separate **Evaluations** (labeled accuracy against isolated ground truth) from **Operational Monitoring** (real execution telemetry).
   > - On the **457-row historical baseline** across 3 independent Claude Opus 5.5 audit runs: **100% precision and 100% recall** (26/26 planted issues, \$74,037.25 simulated exposure, mean **\$0.44** and **117s** per audit), plus **10/10 Q&A** and **100% across 108 contract extraction fields**.
   > - On a **fresh, author-constructed 63-row synthetic benchmark** (answer key never exposed to the agent) executed in Phase 4B: **100% precision, 100% recall, and 1.00 F1** (10/10 issues, \$23,936.00 simulated exposure) in **64 seconds** for **\$0.2384**—avoiding both compliant traps and even flagging a PO-date vs. invoice-date rebate edge case on its own. An additional constrained live Ask run (`max_tool_calls=20`) also proved our budget wrap-up works live (`status=budget_exhausted`, preserving all 7 verified findings recorded before the cap).
   > - In **Operational Monitoring**, execution modes are never blended into misleading averages, historical demo replays never inflate paid live API spend, and overlapping findings sharing a PO/invoice are surfaced via gross exposure vs. a conservative overlap-adjusted estimate."
2. **Security & Testing Rigor:**
   > "The agent sits behind a 4-layer read-only database guard (authorized-directory/symlink blocking, `mode=ro`, `guard_sql`, timeout/row cap), strict tool schemas, answer-key isolation, budget-aware bounded retries (with SDK auto-retries disabled so retries never multiply), secret redaction, CSV/Markdown injection sanitization, and session-isolated public demo storage. Everything is backed by **66 offline automated tests** (including adversarial prompt-injection and API-failure mocks), **17/17 developer UAT**, **7/7 owner UAT**, and **0 known CVEs** across 78 packages via `pip-audit`."

## Minute 3:30–4:15 — Implementation Lifecycle & Operational Handover
> "Beyond code, I treated this as a complete AI delivery lifecycle: formal business requirements and feasibility analysis, UAT plans, dependency security assessment, scenario-based ROI modeling (strictly separating measured technical metrics from hypothetical labor assumptions), a user enablement guide with a proposed 30-day adoption plan, and an operational handover runbook. In a production enterprise rollout, the natural next steps would be managed Postgres persistence, SSO/RBAC authentication, and scheduled ERP connectors through the existing MCP/tool layer."
