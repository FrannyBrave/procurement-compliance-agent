"""Phase 7C regression tests: fail-safe config (M-1), exposure overlap groups (M-2), programmatic
supplier/date scope (M-3), per-run Ask findings (M-4), draft telemetry (M-5), upload limit (L-1),
offline benchmark reproduction (L-2), and the Ask/draft authorized-directory boundary (L-3).

All offline: scripted fake clients, no API calls.
"""

from contextlib import contextmanager
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS

import pytest

from agent import config, tools
from agent.db import fetch_all
from agent.loop import run_ask, run_draft_email
from agent.verify import verify_finding
from services import storage
from services.live_runs import ask_state_for, dataset_run_state, draft_supplier_email, persist_live_run
from services.metrics import analyze_exposure, build_monitoring_snapshot, po_lookup_for_dataset

ROOT = Path(__file__).resolve().parent.parent
BASELINE = {"dataset_id": "baseline", "label": "Baseline", "db_path": str(config.DB_PATH),
            "row_counts": {"purchase_orders": 235, "invoices": 220, "credits": 2}}


# ---------------------------------------------------------------- helpers

def _usage():
    return NS(input_tokens=100, output_tokens=50, cache_read_input_tokens=0, cache_creation_input_tokens=0)


def _reply(*blocks, stop="end_turn"):
    return NS(content=list(blocks), stop_reason=stop, usage=_usage(), model="claude-opus-5-5")


def _text(t):
    return NS(type="text", text=t)


def _tool(name, id_, **inp):
    return NS(type="tool_use", name=name, id=id_, input=inp)


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.beta = NS(messages=NS(stream=self._stream))

    @contextmanager
    def _stream(self, **kwargs):
        r = self.responses.pop(0)
        yield NS(get_final_message=lambda: r)


def _po(po_id):
    return fetch_all("SELECT * FROM purchase_orders WHERE po_id = ?", (po_id,))[0]


def _gt(ground_truth, issue_type, n=0):
    return [g for g in ground_truth if g["issue_type"] == issue_type][n]


def _finding(fid, issue_type, record_ids, amount):
    return {"finding_id": fid, "issue_type": issue_type, "record_ids": record_ids,
            "verification": {"status": "verified", "computed_amount_usd": amount}}


