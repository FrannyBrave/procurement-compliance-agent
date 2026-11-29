"""Centralized operational metrics and financial exposure aggregation service.

Design principles:
- Strictly separates execution modes (`live`, `deterministic_precheck`, `historical_demo`) so
  zero-cost offline pre-checks and saved historical replays never distort live AI averages or
  paid API spend totals.
- Distinguishes gross findings-based verified exposure from a conservative overlap-adjusted estimate
  when findings reference overlapping purchase order, invoice, or rebate transactions.
- Never reports live precision, recall, or F1 scores without ground-truth labels.
- Returns None (explicitly unavailable) rather than inventing values when denominators are zero.
"""

from __future__ import annotations

from pathlib import Path
import statistics

from agent import config, db
from .storage import EXECUTION_MODES, OpsStore

FAILED_STATUSES = frozenset({"error", "refusal", "max_tokens"})
INCOMPLETE_STATUSES = frozenset({"interrupted", "budget_exhausted", "running"})

METRIC_DEFINITIONS: list[dict] = [
    {
        "metric": "Execution Success Rate",
        "formula": "completed_runs / total_runs (within a single execution mode)",
        "source": "audit_runs.status",
        "limitations": "Unavailable when total_runs == 0. Never blended across live, pre-check, and historical replay.",
    },
    {
        "metric": "Avg & Median Duration (s)",
        "formula": "mean(duration_s) and median(duration_s) per execution mode",
        "source": "audit_runs.duration_s",
        "limitations": "Measures automated execution only; excludes downstream human review time.",
    },
    {
        "metric": "Live Paid API Cost vs. Historical Replay Cost",
        "formula": "SUM(cost_usd) filtered strictly to execution_mode = 'live'",
        "source": "audit_runs.cost_usd",
        "limitations": "Historical demo replay costs reflect saved baseline runs and are never counted as new live spend.",
    },
    {
        "metric": "Human Escalation Rate",
        "formula": "escalated_findings / total_findings (findings with needs_review = 1)",
        "source": "findings.needs_review",
        "limitations": "Unavailable when total_findings == 0. Measures escalation volume, not false-positive rate.",
    },
    {
        "metric": "Pending Review Backlog / Completed Decisions",
        "formula": "Count of findings whose latest review status is 'pending' vs. 'approved'/'rejected'",
        "source": "findings + latest review_decisions row per (run_id, finding_id)",
        "limitations": "Reflects latest state per finding across recorded runs in the selected mode.",
    },
    {
        "metric": "Gross vs. Conservative Overlap-Adjusted Exposure",
        "formula": "Gross = SUM(verified_amount_usd); findings sharing any PO/invoice/rebate key (directly or transitively) form a group counted at max(verified_amount_usd)",
        "source": "findings (status = 'verified') + read-only invoices.po_id mapping",
        "limitations": "The overlap-adjusted figure is a conservative estimate, not exact deduplication (it may understate independent impacts within a group). Detected exposure is NOT recovered cash. Quarterly rebate interactions with PO overcharges are noted separately rather than silently adjusted.",
    },
    {
        "metric": "Precision, Recall, F1",
        "formula": "Scored against isolated ground truth in data/answers/ground_truth.csv",
        "source": "Evaluations workflow only (evals/run_eval.py)",
        "limitations": "Intentionally omitted from live Operational Monitoring because live transactions lack ground-truth labels.",
    },
]


def po_lookup_for_dataset(db_path: Path | None = None, authorized_dir: Path | None = None) -> dict[str, str]:
    """Read-only mapping of invoice_id -> po_id for cross-record overlap detection."""
    try:
        rows = db.fetch_all("SELECT invoice_id, po_id FROM invoices", db_path=db_path, authorized_dir=authorized_dir)
        return {r["invoice_id"]: r["po_id"] for r in rows if r.get("invoice_id") and r.get("po_id")}
    except Exception:
        return {}


