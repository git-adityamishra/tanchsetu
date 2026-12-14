"""SQLite persistence layer and lightweight repository helpers for TanchSetu.

Design principles:
1. All monetary (INR) and bullion weight/purity fields are persisted as exact
   decimal TEXT strings in SQLite to prevent IEEE-754 floating-point drift.
2. Foreign keys, WAL concurrency mode, busy timeouts, and CHECK/UNIQUE
   constraints are enforced at the database layer.
3. Sensitive shop data (e.g., private_vault_gold_g) is stored securely and
   excluded from scoped Doot RBAC queries.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Iterator

# Allowed enum sets enforced both in SQL CHECK constraints and Python helpers
VALID_ENTITY_TYPES = frozenset({"INDIVIDUAL_HUF", "FIRM_LLP_COMPANY"})
VALID_PURITY_CONVENTIONS = frozenset({"100.0", "999.0"})
VALID_GHAT_METHODS = frozenset({"METHOD_A_PCT_FINE", "METHOD_B_TOUCH_PTS"})
VALID_LANGUAGES = frozenset({"hi", "bn", "kn", "te", "en"})
VALID_JOB_BAG_STATUSES = frozenset(
    {"OPEN", "PAUSED_ANOMALY", "DOOT_VERIFIED", "AWAITING_VOICE_OTP", "SETTLED"}
)
VALID_CONSENT_STATUSES = frozenset({"ACTIVE", "REVOKED"})

DEFAULT_SHOP_TAN = "RPRS14290B"
_INR_QUANT = Decimal("0.01")


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _to_db_decimal_str(value: Decimal | int | str | None) -> str | None:
    """Convert a Decimal/int/str value to a canonical string for SQLite TEXT storage.

    Explicitly rejects Python `float` to enforce the Zero-Float Bullion/INR rule.
    """
    if value is None:
        return None
    if isinstance(value, float):
        raise TypeError("float is forbidden for bullion/currency persistence; use Decimal or str.")
    return str(Decimal(str(value)))


def _resolve_db_path(db_path: str | Path) -> str:
    """Normalize a filesystem path or sqlite:/// URL into a sqlite3 path."""
    raw = str(db_path)
    if raw.startswith("sqlite:///"):
        return raw.replace("sqlite:///", "", 1)
    return raw


