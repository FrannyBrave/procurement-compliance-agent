"""Offline tests for operational persistence, immutable findings, append-only reviews,
report generation, CSV formula sanitization, public demo session isolation, and live API blocking.
"""

from __future__ import annotations

import csv
import io

import pytest

from agent import config
from agent.loop import run_agent
from services.reports import build_findings_csv, build_markdown_report
from services.security import can_run_live_api, redact_secrets, sanitize_csv_cell
from services.storage import OpsStore, get_store


def _sample_run(run_id: str = "precheck-test-001") -> dict:
    return {
        "run_id": run_id,
        "mode": "precheck",
        "model": "deterministic-rules-v1",
        "effort": "n/a",
        "status": "completed",
        "duration_s": 0.12,
        "tool_calls": 0,
        "turns": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "cost_usd": 0.0,
        "started_at": "2026-11-28T16:00:00+00:00",
        "final_text": "Summary brief.",
        "findings": [
            {
                "finding_id": "F-001",
                "issue_type": "price_above_contract",
                "supplier_id": "S01",
                "contract_id": "C01",
                "record_ids": ["PO-90002"],
                "amount_at_risk_usd": 960.0,
                "evidence": "=CMD|' /C calc'!A0 billed above contract",
                "contract_clause": "Section 2. Pricing",
                "confidence": 0.72,
                "needs_review": True,
                "review_status": "pending",
                "verification": {
                    "status": "verified",
                    "computed_amount_usd": 960.0,
                    "notes": ["PO-90002: $1265.00 vs $1185.00 x 12 = $960.00 over."],
                },
            }
        ],
        "trace": [],
        "drafts": [],
    }


def test_persistent_audit_records_immutable_findings_and_append_only_reviews(tmp_path):
    db_file = tmp_path / "ops.db"
    store1 = OpsStore(db_path=db_file, uploads_dir=tmp_path / "uploads")
    store1.save_run(
        _sample_run(),
        execution_mode="deterministic_precheck",
        dataset_id="ds-1",
        dataset_label="Sample Batch",
        scope_records_count=18,
        evaluated_records_count=25,
    )

    # Record two sequential human decisions
    d1 = store1.record_review_decision("precheck-test-001", "F-001", "approved", "A. Buyer", "Confirmed overcharge")
    d2 = store1.record_review_decision("precheck-test-001", "F-001", "rejected", "B. Controller", "Amendment located")
    assert d2["decision_id"] > d1["decision_id"]

    # Re-open fresh OpsStore instance to verify durability across restarts
    store2 = OpsStore(db_path=db_file, uploads_dir=tmp_path / "uploads")
    run = store2.get_run("precheck-test-001")
    assert run is not None and run["verified_exposure_usd"] == 960.0

    findings = store2.get_findings_for_run("precheck-test-001")
    assert len(findings) == 1
    f = findings[0]
    # Original AI/verifier fields are strictly immutable
    assert f["amount_at_risk_usd"] == 960.0
    assert f["verification"]["computed_amount_usd"] == 960.0
    assert f["verification"]["status"] == "verified"
    assert f["initial_review_status"] == "pending"
    # Latest review reflects newest append-only entry, and full history is retained
    assert f["review_status"] == "rejected"
    assert f["latest_reviewer_id"] == "B. Controller"
    assert len(f["decision_history"]) == 2
    assert [d["decision"] for d in f["decision_history"]] == ["approved", "rejected"]


def test_report_generation_and_csv_formula_neutralization(tmp_path):
    store = OpsStore(db_path=tmp_path / "ops.db", uploads_dir=tmp_path / "uploads")
    store.save_run(_sample_run(), execution_mode="deterministic_precheck")
    store.record_review_decision("precheck-test-001", "F-001", "approved", "+EvilReviewer", "@SUM(A1:A2)")

    run = store.get_run("precheck-test-001")
    findings = store.get_findings_for_run("precheck-test-001")
    suppliers = {"S01": "Apex Industrial Metals"}

    md = build_markdown_report(run, findings, suppliers)
    assert "Offline Deterministic Policy Pre-Check" in md
    assert "precheck-test-001" in md
    assert "$960.00" in md
    assert "Human Review Decision Audit Trail" in md
    assert "Self-declared" in md or "self-declared" in md

    csv_text = build_findings_csv(findings, suppliers)
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 1
    # Formula-like text cells are neutralized with leading apostrophe
    assert rows[0]["evidence"].startswith("'=")
    assert rows[0]["reviewer_id_self_declared"].startswith("'+")
    assert rows[0]["review_notes"].startswith("'@")
    # Numeric values remain unescaped numbers
    assert float(rows[0]["verified_amount_usd"]) == 960.0
    assert sanitize_csv_cell(42.5) == 42.5


def test_public_demo_session_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SESSIONS_DIR", tmp_path / "sessions")
    monkeypatch.setattr(config, "PUBLIC_DEMO_MODE", True)

    sess_a = get_store(session_id="visitor_alpha", force_public_demo=True)
    sess_b = get_store(session_id="visitor_beta", force_public_demo=True)
    assert sess_a.is_session_isolated and sess_b.is_session_isolated
    assert sess_a.db_path != sess_b.db_path
    assert sess_a.uploads_dir != sess_b.uploads_dir

    sess_a.save_run(_sample_run("run-alpha"), execution_mode="deterministic_precheck")
    sess_a.record_review_decision("run-alpha", "F-001", "approved", "Visitor A", "Private session note")

    assert sess_a.get_run("run-alpha") is not None
    assert sess_b.get_run("run-alpha") is None
    assert sess_b.list_runs() == []


def test_unauthorized_live_api_execution_blocked_server_side(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-real-looking-key-123456789")
    monkeypatch.setattr(config, "PUBLIC_DEMO_MODE", True)
    monkeypatch.setattr(config, "DISABLE_LIVE", True)

    allowed, reason = can_run_live_api()
    assert not allowed and "public demonstration" in reason.lower()
    with pytest.raises(PermissionError):
        run_agent("Audit everything")

    # Even outside public demo, placeholder key is rejected
    monkeypatch.setattr(config, "PUBLIC_DEMO_MODE", False)
    monkeypatch.setattr(config, "DISABLE_LIVE", False)
    monkeypatch.setenv("PROCUREAI_PUBLIC_DEMO", "0")
    monkeypatch.setenv("AGENT_DISABLE_LIVE", "0")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "your_key_here")
    allowed2, _ = can_run_live_api()
    assert not allowed2
    with pytest.raises(PermissionError):
        run_agent("Audit everything")


def test_secret_redaction_in_operational_logs(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-supersecret999999")
    store = OpsStore(db_path=tmp_path / "ops.db", uploads_dir=tmp_path / "uploads")
    store.log_event("ERROR", "api", "Failed auth with key sk-ant-supersecret999999 and Bearer abcdefghijklmnop")

    events = store.list_events()
    assert len(events) == 1
    assert "supersecret999999" not in events[0]["message"]
    assert "abcdefghijklmnop" not in events[0]["message"]
    assert "[REDACTED" in events[0]["message"]
    assert "sk-ant-" not in redact_secrets("leaked sk-ant-1234567890abcdef")