def _transaction_keys(f: dict, po_map: dict[str, str]) -> set[str]:
    """Underlying transaction keys a finding touches.

    PO-level findings -> their PO IDs; invoice-level findings -> the parent PO of each invoice when the
    mapping is known (else the invoice ID); missed_rebate -> its contract:quarter key.
    """
    rec_ids = [str(r) for r in (f.get("record_ids") or []) if str(r).strip()]
    if f.get("issue_type") in ("invoice_po_mismatch", "duplicate_invoice"):
        return {po_map.get(rid, rid) for rid in rec_ids}
    return set(rec_ids)


def _overlap_kind(group: list[dict], keys_by_fid: dict[str, set[str]]) -> str:
    """Describe how the findings in one connected group overlap (for transparent disclosure)."""
    key_sets = [frozenset(keys_by_fid[f["finding_id"]]) for f in group]
    if len(set(key_sets)) == 1:
        return "identical_transactions"
    ordered = sorted(key_sets, key=len)
    if all(ordered[i] <= ordered[i + 1] for i in range(len(ordered) - 1)):
        return "nested_subset"
    return "partial_overlap"


def analyze_exposure(findings: list[dict], po_for_invoice: dict[str, str] | None = None) -> dict:
    """Compute gross verified exposure and a conservative overlap-adjusted estimate.

    - Every individual finding keeps its own verified dollar amount; gross exposure is their sum.
    - Each verified finding is mapped to the set of underlying transaction keys it touches (see
      _transaction_keys). Findings that share any key - directly or through a chain of shared keys -
      form one overlap group (connected components, so supersets and partial overlaps are caught).
    - A group with one finding is independent and contributes its full amount (exact).
    - A group with 2+ findings contributes max(verified amount) as a CONSERVATIVE ESTIMATE. This avoids
      double counting a shared transaction but is not an exact economic deduplication: when findings
      in a group also carry independent impacts (e.g. a partial overlap [A,B] + [B,C], or a duplicate
      payment plus a price overcharge on the same PO) the true figure lies between the estimate and gross.
    - `estimate_is_exact` is True only when no overlap groups exist.
    """
    po_map = po_for_invoice or {}
    verified = [
        f for f in findings
        if (f.get("verification") or {}).get("status") == "verified"
        and (f.get("verification") or {}).get("computed_amount_usd") is not None
    ]
    gross = round(sum(float(f["verification"]["computed_amount_usd"]) for f in verified), 2)

    # Give every verified finding a stable identifier and its transaction-key set.
    keyed: list[tuple[str, dict]] = []
    for i, f in enumerate(verified):
        fid = str(f.get("finding_id") or f"#{i}")
        keyed.append((fid, {**f, "finding_id": fid}))
    keys_by_fid = {fid: (_transaction_keys(f, po_map) or {f"finding:{fid}"}) for fid, f in keyed}

    # Union-find over findings that share a transaction key.
    parent = {fid: fid for fid, _ in keyed}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    owner_of_key: dict[str, str] = {}
    for fid, _ in keyed:
        for k in keys_by_fid[fid]:
            if k in owner_of_key:
                parent[find(fid)] = find(owner_of_key[k])
            else:
                owner_of_key[k] = fid

    groups: dict[str, list[dict]] = {}
    for fid, f in keyed:
        groups.setdefault(find(fid), []).append(f)

    estimate = 0.0
    overlaps: list[dict] = []
    for grp in sorted(groups.values(), key=lambda g: sorted(f["finding_id"] for f in g)):
        amounts = [float(f["verification"]["computed_amount_usd"]) for f in grp]
        if len(grp) == 1:
            estimate += amounts[0]
            continue
        group_gross = round(sum(amounts), 2)
        group_est = round(max(amounts), 2)
        estimate += group_est
        tx_keys = sorted(set().union(*(keys_by_fid[f["finding_id"]] for f in grp)))
        overlaps.append({
            "transaction_key": ";".join(tx_keys),
            "finding_ids": [f["finding_id"] for f in grp],
            "issue_types": [f["issue_type"] for f in grp],
            "overlap_kind": _overlap_kind(grp, keys_by_fid),
            "gross_usd": group_gross,
            "deduplicated_usd": group_est,          # conservative estimate (max), not exact
            "overlap_adjustment_usd": round(group_gross - group_est, 2),
        })

    estimate = round(estimate, 2)
    overlap_adj = round(gross - estimate, 2)

    # Flag contract-level rebate/overcharge interaction transparently without altering amounts
    price_contracts = {f.get("contract_id") for f in verified if f.get("issue_type") == "price_above_contract" and f.get("contract_id")}
    rebate_notes = []
    for f in verified:
        if f.get("issue_type") == "missed_rebate" and f.get("contract_id") in price_contracts:
            rebate_notes.append(
                f"Contract {f['contract_id']} has both price_above_contract and missed_rebate findings; "
                "adjusting PO prices downward could slightly reduce quarterly spend used for rebate calculation."
            )

    if overlaps:
        note = (
            f"{len(overlaps)} group(s) of verified findings reference overlapping PO/invoice/rebate transactions "
            f"(directly or through a chain of shared records). Gross sum ${gross:,.2f}; conservative overlap-adjusted "
            f"estimate ${estimate:,.2f} (each overlapping group counted at its largest single finding). "
            "This is an estimate, not exact deduplication: it may understate exposure when findings in a group carry "
            "independent impacts, and gross may overstate it. Detected exposure represents simulated/verified "
            "dollars at risk, not realized loss or recovered cash."
        )
    else:
        note = (
            f"No overlapping transactions across {len(verified)} verified finding(s); gross sum and overlap-adjusted "
            f"figure are both ${gross:,.2f} (findings are independent and preserved in full). "
            "Detected exposure represents simulated/verified dollars at risk, not realized loss or recovered cash."
        )

    return {
        "verified_finding_count": len(verified),
        "gross_verified_exposure_usd": gross,
        "deduplicated_exposure_usd": estimate,      # backward-compatible key: conservative overlap-adjusted estimate
        "conservative_exposure_estimate_usd": estimate,
        "estimate_is_exact": not overlaps,
        "overlap_adjustment_usd": overlap_adj,
        "overlap_count": len(overlaps),
        "overlapping_transactions": overlaps,
        "rebate_interaction_notes": rebate_notes,
        "methodology_note": note,
    }