@contextmanager
def get_connection(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with WAL mode, busy_timeout, foreign keys, and Row access."""
    resolved = _resolve_db_path(db_path)
    if resolved != ":memory:":
        Path(resolved).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(resolved)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS shops (
    shop_id TEXT PRIMARY KEY,
    shop_name TEXT NOT NULL,
    entity_type TEXT NOT NULL CHECK (entity_type IN ('INDIVIDUAL_HUF', 'FIRM_LLP_COMPANY')),
    prev_fy_turnover_inr TEXT NOT NULL,
    gstin TEXT,
    tan TEXT NOT NULL DEFAULT 'RPRS14290B',
    private_vault_gold_g TEXT NOT NULL DEFAULT '0.000',
    settlement_purity_convention TEXT NOT NULL DEFAULT '100.0'
        CHECK (settlement_purity_convention IN ('100.0', '999.0')),
    ghat_method TEXT NOT NULL DEFAULT 'METHOD_A_PCT_FINE'
        CHECK (ghat_method IN ('METHOD_A_PCT_FINE', 'METHOD_B_TOUCH_PTS')),
    default_language TEXT NOT NULL DEFAULT 'hi'
        CHECK (default_language IN ('hi', 'bn', 'kn', 'te', 'en')),
    custom_ghat_bands_json TEXT,
    bis_hallmarking_district_mandatory INTEGER NOT NULL DEFAULT 1
        CHECK (bis_hallmarking_district_mandatory IN (0, 1))
);

CREATE TABLE IF NOT EXISTS karigars (
    karigar_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    pan TEXT,
    entity_type TEXT NOT NULL CHECK (entity_type IN ('INDIVIDUAL_HUF', 'FIRM_LLP_COMPANY')),
    gst_registered INTEGER NOT NULL DEFAULT 0 CHECK (gst_registered IN (0, 1)),
    preferred_language TEXT NOT NULL DEFAULT 'hi'
        CHECK (preferred_language IN ('hi', 'bn', 'kn', 'te', 'en')),
    cumulative_fy_majuri_inr TEXT NOT NULL DEFAULT '0.00'
);

CREATE TABLE IF NOT EXISTS job_bags (
    job_bag_id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL,
    karigar_id TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN', 'PAUSED_ANOMALY', 'DOOT_VERIFIED', 'AWAITING_VOICE_OTP', 'SETTLED')),
    issued_at_iso TEXT NOT NULL,
    due_at_iso TEXT,
    issued_gross_g TEXT NOT NULL,
    issued_touch_pct TEXT NOT NULL,
    issued_fine_g TEXT NOT NULL,
    returned_gross_g TEXT,
    stone_carats TEXT NOT NULL DEFAULT '0.000',
    laakh_wax_g TEXT NOT NULL DEFAULT '0.000',
    returned_touch_pct TEXT,
    claimed_ghat_input TEXT,
    xrf_touch_pct TEXT,
    challan_number TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    pause_reason TEXT,
    doot_case_token TEXT UNIQUE,
    finished_fine_g TEXT,
    majuri_bill_inr TEXT,
    tds_amount_inr TEXT,
    settled_at_iso TEXT,
    upi_reference TEXT,
    FOREIGN KEY (shop_id) REFERENCES shops(shop_id) ON DELETE RESTRICT,
    FOREIGN KEY (karigar_id) REFERENCES karigars(karigar_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS challan_sequences (
    year INTEGER PRIMARY KEY,
    last_seq INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS dpdp_consents (
    consent_id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('hi', 'bn', 'kn', 'te', 'en')),
    purpose_id TEXT NOT NULL,
    notice_version TEXT NOT NULL,
    voice_consent_sha256 TEXT NOT NULL,
    granted_at_iso TEXT NOT NULL,
    revoked_at_iso TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'REVOKED'))
);

CREATE TABLE IF NOT EXISTS doot_ledger (
    entry_id TEXT PRIMARY KEY,
    doot_id TEXT NOT NULL,
    shop_id TEXT NOT NULL,
    job_bag_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    commission_inr TEXT NOT NULL,
    created_at_iso TEXT NOT NULL,
    UNIQUE (job_bag_id, event_type),
    FOREIGN KEY (shop_id) REFERENCES shops(shop_id) ON DELETE RESTRICT,
    FOREIGN KEY (job_bag_id) REFERENCES job_bags(job_bag_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS pramg_traces (
    trace_id TEXT PRIMARY KEY,
    job_bag_id TEXT NOT NULL,
    step_name TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    cost_inr TEXT NOT NULL,
    created_at_iso TEXT NOT NULL,
    FOREIGN KEY (job_bag_id) REFERENCES job_bags(job_bag_id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_job_bags_shop ON job_bags(shop_id);
CREATE INDEX IF NOT EXISTS idx_job_bags_karigar ON job_bags(karigar_id);
CREATE INDEX IF NOT EXISTS idx_job_bags_token ON job_bags(doot_case_token);
CREATE INDEX IF NOT EXISTS idx_dpdp_subject ON dpdp_consents(subject_id, purpose_id, status);
CREATE INDEX IF NOT EXISTS idx_doot_ledger_doot ON doot_ledger(doot_id, shop_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_doot_ledger_bag_event ON doot_ledger(job_bag_id, event_type);
CREATE INDEX IF NOT EXISTS idx_pramg_bag ON pramg_traces(job_bag_id);
"""


def _ensure_column(
    conn: sqlite3.Connection,
    table: str,
    column: str,
    column_def: str,
) -> None:
    """Safely add a missing column to an existing SQLite table via ALTER TABLE."""
    existing = {
        row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    }
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_def}")


