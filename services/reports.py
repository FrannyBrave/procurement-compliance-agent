"""Business-ready audit report and formula-safe CSV export generation."""

from __future__ import annotations

import csv
import io

from .security import sanitize_csv_cell

ISSUE_LABELS = {
    "price_above_contract": "Price above contract",
    "off_contract": "Off-contract spend",
    "expired_contract": "Expired contract",
    "invoice_po_mismatch": "Invoice ≠ PO",
    "duplicate_invoice": "Duplicate invoice",
    "missed_rebate": "Missed rebate",
}

EXECUTION_MODE_LABELS = {
    "historical_demo": "Historical AI Demo Replay (Saved Baseline Run)",
    "deterministic_precheck": "Offline Deterministic Policy Pre-Check (No Live AI Call)",
    "live": "Live Claude AI Execution",
}


def build_findings_csv(findings: list[dict], supplier_names: dict[str, str]) -> str:
    """Export findings with immutable AI/verifier columns + latest human review columns, neutralizing CSV formulas."""
    fieldnames = [
        "finding_id",
        "issue_type",
        "issue_label",
        "supplier_id",
        "supplier_name",
        "contract_id",
        "record_ids",
        "claimed_amount_usd",
        "verified_amount_usd",
        "verification_status",
        "confidence",
        "needs_review",
        "initial_review_status",
        "current_review_status",
        "reviewer_id_self_declared",
        "review_decided_at_utc",
        "review_notes",
        "contract_clause",
        "evidence",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    for f in findings:
        v = f.get("verification") or {}
        sid = f.get("supplier_id") or ""
        writer.writerow({
            "finding_id": sanitize_csv_cell(f.get("finding_id", "")),
            "issue_type": sanitize_csv_cell(f.get("issue_type", "")),
            "issue_label": sanitize_csv_cell(ISSUE_LABELS.get(f.get("issue_type", ""), f.get("issue_type", ""))),
            "supplier_id": sanitize_csv_cell(sid),
            "supplier_name": sanitize_csv_cell(supplier_names.get(sid, sid)),
            "contract_id": sanitize_csv_cell(f.get("contract_id", "")),
            "record_ids": sanitize_csv_cell(";".join(f.get("record_ids") or [])),
            "claimed_amount_usd": round(float(f.get("amount_at_risk_usd") or 0.0), 2),
            "verified_amount_usd": "" if v.get("computed_amount_usd") is None else round(float(v["computed_amount_usd"]), 2),
            "verification_status": sanitize_csv_cell(v.get("status", "")),
            "confidence": round(float(f.get("confidence") or 0.0), 3),
            "needs_review": bool(f.get("needs_review")),
            "initial_review_status": sanitize_csv_cell(f.get("initial_review_status", f.get("review_status", ""))),
            "current_review_status": sanitize_csv_cell(f.get("review_status", "")),
            "reviewer_id_self_declared": sanitize_csv_cell(f.get("latest_reviewer_id", "")),
            "review_decided_at_utc": sanitize_csv_cell(f.get("latest_decided_at", "")),
            "review_notes": sanitize_csv_cell(f.get("latest_review_notes", "")),
            "contract_clause": sanitize_csv_cell(f.get("contract_clause", "")),
            "evidence": sanitize_csv_cell(f.get("evidence", "")),
        })
    return buf.getvalue()


def build_markdown_report(run: dict, findings: list[dict], supplier_names: dict[str, str]) -> str:
    """Generate a traceable, business-ready Markdown compliance audit report."""
    mode_label = EXECUTION_MODE_LABELS.get(run.get("execution_mode", ""), run.get("execution_mode", "Unknown"))
    verified = [f for f in findings if (f.get("verification") or {}).get("status") == "verified"]
    verified_usd = sum(float(f["verification"]["computed_amount_usd"] or 0.0) for f in verified)
    approved = sum(1 for f in findings if f.get("review_status") == "approved")
    rejected = sum(1 for f in findings if f.get("review_status") == "rejected")
    pending = sum(1 for f in findings if f.get("review_status") == "pending")
    auto_acc = sum(1 for f in findings if f.get("review_status") == "auto_accepted")

    # Aggregates by policy and supplier
    by_type: dict[str, list[float]] = {}
    by_supplier: dict[str, list[float]] = {}
    for f in findings:
        amt = float((f.get("verification") or {}).get("computed_amount_usd") or 0.0)
        by_type.setdefault(f["issue_type"], []).append(amt)
        sname = supplier_names.get(f.get("supplier_id", ""), f.get("supplier_id", "Unknown"))
        by_supplier.setdefault(sname, []).append(amt)

    lines = [
        "# ProcureAI — Compliance Audit Report",
        "",
        f"> **Execution Mode:** {mode_label}",
        "> **Synthetic Data Notice:** Detected amounts represent **verified compliance exposure**, not automatically recovered cash.",
        "",
        "## 1. Run Metadata",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Run ID | `{run.get('run_id', '')}` |",
        f"| Execution Mode | {mode_label} |",
        f"| Dataset | {run.get('dataset_label', 'Baseline Synthetic Dataset')} (`{run.get('dataset_id', 'baseline')}`) |",
        f"| Status | `{run.get('status', '')}` |",
        f"| Engine / Model | `{run.get('model', '')}` (effort: `{run.get('effort', 'n/a')}`) |",
        f"| Started (UTC) | {run.get('started_at', '')} |",
        f"| Duration | {run.get('duration_s', 0)}s |",
        f"| API Cost | ${float(run.get('cost_usd') or 0.0):.4f} |",
        f"| Tool Calls / Turns | {run.get('tool_calls', 0)} tool calls / {run.get('turns', 0)} turns |",
        f"| Record Coverage | {run.get('evaluated_records_note', 'Not recorded')} |",
        "",
        "## 2. Executive Exposure & Review Summary",
        "",
        f"- **Total findings recorded:** {len(findings)} ({len(verified)} deterministically verified)",
        f"- **Verified compliance exposure:** **${verified_usd:,.2f}**",
        f"- **Human review status:** {approved} approved · {rejected} rejected · {pending} pending review · {auto_acc} auto-accepted",
        "",
        "### Exposure by Policy Type",
        "",
        "| Policy Type | Findings | Verified / Computed Exposure (USD) |",
        "|---|---:|---:|",
    ]
    for issue_type, amounts in sorted(by_type.items(), key=lambda kv: sum(kv[1]), reverse=True):
        lines.append(f"| {ISSUE_LABELS.get(issue_type, issue_type)} | {len(amounts)} | ${sum(amounts):,.2f} |")
    if not by_type:
        lines.append("| *(No findings)* | 0 | $0.00 |")

    lines += [
        "",
        "### Exposure by Supplier",
        "",
        "| Supplier | Findings | Verified / Computed Exposure (USD) |",
        "|---|---:|---:|",
    ]
    for sname, amounts in sorted(by_supplier.items(), key=lambda kv: sum(kv[1]), reverse=True):
        lines.append(f"| {sname} | {len(amounts)} | ${sum(amounts):,.2f} |")
    if not by_supplier:
        lines.append("| *(No findings)* | 0 | $0.00 |")

    lines += [
        "",
        "## 3. Detailed Traceable Findings",
        "",
        "| ID | Policy | Supplier | Record IDs | Claimed ($) | Verified ($) | Check | Review Status | Reviewer (Self-Declared) | Policy Reference |",
        "|---|---|---|---|---:|---:|---|---|---|---|",
    ]
    for f in findings:
        v = f.get("verification") or {}
        sname = supplier_names.get(f.get("supplier_id", ""), f.get("supplier_id", ""))
        v_amt = "—" if v.get("computed_amount_usd") is None else f"${float(v['computed_amount_usd']):,.2f}"
        clause = (f.get("contract_clause") or "—").replace("|", "/")
        lines.append(
            f"| {f['finding_id']} | {ISSUE_LABELS.get(f['issue_type'], f['issue_type'])} | {sname} | "
            f"{', '.join(f.get('record_ids') or [])} | ${float(f.get('amount_at_risk_usd') or 0.0):,.2f} | "
            f"{v_amt} | {v.get('status', '')} | {f.get('review_status', '')} | "
            f"{f.get('latest_reviewer_id') or '—'} | {clause} |"
        )
    if not findings:
        lines.append("| — | *(No compliance findings recorded)* | — | — | $0.00 | $0.00 | — | — | — | — |")

    # Human review audit trail
    decisions = [
        (f["finding_id"], d)
        for f in findings
        for d in (f.get("decision_history") or [])
    ]
    lines += ["", "## 4. Human Review Decision Audit Trail", ""]
    if decisions:
        lines += [
            "*Note: Reviewer identifiers are self-declared names/initials (not authenticated enterprise SSO identities). Original AI findings and deterministic verification results remain immutable.*",
            "",
            "| Timestamp (UTC) | Finding | Reviewer | Decision | Notes |",
            "|---|---|---|---|---|",
        ]
        for fid, d in decisions:
            note = (d.get("notes") or "—").replace("|", "/").replace("\n", " ")
            lines.append(f"| {d['decided_at']} | {fid} | {d['reviewer_id']} | {d['decision']} | {note} |")
    else:
        lines.append("No manual human review decisions have been recorded for this run yet.")

    if run.get("final_text"):
        lines += ["", "## 5. Original Run Brief", "", run["final_text"]]

    return "\n".join(lines) + "\n"