def _classify_run_error(run: dict) -> str | None:
    status = run.get("status", "")
    if status == "completed":
        return None
    if status in ("refusal", "max_tokens", "budget_exhausted", "interrupted"):
        return status
    msg = (run.get("error_message") or "").lower()
    if "rate limit" in msg:
        return "rate_limit"
    if "timed out" in msg or "timeout" in msg:
        return "timeout"
    if "authentication" in msg or "permission denied" in msg or "api key" in msg:
        return "authentication"
    if "network" in msg or "connection" in msg:
        return "network"
    if "malformed" in msg or "unexpected" in msg:
        return "invalid_response"
    return "api_or_runtime_error"


def compute_mode_metrics(
    runs: list[dict],
    findings_by_run: dict[str, list[dict]],
    events: list[dict],
    po_for_invoice_by_dataset: dict[str, dict[str, str]] | None = None,
) -> dict:
    """Compute substantiated operational metrics for a single homogeneous set of runs."""
    total_runs = len(runs)
    successful = sum(1 for r in runs if r["status"] == "completed")
    failed = sum(1 for r in runs if r["status"] in FAILED_STATUSES)
    incomplete = sum(1 for r in runs if r["status"] in INCOMPLETE_STATUSES)

    durations = [float(r["duration_s"]) for r in runs]
    costs = [float(r["cost_usd"]) for r in runs]
    tool_calls = [int(r["tool_calls"]) for r in runs]
    run_ids_set = {r["run_id"] for r in runs}

    all_findings = [f for r in runs for f in findings_by_run.get(r["run_id"], [])]
    total_findings = len(all_findings)
    verified_findings = sum(1 for f in all_findings if (f.get("verification") or {}).get("status") == "verified")
    escalated_findings = sum(1 for f in all_findings if f.get("needs_review"))
    pending_backlog = sum(1 for f in all_findings if f.get("review_status") == "pending")
    completed_reviews = sum(1 for f in all_findings if f.get("review_status") in ("approved", "rejected"))
    decision_events = sum(len(f.get("decision_history") or []) for f in all_findings)

    # Latest compliance run exposure (never summed across repeated audits of the same dataset)
    compliance_runs = [r for r in runs if r["mode"] in ("audit", "precheck")]
    latest = compliance_runs[0] if compliance_runs else (runs[0] if runs else None)
    if latest:
        po_map = (po_for_invoice_by_dataset or {}).get(latest["dataset_id"])
        latest_exp = analyze_exposure(findings_by_run.get(latest["run_id"], []), po_for_invoice=po_map)
    else:
        latest_exp = analyze_exposure([])

    # Error categories from both failed/incomplete runs and operational_events
    errors_by_cat: dict[str, int] = {}
    for r in runs:
        cat = _classify_run_error(r)
        if cat:
            errors_by_cat[cat] = errors_by_cat.get(cat, 0) + 1
    for ev in events:
        if ev.get("level") in ("ERROR", "WARNING"):
            ev_rid = ev.get("run_id") or ""
            if not ev_rid or ev_rid in run_ids_set:
                cat = ev.get("category") or "other"
                errors_by_cat[cat] = errors_by_cat.get(cat, 0) + 1

    models_observed = sorted({f"{r['model']} ({r['effort']})" for r in runs})

    return {
        "total_runs": total_runs,
        "successful_runs": successful,
        "failed_runs": failed,
        "incomplete_runs": incomplete,
        "execution_success_rate": round(successful / total_runs, 4) if total_runs else None,
        "avg_duration_s": round(statistics.mean(durations), 2) if durations else None,
        "median_duration_s": round(statistics.median(durations), 2) if durations else None,
        "total_cost_usd": round(sum(costs), 4),
        "avg_cost_usd": round(statistics.mean(costs), 4) if costs else None,
        "total_input_tokens": sum(int(r["input_tokens"]) for r in runs),
        "total_output_tokens": sum(int(r["output_tokens"]) for r in runs),
        "total_cache_read_tokens": sum(int(r["cache_read_tokens"]) for r in runs),
        "total_tool_calls": sum(tool_calls),
        "avg_tool_calls": round(statistics.mean(tool_calls), 1) if tool_calls else None,
        "total_findings": total_findings,
        "avg_findings_per_run": round(total_findings / total_runs, 2) if total_runs else None,
        "verified_findings": verified_findings,
        "escalated_findings": escalated_findings,
        "human_escalation_rate": round(escalated_findings / total_findings, 4) if total_findings else None,
        "pending_review_backlog": pending_backlog,
        "completed_review_decisions": completed_reviews,
        "total_decision_events": decision_events,
        "latest_run_id": latest["run_id"] if latest else None,
        "latest_exposure": latest_exp,
        "errors_by_category": errors_by_cat,
        "models_observed": models_observed,
    }