def init_db(db_path: str | Path) -> None:
    """Initialize the TanchSetu SQLite schema with all tables, indexes, and safe migrations."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _ensure_column(conn, "shops", "tan", f"TEXT NOT NULL DEFAULT '{DEFAULT_SHOP_TAN}'")
        _ensure_column(conn, "job_bags", "finished_fine_g", "TEXT")
        _ensure_column(conn, "job_bags", "majuri_bill_inr", "TEXT")
        _ensure_column(conn, "job_bags", "tds_amount_inr", "TEXT")
        _ensure_column(conn, "job_bags", "settled_at_iso", "TEXT")
        _ensure_column(conn, "job_bags", "upi_reference", "TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_doot_ledger_bag_event "
            "ON doot_ledger(job_bag_id, event_type)"
        )


def _row_to_shop(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """Convert a shops SQLite row into a typed dictionary."""
    if row is None:
        return None
    data = dict(row)
    data["prev_fy_turnover_inr"] = Decimal(data["prev_fy_turnover_inr"])
    data["private_vault_gold_g"] = Decimal(data["private_vault_gold_g"])
    data["bis_hallmarking_district_mandatory"] = bool(data["bis_hallmarking_district_mandatory"])
    if not data.get("tan"):
        data["tan"] = DEFAULT_SHOP_TAN
    return data


def _row_to_karigar(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """Convert a karigars SQLite row into a typed dictionary."""
    if row is None:
        return None
    data = dict(row)
    data["gst_registered"] = bool(data["gst_registered"])
    data["cumulative_fy_majuri_inr"] = Decimal(data["cumulative_fy_majuri_inr"])
    return data


def _row_to_job_bag(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """Convert a job_bags SQLite row into a typed dictionary with Decimal fields."""
    if row is None:
        return None
    data = dict(row)
    decimal_fields = (
        "issued_gross_g",
        "issued_touch_pct",
        "issued_fine_g",
        "returned_gross_g",
        "stone_carats",
        "laakh_wax_g",
        "returned_touch_pct",
        "claimed_ghat_input",
        "xrf_touch_pct",
        "finished_fine_g",
        "majuri_bill_inr",
        "tds_amount_inr",
    )
    for field in decimal_fields:
        if field in data and data[field] is not None:
            data[field] = Decimal(data[field])
    return data


# ---------------------------------------------------------------------------
# Monotonic Rule 55 Delivery Challan Sequence Helper
# ---------------------------------------------------------------------------


def next_challan_number(db_path: str | Path, year: int = 2026) -> str:
    """Allocate the next strictly sequential Delivery Challan number (DC-YYYY-NNNN).

    Respects already-seeded challans present in `job_bags` and persists the
    monotonic watermark in `challan_sequences`.
    """
    if isinstance(year, bool) or not isinstance(year, int) or year <= 0:
        raise ValueError(f"Invalid challan sequence year: {year}")

    prefix = f"DC-{year}-"
    with get_connection(db_path) as conn:
        # Acquire write lock immediately and ensure sequence row exists for year
        conn.execute(
            """
            INSERT INTO challan_sequences (year, last_seq)
            VALUES (?, 0)
            ON CONFLICT(year) DO UPDATE SET last_seq = last_seq
            """,
            (year,),
        )
        seq_row = conn.execute(
            "SELECT last_seq FROM challan_sequences WHERE year = ?",
            (year,),
        ).fetchone()
        current_seq = int(seq_row["last_seq"]) if seq_row is not None else 0

        existing_rows = conn.execute(
            "SELECT challan_number FROM job_bags WHERE challan_number LIKE ?",
            (f"{prefix}%",),
        ).fetchall()
        max_seeded = 0
        for row in existing_rows:
            suffix = str(row["challan_number"])[len(prefix) :]
            if suffix.isdigit():
                parsed = int(suffix)
                if parsed > max_seeded:
                    max_seeded = parsed

        next_seq = max(current_seq, max_seeded) + 1
        conn.execute(
            "UPDATE challan_sequences SET last_seq = ? WHERE year = ?",
            (next_seq, year),
        )

    return f"{prefix}{next_seq:04d}"


# ---------------------------------------------------------------------------
# Shop CRUD Helpers
# ---------------------------------------------------------------------------


def create_shop(
    db_path: str | Path,
    *,
    shop_id: str,
    shop_name: str,
    entity_type: str,
    prev_fy_turnover_inr: Decimal | int | str,
    gstin: str | None = None,
    tan: str = DEFAULT_SHOP_TAN,
    private_vault_gold_g: Decimal | int | str = Decimal("0.000"),
    settlement_purity_convention: str = "100.0",
    ghat_method: str = "METHOD_A_PCT_FINE",
    default_language: str = "hi",
    custom_ghat_bands_json: str | dict[str, list[str | int]] | None = None,
    bis_hallmarking_district_mandatory: bool = True,
) -> dict[str, Any]:
    """Insert a new jeweller shop record with regional onboarding controls."""
    if entity_type not in VALID_ENTITY_TYPES:
        raise ValueError(f"Invalid entity_type: {entity_type}")
    if settlement_purity_convention not in VALID_PURITY_CONVENTIONS:
        raise ValueError(f"Invalid settlement_purity_convention: {settlement_purity_convention}")
    if ghat_method not in VALID_GHAT_METHODS:
        raise ValueError(f"Invalid ghat_method: {ghat_method}")
    if default_language not in VALID_LANGUAGES:
        raise ValueError(f"Invalid default_language: {default_language}")

    bands_str: str | None
    if isinstance(custom_ghat_bands_json, dict):
        bands_str = json.dumps(custom_ghat_bands_json)
    else:
        bands_str = custom_ghat_bands_json

    normalized_tan = (tan or DEFAULT_SHOP_TAN).strip().upper()

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO shops (
                shop_id, shop_name, entity_type, prev_fy_turnover_inr, gstin, tan,
                private_vault_gold_g, settlement_purity_convention, ghat_method,
                default_language, custom_ghat_bands_json, bis_hallmarking_district_mandatory
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                shop_id,
                shop_name,
                entity_type,
                _to_db_decimal_str(prev_fy_turnover_inr),
                gstin,
                normalized_tan,
                _to_db_decimal_str(private_vault_gold_g),
                settlement_purity_convention,
                ghat_method,
                default_language,
                bands_str,
                1 if bis_hallmarking_district_mandatory else 0,
            ),
        )
    shop = get_shop(db_path, shop_id)
    assert shop is not None
    return shop


def get_shop(db_path: str | Path, shop_id: str) -> dict[str, Any] | None:
    """Fetch a single shop by shop_id."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM shops WHERE shop_id = ?", (shop_id,)).fetchone()
    return _row_to_shop(row)


