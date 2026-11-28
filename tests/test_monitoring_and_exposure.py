"""Offline tests for centralized operational metrics, execution-mode separation,
empty states, financial exposure overlap deduplication, and sanitized Markdown reports.
"""

from __future__ import annotations

import pytest

from services.metrics import analyze_exposure, build_monitoring_snapshot, compute_mode_metrics
from services.reports import build_markdown_report
from services.storage import OpsStore


def _make_finding(fid: str, issue_type: str, record_ids: list[str], amount: float,
                  contract_id: str = "C01", status: str = "verified", needs_review: bool = False) -> dict:
    return {
        "finding_id": fid,
        "issue_type": issue_type,
        "supplier_id": "S01",
        "contract_id": contract_id,
        "record_ids": record_ids,
        "amount_at_risk_usd": amount,
        "evidence": f"Evidence for {fid}",
        "contract_clause": "Section 2",
        "confidence": 0.9 if not needs_review else 0.65,
        "needs_review": needs_review,
        "review_status": "pending" if needs_review else "auto_accepted",
        "verification": {"status": status, "computed_amount_usd": amount, "notes": []},
    }


def _make_run(run_id: str, *, mode: str = "audit", status: str = "completed",
              duration_s: float = 10.0, cost_usd: float = 0.0, tool_calls: int = 0,
              findings: list[dict] | None = None, error: str = "") -> dict:
    return {
        "run_id": run_id,
        "mode": mode,
        "model": "claude-opus-5-5" if cost_usd > 0 else "deterministic-rules-v1",
        "effort": "medium" if cost_usd > 0 else "n/a",
        "status": status,
        "duration_s": duration_s,
        "tool_calls": tool_calls,
        "turns": 4 if tool_calls else 0,
        "input_tokens": 1000 if cost_usd > 0 else 0,
        "output_tokens": 250 if cost_usd > 0 else 0,
        "cache_read_tokens": 0,
        "cost_usd": cost_usd,
        "started_at": "2026-11-28T16:00:00+00:00",
        "final_text": "Brief",
        "findings": findings or [],
        "trace": [],
        "drafts": [],
        "error": error,
    }


def test_zero_run_and_empty_data_conditions(tmp_path):
    store = OpsStore(db_path=tmp_path / "ops.db", uploads_dir=tmp_path / "uploads")
    snap = build_monitoring_snapshot(store)
    sel = snap["selected"]
    assert sel["total_runs"] == 0
    assert sel["execution_success_rate"] is None
    assert sel["human_escalation_rate"] is None
    assert sel["avg_duration_s"] is None
    assert sel["median_duration_s"] is None
    assert sel["avg_cost_usd"] is None
    assert sel["pending_review_backlog"] == 0
    assert snap["paid_live_api_cost_usd"] == 0.0
    assert snap["historical_replay_cost_usd"] == 0.0


