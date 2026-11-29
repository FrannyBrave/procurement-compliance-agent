"""Schema-anchored procurement CSV ingestion, isolated read-only snapshot creation,
and offline deterministic policy pre-checks.

Relational dependencies (anchored to baseline suppliers S01-S15, contracts C01-C10, and terms.json):
- Full transactional batch: purchase_orders.csv + invoices.csv + optional credits.csv
- Purchase orders only: purchase_orders.csv (enables PO-level checks only)
- Invoices only: invoices.csv referencing baseline POs (enables invoice-level checks only)

Security & integrity invariants:
- Never reads data/answers/.
- Never modifies baseline data/procurement.db.
- Enforces file size and row limits, strict schemas, data types, duplicate ID checks,
  foreign-key integrity, and path-traversal protection.
- Compiles validated uploads into isolated read-only SQLite snapshots (chmod 0o444) queried
  exclusively through agent.db's 3-layer read-only guard.
- Offline deterministic pre-checks are clearly labeled as deterministic rules (never live AI).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
import io
import math
import os
from pathlib import Path
import sqlite3
import time
import uuid

from agent import config, db
from agent.verify import ISSUE_TYPES, QUARTERS, load_terms, verify_finding
from .security import detect_suspicious_instructions, has_formula_prefix, safe_child_path, safe_filename

REQUIRED_COLUMNS: dict[str, list[str]] = {
    "purchase_orders": [
        "po_id", "po_date", "supplier_id", "category", "item_code", "description",
        "quantity", "unit_price", "amount", "contract_id", "requester", "business_unit",
    ],
    "invoices": [
        "invoice_id", "po_id", "supplier_id", "invoice_date", "quantity", "unit_price", "amount",
    ],
    "credits": [
        "credit_id", "supplier_id", "contract_id", "credit_date", "amount", "reason",
    ],
}

_FREE_TEXT_COLUMNS: dict[str, tuple[str, ...]] = {
    "purchase_orders": ("description", "requester", "business_unit", "category"),
    "invoices": (),
    "credits": ("reason",),
}

_SNAPSHOT_SCHEMA = """
CREATE TABLE suppliers (supplier_id TEXT PRIMARY KEY, name TEXT, category TEXT, country TEXT);
CREATE TABLE contracts (contract_id TEXT PRIMARY KEY, supplier_id TEXT, category TEXT,
                        start_date TEXT, end_date TEXT);
CREATE TABLE purchase_orders (po_id TEXT PRIMARY KEY, po_date TEXT, supplier_id TEXT, category TEXT,
                              item_code TEXT, description TEXT, quantity INTEGER, unit_price REAL,
                              amount REAL, contract_id TEXT, requester TEXT, business_unit TEXT);
CREATE TABLE invoices (invoice_id TEXT PRIMARY KEY, po_id TEXT, supplier_id TEXT, invoice_date TEXT,
                       quantity INTEGER, unit_price REAL, amount REAL);
CREATE TABLE credits (credit_id TEXT PRIMARY KEY, supplier_id TEXT, contract_id TEXT, credit_date TEXT,
                      amount REAL, reason TEXT);