def update_shop_controls(
    db_path: str | Path,
    shop_id: str,
    **updates: Any,
) -> dict[str, Any]:
    """Update allowed regional onboarding controls or attributes on a shop."""
    allowed_fields = {
        "shop_name",
        "entity_type",
        "prev_fy_turnover_inr",
        "gstin",
        "tan",
        "private_vault_gold_g",
        "settlement_purity_convention",
        "ghat_method",
        "default_language",
        "custom_ghat_bands_json",
        "bis_hallmarking_district_mandatory",
    }
    invalid = set(updates.keys()) - allowed_fields
    if invalid:
        raise ValueError(f"Unsupported shop update fields: {sorted(invalid)}")
    if not updates:
        shop = get_shop(db_path, shop_id)
        if shop is None:
            raise KeyError(f"Shop not found: {shop_id}")
        return shop

    clauses: list[str] = []
    values: list[Any] = []
    for key, val in updates.items():
        if key in {"prev_fy_turnover_inr", "private_vault_gold_g"}:
            val = _to_db_decimal_str(val)
        elif key == "tan":
            val = (str(val).strip().upper() if val else DEFAULT_SHOP_TAN)
        elif key == "bis_hallmarking_district_mandatory":
            val = 1 if val else 0
        elif key == "custom_ghat_bands_json" and isinstance(val, dict):
            val = json.dumps(val)
        clauses.append(f"{key} = ?")
        values.append(val)

    values.append(shop_id)
    with get_connection(db_path) as conn:
        cur = conn.execute(f"UPDATE shops SET {', '.join(clauses)} WHERE shop_id = ?", values)
        if cur.rowcount == 0:
            raise KeyError(f"Shop not found: {shop_id}")
    shop = get_shop(db_path, shop_id)
    assert shop is not None
    return shop


# ---------------------------------------------------------------------------
# Karigar CRUD Helpers
# ---------------------------------------------------------------------------