@pytest.fixture
def no_secrets(monkeypatch):
    """No Streamlit secrets and no safety env vars, so each test controls every source."""
    monkeypatch.delitem(sys.modules, "streamlit", raising=False)
    for name in ("PROCUREAI_PUBLIC_DEMO", "AGENT_DISABLE_LIVE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "PUBLIC_DEMO_MODE", False)
    monkeypatch.setattr(config, "DISABLE_LIVE", False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-a-real-key-9999")


def _secrets(monkeypatch, **values):
    mod = ModuleType("streamlit")
    mod.secrets = dict(values)
    monkeypatch.setitem(sys.modules, "streamlit", mod)


# ---------------------------------------------------------------- M-1 fail-safe configuration

@pytest.mark.parametrize("raw,expected", [
    (None, (False, False)), ("", (False, False)), ("0", (False, False)), ("false", (False, False)),
    (" No ", (False, False)), ("off", (False, False)), (False, (False, False)), (0, (False, False)),
    ("1", (True, False)), (" 1 ", (True, False)), ("TRUE", (True, False)), ("yes", (True, False)),
    ("on", (True, False)), (True, (True, False)), (1, (True, False)),
    ("maybe", (True, True)), ("2", (True, True)), (7, (True, True)), ("enabled!", (True, True)),
])
def test_restrictive_flag_parsing_fails_safe(raw, expected):
    assert config.parse_restrictive_flag(raw) == expected


@pytest.mark.parametrize("env_value", ["true", "True", " 1", "1 ", "yes", "garbage"])
def test_public_demo_env_values_block_live_api(no_secrets, monkeypatch, env_value):
    monkeypatch.setenv("PROCUREAI_PUBLIC_DEMO", env_value)
    assert config.is_public_demo() is True
    allowed, reason = config.live_execution_allowed()
    assert allowed is False and "public demonstration" in reason


@pytest.mark.parametrize("secret_value", [True, 1, "1", "true", "TRUE", "nonsense"])
def test_public_demo_streamlit_secret_values_block_live_api(no_secrets, monkeypatch, secret_value):
    _secrets(monkeypatch, PROCUREAI_PUBLIC_DEMO=secret_value)
    assert config.is_public_demo() is True
    assert config.live_execution_allowed()[0] is False


def test_permissive_setting_never_overrides_restrictive_one(no_secrets, monkeypatch):
    monkeypatch.setenv("PROCUREAI_PUBLIC_DEMO", "0")
    _secrets(monkeypatch, PROCUREAI_PUBLIC_DEMO=True)
    assert config.is_public_demo() is True
    monkeypatch.setenv("PROCUREAI_PUBLIC_DEMO", "1")
    _secrets(monkeypatch, PROCUREAI_PUBLIC_DEMO=False)
    assert config.is_public_demo() is True
    monkeypatch.delenv("PROCUREAI_PUBLIC_DEMO")
    _secrets(monkeypatch, AGENT_DISABLE_LIVE="definitely")
    allowed, reason = config.live_execution_allowed()
    assert allowed is False and "AGENT_DISABLE_LIVE" in reason
    assert any("AGENT_DISABLE_LIVE" in w for w in config.config_warnings())
    assert all("definitely" not in w for w in config.config_warnings())   # values never echoed


def test_explicit_private_configuration_still_allows_live(no_secrets, monkeypatch):
    monkeypatch.setenv("PROCUREAI_PUBLIC_DEMO", "0")
    monkeypatch.setenv("AGENT_DISABLE_LIVE", "false")
    assert config.live_execution_allowed() == (True, "Live Claude API execution is enabled.")
    monkeypatch.delenv("PROCUREAI_PUBLIC_DEMO")
    monkeypatch.delenv("AGENT_DISABLE_LIVE")
    assert config.live_execution_allowed()[0] is True   # unset = private local mode
    assert config.config_warnings() == []


def test_run_agent_refuses_paid_call_under_malformed_flag(no_secrets, monkeypatch):
    _secrets(monkeypatch, PROCUREAI_PUBLIC_DEMO="sure")
    with pytest.raises(PermissionError):
        run_ask("Which supplier spent the most?")


@pytest.mark.parametrize("value,isolated", [("true", True), ("bogus", True), (True, True), ("0", False)])
def test_visitor_storage_mode_follows_fail_safe_flag(no_secrets, monkeypatch, tmp_path, value, isolated):
    monkeypatch.setattr(config, "SESSIONS_DIR", tmp_path / "sessions")
    monkeypatch.setattr(config, "OPS_DB_PATH", tmp_path / "ops" / "procureai_ops.db")
    monkeypatch.setattr(config, "UPLOADS_DIR", tmp_path / "ops" / "uploads")
    _secrets(monkeypatch, PROCUREAI_PUBLIC_DEMO=value)
    store = storage.get_store(session_id="sess_abc123")
    assert store.is_session_isolated is isolated
    if isolated:
        assert (tmp_path / "sessions") in store.db_path.parents


# ---------------------------------------------------------------- M-2 exposure overlap groups

def test_superset_overlap_is_grouped_and_labelled_as_estimate():
    exp = analyze_exposure([
        _finding("F-001", "price_above_contract", ["PO-A"], 1422.0),
        _finding("F-002", "price_above_contract", ["PO-A", "PO-B"], 1518.75),
    ])
    assert exp["gross_verified_exposure_usd"] == 2940.75
    assert exp["deduplicated_exposure_usd"] == 1518.75 == exp["conservative_exposure_estimate_usd"]
    assert exp["estimate_is_exact"] is False and exp["overlap_count"] == 1
    assert exp["overlapping_transactions"][0]["overlap_kind"] == "nested_subset"
    assert "not exact deduplication" in exp["methodology_note"]


def test_exact_overlap_and_partial_overlap_chain():
    exact = analyze_exposure([
        _finding("F-001", "price_above_contract", ["PO-A"], 500.0),
        _finding("F-002", "expired_contract", ["PO-A"], 9000.0),
    ])
    assert exact["deduplicated_exposure_usd"] == 9000.0
    assert exact["overlapping_transactions"][0]["overlap_kind"] == "identical_transactions"

    # [A,B] and [B,C] share B; [C,D] joins the chain through C. Disjoint [E] stays independent.
    chain = analyze_exposure([
        _finding("F-001", "price_above_contract", ["PO-A", "PO-B"], 300.0),
        _finding("F-002", "price_above_contract", ["PO-B", "PO-C"], 200.0),
        _finding("F-003", "price_above_contract", ["PO-C", "PO-D"], 100.0),
        _finding("F-004", "off_contract", ["PO-E"], 50.0),
    ])
    assert chain["overlap_count"] == 1
    grp = chain["overlapping_transactions"][0]
    assert grp["overlap_kind"] == "partial_overlap" and set(grp["finding_ids"]) == {"F-001", "F-002", "F-003"}
    assert chain["gross_verified_exposure_usd"] == 650.0
    assert chain["deduplicated_exposure_usd"] == 350.0       # 300 (group max) + 50 (independent)
    assert chain["overlap_adjustment_usd"] == 300.0


def test_independent_findings_are_exact_and_unverified_are_excluded():
    exp = analyze_exposure([
        _finding("F-001", "price_above_contract", ["PO-A"], 100.0),
        _finding("F-002", "off_contract", ["PO-B"], 200.0),
        {**_finding("F-003", "off_contract", ["PO-A"], 999.0),
         "verification": {"status": "not_supported", "computed_amount_usd": None}},
    ])
    assert exp["estimate_is_exact"] is True and exp["overlap_count"] == 0
    assert exp["gross_verified_exposure_usd"] == exp["deduplicated_exposure_usd"] == 300.0


def test_duplicate_invoice_overlaps_via_parent_po(ground_truth):
    dup = _gt(ground_truth, "duplicate_invoice")
    inv_a, inv_b = dup["record_ids"].split(";")
    po_map = po_lookup_for_dataset()
    exp = analyze_exposure([
        _finding("F-001", "duplicate_invoice", [inv_a, inv_b], 1758.4),
        _finding("F-002", "duplicate_invoice", [inv_a], 1758.4),            # single-cited re-record
        _finding("F-003", "price_above_contract", [po_map[inv_a]], 40.0),   # same parent PO
    ], po_for_invoice=po_map)
    assert exp["overlap_count"] == 1
    assert exp["overlapping_transactions"][0]["transaction_key"] == po_map[inv_a]
    assert exp["deduplicated_exposure_usd"] == 1758.4
    assert exp["gross_verified_exposure_usd"] == 3556.8


def test_saved_benchmark_exposure_totals_unchanged():
    demo = json.loads((ROOT / "results/demo_audit.json").read_text())
    exp = analyze_exposure(demo["findings"], po_lookup_for_dataset())
    assert exp["gross_verified_exposure_usd"] == exp["deduplicated_exposure_usd"] == 74037.25
    fresh = json.loads((ROOT / "results/fresh_benchmark_eval_20261128.json").read_text())["live_audit"]
    exp = analyze_exposure(fresh["findings"])
    assert exp["gross_verified_exposure_usd"] == exp["deduplicated_exposure_usd"] == 23936.0


# ---------------------------------------------------------------- M-3 supplier attribution and scope

def _record(state, issue_type, supplier_id, record_ids, amount=0.0):
    out, is_error = tools.execute(state, "record_finding", dict(
        issue_type=issue_type, supplier_id=supplier_id, contract_id="", record_ids=record_ids,
        amount_at_risk_usd=amount, evidence="e", contract_clause="", confidence=0.95))
    return json.loads(out), is_error


def test_supplier_attribution_verified_against_records(true_terms, ground_truth):
    g = _gt(ground_truth, "price_above_contract")
    po = _po(g["record_ids"])
    amount = float(g["impact_usd"])
    ok, _ = _record(tools.RunState(), "price_above_contract", po["supplier_id"], [po["po_id"]], amount)
    assert ok["verification"]["status"] == "verified"

    other = next(s for s in ("S01", "S02", "S03") if s != po["supplier_id"])
    bad, _ = _record(tools.RunState(), "price_above_contract", other, [po["po_id"]], amount)
    assert bad["verification"]["status"] == "not_supported" and bad["needs_review"] is True
    assert bad["verification"]["computed_amount_usd"] is None
    assert "does not match" in bad["verification"]["notes"][-1]

    unknown, _ = _record(tools.RunState(), "price_above_contract", "S99", [po["po_id"]], amount)
    assert unknown["verification"]["status"] == "not_supported"
    assert "Unknown supplier_id" in unknown["verification"]["notes"][-1]


def test_rebate_supplier_is_the_contract_supplier(true_terms, ground_truth):
    g = _gt(ground_truth, "missed_rebate")
    f = {"issue_type": "missed_rebate", "record_ids": [g["record_ids"]], "amount_at_risk_usd": float(g["impact_usd"])}
    assert verify_finding({**f, "supplier_id": g["supplier_id"]}, terms=true_terms)["status"] == "verified"
    assert verify_finding({**f, "supplier_id": "S01" if g["supplier_id"] != "S01" else "S02"},
                          terms=true_terms)["status"] == "not_supported"
    # MCP check_finding omits supplier_id entirely: attribution check is skipped, math still verified.
    assert verify_finding(f, terms=true_terms)["status"] == "verified"


def test_supplier_scope_is_enforced_in_code(true_terms, ground_truth):
    g = _gt(ground_truth, "price_above_contract")
    po = _po(g["record_ids"])
    in_scope = tools.RunState(allowed_supplier_ids=[po["supplier_id"]])
    res, is_error = _record(in_scope, "price_above_contract", po["supplier_id"], [po["po_id"]], float(g["impact_usd"]))
    assert not is_error and res["verification"]["status"] == "verified"

    out_scope = tools.RunState(allowed_supplier_ids=["S14"])
    res, is_error = _record(out_scope, "price_above_contract", po["supplier_id"], [po["po_id"]], 1.0)
    assert is_error and "outside the active audit scope" in res["error"] and not out_scope.findings
    # Claiming an in-scope supplier for an out-of-scope record is also rejected.
    res, is_error = _record(out_scope, "price_above_contract", "S14", [po["po_id"]], 1.0)
    assert is_error and not out_scope.findings
    # Unknown record IDs cannot be confirmed as in scope.
    res, is_error = _record(out_scope, "price_above_contract", "S14", ["PO-99999"], 1.0)
    assert is_error and "Cannot confirm audit scope" in res["error"]


def test_date_scope_boundaries_are_inclusive(true_terms, ground_truth):
    g = _gt(ground_truth, "off_contract")
    po = _po(g["record_ids"])
    d = po["po_date"]
    for date_from, date_to, allowed in ((d, d, True), (d, "", True), ("", d, True),
                                        ("2026-12-01", "", False), ("", "2026-01-01", False)):
        if not allowed and ((date_from and d >= date_from) or (date_to and d <= date_to)):
            continue  # guard: the chosen PO date happens to sit inside the "outside" window
        st = tools.RunState(scope_date_from=date_from, scope_date_to=date_to)
        res, is_error = _record(st, "off_contract", po["supplier_id"], [po["po_id"]], float(g["impact_usd"]))
        assert is_error is (not allowed), (date_from, date_to, res)


def test_invoice_date_semantics_and_duplicate_pairs(true_terms, ground_truth):
    g = _gt(ground_truth, "duplicate_invoice")
    ids = g["record_ids"].split(";")
    dates = sorted(fetch_all(f"SELECT invoice_date FROM invoices WHERE invoice_id IN ({','.join('?' * len(ids))})",
                             tuple(ids)), key=lambda r: r["invoice_date"])
    first, last = dates[0]["invoice_date"], dates[-1]["invoice_date"]
    both = tools.RunState(scope_date_from=first, scope_date_to=last)
    res, is_error = _record(both, "duplicate_invoice", g["supplier_id"], ids, float(g["impact_usd"]))
    assert not is_error and res["verification"]["status"] == "verified"
    if first != last:   # every cited invoice must fall inside the date scope
        only_first = tools.RunState(scope_date_from=first, scope_date_to=first)
        _, is_error = _record(only_first, "duplicate_invoice", g["supplier_id"], ids, float(g["impact_usd"]))
        assert is_error


def test_rebate_quarter_scope_uses_quarter_overlap(true_terms, ground_truth):
    g = _gt(ground_truth, "missed_rebate")
    key = g["record_ids"]
    year, q = key.split(":")[1][:4], key.split(":")[1][4:]
    q_start = {"Q1": "01-01", "Q2": "04-01", "Q3": "07-01", "Q4": "10-01"}[q]
    inside = tools.RunState(scope_date_from=f"{year}-{q_start}", scope_date_to=f"{year}-{q_start}")
    res, is_error = _record(inside, "missed_rebate", g["supplier_id"], [key], float(g["impact_usd"]))
    assert not is_error and res["verification"]["status"] == "verified"
    outside = tools.RunState(scope_date_from=f"{int(year) + 1}-01-01")
    _, is_error = _record(outside, "missed_rebate", g["supplier_id"], [key], float(g["impact_usd"]))
    assert is_error


def test_run_audit_wires_scope_and_rejects_bad_dates(monkeypatch, tmp_path):
    from agent import loop
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path)
    st = tools.RunState()
    loop.run_audit(issue_types=["off_contract"], supplier_ids=["S11"], date_from="2026-02-01",
                   date_to="2026-03-31", state=st, client=FakeClient([_reply(_text("done"))]))
    assert st.allowed_issue_types == ["off_contract"] and st.allowed_supplier_ids == ["S11"]
    assert (st.scope_date_from, st.scope_date_to) == ("2026-02-01", "2026-03-31")
    with pytest.raises(ValueError):
        loop.run_audit(date_from="02/01/2026", client=FakeClient([]))


# ---------------------------------------------------------------- M-4 Ask state, M-5 drafts, L-3 boundary

def _record_call(id_, g, supplier):
    return _tool("record_finding", id_, issue_type=g["issue_type"], supplier_id=supplier, contract_id="",
                 record_ids=g["record_ids"].split(";"), amount_at_risk_usd=float(g["impact_usd"]),
                 evidence="e", contract_clause="", confidence=0.95)


def test_repeated_ask_turns_persist_only_their_own_findings(true_terms, ground_truth, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")
    store = storage.OpsStore(tmp_path / "ops.db", tmp_path / "uploads")
    g1, g2 = _gt(ground_truth, "off_contract", 0), _gt(ground_truth, "off_contract", 1)

    state, reset = ask_state_for(store, BASELINE, None, None)
    assert reset is True
    r1 = run_ask("q1", state=state, client=FakeClient([
        _reply(_record_call("a", g1, g1["supplier_id"]), stop="tool_use"), _reply(_text("one"))])).to_dict()
    persist_live_run(store, r1, BASELINE)

    state, reset = ask_state_for(store, BASELINE, state, "baseline")
    assert reset is False and len(state.findings) == 1           # prior finding kept as context
    r2 = run_ask("q2", state=state, client=FakeClient([
        _reply(_record_call("b", g2, g2["supplier_id"]), stop="tool_use"), _reply(_text("two"))])).to_dict()
    persist_live_run(store, r2, BASELINE)

    assert [f["record_ids"] for f in r1["findings"]] == [[g1["record_ids"]]]
    assert [f["record_ids"] for f in r2["findings"]] == [[g2["record_ids"]]]
    live = build_monitoring_snapshot(store, execution_mode="live")["selected"]
    assert live["total_runs"] == 2 and live["total_findings"] == 2
    assert live["escalated_findings"] == 0 and live["pending_review_backlog"] == 0

    # A third turn with no new findings persists none (previously it re-saved both).
    r3 = run_ask("q3", state=state, client=FakeClient([_reply(_text("three"))])).to_dict()
    assert r3["findings"] == []


def test_ask_state_resets_when_dataset_changes(tmp_path):
    store = storage.OpsStore(tmp_path / "ops.db", tmp_path / "uploads")
    state, _ = ask_state_for(store, BASELINE, None, None)
    state.findings["F-001"] = {"finding_id": "F-001"}
    other = {**BASELINE, "dataset_id": "ds-x", "db_path": str(tmp_path / "uploads" / "ds-x" / "procurement.db")}
    new_state, reset = ask_state_for(store, other, state, "baseline")
    assert reset is True and new_state is not state and new_state.findings == {}
    assert new_state.db_path == Path(other["db_path"]) and new_state.authorized_db_dir == store.uploads_dir


def test_ask_and_draft_state_cannot_read_another_sessions_snapshot(tmp_path):
    mine = storage.OpsStore(tmp_path / "s1" / "ops.db", tmp_path / "s1" / "uploads")
    theirs = tmp_path / "s2" / "uploads" / "ds-other"
    theirs.mkdir(parents=True)
    shutil.copy(config.DB_PATH, theirs / "procurement.db")
    foreign = {**BASELINE, "dataset_id": "ds-other", "db_path": str(theirs / "procurement.db")}

    ask_state, _ = ask_state_for(mine, foreign, None, None)
    draft_state = dataset_run_state(mine, foreign)
    for st in (ask_state, draft_state):
        out, is_error = tools.execute(st, "run_sql", {"query": "SELECT COUNT(*) FROM invoices", "purpose": "p"})
        assert is_error and "outside the authorized" in out
    # Own baseline still readable.
    ok_state = dataset_run_state(mine, BASELINE)
    _, is_error = tools.execute(ok_state, "run_sql", {"query": "SELECT COUNT(*) FROM invoices", "purpose": "p"})
    assert not is_error


def test_supplier_draft_is_tracked_as_live_spend_without_findings(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RUNS_DIR", tmp_path / "runs")
    store = storage.OpsStore(tmp_path / "ops.db", tmp_path / "uploads")
    source = {"run_id": "precheck-src-001", "mode": "precheck", "status": "completed", "findings": [{
        "finding_id": "F-001", "issue_type": "off_contract", "supplier_id": "S11", "contract_id": "",
        "record_ids": ["PO-1"], "amount_at_risk_usd": 10.0, "evidence": "e", "contract_clause": "",
        "confidence": 1.0, "needs_review": False, "review_status": "auto_accepted",
        "verification": {"status": "verified", "computed_amount_usd": 10.0, "notes": []}}]}
    store.save_run(source, execution_mode="deterministic_precheck")
    finding = store.get_findings_for_run("precheck-src-001")[0]

    client = FakeClient([
        _reply(_tool("record_finding", "r", issue_type="off_contract", supplier_id="S11", contract_id="",
                     record_ids=["PO-2"], amount_at_risk_usd=1.0, evidence="e", contract_clause="", confidence=1.0),
               _tool("draft_supplier_email", "d", finding_id="F-001", subject="Dispute", body="Hello"),
               stop="tool_use"),
        _reply(_text("Draft saved.")),
    ])
    res = draft_supplier_email(store, store.get_run("precheck-src-001"), finding, BASELINE, "Draft it.",
                               runner=run_draft_email, client=client)

    assert res["mode"] == "draft" and res["status"] == "completed" and res["findings"] == []
    rf = next(e for e in res["trace"] if e["kind"] == "tool" and e["name"] == "record_finding")
    assert rf["is_error"] and "outside the active audit scope" in rf["result"]
    saved = store.get_run(res["run_id"])
    assert saved["execution_mode"] == "live" and saved["mode"] == "draft" and saved["findings_count"] == 0
    assert saved["cost_usd"] == res["cost_usd"] > 0
    assert saved["audit_scope"] == {"source_run_id": "precheck-src-001", "finding_id": "F-001"}
    assert store.get_run("precheck-src-001")["drafts"] == [{"finding_id": "F-001", "subject": "Dispute", "body": "Hello"}]

    snap = build_monitoring_snapshot(store)
    assert snap["paid_live_api_cost_usd"] == round(res["cost_usd"], 4)
    assert snap["by_mode"]["live"]["total_findings"] == 0
    # Drafts are never treated as the latest compliance audit.
    assert snap["by_mode"]["deterministic_precheck"]["latest_run_id"] == "precheck-src-001"


def test_draft_refused_server_side_in_public_demo(no_secrets, monkeypatch, tmp_path):
    monkeypatch.setenv("PROCUREAI_PUBLIC_DEMO", "1")
    store = storage.OpsStore(tmp_path / "ops.db", tmp_path / "uploads")
    with pytest.raises(PermissionError):
        draft_supplier_email(store, {"run_id": "x"}, {"finding_id": "F-001"}, BASELINE, "Draft.",
                             runner=run_draft_email)
    assert store.list_runs() == []


# ---------------------------------------------------------------- L-1 upload limit, L-2 reproduction

def test_streamlit_upload_limit_matches_application_limit():
    import tomllib
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    assert cfg["server"]["maxUploadSize"] * 1024 * 1024 == config.MAX_UPLOAD_BYTES


def test_offline_benchmark_reproduction_from_committed_artifacts():
    sys.path.insert(0, str(ROOT / "evals"))
    import run_eval
    out = run_eval.reproduce()
    hist, fresh = out["historical_demo"], out["fresh_benchmark_v1"]
    assert hist["detection"]["true_positives"] == 26 and hist["detection"]["false_positives"] == 0
    assert hist["verified_detection"]["f1"] == 1.0 and hist["financial"]["amount_exact_matches"] == 26
    assert hist["financial"]["verified_usd_found"] == 74037.25
    assert fresh["detection"]["true_positives"] == 10 and fresh["detection"]["false_negatives"] == 0
    assert fresh["verified_detection"]["f1"] == 1.0 and fresh["financial"]["verified_usd_found"] == 23936.0
    assert fresh["recorded_score"]["f1"] == 1.0


def test_rescore_does_not_count_unsupported_findings_as_verified(ground_truth):
    sys.path.insert(0, str(ROOT / "evals"))
    import run_eval
    truth = run_eval._load_truth_file(config.ANSWERS_DIR / "ground_truth.csv")
    g = _gt(ground_truth, "price_above_contract")
    run = {"run_id": "t", "findings": [
        {"issue_type": g["issue_type"], "supplier_id": g["supplier_id"], "record_ids": [g["record_ids"]],
         "amount_at_risk_usd": float(g["impact_usd"])},
        {"issue_type": g["issue_type"], "supplier_id": g["supplier_id"], "record_ids": [g["record_ids"]],
         "amount_at_risk_usd": float(g["impact_usd"])},                         # duplicate
        {"issue_type": "off_contract", "supplier_id": "S01", "record_ids": ["PO-99999"],
         "amount_at_risk_usd": 5.0},                                            # unsupported false positive
        {"issue_type": g["issue_type"], "supplier_id": "S99",
         "record_ids": [_gt(ground_truth, "price_above_contract", 1)["record_ids"]],
         "amount_at_risk_usd": 1.0},                                            # detected but mis-attributed
    ]}
    s = run_eval.rescore(run, truth)
    assert s["detection"]["true_positives"] == 2 and s["detection"]["duplicates"] == 1
    assert s["detection"]["false_positives"] == 1
    assert s["verified_detection"]["true_positives"] == 1
    assert s["financial"]["amount_exact_matches"] == 1
