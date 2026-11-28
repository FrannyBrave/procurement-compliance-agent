"""Writable operational storage for ProcureAI (strictly isolated from agent read-only DBs).

Supports two operating modes:
1. Local / private persistent mode: SQLite at state/procureai_ops.db, uploads at state/uploads/.
2. Public demonstration mode (PROCUREAI_PUBLIC_DEMO=1): session-scoped SQLite and upload
   directories under state/sessions/<session_id>/ so concurrent visitors cannot view or modify
   each other's uploaded datasets, review decisions, or operational records.

Invariants:
- Original AI / pre-check findings and deterministic verification results are written once to
  `findings` and are NEVER mutated by human review actions.
- Human review decisions are recorded in an append-only `review_decisions` ledger.
- Operational logs redact secrets before persistence.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import sqlite3
import uuid

from agent import config
from agent.db import fetch_all as fetch_procurement_rows
from .security import redact_secrets, safe_child_path, validate_safe_id

EXECUTION_MODES = ("historical_demo", "deterministic_precheck", "live")
VALID_DECISIONS = ("approved", "rejected", "pending")

OPS_SCHEMA = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS audit_runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    execution_mode TEXT NOT NULL,
    mode TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    dataset_label TEXT NOT NULL,
    audit_scope_json TEXT NOT NULL,
    status TEXT NOT NULL,
    model TEXT NOT NULL,
    effort TEXT NOT NULL,
    duration_s REAL NOT NULL,
    scope_records_count INTEGER,
    sql_rows_returned INTEGER,
    evaluated_records_count INTEGER,
    evaluated_records_note TEXT NOT NULL,
    findings_count INTEGER NOT NULL,
    verified_exposure_usd REAL NOT NULL,
    escalated_count INTEGER NOT NULL,
    escalation_rate REAL NOT NULL,
    tool_calls INTEGER NOT NULL,
    turns INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cache_read_tokens INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    error_message TEXT NOT NULL,
    final_text TEXT NOT NULL,
    trace_json TEXT NOT NULL,
    drafts_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS findings (
    run_id TEXT NOT NULL,
    finding_id TEXT NOT NULL,
    issue_type TEXT NOT NULL,
    supplier_id TEXT NOT NULL,
    contract_id TEXT NOT NULL,
    record_ids_json TEXT NOT NULL,
    claimed_amount_usd REAL NOT NULL,
    verified_amount_usd REAL,
    verification_status TEXT NOT NULL,
    verification_notes_json TEXT NOT NULL,
    evidence TEXT NOT NULL,
    contract_clause TEXT NOT NULL,
    confidence REAL NOT NULL,
    needs_review INTEGER NOT NULL,
    initial_review_status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (run_id, finding_id),
    FOREIGN KEY (run_id) REFERENCES audit_runs(run_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS review_decisions (
    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    finding_id TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    notes TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    FOREIGN KEY (run_id, finding_id) REFERENCES findings(run_id, finding_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ingested_datasets (
    dataset_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    ingestion_mode TEXT NOT NULL,
    created_at TEXT NOT NULL,
    files_json TEXT NOT NULL,
    row_counts_json TEXT NOT NULL,
    supported_policies_json TEXT NOT NULL,
    unsupported_policies_json TEXT NOT NULL,
    warnings_json TEXT NOT NULL,
    db_path TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS operational_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    level TEXT NOT NULL,
    category TEXT NOT NULL,
    run_id TEXT NOT NULL,
    message TEXT NOT NULL,
    details_json TEXT NOT NULL
);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _count_sql_rows_from_trace(trace: list[dict]) -> int:
    total = 0
    for event in trace or []:
        if event.get("kind") == "tool" and event.get("name") == "run_sql" and not event.get("is_error"):
            try:
                payload = json.loads(event.get("result", "{}"))
                total += int(payload.get("row_count", 0) or 0)
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
    return total


def _baseline_scope_record_count() -> int:
    if not config.DB_PATH.exists():
        return 0
    total = 0
    for table in ("purchase_orders", "invoices", "credits"):
        total += int(fetch_procurement_rows(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"])
    return total


def cleanup_stale_sessions(sessions_dir: Path | None = None, ttl_hours: int = config.SESSION_TTL_HOURS,
                           active_session_id: str | None = None) -> int:
    """Remove expired public-demo session directories safely without touching active sessions or symlinks."""
    base = (sessions_dir or config.SESSIONS_DIR).resolve()
    if not base.exists():
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(hours=ttl_hours)
    removed = 0
    for child in base.iterdir():
        if child.is_symlink() or not child.is_dir():
            continue
        if active_session_id and child.name == active_session_id:
            continue
        # Check directory, ops DB, and heartbeat timestamps so recently active sessions are never deleted.
        candidates = [child, child / ".last_active", child / "ops.db"]
        mtimes = [
            datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
            for p in candidates if p.exists() and not p.is_symlink()
        ]
        latest_activity = max(mtimes) if mtimes else datetime.fromtimestamp(child.stat().st_mtime, tz=timezone.utc)
        if latest_activity < cutoff:
            shutil.rmtree(child, ignore_errors=True)
            removed += 1
    return removed


class OpsStore:
    """SQLite-backed operational store for audit runs, immutable findings, and append-only reviews."""

    def __init__(self, db_path: Path, uploads_dir: Path, is_session_isolated: bool = False,
                 session_id: str | None = None):
        self.db_path = Path(db_path)
        self.uploads_dir = Path(uploads_dir)
        self.is_session_isolated = is_session_isolated
        self.session_id = session_id
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._touch_heartbeat()

    def _touch_heartbeat(self) -> None:
        if self.is_session_isolated:
            try:
                (self.db_path.parent / ".last_active").write_text(_utc_now())
            except OSError:
                pass

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path, check_same_thread=False)
        con.execute("PRAGMA foreign_keys = ON")
        con.row_factory = sqlite3.Row
        return con

    def _init_db(self) -> None:
        con = self._connect()
        try:
            con.executescript(OPS_SCHEMA)
            con.commit()
        finally:
            con.close()

    # ---------------------------------------------------------------- seeding

    def seed_historical_demo(self) -> int:
        """Idempotently load saved historical demo runs from results/ tagged historical_demo."""
        seeded = 0
        scope_count = _baseline_scope_record_count()
        for filename, mode_hint in (("demo_audit.json", "audit"), ("demo_ask.json", "ask")):
            path = config.RESULTS_DIR / filename
            if not path.exists():
                continue
            try:
                raw = json.loads(path.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            run_id = raw.get("run_id")
            if not run_id or self.get_run(run_id) is not None:
                continue
            sql_rows = _count_sql_rows_from_trace(raw.get("trace", []))
            self.save_run(
                raw,
                execution_mode="historical_demo",
                dataset_id="baseline",
                dataset_label="Baseline Synthetic Dataset (Historical Replay)",
                audit_scope={"issue_types": [], "supplier_ids": [], "date_from": "", "date_to": ""},
                scope_records_count=scope_count,
                sql_rows_returned=sql_rows,
                evaluated_records_count=None,
                evaluated_records_note=(
                    f"Historical SQL-agent replay: {scope_count} transactional records in scope; "
                    f"{sql_rows} rows returned across SQL queries."
                ),
            )
            seeded += 1
        return seeded

    # ---------------------------------------------------------------- runs & immutable findings

    def save_run(self, run_dict: dict, *, execution_mode: str,
                 dataset_id: str = "baseline",
                 dataset_label: str = "Baseline Synthetic Dataset",
                 audit_scope: dict | None = None,
                 scope_records_count: int | None = None,
                 sql_rows_returned: int | None = None,
                 evaluated_records_count: int | None = None,
                 evaluated_records_note: str = "") -> str:
        if execution_mode not in EXECUTION_MODES:
            raise ValueError(f"execution_mode must be one of {EXECUTION_MODES}.")
        run_id = str(run_dict["run_id"])
        findings = list(run_dict.get("findings") or [])
        verified_exposure = round(sum(
            float(f.get("verification", {}).get("computed_amount_usd") or 0.0)
            for f in findings
            if f.get("verification", {}).get("status") == "verified"
        ), 2)
        escalated = sum(1 for f in findings if bool(f.get("needs_review")))
        escalation_rate = round(escalated / len(findings), 4) if findings else 0.0
        if sql_rows_returned is None:
            sql_rows_returned = _count_sql_rows_from_trace(run_dict.get("trace") or [])
        if not evaluated_records_note:
            if evaluated_records_count is not None:
                evaluated_records_note = f"Programmatically evaluated {evaluated_records_count} in-scope records."
            else:
                evaluated_records_note = (
                    f"SQL-aggregated agent run ({scope_records_count or 0} records in scope; "
                    f"{sql_rows_returned} rows returned by SQL queries)."
                )

        now = _utc_now()
        started_at = str(run_dict.get("started_at") or now)
        error_msg = redact_secrets(str(run_dict.get("error") or ""))
        con = self._connect()
        try:
            con.execute(
                """
                INSERT OR IGNORE INTO audit_runs (
                    run_id, started_at, completed_at, execution_mode, mode, dataset_id, dataset_label,
                    audit_scope_json, status, model, effort, duration_s,
                    scope_records_count, sql_rows_returned, evaluated_records_count, evaluated_records_note,
                    findings_count, verified_exposure_usd, escalated_count, escalation_rate,
                    tool_calls, turns, input_tokens, output_tokens, cache_read_tokens, cost_usd,
                    error_message, final_text, trace_json, drafts_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    run_id,
                    started_at,
                    now,
                    execution_mode,
                    str(run_dict.get("mode") or "audit"),
                    dataset_id,
                    dataset_label,
                    json.dumps(audit_scope or run_dict.get("audit_scope") or {}),
                    str(run_dict.get("status") or "completed"),
                    str(run_dict.get("model") or "unknown"),
                    str(run_dict.get("effort") or "n/a"),
                    float(run_dict.get("duration_s") or 0.0),
                    scope_records_count,
                    sql_rows_returned,
                    evaluated_records_count,
                    evaluated_records_note,
                    len(findings),
                    verified_exposure,
                    escalated,
                    escalation_rate,
                    int(run_dict.get("tool_calls") or 0),
                    int(run_dict.get("turns") or 0),
                    int(run_dict.get("input_tokens") or 0),
                    int(run_dict.get("output_tokens") or 0),
                    int(run_dict.get("cache_read_tokens") or 0),
                    round(float(run_dict.get("cost_usd") or 0.0), 4),
                    error_msg,
                    str(run_dict.get("final_text") or ""),
                    json.dumps(run_dict.get("trace") or [], default=str),
                    json.dumps(run_dict.get("drafts") or [], default=str),
                ),
            )
            for f in findings:
                v = f.get("verification") or {}
                con.execute(
                    """
                    INSERT OR IGNORE INTO findings (
                        run_id, finding_id, issue_type, supplier_id, contract_id, record_ids_json,
                        claimed_amount_usd, verified_amount_usd, verification_status, verification_notes_json,
                        evidence, contract_clause, confidence, needs_review, initial_review_status, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        run_id,
                        str(f["finding_id"]),
                        str(f["issue_type"]),
                        str(f.get("supplier_id") or ""),
                        str(f.get("contract_id") or ""),
                        json.dumps(list(f.get("record_ids") or [])),
                        round(float(f.get("amount_at_risk_usd") or 0.0), 2),
                        None if v.get("computed_amount_usd") is None else round(float(v["computed_amount_usd"]), 2),
                        str(v.get("status") or "unverifiable"),
                        json.dumps(list(v.get("notes") or [])),
                        str(f.get("evidence") or ""),
                        str(f.get("contract_clause") or ""),
                        float(f.get("confidence") or 0.0),
                        1 if f.get("needs_review") else 0,
                        str(f.get("review_status") or ("pending" if f.get("needs_review") else "auto_accepted")),
                        now,
                    ),
                )
            con.commit()
        finally:
            con.close()
        return run_id

    def _hydrate_run(self, row: sqlite3.Row) -> dict:
        d = dict(row)
        d["audit_scope"] = json.loads(d.pop("audit_scope_json") or "{}")
        d["trace"] = json.loads(d.pop("trace_json") or "[]")
        d["drafts"] = json.loads(d.pop("drafts_json") or "[]")
        return d

    def get_run(self, run_id: str) -> dict | None:
        con = self._connect()
        try:
            row = con.execute("SELECT * FROM audit_runs WHERE run_id = ?", (run_id,)).fetchone()
            return self._hydrate_run(row) if row else None
        finally:
            con.close()

    def list_runs(self, execution_mode: str | None = None, mode: str | None = None, limit: int = 100) -> list[dict]:
        clauses, params = [], []
        if execution_mode:
            clauses.append("execution_mode = ?")
            params.append(execution_mode)
        if mode:
            clauses.append("mode = ?")
            params.append(mode)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        con = self._connect()
        try:
            rows = con.execute(
                f"SELECT * FROM audit_runs {where} ORDER BY started_at DESC, completed_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            return [self._hydrate_run(r) for r in rows]
        finally:
            con.close()

    def get_findings_for_run(self, run_id: str) -> list[dict]:
        """Return immutable findings paired with latest human review decision and full audit trail."""
        con = self._connect()
        try:
            f_rows = con.execute(
                "SELECT * FROM findings WHERE run_id = ? ORDER BY finding_id ASC", (run_id,)
            ).fetchall()
            d_rows = con.execute(
                "SELECT * FROM review_decisions WHERE run_id = ? ORDER BY decision_id ASC", (run_id,)
            ).fetchall()
        finally:
            con.close()

        decisions_by_finding: dict[str, list[dict]] = {}
        for dr in d_rows:
            decisions_by_finding.setdefault(dr["finding_id"], []).append(dict(dr))

        out = []
        for fr in f_rows:
            hist = decisions_by_finding.get(fr["finding_id"], [])
            latest = hist[-1] if hist else None
            out.append({
                "run_id": fr["run_id"],
                "finding_id": fr["finding_id"],
                "issue_type": fr["issue_type"],
                "supplier_id": fr["supplier_id"],
                "contract_id": fr["contract_id"],
                "record_ids": json.loads(fr["record_ids_json"]),
                "amount_at_risk_usd": fr["claimed_amount_usd"],
                "verification": {
                    "status": fr["verification_status"],
                    "computed_amount_usd": fr["verified_amount_usd"],
                    "notes": json.loads(fr["verification_notes_json"]),
                },
                "evidence": fr["evidence"],
                "contract_clause": fr["contract_clause"],
                "confidence": fr["confidence"],
                "needs_review": bool(fr["needs_review"]),
                "initial_review_status": fr["initial_review_status"],
                "review_status": latest["decision"] if latest else fr["initial_review_status"],
                "latest_reviewer_id": latest["reviewer_id"] if latest else "",
                "latest_review_notes": latest["notes"] if latest else "",
                "latest_decided_at": latest["decided_at"] if latest else "",
                "decision_history": hist,
                "created_at": fr["created_at"],
            })
        return out

    # ---------------------------------------------------------------- append-only review ledger

    def record_review_decision(self, run_id: str, finding_id: str, decision: str,
                               reviewer_id: str, notes: str = "") -> dict:
        if decision not in VALID_DECISIONS:
            raise ValueError(f"decision must be one of {VALID_DECISIONS}.")
        reviewer = (reviewer_id or "").strip()[:80]
        if not reviewer:
            raise ValueError("Please enter a reviewer identifier (name or initials).")
        clean_notes = (notes or "").strip()[:1000]
        now = _utc_now()
        con = self._connect()
        try:
            exists = con.execute(
                "SELECT 1 FROM findings WHERE run_id = ? AND finding_id = ?", (run_id, finding_id)
            ).fetchone()
            if not exists:
                raise KeyError(f"Finding {finding_id} not found in run {run_id}.")
            cur = con.execute(
                """
                INSERT INTO review_decisions (run_id, finding_id, reviewer_id, decision, notes, decided_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, finding_id, reviewer, decision, clean_notes, now),
            )
            con.commit()
            decision_id = cur.lastrowid
        finally:
            con.close()
        self.log_event(
            "INFO", "review", f"Recorded {decision} decision for {finding_id}",
            run_id=run_id, details={"finding_id": finding_id, "decision": decision},
        )
        return {
            "decision_id": decision_id,
            "run_id": run_id,
            "finding_id": finding_id,
            "reviewer_id": reviewer,
            "decision": decision,
            "notes": clean_notes,
            "decided_at": now,
        }

    def save_draft_for_run(self, run_id: str, draft: dict) -> None:
        """Append a saved supplier email draft (never sent) to a run's drafts list."""
        con = self._connect()
        try:
            row = con.execute("SELECT drafts_json FROM audit_runs WHERE run_id = ?", (run_id,)).fetchone()
            if not row:
                return
            drafts = json.loads(row["drafts_json"] or "[]")
            drafts.append(draft)
            con.execute("UPDATE audit_runs SET drafts_json = ? WHERE run_id = ?", (json.dumps(drafts), run_id))
            con.commit()
        finally:
            con.close()

    # ---------------------------------------------------------------- datasets

    def register_dataset(self, descriptor: dict) -> None:
        con = self._connect()
        try:
            con.execute(
                """
                INSERT OR REPLACE INTO ingested_datasets (
                    dataset_id, label, ingestion_mode, created_at, files_json, row_counts_json,
                    supported_policies_json, unsupported_policies_json, warnings_json, db_path
                ) VALUES (?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    descriptor["dataset_id"],
                    descriptor["label"],
                    descriptor["ingestion_mode"],
                    descriptor["created_at"],
                    json.dumps(descriptor["files"]),
                    json.dumps(descriptor["row_counts"]),
                    json.dumps(descriptor["supported_policies"]),
                    json.dumps(descriptor["unsupported_policies"]),
                    json.dumps(descriptor.get("warnings") or []),
                    str(descriptor["db_path"]),
                ),
            )
            con.commit()
        finally:
            con.close()

    def _hydrate_dataset(self, row: sqlite3.Row) -> dict:
        return {
            "dataset_id": row["dataset_id"],
            "label": row["label"],
            "ingestion_mode": row["ingestion_mode"],
            "created_at": row["created_at"],
            "files": json.loads(row["files_json"]),
            "row_counts": json.loads(row["row_counts_json"]),
            "supported_policies": json.loads(row["supported_policies_json"]),
            "unsupported_policies": json.loads(row["unsupported_policies_json"]),
            "warnings": json.loads(row["warnings_json"]),
            "db_path": row["db_path"],
        }

    def list_datasets(self) -> list[dict]:
        con = self._connect()
        try:
            rows = con.execute("SELECT * FROM ingested_datasets ORDER BY created_at DESC").fetchall()
            return [self._hydrate_dataset(r) for r in rows]
        finally:
            con.close()

    def get_dataset(self, dataset_id: str) -> dict | None:
        con = self._connect()
        try:
            row = con.execute("SELECT * FROM ingested_datasets WHERE dataset_id = ?", (dataset_id,)).fetchone()
            return self._hydrate_dataset(row) if row else None
        finally:
            con.close()

    # ---------------------------------------------------------------- operational events & summary

    def log_event(self, level: str, category: str, message: str, run_id: str = "",
                  details: dict | None = None) -> None:
        safe_msg = redact_secrets(message)[:500]
        safe_details = redact_secrets(json.dumps(details or {}, default=str))[:2000]
        con = self._connect()
        try:
            con.execute(
                """
                INSERT INTO operational_events (timestamp, level, category, run_id, message, details_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_utc_now(), level.upper(), category, run_id, safe_msg, safe_details),
            )
            con.commit()
        finally:
            con.close()

    def list_events(self, limit: int = 100) -> list[dict]:
        con = self._connect()
        try:
            rows = con.execute(
                "SELECT * FROM operational_events ORDER BY event_id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            con.close()

    def get_all_findings_by_run(self, run_ids: list[str] | None = None) -> dict[str, list[dict]]:
        """Batch fetch immutable findings + latest human review status keyed by run_id."""
        if run_ids is None:
            run_ids = [r["run_id"] for r in self.list_runs(limit=500)]
        return {rid: self.get_findings_for_run(rid) for rid in run_ids}

    def operational_summary(self, execution_mode: str | None = None) -> dict:
        """Backward-compatible wrapper delegating to centralized services.metrics."""
        from .metrics import compute_mode_metrics
        runs = self.list_runs(execution_mode=execution_mode, limit=500)
        findings_by_run = self.get_all_findings_by_run([r["run_id"] for r in runs])
        events = self.list_events(limit=500)
        m = compute_mode_metrics(runs, findings_by_run, events)
        by_mode = {em: sum(1 for r in runs if r["execution_mode"] == em) for em in EXECUTION_MODES}
        return {
            "total_runs": m["total_runs"],
            "completed_runs": m["successful_runs"],
            "failed_or_stopped_runs": m["failed_runs"] + m["incomplete_runs"],
            "total_cost_usd": m["total_cost_usd"],
            "total_findings": m["total_findings"],
            "total_escalated": m["escalated_findings"],
            "escalation_rate": m["human_escalation_rate"] or 0.0,
            "avg_duration_s": m["avg_duration_s"] or 0.0,
            "avg_tool_calls": m["avg_tool_calls"] or 0.0,
            "by_execution_mode": by_mode,
        }


def get_store(session_id: str | None = None, force_public_demo: bool | None = None) -> OpsStore:
    """Return a local persistent OpsStore or a session-isolated public-demo OpsStore."""
    public_demo = config.is_public_demo() if force_public_demo is None else force_public_demo
    if public_demo:
        sid = validate_safe_id(session_id or f"sess_{uuid.uuid4().hex[:12]}", label="session_id")
        cleanup_stale_sessions(active_session_id=sid)
        sess_root = safe_child_path(config.SESSIONS_DIR, sid)
        return OpsStore(
            db_path=sess_root / "ops.db",
            uploads_dir=sess_root / "uploads",
            is_session_isolated=True,
            session_id=sid,
        )
    return OpsStore(
        db_path=config.OPS_DB_PATH,
        uploads_dir=config.UPLOADS_DIR,
        is_session_isolated=False,
    )