def create_karigar(
    db_path: str | Path,
    *,
    karigar_id: str,
    name: str,
    phone: str,
    entity_type: str = "INDIVIDUAL_HUF",
    pan: str | None = None,
    gst_registered: bool = False,
    preferred_language: str = "hi",
    cumulative_fy_majuri_inr: Decimal | int | str = Decimal("0.00"),
) -> dict[str, Any]:
    """Insert a karigar (artisan) profile into SQLite."""
    if entity_type not in VALID_ENTITY_TYPES:
        raise ValueError(f"Invalid entity_type: {entity_type}")
    if preferred_language not in VALID_LANGUAGES:
        raise ValueError(f"Invalid preferred_language: {preferred_language}")

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO karigars (
                karigar_id, name, phone, pan, entity_type,
                gst_registered, preferred_language, cumulative_fy_majuri_inr
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                karigar_id,
                name,
                phone,
                pan.upper().strip() if pan else None,
                entity_type,
                1 if gst_registered else 0,
                preferred_language,
                _to_db_decimal_str(cumulative_fy_majuri_inr),
            ),
        )
    karigar = get_karigar(db_path, karigar_id)
    assert karigar is not None
    return karigar


def get_karigar(db_path: str | Path, karigar_id: str) -> dict[str, Any] | None:
    """Fetch a karigar record by karigar_id."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM karigars WHERE karigar_id = ?", (karigar_id,)).fetchone()
    return _row_to_karigar(row)


def update_karigar_cumulative_majuri(
    db_path: str | Path,
    karigar_id: str,
    new_cumulative_inr: Decimal | int | str,
) -> dict[str, Any]:
    """Update a karigar's cumulative FY majuri total."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE karigars SET cumulative_fy_majuri_inr = ? WHERE karigar_id = ?",
            (_to_db_decimal_str(new_cumulative_inr), karigar_id),
        )
        if cur.rowcount == 0:
            raise KeyError(f"Karigar not found: {karigar_id}")
    karigar = get_karigar(db_path, karigar_id)
    assert karigar is not None
    return karigar


def get_karigar_settled_fy_totals(
    db_path: str | Path,
    shop_id: str,
    karigar_id: str,
) -> tuple[Decimal, Decimal]:
    """Return exact Decimal (total_majuri_bill_inr, total_tds_amount_inr) for SETTLED bags.

    Summation is performed in pure Python Decimal over TEXT columns to avoid
    SQLite's IEEE-754 float coercion in SQL SUM().
    """
    total_majuri = Decimal("0.00")
    total_tds = Decimal("0.00")

    with get_connection(db_path) as conn:
        has_settlements = (
            conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='job_bag_settlements'"
            ).fetchone()
            is not None
        )
        if has_settlements:
            rows = conn.execute(
                """
                SELECT b.majuri_bill_inr AS b_majuri,
                       s.majuri_bill_inr AS s_majuri,
                       b.tds_amount_inr AS b_tds,
                       s.tds_amount_inr AS s_tds
                FROM job_bags b
                LEFT JOIN job_bag_settlements s ON s.job_bag_id = b.job_bag_id
                WHERE b.shop_id = ?
                  AND b.karigar_id = ?
                  AND b.status = 'SETTLED'
                """,
                (shop_id, karigar_id),
            ).fetchall()
            for row in rows:
                b_m = Decimal(row["b_majuri"]) if row["b_majuri"] is not None else Decimal("0.00")
                s_m = Decimal(row["s_majuri"]) if row["s_majuri"] is not None else Decimal("0.00")
                b_t = Decimal(row["b_tds"]) if row["b_tds"] is not None else Decimal("0.00")
                s_t = Decimal(row["s_tds"]) if row["s_tds"] is not None else Decimal("0.00")
                total_majuri += max(b_m, s_m)
                total_tds += max(b_t, s_t)
        else:
            rows = conn.execute(
                """
                SELECT majuri_bill_inr, tds_amount_inr
                FROM job_bags
                WHERE shop_id = ?
                  AND karigar_id = ?
                  AND status = 'SETTLED'
                """,
                (shop_id, karigar_id),
            ).fetchall()
            for row in rows:
                if row["majuri_bill_inr"] is not None:
                    total_majuri += Decimal(row["majuri_bill_inr"])
                if row["tds_amount_inr"] is not None:
                    total_tds += Decimal(row["tds_amount_inr"])

    return (
        total_majuri.quantize(_INR_QUANT, rounding=ROUND_HALF_UP),
        total_tds.quantize(_INR_QUANT, rounding=ROUND_HALF_UP),
    )