"""

# Self-contained synthetic sample rows for public/local testing (never reads data/answers/).
_SAMPLE_POS = [
    ("PO-90001", "2026-02-10", "S01", "Direct Materials", "DM-1010", "Cold-rolled steel sheet, 16 gauge", 10, 1185.00, 11850.00, "C01", "M. Chen", "Plant A"),
    ("PO-90002", "2026-02-18", "S01", "Direct Materials", "DM-1010", "Cold-rolled steel sheet, 16 gauge", 12, 1265.00, 15180.00, "C01", "R. Okafor", "Plant A"),
    ("PO-90003", "2026-03-04", "S03", "MRO", "MRO-311", "Ball bearing 6205-2RS", 100, 7.85, 785.00, "C03", "J. Alvarez", "Plant B"),
    ("PO-90004", "2026-03-15", "S11", "MRO", "QP-114", "Nitrile gloves, box of 100 (web order)", 40, 14.99, 599.60, "", "T. Brooks", "Plant B"),
    ("PO-90005", "2026-04-12", "S05", "Logistics & Freight", "LOG-501", "FTL dry van, Chicago to Dallas", 4, 2350.00, 9400.00, "C05", "L. Novak", "Distribution"),
    ("PO-90006", "2026-05-08", "S07", "IT & Software", "IT-701", "ERP user license, monthly", 50, 85.00, 4250.00, "C07", "A. Haddad", "Corporate"),
    ("PO-90007", "2026-06-01", "S13", "Professional Services", "PS-100", "Strategy workshop, daily rate", 2, 4200.00, 8400.00, "", "S. Patel", "Corporate"),
    ("PO-90008", "2026-07-15", "S04", "Facilities", "FAC-100", "Janitorial service, Plant A (monthly)", 1, 9400.00, 9400.00, "C04", "M. Chen", "Plant A"),
]

_SAMPLE_INVOICES = [
    ("INV-950001", "PO-90001", "S01", "2026-02-25", 10, 1185.00, 11850.00),
    ("INV-950002", "PO-90002", "S01", "2026-03-05", 12, 1265.00, 15180.00),
    ("INV-950003", "PO-90003", "S03", "2026-03-20", 110, 7.85, 863.50),
    ("INV-950004", "PO-90004", "S11", "2026-03-28", 40, 14.99, 599.60),
    ("INV-950005", "PO-90005", "S05", "2026-04-28", 4, 2350.00, 9400.00),
    ("INV-950006", "PO-90005", "S05", "2026-05-01", 4, 2350.00, 9400.00),
    ("INV-950007", "PO-90006", "S07", "2026-05-24", 50, 85.00, 4250.00),
    ("INV-950008", "PO-90007", "S13", "2026-06-18", 2, 4200.00, 8400.00),
    ("INV-950009", "PO-90008", "S04", "2026-08-01", 1, 9400.00, 9400.00),
]

_SAMPLE_CREDITS = [
    ("CR-901", "S03", "C03", "2026-04-10", 125.00, "Damaged goods return"),
]


@dataclass
class ValidationResult:
    ok: bool
    table_name: str
    rows: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    suspicious_text_count: int = 0
    formula_cell_count: int = 0


def template_csv(table_name: str) -> str:
    """Return a blank schema-compliant CSV template for download."""
    if table_name not in REQUIRED_COLUMNS:
        raise ValueError(f"Unsupported table template: {table_name}")
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(REQUIRED_COLUMNS[table_name])
    return buf.getvalue()


def sample_batch_csvs() -> dict[str, str]:
    """Return a validated synthetic sample batch referencing baseline suppliers/contracts."""
    data = {
        "purchase_orders": _SAMPLE_POS,
        "invoices": _SAMPLE_INVOICES,
        "credits": _SAMPLE_CREDITS,
    }
    out = {}
    for table, rows in data.items():
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(REQUIRED_COLUMNS[table])
        writer.writerows(rows)
        out[table] = buf.getvalue()
    return out


def _parse_iso_date(value: str, label: str, row_num: int, errors: list[str]) -> str:
    s = (value or "").strip()
    try:
        date.fromisoformat(s)
        return s
    except ValueError:
        errors.append(f"Row {row_num}: invalid ISO date for '{label}' ({s!r}; expected YYYY-MM-DD).")
        return ""


def _parse_pos_int(value: str, label: str, row_num: int, errors: list[str]) -> int:
    s = (value or "").strip()
    try:
        n = int(s)
        if n <= 0:
            raise ValueError("must be > 0")
        return n
    except ValueError:
        errors.append(f"Row {row_num}: '{label}' must be a positive integer (got {s!r}).")
        return 0


def _parse_pos_float(value: str, label: str, row_num: int, errors: list[str]) -> float:
    s = (value or "").strip()
    try:
        x = float(s)
        if not math.isfinite(x) or x <= 0:
            raise ValueError("must be finite > 0")
        return round(x, 2)
    except ValueError:
        errors.append(f"Row {row_num}: '{label}' must be a positive number (got {s!r}).")
        return 0.0


def validate_csv_bytes(table_name: str, raw: bytes, filename: str = "") -> ValidationResult:
    """Validate uploaded CSV bytes for structure, types, duplicates, and untrusted text patterns."""
    if table_name not in REQUIRED_COLUMNS:
        return ValidationResult(ok=False, table_name=table_name, errors=[f"Unsupported table: {table_name}"])
    display_name = safe_filename(filename or f"{table_name}.csv")
    errors: list[str] = []
    warnings: list[str] = []

    if not raw:
        return ValidationResult(ok=False, table_name=table_name, errors=[f"{display_name}: file is empty."])
    if len(raw) > config.MAX_UPLOAD_BYTES:
        mb = config.MAX_UPLOAD_BYTES / (1024 * 1024)
        return ValidationResult(
            ok=False, table_name=table_name,
            errors=[f"{display_name}: file exceeds the {mb:.1f} MB upload size limit."],
        )
    if b"\x00" in raw:
        return ValidationResult(ok=False, table_name=table_name, errors=[f"{display_name}: binary/null bytes detected."])
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ValidationResult(ok=False, table_name=table_name, errors=[f"{display_name}: file must be valid UTF-8 text."])

    try:
        raw_rows = list(csv.reader(io.StringIO(text)))
    except csv.Error as e:
        return ValidationResult(ok=False, table_name=table_name, errors=[f"{display_name}: malformed CSV ({e})."])

    # Drop completely blank trailing lines
    raw_rows = [r for r in raw_rows if any(cell.strip() for cell in r)]
    if len(raw_rows) < 2:
        return ValidationResult(
            ok=False, table_name=table_name,
            errors=[f"{display_name}: must include a header row and at least one data row."],
        )

    header = [h.strip() for h in raw_rows[0]]
    required = REQUIRED_COLUMNS[table_name]
    missing_cols = [c for c in required if c not in header]
    if missing_cols:
        return ValidationResult(
            ok=False, table_name=table_name,
            errors=[f"{display_name}: missing required columns: {', '.join(missing_cols)}."],
        )
    if len(set(header)) != len(header):
        return ValidationResult(
            ok=False, table_name=table_name,
            errors=[f"{display_name}: duplicate column headers detected."],
        )
    extra_cols = [c for c in header if c not in required]
    if extra_cols:
        warnings.append(f"{display_name}: ignoring unrecognized columns: {', '.join(extra_cols)}.")

    data_rows = raw_rows[1:]
    if len(data_rows) > config.MAX_UPLOAD_ROWS:
        return ValidationResult(
            ok=False, table_name=table_name,
            errors=[f"{display_name}: contains {len(data_rows)} rows, exceeding the {config.MAX_UPLOAD_ROWS} row limit."],
        )

    col_idx = {c: header.index(c) for c in required}
    pk_col = required[0]
    seen_pks: set[str] = set()
    parsed: list[dict] = []
    suspicious_count = 0
    formula_count = 0

    for idx, r in enumerate(data_rows, start=2):
        if len(r) != len(header):
            errors.append(f"{display_name} row {idx}: expected {len(header)} columns, found {len(r)}.")
            continue
        rec = {c: r[col_idx[c]].strip() for c in required}
        pk = rec[pk_col]
        if not pk:
            errors.append(f"{display_name} row {idx}: '{pk_col}' is required.")
            continue
        if pk in seen_pks:
            errors.append(f"{display_name} row {idx}: duplicate {pk_col} '{pk}'.")
            continue
        seen_pks.add(pk)

        for tcol in _FREE_TEXT_COLUMNS[table_name]:
            val = rec.get(tcol, "")
            if detect_suspicious_instructions(val):
                suspicious_count += 1
            if has_formula_prefix(val):
                formula_count += 1

        if table_name == "purchase_orders":
            po_date = _parse_iso_date(rec["po_date"], "po_date", idx, errors)
            qty = _parse_pos_int(rec["quantity"], "quantity", idx, errors)
            unit_price = _parse_pos_float(rec["unit_price"], "unit_price", idx, errors)
            amount = _parse_pos_float(rec["amount"], "amount", idx, errors)
            for req_str in ("supplier_id", "category", "item_code"):
                if not rec[req_str]:
                    errors.append(f"{display_name} row {idx}: '{req_str}' is required.")
            if qty > 0 and unit_price > 0 and amount > 0:
                expected_amt = round(qty * unit_price, 2)
                if abs(amount - expected_amt) > max(0.05, 0.01 * expected_amt):
                    errors.append(
                        f"{display_name} row {idx} ({pk}): amount ${amount:,.2f} does not match "
                        f"quantity × unit_price (${expected_amt:,.2f})."
                    )
            parsed.append({
                "po_id": pk,
                "po_date": po_date,
                "supplier_id": rec["supplier_id"],
                "category": rec["category"],
                "item_code": rec["item_code"],
                "description": rec["description"][:300],
                "quantity": qty,
                "unit_price": unit_price,
                "amount": amount,
                "contract_id": rec["contract_id"] or None,
                "requester": rec["requester"][:120],
                "business_unit": rec["business_unit"][:120],
            })
        elif table_name == "invoices":
            inv_date = _parse_iso_date(rec["invoice_date"], "invoice_date", idx, errors)
            qty = _parse_pos_int(rec["quantity"], "quantity", idx, errors)
            unit_price = _parse_pos_float(rec["unit_price"], "unit_price", idx, errors)
            amount = _parse_pos_float(rec["amount"], "amount", idx, errors)
            for req_str in ("po_id", "supplier_id"):
                if not rec[req_str]:
                    errors.append(f"{display_name} row {idx}: '{req_str}' is required.")
            if qty > 0 and unit_price > 0 and amount > 0:
                expected_amt = round(qty * unit_price, 2)
                if abs(amount - expected_amt) > max(0.05, 0.01 * expected_amt):
                    errors.append(
                        f"{display_name} row {idx} ({pk}): amount ${amount:,.2f} does not match "
                        f"quantity × unit_price (${expected_amt:,.2f})."
                    )
            parsed.append({
                "invoice_id": pk,
                "po_id": rec["po_id"],
                "supplier_id": rec["supplier_id"],
                "invoice_date": inv_date,
                "quantity": qty,
                "unit_price": unit_price,
                "amount": amount,
            })
        elif table_name == "credits":
            cr_date = _parse_iso_date(rec["credit_date"], "credit_date", idx, errors)
            amount = _parse_pos_float(rec["amount"], "amount", idx, errors)
            for req_str in ("supplier_id", "contract_id"):
                if not rec[req_str]:
                    errors.append(f"{display_name} row {idx}: '{req_str}' is required.")
            parsed.append({
                "credit_id": pk,
                "supplier_id": rec["supplier_id"],
                "contract_id": rec["contract_id"],
                "credit_date": cr_date,
                "amount": amount,
                "reason": rec["reason"][:300],
            })

    if suspicious_count:
        warnings.append(
            f"{display_name}: detected {suspicious_count} text cell(s) containing instruction-like patterns. "
            "All uploaded text is treated strictly as untrusted data, never as instructions."
        )
    if formula_count:
        warnings.append(
            f"{display_name}: detected {formula_count} cell(s) starting with spreadsheet formula characters "
            "(=, +, -, @); exported CSVs neutralize these automatically."
        )
    return ValidationResult(
        ok=not errors,
        table_name=table_name,
        rows=parsed,
        errors=errors[:50],
        warnings=warnings,
        suspicious_text_count=suspicious_count,
        formula_cell_count=formula_count,
    )


def _baseline_master_data() -> tuple[list[dict], list[dict], dict[str, dict]]:
    suppliers = db.fetch_all("SELECT supplier_id, name, category, country FROM suppliers")
    contracts = db.fetch_all("SELECT contract_id, supplier_id, category, start_date, end_date FROM contracts")
    pos_by_id = {
        r["po_id"]: r for r in db.fetch_all("SELECT * FROM purchase_orders")
    }
    return suppliers, contracts, pos_by_id


def ingest_dataset(
    uploads_dir: Path,
    label: str,
    po_bytes: bytes | None = None,
    inv_bytes: bytes | None = None,
    cr_bytes: bytes | None = None,
    filenames: dict[str, str] | None = None,
) -> tuple[dict | None, list[str], list[str]]:
    """Validate transactional CSVs against baseline master data and build an isolated read-only SQLite snapshot."""
    filenames = filenames or {}
    if po_bytes is None and inv_bytes is None:
        return None, ["Upload at least purchase_orders.csv or invoices.csv."], []

    errors: list[str] = []
    warnings: list[str] = []
    po_res = validate_csv_bytes("purchase_orders", po_bytes, filenames.get("purchase_orders", "purchase_orders.csv")) if po_bytes is not None else None
    inv_res = validate_csv_bytes("invoices", inv_bytes, filenames.get("invoices", "invoices.csv")) if inv_bytes is not None else None
    cr_res = validate_csv_bytes("credits", cr_bytes, filenames.get("credits", "credits.csv")) if cr_bytes is not None else None

    for res in (po_res, inv_res, cr_res):
        if res is not None:
            errors.extend(res.errors)
            warnings.extend(res.warnings)
    if errors:
        return None, errors[:50], warnings

    suppliers, contracts, baseline_pos = _baseline_master_data()
    valid_suppliers = {s["supplier_id"] for s in suppliers}
    valid_contracts = {c["contract_id"] for c in contracts}

    # Referential integrity checks
    if po_res is not None:
        po_lookup = {r["po_id"]: r for r in po_res.rows}
        for r in po_res.rows:
            if r["supplier_id"] not in valid_suppliers:
                errors.append(f"PO {r['po_id']}: unknown supplier_id '{r['supplier_id']}' (expected one of baseline S01–S15).")
            if r["contract_id"] and r["contract_id"] not in valid_contracts:
                errors.append(f"PO {r['po_id']}: unknown contract_id '{r['contract_id']}' (expected one of baseline C01–C10).")
    else:
        po_lookup = baseline_pos

    if inv_res is not None:
        for r in inv_res.rows:
            if r["supplier_id"] not in valid_suppliers:
                errors.append(f"Invoice {r['invoice_id']}: unknown supplier_id '{r['supplier_id']}'.")
            ref_po = po_lookup.get(r["po_id"])
            if ref_po is None:
                source_hint = "uploaded purchase_orders.csv" if po_res is not None else "baseline purchase_orders"
                errors.append(f"Invoice {r['invoice_id']}: references unknown po_id '{r['po_id']}' not in {source_hint}.")
            elif ref_po["supplier_id"] != r["supplier_id"]:
                errors.append(
                    f"Invoice {r['invoice_id']}: supplier_id '{r['supplier_id']}' does not match "
                    f"PO {r['po_id']} supplier_id '{ref_po['supplier_id']}'."
                )

    if cr_res is not None:
        for r in cr_res.rows:
            if r["supplier_id"] not in valid_suppliers:
                errors.append(f"Credit {r['credit_id']}: unknown supplier_id '{r['supplier_id']}'.")
            if r["contract_id"] not in valid_contracts:
                errors.append(f"Credit {r['credit_id']}: unknown contract_id '{r['contract_id']}'.")

    if errors:
        return None, errors[:50], warnings

    # Determine ingestion mode and supported policies honestly
    if po_res is not None and inv_res is not None and cr_res is not None:
        ingestion_mode = "full_transactional_batch"
        supported = list(ISSUE_TYPES)
        unsupported = {}
    elif po_res is not None and inv_res is not None:
        ingestion_mode = "po_and_invoices_batch"
        supported = [
            "price_above_contract", "off_contract", "expired_contract",
            "invoice_po_mismatch", "duplicate_invoice",
        ]
        unsupported = {"missed_rebate": "Requires credits.csv to verify whether earned rebates were already credited."}
    elif po_res is not None:
        ingestion_mode = "purchase_orders_only"
        supported = ["price_above_contract", "off_contract", "expired_contract"]
        unsupported = {
            "invoice_po_mismatch": "Requires invoices.csv.",
            "duplicate_invoice": "Requires invoices.csv.",
            "missed_rebate": "Requires credits.csv alongside full-quarter purchase_orders.csv.",
        }
    else:
        ingestion_mode = "invoices_only_vs_baseline_pos"
        supported = ["invoice_po_mismatch", "duplicate_invoice"]
        unsupported = {
            "price_above_contract": "Requires uploaded purchase_orders.csv (baseline POs used only as FK reference).",
            "off_contract": "Requires uploaded purchase_orders.csv.",
            "expired_contract": "Requires uploaded purchase_orders.csv.",
            "missed_rebate": "Requires uploaded purchase_orders.csv and credits.csv.",
        }

    # Build isolated read-only SQLite snapshot
    dataset_id = f"ds-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    ds_dir = safe_child_path(uploads_dir, dataset_id)
    ds_dir.mkdir(parents=True, exist_ok=True)
    db_file = ds_dir / "procurement.db"

    po_rows = po_res.rows if po_res is not None else list(baseline_pos.values())
    inv_rows = inv_res.rows if inv_res is not None else []
    cr_rows = cr_res.rows if cr_res is not None else []

    con = sqlite3.connect(db_file)
    try:
        con.executescript(_SNAPSHOT_SCHEMA)
        for name, rows in (
            ("suppliers", suppliers),
            ("contracts", contracts),
            ("purchase_orders", po_rows),
            ("invoices", inv_rows),
            ("credits", cr_rows),
        ):
            if not rows:
                continue
            cols = list(rows[0].keys())
            con.executemany(
                f"INSERT INTO {name} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                [[None if r[c] == "" else r[c] for c in cols] for r in rows],
            )
        con.commit()
    finally:
        con.close()

    # Mark snapshot read-only at the OS level in addition to SQLite URI mode=ro
    os.chmod(db_file, 0o444)

    clean_label = (label or "").strip()[:80] or f"Uploaded batch ({dataset_id})"
    descriptor = {
        "dataset_id": dataset_id,
        "label": clean_label,
        "ingestion_mode": ingestion_mode,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "files": {k: safe_filename(v) for k, v in filenames.items() if v},
        "row_counts": {
            "suppliers": len(suppliers),
            "contracts": len(contracts),
            "purchase_orders": len(po_rows),
            "invoices": len(inv_rows),
            "credits": len(cr_rows),
        },
        "supported_policies": supported,
        "unsupported_policies": unsupported,
        "warnings": warnings,
        "db_path": str(db_file),
    }
    return descriptor, [], warnings


# ---------------------------------------------------------------- offline deterministic pre-check

def _filter_sql(supplier_ids: list[str] | None, date_col: str, date_from: str, date_to: str,
                prefix: str = "") -> tuple[str, list]:
    clauses, params = [], []
    if supplier_ids:
        clauses.append(f"{prefix}supplier_id IN ({','.join('?' * len(supplier_ids))})")
        params.extend(supplier_ids)
    if date_from:
        clauses.append(f"{prefix}{date_col} >= ?")
        params.append(date_from)
    if date_to:
        clauses.append(f"{prefix}{date_col} <= ?")
        params.append(date_to)
    return (" AND ".join(clauses), params)


def run_deterministic_precheck(
    db_path: Path | None = None,
    *,
    dataset_id: str = "baseline",
    dataset_label: str = "Baseline Synthetic Dataset",
    issue_types: list[str] | None = None,
    supplier_ids: list[str] | None = None,
    date_from: str = "",
    date_to: str = "",
    supported_policies: list[str] | None = None,
    authorized_dir: Path | None = None,
) -> dict:
    """Run an offline deterministic compliance pre-check (zero API calls, never live AI).

    Every candidate finding is independently verified via agent.verify.verify_finding() against the
    read-only SQLite database and extracted contract terms.
    """
    for value in (date_from, date_to):
        if value:
            date.fromisoformat(value)   # raises ValueError on malformed scope dates
    t0 = time.monotonic()
    allowed = list(supported_policies) if supported_policies is not None else list(ISSUE_TYPES)
    selected = [t for t in (issue_types or allowed) if t in allowed]
    terms = load_terms() or {}
    findings: list[dict] = []
    trace: list[dict] = []
    seq = 0
    evaluated_records = 0

    def add_finding(issue_type: str, supplier_id: str, contract_id: str, record_ids: list[str],
                    claimed: float, evidence: str, clause: str) -> None:
        nonlocal seq
        ids = sorted({r.strip() for r in record_ids if r.strip()})
        candidate = {
            "issue_type": issue_type,
            "supplier_id": supplier_id,
            "contract_id": contract_id,
            "record_ids": ids,
            "amount_at_risk_usd": round(float(claimed), 2),
            "evidence": evidence,
            "contract_clause": clause,
            "confidence": 1.0,
        }
        verification = verify_finding(candidate, terms=terms, db_path=db_path, authorized_dir=authorized_dir)
        if verification["status"] == "not_supported":
            return
        seq += 1
        fid = f"F-{seq:03d}"
        needs_review = verification["status"] != "verified"
        candidate["finding_id"] = fid
        candidate["verification"] = verification
        candidate["needs_review"] = needs_review
        candidate["review_status"] = "pending" if needs_review else "auto_accepted"
        findings.append(candidate)

    # Fetch scoped POs, invoices, credits read-only
    po_where, po_params = _filter_sql(supplier_ids, "po_date", date_from, date_to)
    po_sql = f"SELECT * FROM purchase_orders {'WHERE ' + po_where if po_where else ''} ORDER BY po_date, po_id"
    pos = db.fetch_all(po_sql, tuple(po_params), db_path=db_path, authorized_dir=authorized_dir)

    inv_where, inv_params = _filter_sql(supplier_ids, "invoice_date", date_from, date_to)
    inv_sql = f"SELECT * FROM invoices {'WHERE ' + inv_where if inv_where else ''} ORDER BY invoice_date, invoice_id"
    invoices = db.fetch_all(inv_sql, tuple(inv_params), db_path=db_path, authorized_dir=authorized_dir)

    contracts = db.fetch_all("SELECT * FROM contracts ORDER BY contract_id", db_path=db_path, authorized_dir=authorized_dir)
    contracts_by_id = {c["contract_id"]: c for c in contracts}
    pos_by_id = {p["po_id"]: p for p in db.fetch_all("SELECT * FROM purchase_orders", db_path=db_path, authorized_dir=authorized_dir)}
    credits_count = int(db.fetch_all("SELECT COUNT(*) AS n FROM credits", db_path=db_path, authorized_dir=authorized_dir)[0]["n"])
    scope_records_count = len(pos) + len(invoices) + credits_count

    # 1. price_above_contract
    if "price_above_contract" in selected:
        checked = 0
        for p in pos:
            if not p["contract_id"]:
                continue
            checked += 1
            t = terms.get(p["contract_id"])
            if not t:
                continue
            c_price = {i["item_code"]: i["unit_price"] for i in t.get("items", [])}.get(p["item_code"])
            if c_price is not None and p["unit_price"] > c_price + 0.005:
                over = round((p["unit_price"] - c_price) * p["quantity"], 2)
                add_finding(
                    "price_above_contract", p["supplier_id"], p["contract_id"], [p["po_id"]], over,
                    f"{p['po_id']} ({p['po_date']}) billed {p['item_code']} at ${p['unit_price']:.2f} vs "
                    f"contract {p['contract_id']} price ${c_price:.2f} x {p['quantity']} = ${over:,.2f} over.",
                    "Section 2. Pricing (fixed contract unit prices)",
                )
        evaluated_records += checked
        trace.append({"kind": "precheck", "policy": "price_above_contract", "checked_records": checked})

    # 2. off_contract
    if "off_contract" in selected:
        checked = 0
        for p in pos:
            if p["contract_id"]:
                continue
            checked += 1
            own = [c for c in contracts if c["supplier_id"] == p["supplier_id"] and c["start_date"] <= p["po_date"] <= c["end_date"]]
            if own:
                continue
            covering = [c for c in contracts if c["category"] == p["category"] and c["start_date"] <= p["po_date"] <= c["end_date"]]
            if covering:
                cov_ids = ", ".join(c["contract_id"] for c in covering)
                add_finding(
                    "off_contract", p["supplier_id"], covering[0]["contract_id"], [p["po_id"]], p["amount"],
                    f"{p['po_id']} ({p['po_date']}) spent ${p['amount']:,.2f} with non-contracted {p['supplier_id']} "
                    f"in {p['category']}; active contract(s) covering category: {cov_ids}.",
                    "Section 6. Exclusivity (contracted category sourcing)",
                )
        evaluated_records += checked
        trace.append({"kind": "precheck", "policy": "off_contract", "checked_records": checked})

    # 3. expired_contract
    if "expired_contract" in selected:
        checked = 0
        for p in pos:
            if not p["contract_id"]:
                continue
            checked += 1
            c = contracts_by_id.get(p["contract_id"])
            if c and not (c["start_date"] <= p["po_date"] <= c["end_date"]):
                add_finding(
                    "expired_contract", p["supplier_id"], c["contract_id"], [p["po_id"]], p["amount"],
                    f"{p['po_id']} dated {p['po_date']} (${p['amount']:,.2f}) references {c['contract_id']}, "
                    f"whose term ran {c['start_date']} to {c['end_date']}.",
                    "Section 1. Term (no automatic renewal)",
                )
        evaluated_records += checked
        trace.append({"kind": "precheck", "policy": "expired_contract", "checked_records": checked})

    # 4. invoice_po_mismatch
    if "invoice_po_mismatch" in selected:
        checked = 0
        for inv in invoices:
            po = pos_by_id.get(inv["po_id"])
            if not po:
                continue
            checked += 1
            if inv["quantity"] != po["quantity"] or abs(inv["unit_price"] - po["unit_price"]) >= 0.005:
                diff = round(inv["amount"] - po["amount"], 2)
                add_finding(
                    "invoice_po_mismatch", inv["supplier_id"], po.get("contract_id") or "", [inv["invoice_id"]], diff,
                    f"{inv['invoice_id']} bills {inv['quantity']} x ${inv['unit_price']:.2f} (${inv['amount']:,.2f}) "
                    f"vs {po['po_id']} {po['quantity']} x ${po['unit_price']:.2f} (${po['amount']:,.2f}); diff ${diff:,.2f}.",
                    "Section 3. Payment Terms (invoice must match PO quantity and price)",
                )
        evaluated_records += checked
        trace.append({"kind": "precheck", "policy": "invoice_po_mismatch", "checked_records": checked})

    # 5. duplicate_invoice
    if "duplicate_invoice" in selected:
        groups: dict[tuple, list[dict]] = {}
        for inv in invoices:
            key = (inv["po_id"], round(float(inv["amount"]), 2), inv["supplier_id"])
            groups.setdefault(key, []).append(inv)
        for (po_id, amount, sid), grp in groups.items():
            if len(grp) > 1:
                inv_ids = sorted(i["invoice_id"] for i in grp)
                dup_amt = round(amount * (len(grp) - 1), 2)
                add_finding(
                    "duplicate_invoice", sid, "", inv_ids, dup_amt,
                    f"{len(grp)} identical invoices ({', '.join(inv_ids)}) for {po_id} at ${amount:,.2f} each.",
                    "Section 3. Payment Terms (prevent duplicate invoice payment)",
                )
        evaluated_records += len(invoices)
        trace.append({"kind": "precheck", "policy": "duplicate_invoice", "checked_records": len(invoices)})

    # 6. missed_rebate
    if "missed_rebate" in selected:
        as_of = date.fromisoformat(config.AS_OF_DATE)
        checked = 0
        year = config.AS_OF_DATE[:4]
        for cid, t in sorted(terms.items()):
            if not t.get("rebate"):
                continue
            c = contracts_by_id.get(cid)
            if not c:
                continue
            if supplier_ids and c["supplier_id"] not in supplier_ids:
                continue
            for q, (q_start_mmdd, q_end_mmdd) in QUARTERS.items():
                q_start, q_end = f"{year}-{q_start_mmdd}", f"{year}-{q_end_mmdd}"
                if date.fromisoformat(q_end) + timedelta(days=30) > as_of:
                    continue
                if date_from and q_end < date_from:
                    continue
                if date_to and q_start > date_to:
                    continue
                checked += 1
                spend = db.fetch_all(
                    "SELECT COALESCE(SUM(amount), 0) AS s FROM purchase_orders WHERE contract_id = ? "
                    "AND po_date BETWEEN ? AND ? AND po_date BETWEEN ? AND ?",
                    (cid, q_start, q_end, t["start_date"], t["end_date"]),
                    db_path=db_path,
                    authorized_dir=authorized_dir,
                )[0]["s"]
                threshold = t["rebate"]["quarterly_threshold_usd"]
                if spend <= threshold:
                    continue
                owed = round(spend * t["rebate"]["percent"] / 100.0, 2)
                credited = db.fetch_all(
                    "SELECT COALESCE(SUM(amount), 0) AS s FROM credits WHERE contract_id = ? AND reason LIKE ?",
                    (cid, f"%rebate%{year}{q}%"),
                    db_path=db_path,
                    authorized_dir=authorized_dir,
                )[0]["s"]
                if credited < owed - 1:
                    key = f"{cid}:{year}{q}"
                    add_finding(
                        "missed_rebate", c["supplier_id"], cid, [key], round(owed - credited, 2),
                        f"{key} spend ${spend:,.2f} exceeded ${threshold:,.0f} threshold; "
                        f"{t['rebate']['percent']}% rebate owed ${owed:,.2f}, credited ${credited:,.2f}.",
                        "Section 4. Volume Rebate (credit due 30 days after quarter end)",
                    )
        evaluated_records += checked
        trace.append({"kind": "precheck", "policy": "missed_rebate", "checked_records": checked})

    duration_s = round(time.monotonic() - t0, 3)
    verified_total = sum(
        float(f["verification"]["computed_amount_usd"] or 0.0)
        for f in findings if f["verification"]["status"] == "verified"
    )
    summary_md = (
        f"### Offline Deterministic Policy Pre-Check Summary *(Not a Live AI Run)*\n\n"
        f"- **Dataset:** {dataset_label} (`{dataset_id}`)\n"
        f"- **Policies evaluated:** {', '.join(selected) if selected else 'None'}\n"
        f"- **Records evaluated:** {evaluated_records} policy-level record checks across {scope_records_count} in-scope records\n"
        f"- **Verified compliance exposure:** **${verified_total:,.2f}** across **{len(findings)}** finding(s)\n\n"
        f"> **Scope & Limitation Note:** This offline pre-check applies deterministic Python rules over structured "
        f"tables and extracted contract terms (`terms.json`). It does not call the Claude API, does not interpret "
        f"free-text contract prose or subtle edge-case ambiguities, and schema validation does not guarantee perfect "
        f"compliance detection on arbitrary real-world datasets."
    )

    return {
        "run_id": f"precheck-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}",
        "mode": "precheck",
        "execution_mode": "deterministic_precheck",
        "dataset_id": dataset_id,
        "dataset_label": dataset_label,
        "audit_scope": {
            "issue_types": selected,
            "supplier_ids": list(supplier_ids or []),
            "date_from": date_from,
            "date_to": date_to,
        },
        "task": f"Offline deterministic policy pre-check on {dataset_label}",
        "model": "deterministic-rules-v1",
        "effort": "n/a",
        "status": "completed",
        "final_text": summary_md,
        "findings": findings,
        "drafts": [],
        "trace": trace,
        "tool_calls": 0,
        "turns": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "cost_usd": 0.0,
        "duration_s": duration_s,
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "error": "",
        "scope_records_count": scope_records_count,
        "evaluated_records_count": evaluated_records,
        "evaluated_records_note": (
            f"Offline deterministic pre-check programmatically performed {evaluated_records} policy-record "
            f"evaluations across {scope_records_count} in-scope records."
        ),
    }
