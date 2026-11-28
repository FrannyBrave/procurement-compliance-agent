# ProcureAI — Operational Monitoring, Reliability & Security Architecture

This document defines ProcureAI's operational telemetry methodology, financial exposure calculation, failure-recovery controls, security boundaries, tested threat scenarios, and deployment/dependency compatibility findings.

---

## 1. Operational Monitoring Architecture & Metric Definitions

All operational metrics are computed centrally in [services/metrics.py](file:///Users/admin/procurement-compliance-agent/services/metrics.py) from real execution records persisted in `OpsStore` ([services/storage.py](file:///Users/admin/procurement-compliance-agent/services/storage.py)).

### 1.1 Execution-Mode Separation
ProcureAI strictly distinguishes three execution modes and **never blends heterogeneous modes into misleading averages**:
1. **Historical AI Demo Replay (`historical_demo`):** Curated baseline runs imported idempotently from `results/demo_*.json`. Never counted as new live execution or paid live API spend.
2. **Offline Deterministic Policy Pre-Check (`deterministic_precheck`):** Rule-based verification over structured SQLite tables and `terms.json` (`$0.00` API cost). Never labeled as LLM-generated output.
3. **Private Live AI Execution (`live`):** Authenticated live Claude runs invoked when server-side gates permit.

When viewing *"All execution modes"* across multiple active modes, duration, cost, and tool-call averages are suppressed in the aggregate banner and displayed strictly per execution mode.

### 1.2 Metric Definitions, Denominators & Limitations

| Metric | Formula & Denominator | Data Source | Limitations |
|---|---|---|---|
| **Execution Success Rate** | `completed_runs / total_runs` (within one execution mode) | `audit_runs.status` | Marked unavailable (`None`) when `total_runs == 0`. |
| **Avg & Median Duration** | `mean(duration_s)`, `median(duration_s)` per mode | `audit_runs.duration_s` | Measures automated runtime only; excludes downstream human review time. |
| **Paid Live API Cost** | `SUM(cost_usd)` where `execution_mode = 'live'` | `audit_runs.cost_usd` | Strictly excludes `historical_demo` replay costs. |
| **Human Escalation Rate** | `escalated_findings / total_findings` (`needs_review = 1`) | `findings.needs_review` | Unavailable when `total_findings == 0`; measures escalation volume, not false-positive rate. |
| **Pending Review Backlog / Completed Decisions** | Count of findings whose latest review status is `pending` vs. `approved`/`rejected` | `findings` + latest `review_decisions` | Derived per `(run_id, finding_id)` without altering immutable findings. |
| **Record Coverage** | Substantiated per mode: `scope_records_count` + `sql_rows_returned` (LLM runs) vs. exact `evaluated_records_count` (deterministic pre-check) | `audit_runs` + trace `run_sql` results | Never reports source table size as rows individually inspected by an SQL-aggregating LLM. |
| **Precision / Recall / F1** | Scored against isolated ground truth (`data/answers/ground_truth.csv`) | `Evaluations` tab only | Intentionally omitted from Operational Monitoring because live transactions lack ground-truth labels. |

---

## 2. Financial Exposure Aggregation Methodology

Implemented in `analyze_exposure()` ([services/metrics.py](file:///Users/admin/procurement-compliance-agent/services/metrics.py)):
1. **Individual finding preservation:** Every verified finding retains its exact deterministically computed dollar amount.
2. **Gross Verified Exposure:** Sum of `computed_amount_usd` across all findings with `verification.status == "verified"`.
3. **Overlap Detection & Deduplicated Estimated Exposure:**
   - PO-level findings (`price_above_contract`, `off_contract`, `expired_contract`) map to their `PO-*` record ID.
   - Invoice-level findings (`invoice_po_mismatch`, `duplicate_invoice`) map via read-only `invoices.po_id` lookup to their parent `PO-*` transaction key when available.
   - When 2+ verified findings reference the same underlying transaction key, the conservative deduplicated exposure takes `max(verified_amount_usd)` for that transaction group and reports the exact `overlap_adjustment_usd` and overlapping finding IDs.
   - Contract-level co-occurrence of `price_above_contract` and `missed_rebate` is surfaced via explicit `rebate_interaction_notes` rather than silently altering rebate math.
4. **Business Distinction:** Both gross and deduplicated figures represent **verified compliance exposure (dollars at risk)**, never automatically realized cash recovery or net business savings.

---

## 3. Reliability, Retries & Error Handling

- **Bounded Retries ([agent/loop.py](file:///Users/admin/procurement-compliance-agent/agent/loop.py), [agent/config.py](file:///Users/admin/procurement-compliance-agent/agent/config.py)):**
  - Retries **only** genuinely transient failures (`RateLimitError`, `APITimeoutError`, `APIConnectionError`, HTTP `429/500/502/503/529`), up to `MAX_API_RETRIES = 2` with capped exponential backoff (`<= 8s`), and only when `cost_usd < max_cost_usd` and `tool_calls < max_tool_calls`.
  - **Never retries** non-retryable failures (`AuthenticationError`, `PermissionDeniedError`, `BadRequestError`, `PermissionError`, `KeyboardInterrupt`).
- **Partial-Finding Preservation:** On failed, interrupted (`KeyboardInterrupt`), truncated (`max_tokens`), refused, or budget-exhausted runs, any findings already verified and recorded in `RunState` are preserved and clearly tagged as coming from an incomplete run (`status != "completed"`).
- **UI & Service Resilience:** Malformed API responses, unexpected tool exceptions, report generation failures, and operational storage initialization errors are caught and presented with concise business-friendly messages while logging redacted diagnostics to `operational_events`.

---

## 4. Security Boundaries, Tested Threats & Known Limitations

### 4.1 Enforced Security Boundaries
- **4-Layer Agent Database Boundary ([agent/db.py](file:///Users/admin/procurement-compliance-agent/agent/db.py)):**
  1. Authorized-path check blocks symlinks, `procureai_ops.db`/`ops.db`, `data/answers/`, arbitrary non-`procurement.db` files, and cross-session snapshots outside `RunState.authorized_db_dir`.
  2. SQLite URI `mode=ro` + `PRAGMA query_only = ON`.
  3. `guard_sql()` allows only a single `SELECT`/`WITH` query without write/admin keywords.
  4. 5-second progress-handler timeout + 200-row cap.
- **Programmatic Scope & Tool Enforcement ([agent/tools.py](file:///Users/admin/procurement-compliance-agent/agent/tools.py)):** Strict closed tool schemas (`strict: True`, `additionalProperties: False`), allowlisted contract IDs (`^C\d{2}$`), programmatic `allowed_issue_types` enforcement in `record_finding`, draft-only supplier emails, and deterministic code verification in `agent/verify.py`.
- **Server-Side Live API Block ([agent/config.py](file:///Users/admin/procurement-compliance-agent/agent/config.py), [agent/loop.py](file:///Users/admin/procurement-compliance-agent/agent/loop.py)):** When `PROCUREAI_PUBLIC_DEMO=1`, `AGENT_DISABLE_LIVE=1`, or `ANTHROPIC_API_KEY` is missing/placeholder, `run_agent()` raises `PermissionError` before instantiating an Anthropic client—UI state cannot override it.
- **Public Demo Isolation ([services/storage.py](file:///Users/admin/procurement-compliance-agent/services/storage.py)):** Session-scoped temp SQLite DBs and upload directories under `state/sessions/<session_id>/` with heartbeat-protected TTL cleanup that skips symlinks and never deletes active sessions.
- **Export & Log Hygiene ([services/security.py](file:///Users/admin/procurement-compliance-agent/services/security.py)):** Secret redaction (`sk-ant-...`, `Bearer ...`, active env key) on all operational events and error messages; CSV formula neutralization (`=`, `+`, `-`, `@`) on exported text cells; HTML/pipe escaping (`sanitize_markdown_text`) in Markdown reports.

### 4.2 Tested Adversarial Scenarios (Offline Automated Tests)
Verified in [tests/test_reliability_and_security.py](file:///Users/admin/procurement-compliance-agent/tests/test_reliability_and_security.py) and [tests/test_ingestion.py](file:///Users/admin/procurement-compliance-agent/tests/test_ingestion.py):
- Malicious prompt-injection text in uploaded CSV fields + scripted compromised LLM attempting SQL write (`DROP TABLE`), answer-key path traversal (`../../data/answers/ground_truth.csv`), unknown external email tool, out-of-scope finding recording, and fabricated dollar inflation (`$999,999`) — all 5 contained programmatically.
- Cross-session snapshot access attempt, symlinked DB path, arbitrary host DB path, operational DB access, and evaluation answer-key access — all blocked by `SQLRejected`.
- Server-side live API blocking under `PROCUREAI_PUBLIC_DEMO=1`, `AGENT_DISABLE_LIVE=1`, and placeholder API keys.
- Secret leakage in error logs, CSV formula injection, and HTML injection in Markdown reports.

### 4.3 Known Security Limitations (Honest Scope Disclosure)
- **Tested scenarios ≠ universal guarantee:** Prompt-injection defenses above enforce hard tool, scope, and verification boundaries, but subtle phrasing attacks in free-text fields could still degrade an LLM's narrative brief quality (though they cannot mutate data, invent record IDs, or falsify deterministically verified amounts).
- **No user authentication / SSO:** Reviewer identifiers are self-declared strings explicitly labeled as non-authenticated.
- **Cloud ephemeral storage:** On Streamlit Community Cloud, container restarts wipe local session SQLite files (mitigated by idempotent re-seeding of historical demo runs).

---

## 5. Dependency & Deployment Compatibility Findings

- **Direct dependency audit (`pip check` & AST import scan):** Zero broken requirements. `pydantic>=2.10,<3` (directly imported by `agent/extract_terms.py`, installed `2.14.4`) is now explicitly declared in [requirements.txt](file:///Users/admin/procurement-compliance-agent/requirements.txt). No unnecessary packages were added.
- **Streamlit Community Cloud Python compatibility:** Streamlit Community Cloud supports all released Python versions actively receiving security updates (default `3.12`; `3.13` and `3.14` selectable via **Advanced settings → Python version** in the Community Cloud dashboard; `runtime.txt` is ignored by Community Cloud). All ProcureAI code and `requirements.txt` constraints are portable across Python `3.12`–`3.14` (verified locally on `Python 3.14.8` with prebuilt arm64 wheels).
- **Security deployment note:** Deploy publicly with `PROCUREAI_PUBLIC_DEMO=1` and **no `ANTHROPIC_API_KEY`** configured in hosting secrets so public visitors have zero ability to trigger paid API calls.