# ---------------------------------------------------------------------------
# Job Bag CRUD Helpers
# ---------------------------------------------------------------------------


def create_job_bag(
    db_path: str | Path,
    *,
    job_bag_id: str,
    shop_id: str,
    karigar_id: str,
    category: str,
    issued_gross_g: Decimal | int | str,
    issued_touch_pct: Decimal | int | str,
    issued_fine_g: Decimal | int | str,
    idempotency_key: str,
    status: str = "OPEN",
    issued_at_iso: str | None = None,
    due_at_iso: str | None = None,
    returned_gross_g: Decimal | int | str | None = None,
    stone_carats: Decimal | int | str = Decimal("0.000"),
    laakh_wax_g: Decimal | int | str = Decimal("0.000"),
    returned_touch_pct: Decimal | int | str | None = None,
    claimed_ghat_input: Decimal | int | str | None = None,
    xrf_touch_pct: Decimal | int | str | None = None,
    challan_number: str | None = None,
    pause_reason: str | None = None,
    doot_case_token: str | None = None,
    finished_fine_g: Decimal | int | str | None = None,
    majuri_bill_inr: Decimal | int | str | None = None,
    tds_amount_inr: Decimal | int | str | None = None,
    settled_at_iso: str | None = None,
    upi_reference: str | None = None,
) -> dict[str, Any]:
    """Create a job bag record (case memory unit) with strict idempotency key."""
    if status not in VALID_JOB_BAG_STATUSES:
        raise ValueError(f"Invalid job bag status: {status}")
    issued_ts = issued_at_iso or utc_now_iso()

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO job_bags (
                job_bag_id, shop_id, karigar_id, category, status,
                issued_at_iso, due_at_iso, issued_gross_g, issued_touch_pct, issued_fine_g,
                returned_gross_g, stone_carats, laakh_wax_g, returned_touch_pct,
                claimed_ghat_input, xrf_touch_pct, challan_number,
                idempotency_key, pause_reason, doot_case_token,
                finished_fine_g, majuri_bill_inr, tds_amount_inr, settled_at_iso, upi_reference
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_bag_id,
                shop_id,
                karigar_id,
                category,
                status,
                issued_ts,
                due_at_iso,
                _to_db_decimal_str(issued_gross_g),
                _to_db_decimal_str(issued_touch_pct),
                _to_db_decimal_str(issued_fine_g),
                _to_db_decimal_str(returned_gross_g),
                _to_db_decimal_str(stone_carats),
                _to_db_decimal_str(laakh_wax_g),
                _to_db_decimal_str(returned_touch_pct),
                _to_db_decimal_str(claimed_ghat_input),
                _to_db_decimal_str(xrf_touch_pct),
                challan_number,
                idempotency_key,
                pause_reason,
                doot_case_token,
                _to_db_decimal_str(finished_fine_g),
                _to_db_decimal_str(majuri_bill_inr),
                _to_db_decimal_str(tds_amount_inr),
                settled_at_iso,
                upi_reference,
            ),
        )
    bag = get_job_bag(db_path, job_bag_id)
    assert bag is not None
    return bag


def get_job_bag(db_path: str | Path, job_bag_id: str) -> dict[str, Any] | None:
    """Fetch a job bag by job_bag_id."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM job_bags WHERE job_bag_id = ?", (job_bag_id,)
        ).fetchone()
    return _row_to_job_bag(row)


def get_job_bag_by_token(db_path: str | Path, doot_case_token: str) -> dict[str, Any] | None:
    """Fetch a job bag bound to a specific 6-digit Doot case token."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM job_bags WHERE doot_case_token = ?", (doot_case_token,)
        ).fetchone()
    return _row_to_job_bag(row)


