"""Targeted Phase 4 validation tests: SDK retry non-multiplication, cost-budget enforcement,
financial exposure methodology guarantees, and baseline evaluation dataset integrity.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from agent import config, db, loop
from evals.run_eval import load_truth, score_audit
from services.metrics import analyze_exposure


def _usage(inp: int = 1000, out: int = 500):
    return NS(input_tokens=inp, output_tokens=out, cache_read_input_tokens=0, cache_creation_input_tokens=0)


def _reply(*blocks, stop: str = "end_turn", inp: int = 1000, out: int = 500):
    return NS(content=list(blocks), stop_reason=stop, usage=_usage(inp, out), model="claude-opus-5-5")


def _text(t: str):
    return NS(type="text", text=t)


def _tool(name: str, id_: str, **inp):
    return NS(type="tool_use", name=name, id=id_, input=inp)


class _Scripted:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.beta = NS(messages=NS(stream=self._stream))

    @contextmanager
    def _stream(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        r = self.responses.pop(0)
        yield NS(get_final_message=lambda: r)


def test_sdk_client_initialized_with_zero_sdk_retries_to_prevent_multiplication(tmp_path, monkeypatch):
    """Verify agent/loop.py disables Anthropic SDK auto-retries so custom retries cannot multiply."""
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(config, "PUBLIC_DEMO_MODE", False)
    monkeypatch.setattr(config, "DISABLE_LIVE", False)
    monkeypatch.setenv("PROCUREAI_PUBLIC_DEMO", "0")
    monkeypatch.setenv("AGENT_DISABLE_LIVE", "0")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-a-real-key-9999")

    captured_kwargs = {}

    class SpyAnthropic:
        def __init__(self, **kwargs):
            captured_kwargs.update(kwargs)
            self.beta = NS(messages=NS(stream=self._stream))

        @contextmanager
        def _stream(self, **kwargs):
            yield NS(get_final_message=lambda: _reply(_text("ok")))

    monkeypatch.setattr(loop.anthropic, "Anthropic", SpyAnthropic)
    res = loop.run_agent("ping")
    assert res.status == "completed"
    assert captured_kwargs.get("max_retries") == 0
    assert captured_kwargs.get("timeout") == config.API_TIMEOUT_SECONDS


def test_cost_budget_stops_tools_and_forces_wrap_up(tmp_path, monkeypatch):
    """Once cumulative cost reaches max_cost_usd, remaining tools are rejected and next turn disables tools."""
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path)
    # 10,000 output tokens on claude-opus-5-5 costs $0.20, exceeding max_cost_usd=0.05
    client = _Scripted([
        _reply(_tool("run_sql", "t1", query="SELECT 1", purpose="check"), stop="tool_use", inp=1000, out=10000),
        _reply(_text("Wrapped up after cost cap.")),
    ])
    res = loop.run_agent("audit", client=client, max_cost_usd=0.05)
    assert res.status == "budget_exhausted"
    assert res.tool_calls == 0
    assert client.requests[1]["tool_choice"] == {"type": "none"}
    tool_res = client.requests[1]["messages"][-1]["content"][0]
    assert tool_res["is_error"] is True and "Budget exhausted" in tool_res["content"]


def test_exposure_methodology_preserves_independent_findings_and_excludes_unverified():
    findings = [
        {
            "finding_id": "F-001", "issue_type": "price_above_contract", "contract_id": "C01",
            "record_ids": ["PO-1"], "amount_at_risk_usd": 300.0,
            "verification": {"status": "verified", "computed_amount_usd": 300.0, "notes": []},
        },
        {
            "finding_id": "F-002", "issue_type": "off_contract", "contract_id": "C03",
            "record_ids": ["PO-2"], "amount_at_risk_usd": 450.0,
            "verification": {"status": "verified", "computed_amount_usd": 450.0, "notes": []},
        },
        {
            "finding_id": "F-003", "issue_type": "expired_contract", "contract_id": "C04",
            "record_ids": ["PO-3"], "amount_at_risk_usd": 900.0,
            "verification": {"status": "not_supported", "computed_amount_usd": None, "notes": []},
        },
    ]
    exp = analyze_exposure(findings)
    # Independent verified findings are NEVER reduced; unverified/not_supported findings are excluded
    assert exp["verified_finding_count"] == 2
    assert exp["gross_verified_exposure_usd"] == 750.0
    assert exp["deduplicated_exposure_usd"] == 750.0
    assert exp["overlap_count"] == 0
    assert "not realized loss or recovered cash" in exp["methodology_note"]
    # Original finding dicts remain completely unmutated
    assert findings[0]["verification"]["computed_amount_usd"] == 300.0
    assert findings[1]["verification"]["computed_amount_usd"] == 450.0


def test_original_baseline_dataset_and_historical_eval_integrity():
    """Confirm baseline procurement DB and ground-truth evaluation artifacts remain completely unaltered."""
    assert db.fetch_all("SELECT COUNT(*) AS n FROM suppliers")[0]["n"] == 15
    assert db.fetch_all("SELECT COUNT(*) AS n FROM contracts")[0]["n"] == 10
    assert db.fetch_all("SELECT COUNT(*) AS n FROM purchase_orders")[0]["n"] == 235
    assert db.fetch_all("SELECT COUNT(*) AS n FROM invoices")[0]["n"] == 220
    assert db.fetch_all("SELECT COUNT(*) AS n FROM credits")[0]["n"] == 2

    truth = load_truth()
    assert len(truth) == 26
    assert round(sum(t["impact_usd"] for t in truth), 2) == 74037.25

    demo_audit = json.loads((config.RESULTS_DIR / "demo_audit.json").read_text())
    scored = score_audit(demo_audit)
    assert scored["precision"] == 1.0
    assert scored["recall"] == 1.0
    assert scored["f1"] == 1.0
    assert scored["usd_found"] == 74037.25


def test_streamlit_secrets_enforces_public_demo_server_side(monkeypatch):
    """Verify agent/config.py honors PROCUREAI_PUBLIC_DEMO set via st.secrets on Streamlit Cloud."""
    import sys

    monkeypatch.setattr(config, "PUBLIC_DEMO_MODE", False)
    monkeypatch.setattr(config, "DISABLE_LIVE", False)
    monkeypatch.delenv("PROCUREAI_PUBLIC_DEMO", raising=False)
    monkeypatch.delenv("AGENT_DISABLE_LIVE", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-a-real-key-9999")

    fake_st = NS(secrets={"PROCUREAI_PUBLIC_DEMO": "1"})
    monkeypatch.setitem(sys.modules, "streamlit", fake_st)
    assert config.is_public_demo() is True
    allowed, reason = config.live_execution_allowed()
    assert not allowed and "public demonstration" in reason.lower()