def test_execution_mode_separation_and_historical_replay_accounting(tmp_path):
    store = OpsStore(db_path=tmp_path / "ops.db", uploads_dir=tmp_path / "uploads")
    # 1. Historical demo replay ($0.48 saved baseline — MUST NOT count as paid live API spend)
    store.save_run(
        _make_run("demo-1", status="completed", duration_s=119.0, cost_usd=0.48, tool_calls=43,
                  findings=[_make_finding("F-001", "expired_contract", ["PO-1"], 9400.0, needs_review=True)]),
        execution_mode="historical_demo",
    )
    # 2. Offline deterministic pre-check ($0.00, 0.05s)
    store.save_run(
        _make_run("pre-1", mode="precheck", status="completed", duration_s=0.05, cost_usd=0.0, tool_calls=0,
                  findings=[_make_finding("F-001", "price_above_contract", ["PO-2"], 500.0)]),
        execution_mode="deterministic_precheck",
    )
    # 3. Private live AI runs (one completed, one failed rate limit, one interrupted)
    store.save_run(
        _make_run("live-1", status="completed", duration_s=80.0, cost_usd=0.35, tool_calls=30,
                  findings=[_make_finding("F-001", "price_above_contract", ["PO-3"], 400.0, needs_review=True)]),
        execution_mode="live",
    )
    store.save_run(
        _make_run("live-2", status="error", duration_s=12.0, cost_usd=0.05, tool_calls=4,
                  error="Rate limit exceeded after 2 retries"),
        execution_mode="live",
    )
    store.save_run(
        _make_run("live-3", status="interrupted", duration_s=20.0, cost_usd=0.10, tool_calls=8,
                  findings=[_make_finding("F-001", "off_contract", ["PO-4"], 300.0)]),
        execution_mode="live",
    )
    store.record_review_decision("live-1", "F-001", "approved", "A. Reviewer", "Looks good")

    snap_all = build_monitoring_snapshot(store)
    # Paid live API cost strictly reflects execution_mode == "live" (0.35 + 0.05 + 0.10 = 0.50), NOT demo's 0.48!
    assert snap_all["paid_live_api_cost_usd"] == pytest.approx(0.50, abs=1e-4)
    assert snap_all["historical_replay_cost_usd"] == pytest.approx(0.48, abs=1e-4)
    assert snap_all["deterministic_precheck_cost_usd"] == 0.0
    # Blended averages across heterogeneous modes are suppressed with an explicit warning
    assert snap_all["blended_warning"] is not None
    assert snap_all["selected"]["avg_duration_s"] is None
    assert snap_all["selected"]["avg_cost_usd"] is None

    # Live-only slice computes exact unblended statistics
    live_m = snap_all["by_mode"]["live"]
    assert live_m["total_runs"] == 3
    assert live_m["successful_runs"] == 1
    assert live_m["failed_runs"] == 1
    assert live_m["incomplete_runs"] == 1
    assert live_m["execution_success_rate"] == pytest.approx(1 / 3, abs=1e-3)
    assert live_m["median_duration_s"] == 20.0
    assert live_m["pending_review_backlog"] == 0  # live-1 F-001 was approved
    assert live_m["completed_review_decisions"] == 1
    assert live_m["errors_by_category"].get("rate_limit", 0) >= 1
    assert live_m["errors_by_category"].get("interrupted", 0) >= 1


def test_financial_exposure_overlap_deduplication_and_rebate_interaction():
    # PO-100 has BOTH expired_contract ($9,400) and price_above_contract ($600),
    # AND INV-500 (mapped to PO-100) has invoice_po_mismatch ($250).
    # PO-200 has standalone off_contract ($1,200).
    # C01:2026Q1 has missed_rebate ($2,000) sharing contract C01 with price_above_contract.
    findings = [
        _make_finding("F-001", "expired_contract", ["PO-100"], 9400.0, contract_id="C04"),
        _make_finding("F-002", "price_above_contract", ["PO-100"], 600.0, contract_id="C01"),
        _make_finding("F-003", "invoice_po_mismatch", ["INV-500"], 250.0, contract_id="C04"),
        _make_finding("F-004", "off_contract", ["PO-200"], 1200.0, contract_id="C03"),
        _make_finding("F-005", "missed_rebate", ["C01:2026Q1"], 2000.0, contract_id="C01"),
    ]
    exp = analyze_exposure(findings, po_for_invoice={"INV-500": "PO-100"})
    assert exp["gross_verified_exposure_usd"] == 13450.0
    # Overlapping group on PO-100 capped conservatively at max(9400, 600, 250) = 9400; plus 1200 + 2000 = 12600
    assert exp["deduplicated_exposure_usd"] == 12600.0
    assert exp["overlap_adjustment_usd"] == 850.0
    assert exp["overlap_count"] == 1
    assert exp["overlapping_transactions"][0]["transaction_key"] == "PO-100"
    assert set(exp["overlapping_transactions"][0]["finding_ids"]) == {"F-001", "F-002", "F-003"}
    assert len(exp["rebate_interaction_notes"]) == 1


def test_markdown_report_sanitizes_untrusted_html_and_displays_overlap():
    run = _make_run("r-1", status="interrupted")
    findings = [
        _make_finding("F-001", "expired_contract", ["PO-100"], 5000.0),
        _make_finding("F-002", "price_above_contract", ["PO-100"], 400.0),
    ]
    findings[0]["contract_clause"] = "<script>alert(1)</script> | Section 1"
    findings[0]["latest_reviewer_id"] = "<b>Bad</b>"
    findings[0]["decision_history"] = [
        {"decided_at": "2026-11-28T16:00:00+00:00", "reviewer_id": "<b>Bad</b>", "decision": "approved", "notes": "ok <img src=x>"}
    ]
    md = build_markdown_report(run, findings, {"S01": "Apex | Metals"})
    assert "<script>" not in md
    assert "<img" not in md
    assert "&lt;script&gt;" in md
    assert "Overlapping Financial Findings" in md
    assert "$5,400.00" in md and "$5,000.00" in md
    assert "Incomplete/Stopped Run (`interrupted`)" in md