def list_job_bags_for_shop(db_path: str | Path, shop_id: str) -> list[dict[str, Any]]:
    """List all job bags belonging to a specific shop."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM job_bags WHERE shop_id = ? ORDER BY issued_at_iso DESC",
            (shop_id,),
        ).fetchall()
    return [bag for row in rows if (bag := _row_to_job_bag(row)) is not None]


def update_job_bag(
    db_path: str | Path,
    job_bag_id: str,
    **updates: Any,
) -> dict[str, Any]:
    """Update fields on an existing job bag with Decimal validation."""
    allowed_fields = {
        "status",
        "due_at_iso",
        "returned_gross_g",
        "stone_carats",
        "laakh_wax_g",
        "returned_touch_pct",
        "claimed_ghat_input",
        "xrf_touch_pct",
        "challan_number",
        "pause_reason",
        "doot_case_token",
        "finished_fine_g",
        "majuri_bill_inr",
        "tds_amount_inr",
        "settled_at_iso",
        "upi_reference",
    }
    decimal_fields = {
        "returned_gross_g",
        "stone_carats",
        "laakh_wax_g",
        "returned_touch_pct",
        "claimed_ghat_input",
        "xrf_touch_pct",
        "finished_fine_g",
        "majuri_bill_inr",
        "tds_amount_inr",
    }
    invalid = set(updates.keys()) - allowed_fields
    if invalid:
        raise ValueError(f"Unsupported job_bag update fields: {sorted(invalid)}")
    if "status" in updates and updates["status"] not in VALID_JOB_BAG_STATUSES:
        raise ValueError(f"Invalid job bag status: {updates['status']}")
    if not updates:
        bag = get_job_bag(db_path, job_bag_id)
        if bag is None:
            raise KeyError(f"Job bag not found: {job_bag_id}")
        return bag

    clauses: list[str] = []
    values: list[Any] = []
    for key, val in updates.items():
        if key in decimal_fields:
            val = _to_db_decimal_str(val)
        clauses.append(f"{key} = ?")
        values.append(val)

    values.append(job_bag_id)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            f"UPDATE job_bags SET {', '.join(clauses)} WHERE job_bag_id = ?",
            values,
        )
        if cur.rowcount == 0:
            raise KeyError(f"Job bag not found: {job_bag_id}")
    bag = get_job_bag(db_path, job_bag_id)
    assert bag is not None
    return bag


# ---------------------------------------------------------------------------
# DPDP Consent Persistence Helpers
# ---------------------------------------------------------------------------


def insert_dpdp_consent(
    db_path: str | Path,
    *,
    consent_id: str,
    subject_id: str,
    language: str,
    purpose_id: str,
    notice_version: str,
    voice_consent_sha256: str,
    granted_at_iso: str,
    status: str = "ACTIVE",
) -> dict[str, Any]:
    """Persist an itemized DPDP consent receipt."""
    if language not in VALID_LANGUAGES:
        raise ValueError(f"Invalid language: {language}")
    if status not in VALID_CONSENT_STATUSES:
        raise ValueError(f"Invalid consent status: {status}")

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO dpdp_consents (
                consent_id, subject_id, language, purpose_id, notice_version,
                voice_consent_sha256, granted_at_iso, revoked_at_iso, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)
            """,
            (
                consent_id,
                subject_id,
                language,
                purpose_id,
                notice_version,
                voice_consent_sha256,
                granted_at_iso,
                status,
            ),
        )
    record = get_dpdp_consent(db_path, consent_id)
    assert record is not None
    return record


def get_dpdp_consent(db_path: str | Path, consent_id: str) -> dict[str, Any] | None:
    """Fetch a single DPDP consent record by consent_id."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM dpdp_consents WHERE consent_id = ?", (consent_id,)
        ).fetchone()
    return dict(row) if row is not None else None


def mark_dpdp_consent_revoked(
    db_path: str | Path,
    consent_id: str,
    revoked_at_iso: str | None = None,
) -> dict[str, Any]:
    """Mark a consent record REVOKED with UTC timestamp."""
    ts = revoked_at_iso or utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE dpdp_consents
            SET status = 'REVOKED', revoked_at_iso = ?
            WHERE consent_id = ?
            """,
            (ts, consent_id),
        )
        if cur.rowcount == 0:
            raise KeyError(f"Consent not found: {consent_id}")
    record = get_dpdp_consent(db_path, consent_id)
    assert record is not None
    return record


