"""Dataset-scoped state and telemetry persistence for live Claude runs started from the UI.

Keeps the Streamlit layer thin and makes these rules testable offline:
- Every live run reads only its own dataset snapshot, under the session's authorized upload directory.
- Ask state (prior findings used as conversational context) is partitioned per dataset.
- Every paid live run, including supplier-email drafts, is persisted to operational storage so its
  API cost appears in live cost reporting; only findings recorded during that run are persisted.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from agent.tools import RunState
from .storage import OpsStore


def dataset_db_path(dataset: dict) -> Path:
    return Path(dataset["db_path"])


def scope_record_count(dataset: dict) -> int:
    rc = dataset.get("row_counts") or {}
    return int(rc.get("purchase_orders", 0)) + int(rc.get("invoices", 0)) + int(rc.get("credits", 0))


def dataset_run_state(store: OpsStore, dataset: dict, **fields) -> RunState:
    """A fresh RunState bound to one dataset snapshot and the session's authorized directory."""
    return RunState(db_path=dataset_db_path(dataset), authorized_db_dir=store.uploads_dir, **fields)


def ask_state_for(store: OpsStore, dataset: dict, current: RunState | None,
                  current_dataset_id: str | None) -> tuple[RunState, bool]:
    """Reuse the Ask conversation state only for the same dataset; otherwise start a new partition.

    Returns (state, was_reset).
    """
    if current is not None and current_dataset_id == dataset["dataset_id"]:
        current.db_path = dataset_db_path(dataset)
        current.authorized_db_dir = store.uploads_dir
        return current, False
    return dataset_run_state(store, dataset), True


def persist_live_run(store: OpsStore, res: dict, dataset: dict, audit_scope: dict | None = None) -> str:
    """Save one live run (audit, ask, or draft) with its cost and only its own findings."""
    run_id = store.save_run(
        res,
        execution_mode="live",
        dataset_id=dataset["dataset_id"],
        dataset_label=dataset["label"],
        audit_scope=audit_scope if audit_scope is not None else res.get("audit_scope"),
        scope_records_count=scope_record_count(dataset),
    )
    store.log_event(
        "INFO" if res.get("status") == "completed" else "WARNING",
        "api",
        f"Live {res.get('mode', 'run')} {res['run_id']} finished with status {res.get('status')}",
        run_id=res["run_id"],
    )
    return run_id


def draft_supplier_email(store: OpsStore, source_run: dict, finding: dict, dataset: dict, question: str,
                         runner: Callable[..., object], **runner_kwargs) -> dict:
    """Run a draft-only supplier email request, persist its telemetry, and attach drafts to the source run.

    `runner` is agent.loop.run_draft_email (injected so tests can pass a mocked client).
    Nothing is ever sent; drafts are stored for buyer review only.
    """
    state = dataset_run_state(store, dataset)
    res = runner(finding=finding, question=question, state=state,
                 dataset_id=dataset["dataset_id"], **runner_kwargs)
    res = res.to_dict() if hasattr(res, "to_dict") else res
    persist_live_run(store, res, dataset, audit_scope={"source_run_id": source_run["run_id"],
                                                       "finding_id": finding["finding_id"]})
    for d in res.get("drafts") or []:
        store.save_draft_for_run(source_run["run_id"], d)
    return res