def build_monitoring_snapshot(store: OpsStore, execution_mode: str | None = None) -> dict:
    """Build a complete, execution-mode-separated monitoring snapshot from OpsStore."""
    all_runs = store.list_runs(limit=500)
    findings_by_run = store.get_all_findings_by_run([r["run_id"] for r in all_runs])
    events = store.list_events(limit=500)

    # Build invoice->PO map per dataset for accurate cross-record overlap detection
    po_maps: dict[str, dict[str, str]] = {"baseline": po_lookup_for_dataset(config.DB_PATH)}
    for ds in store.list_datasets():
        p = Path(ds["db_path"])
        if p.exists():
            po_maps[ds["dataset_id"]] = po_lookup_for_dataset(p, authorized_dir=store.uploads_dir)

    by_mode = {}
    for em in EXECUTION_MODES:
        mode_runs = [r for r in all_runs if r["execution_mode"] == em]
        by_mode[em] = compute_mode_metrics(mode_runs, findings_by_run, events, po_for_invoice_by_dataset=po_maps)

    filtered_runs = [r for r in all_runs if not execution_mode or r["execution_mode"] == execution_mode]
    selected = (
        by_mode[execution_mode]
        if execution_mode in by_mode
        else compute_mode_metrics(filtered_runs, findings_by_run, events, po_for_invoice_by_dataset=po_maps)
    )

    # When viewing 'all', prevent misleading blended duration/cost/tool averages across heterogeneous modes.
    blended_warning = None
    if not execution_mode:
        active_modes = [em for em in EXECUTION_MODES if by_mode[em]["total_runs"] > 0]
        if len(active_modes) > 1:
            selected = dict(selected)
            selected["avg_duration_s"] = None
            selected["median_duration_s"] = None
            selected["avg_cost_usd"] = None
            selected["avg_tool_calls"] = None
            blended_warning = (
                "Execution modes are active across multiple engines (e.g., offline deterministic pre-checks, "
                "historical AI replays, and/or live AI). Averages for duration, cost, and tool calls are "
                "reported per execution mode below rather than blended."
            )

    trend_rows = [
        {
            "run_id": r["run_id"],
            "started_at": r["started_at"],
            "execution_mode": r["execution_mode"],
            "mode": r["mode"],
            "dataset_id": r["dataset_id"],
            "status": r["status"],
            "model": r["model"],
            "effort": r["effort"],
            "duration_s": r["duration_s"],
            "cost_usd": r["cost_usd"],
            "tool_calls": r["tool_calls"],
            "input_tokens": r["input_tokens"],
            "output_tokens": r["output_tokens"],
            "findings_count": r["findings_count"],
            "escalated_count": r["escalated_count"],
            "escalation_rate": r["escalation_rate"],
            "verified_exposure_usd": r["verified_exposure_usd"],
            "scope_records_count": r["scope_records_count"],
            "sql_rows_returned": r["sql_rows_returned"],
            "evaluated_records_count": r["evaluated_records_count"],
            "error_message": r["error_message"],
        }
        for r in reversed(filtered_runs)
    ]

    return {
        "execution_mode_filter": execution_mode or "all",
        "selected": selected,
        "by_mode": by_mode,
        "blended_warning": blended_warning,
        "paid_live_api_cost_usd": by_mode["live"]["total_cost_usd"],
        "historical_replay_cost_usd": by_mode["historical_demo"]["total_cost_usd"],
        "deterministic_precheck_cost_usd": by_mode["deterministic_precheck"]["total_cost_usd"],
        "trend_rows": trend_rows,
        "events": events,
        "config_snapshot": {
            "model": config.MODEL,
            "effort": config.EFFORT,
            "max_tool_calls": config.MAX_TOOL_CALLS,
            "max_cost_usd": config.MAX_COST_USD,
            "max_api_retries": config.MAX_API_RETRIES,
            "api_timeout_s": config.API_TIMEOUT_SECONDS,
            "review_confidence_threshold": config.REVIEW_CONFIDENCE_THRESHOLD,
            "public_demo_mode": config.is_public_demo(),
            "storage_mode": "session_isolated_temp_sqlite" if store.is_session_isolated else "local_persistent_sqlite",
        },
        "metric_definitions": METRIC_DEFINITIONS,
    }