def list_consents_for_subject(
    db_path: str | Path,
    subject_id: str,
    purpose_id: str | None = None,
) -> list[dict[str, Any]]:
    """List DPDP consent records for a subject (optionally filtered by purpose_id)."""
    with get_connection(db_path) as conn:
        if purpose_id is not None:
            rows = conn.execute(
                """
                SELECT * FROM dpdp_consents
                WHERE subject_id = ? AND purpose_id = ?
                ORDER BY granted_at_iso DESC
                """,
                (subject_id, purpose_id),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM dpdp_consents
                WHERE subject_id = ?
                ORDER BY granted_at_iso DESC
                """,
                (subject_id,),
            ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Doot Outcome Ledger & PRAMG Trace Helpers
# ---------------------------------------------------------------------------


def has_doot_ledger_entry(
    db_path: str | Path,
    job_bag_id: str,
    event_type: str,
) -> bool:
    """Return True if a doot_ledger entry already exists for (job_bag_id, event_type)."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT 1 FROM doot_ledger
            WHERE job_bag_id = ? AND event_type = ?
            LIMIT 1
            """,
            (job_bag_id, event_type),
        ).fetchone()
    return row is not None


def insert_doot_ledger_entry(
    db_path: str | Path,
    *,
    entry_id: str,
    doot_id: str,
    shop_id: str,
    job_bag_id: str,
    event_type: str,
    commission_inr: Decimal | int | str,
    created_at_iso: str | None = None,
) -> dict[str, Any]:
    """Record a Doot outcome ledger accrual entry (enforces UNIQUE (job_bag_id, event_type))."""
    ts = created_at_iso or utc_now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO doot_ledger (
                entry_id, doot_id, shop_id, job_bag_id, event_type,
                commission_inr, created_at_iso
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id,
                doot_id,
                shop_id,
                job_bag_id,
                event_type,
                _to_db_decimal_str(commission_inr),
                ts,
            ),
        )
        row = conn.execute(
            "SELECT * FROM doot_ledger WHERE entry_id = ?", (entry_id,)
        ).fetchone()
    assert row is not None
    data = dict(row)
    data["commission_inr"] = Decimal(data["commission_inr"])
    return data


def list_doot_ledger_entries(
    db_path: str | Path,
    doot_id: str | None = None,
    shop_id: str | None = None,
) -> list[dict[str, Any]]:
    """Query Doot outcome ledger entries filtered optionally by doot_id or shop_id."""
    clauses: list[str] = []
    params: list[Any] = []
    if doot_id is not None:
        clauses.append("doot_id = ?")
        params.append(doot_id)
    if shop_id is not None:
        clauses.append("shop_id = ?")
        params.append(shop_id)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM doot_ledger {where_sql} ORDER BY created_at_iso DESC",
            params,
        ).fetchall()
    results: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["commission_inr"] = Decimal(item["commission_inr"])
        results.append(item)
    return results


def insert_pramg_trace(
    db_path: str | Path,
    *,
    trace_id: str,
    job_bag_id: str,
    step_name: str,
    payload: dict[str, Any],
    cost_inr: Decimal | int | str,
    created_at_iso: str | None = None,
) -> dict[str, Any]:
    """Persist an auditable PRAMG agent execution trace step with exact INR cost."""
    ts = created_at_iso or utc_now_iso()
    payload_json = json.dumps(payload, default=str, sort_keys=True)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO pramg_traces (
                trace_id, job_bag_id, step_name, payload_json, cost_inr, created_at_iso
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                trace_id,
                job_bag_id,
                step_name,
                payload_json,
                _to_db_decimal_str(cost_inr),
                ts,
            ),
        )
        row = conn.execute(
            "SELECT * FROM pramg_traces WHERE trace_id = ?", (trace_id,)
        ).fetchone()
    assert row is not None
    data = dict(row)
    data["cost_inr"] = Decimal(data["cost_inr"])
    return data


def list_pramg_traces(db_path: str | Path, job_bag_id: str) -> list[dict[str, Any]]:
    """Retrieve all PRAMG execution trace steps for a given job_bag_id."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM pramg_traces WHERE job_bag_id = ? ORDER BY created_at_iso ASC",
            (job_bag_id,),
        ).fetchall()
    results: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["cost_inr"] = Decimal(item["cost_inr"])
        results.append(item)
    return results