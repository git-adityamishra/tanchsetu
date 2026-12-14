"""TanchSetu FastAPI Backend Application, Demo Seeding & REST API Surface.

Exposes all endpoints for the 4-tab TanchSetu PWA:
  - Tab 1: Jeweller Counter, Regional Onboarding Controls, DPDP Consent, Job Bags,
           Method A/B Ghat Comparison, Fast-Forward Clock, Form 140 & ITC-04 Exports
  - Tab 2: Karigar Free View (Strict Settled vs Open Accounting, Vernacular Sarafa
           Summaries & On-Demand Bulbul TTS, Portable Work-History, Dual-Party Voice-OTP UPI Unlock)
  - Tab 3: JanAI Café / Doot RBAC Console (6-digit Case Token, HMAC Resume, ₹279.65 Ledger)
  - Tab 4: Live PRAMG Execution Trace, Verifiable Latency/PII Proof, Dynamic Cost Breakdown,
           Fault-Injection Retry x3, Simulated Inbox & /eval
"""

from __future__ import annotations

from enum import Enum
import inspect
import json
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, BeforeValidator, Field, field_validator

from backend.database import (
    create_job_bag,
    create_karigar,
    create_shop,
    get_connection,
    get_job_bag,
    get_karigar,
    get_karigar_settled_fy_totals,
    get_shop,
    init_db,
    list_consents_for_subject,
    list_doot_ledger_entries,
    list_job_bags_for_shop,
    list_pramg_traces,
    next_challan_number,
    update_job_bag,
    update_karigar_cumulative_majuri,
    update_shop_controls,
    utc_now_iso,
)
from backend.doot_handoff import (
    DootHandoffError,
    DootInvalidStateError,
    InvalidCaseTokenError,
    get_scoped_doot_view,
    mask_karigar_name,
    sign_doot_webhook,
    verify_and_resume_doot_webhook,
)
from backend.dpdp_consent import (
    ConsentRequiredError,
    ConsentRevokedError,
    assert_processing_allowed,
    get_rule3_notice,
    record_voice_consent,
    revoke_consent,
)
from backend.lyzr_client import DEFAULT_SPOT_RATE_INR, PramgOrchestrator
from backend.media_routes import media_router
from backend.mock_dpi import (
    clear_simulated_inbox,
    dispatch_simulated_message,
    generate_gstn_itc04_payload,
    generate_traces_form140_payload,
    get_simulated_inbox,
    initiate_razorpay_test_upi_payout,
    verify_bis_huid_manakonline,
    verify_pan_api_setu,
)
from backend.rules_engine import (
    STANDARD_BAG_COST_INR,
    JewelleryCategory,
    PurityConvention,
    calc_bag_unit_economics,
    calc_fine_gold_weight,
    compare_ghat_methods,
    evaluate_anomaly_guardrails,
    evaluate_ita_2025_tds,
    quantize_gold,
    quantize_inr,
    to_decimal,
)
from backend.sarvam_bridge import (
    enforce_tts_cap,
    extract_job_bag_intent_105b,
    parse_scale_or_voucher_vision,
    synthesize_bulbul_tts,
)
from eval.run_eval import run_eval_suite

load_dotenv()


# Demo identifiers
DEMO_SHOP_ID = "SHOP_RAIPUR_01"
DEMO_KARIGAR_RAMESH_ID = "KARIGAR_RAMESH_01"
DEMO_KARIGAR_SUBHASH_ID = "KARIGAR_SUBHASH_02"
DEMO_BAG_BANGLE_ID = "BAG_DEMO_BANGLE_01"
DEMO_BAG_AGED_ID = "BAG_DEMO_AGED_02"
DEMO_BAG_HIST_01_ID = "BAG_HIST_01"
DEMO_BAG_HIST_02_ID = "BAG_HIST_02"
DEMO_BAG_HIST_03_ID = "BAG_HIST_03"

WESTERN_GPT4O_BENCHMARK_INR = Decimal("54.00")

_LANG_TO_TTS_CODE: dict[str, str] = {
    "hi": "hi-IN",
    "bn": "bn-IN",
    "kn": "kn-IN",
    "te": "te-IN",
    "en": "en-IN",
}

_COST_BREAKDOWN_KEYS: tuple[str, ...] = (
    "sarvam_stt",
    "sarvam_tts",
    "sarvam_105b",
    "sarvam_doc_ai",
    "lyzr_vpc",
    "whatsapp",
    "ivr_buffer",
)


def _parse_api_decimal(value: Any) -> Decimal:
    """Convert incoming API string/int/float cleanly to Decimal(str(...)) before rules_engine/db."""
    if isinstance(value, Decimal):
        return value
    if value is None or isinstance(value, bool):
        raise ValueError("Invalid numeric value.")
    return Decimal(str(value).strip())


ApiDecimal = Annotated[Decimal, BeforeValidator(_parse_api_decimal)]


def _get_default_db_path() -> str:
    """Resolve DATABASE_URL strictly from environment with local SQLite fallback."""
    return os.getenv("DATABASE_URL", "data/tanchsetu.db").strip() or "data/tanchsetu.db"


def _get_webhook_secret() -> str:
    """Read DOOT_WEBHOOK_SECRET strictly from environment with safe dev fallback."""
    return os.getenv("DOOT_WEBHOOK_SECRET", "tanchsetu-dev-hmac-secret-2026").strip()


def _normalize_language(language: str | None, default_lang: str = "hi") -> tuple[str, str]:
    """Normalize a 2-letter or BCP-47 language tag into (short_code, tts_language_code)."""
    raw = (language or default_lang or "hi").strip().lower()
    short = raw.split("-")[0] if raw else "hi"
    if short not in _LANG_TO_TTS_CODE:
        short = "en"
    return short, _LANG_TO_TTS_CODE[short]


def _enforce_dpdp_consent(db_path: str | Path, karigar_id: str) -> None:
    """Enforce DPDP Act 2023 processing gate, returning HTTP 403 on revoked/missing consent."""
    try:
        assert_processing_allowed(db_path, karigar_id)
    except (ConsentRevokedError, ConsentRequiredError) as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def _coerce_enum_if_needed(value: Any, annotation: Any) -> Any:
    """Coerce string values into an Enum when a rules_engine parameter explicitly expects one."""
    if value is None:
        return None
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        if isinstance(value, annotation):
            return value
        return annotation(value)
    return value


def _call_with_param_aliases(func: Any, candidate_values: dict[str, Any]) -> Any:
    """Invoke a rules_engine function by binding exact signature parameter names from candidate aliases."""
    sig = inspect.signature(func)
    kwargs: dict[str, Any] = {}
    for param_name, param in sig.parameters.items():
        if param_name in candidate_values:
            kwargs[param_name] = _coerce_enum_if_needed(
                candidate_values[param_name], param.annotation
            )
    return func(**kwargs)


def _dump_model_or_dict(obj: Any) -> Any:
    """Normalize a Pydantic model, dict, or list into JSON-friendly Python primitives."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    return obj


def _extract_settled_fy_totals(
    db_path: str | Path,
    karigar: dict[str, Any],
    shop_id: str | None = None,
) -> tuple[Decimal, Decimal]:
    """Read karigar's settled FY majuri & TDS totals via database.get_karigar_settled_fy_totals."""
    raw = get_karigar_settled_fy_totals(db_path, shop_id or DEMO_SHOP_ID, karigar["karigar_id"])
    settled_majuri = Decimal("0.00")
    settled_tds = Decimal("0.00")

    if isinstance(raw, dict):
        for key in (
            "settled_fy_majuri_inr",
            "cumulative_fy_majuri_inr",
            "total_majuri_inr",
            "majuri_inr",
        ):
            if key in raw and raw[key] is not None:
                settled_majuri = quantize_inr(to_decimal(raw[key], key))
                break
        for key in (
            "settled_fy_tds_inr",
            "cumulative_fy_tds_inr",
            "prior_fy_tds_deducted_inr",
            "total_tds_inr",
            "tds_inr",
        ):
            if key in raw and raw[key] is not None:
                settled_tds = quantize_inr(to_decimal(raw[key], key))
                break
    elif isinstance(raw, (tuple, list)) and len(raw) >= 2:
        settled_majuri = quantize_inr(to_decimal(raw[0], "settled_fy_majuri_inr"))
        settled_tds = quantize_inr(to_decimal(raw[1], "settled_fy_tds_inr"))

    prior_fy_majuri = max(
        quantize_inr(to_decimal(karigar.get("cumulative_fy_majuri_inr", "0.00"), "cumulative_fy_majuri_inr")),
        settled_majuri,
    )
    return prior_fy_majuri, settled_tds


def _compute_finished_fine_gold_g(
    bag: dict[str, Any],
    *,
    purity_convention: PurityConvention,
) -> Decimal:
    """Compute settled finished_fine_g strictly from returned weights and purity (never issued_fine_g)."""
    if bag.get("finished_fine_g") is not None:
        return quantize_gold(to_decimal(bag["finished_fine_g"], "finished_fine_g"))

    raw_returned_gross = bag.get("returned_gross_g")
    if raw_returned_gross is None:
        return Decimal("0.000")

    returned_gross_g = to_decimal(raw_returned_gross, "returned_gross_g")
    stone_carats = to_decimal(bag.get("stone_carats") or Decimal("0.000"), "stone_carats")
    laakh_wax_g = to_decimal(bag.get("laakh_wax_g") or Decimal("0.000"), "laakh_wax_g")
    net_returned_g = max(
        Decimal("0.000"),
        quantize_gold(returned_gross_g - (stone_carats * Decimal("0.200")) - laakh_wax_g),
    )
    returned_touch_pct = to_decimal(
        bag.get("returned_touch_pct") or bag["issued_touch_pct"],
        "returned_touch_pct",
    )
    return calc_fine_gold_weight(net_returned_g, returned_touch_pct, convention=purity_convention)


def _build_vernacular_sarafa_summary(
    *,
    karigar_name: str,
    open_fine_gold_g: Decimal,
    verified_fine_gold_g: Decimal,
    settled_bags_count: int,
    total_bags_count: int,
    cumulative_fy_majuri_inr: Decimal,
    language: str,
) -> tuple[str, str, str]:
    """Build natural conversational Sarafa summary (< 250 chars) in hi/bn/kn/te/en + English subtitle."""
    short_lang, tts_lang_code = _normalize_language(language)
    open_str = str(quantize_gold(open_fine_gold_g))
    verified_str = str(quantize_gold(verified_fine_gold_g))
    majuri_str = str(quantize_inr(cumulative_fy_majuri_inr))

    english_subtitle = enforce_tts_cap(
        f"Namaste {karigar_name}, your open fine gold is {open_str}g, "
        f"settled bags {settled_bags_count}/{total_bags_count} ({verified_str}g verified), "
        f"and FY majuri is ₹{majuri_str}. TanchSetu is always ₹0 free for karigars."
    )

    templates: dict[str, str] = {
        "hi": (
            f"नमस्ते {karigar_name}, आपका खुला शुद्ध सोना {open_str}g, "
            f"पूरे {settled_bags_count}/{total_bags_count} बैग ({verified_str}g) "
            f"और चालू वर्ष की मजूरी ₹{majuri_str} है। TanchSetu कारीगरों के लिए हमेशा ₹0 निःशुल्क है।"
        ),
        "bn": (
            f"নমস্কার {karigar_name}, আপনার খোলা খাঁটি সোনা {open_str}g, "
            f"সম্পন্ন {settled_bags_count}/{total_bags_count} ব্যাগ ({verified_str}g) "
            f"এবং চলতি বছরের মজুরি ₹{majuri_str}। কারিগরদের জন্য TanchSetu সর্বদা ₹0 বিনামূল্যে।"
        ),
        "kn": (
            f"ನಮಸ್ಕಾರ {karigar_name}, ನಿಮ್ಮ ಬಾಕಿ ಶುದ್ಧ ಚಿನ್ನ {open_str}g, "
            f"ಪೂರ್ಣಗೊಂಡ {settled_bags_count}/{total_bags_count} ಬ್ಯಾಗ್ ({verified_str}g) "
            f"ಮತ್ತು ಈ ವರ್ಷದ ಮಜೂರಿ ₹{majuri_str}. ಕಾರಿಗಾರರಿಗೆ TanchSetu ಯಾವಾಗಲೂ ₹0 ಉಚಿತ."
        ),
        "te": (
            f"నమస్కారం {karigar_name}, మీ పెండింగ్ స్వచ్ఛమైన బంగారం {open_str}g, "
            f"పూర్తయిన {settled_bags_count}/{total_bags_count} బ్యాగ్‌లు ({verified_str}g) "
            f"మరియు ఈ ఏడాది మజూరి ₹{majuri_str}. కారిగర్లకు TanchSetu ఎల్లప్పుడూ ₹0 ఉచితం."
        ),
        "en": english_subtitle,
    }

    vernacular_summary = enforce_tts_cap(templates[short_lang])
    return vernacular_summary, english_subtitle, tts_lang_code


def _aggregate_trace_cost_breakdown(traces: list[dict[str, Any]]) -> dict[str, Decimal]:
    """Compute exact Decimal itemized INR cost breakdown strictly from each trace's cost_components."""
    breakdown: dict[str, Decimal] = {k: Decimal("0.00") for k in _COST_BREAKDOWN_KEYS}

    for trace in traces:
        payload = trace.get("payload") or {}
        components = payload.get("cost_components")
        if not isinstance(components, dict) or not components:
            continue
        for key, val in components.items():
            amount = to_decimal(val, f"cost_component_{key}")
            breakdown[key] = breakdown.get(key, Decimal("0.00")) + amount

    return {k: quantize_inr(v) for k, v in breakdown.items()}


def _enrich_settlement_receipt(
    settlement: dict[str, Any] | None,
    *,
    bag_status: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Normalize settlement payout receipt metadata so Tab 2 always renders amount, TDS, timestamp & UPI ref."""
    if settlement is None:
        return None, None

    enriched = dict(settlement)
    payout_obj: dict[str, Any] = {}
    raw_payout_json = enriched.get("payout_json")
    if isinstance(raw_payout_json, str) and raw_payout_json.strip():
        try:
            parsed = json.loads(raw_payout_json)
            if isinstance(parsed, dict):
                payout_obj = dict(parsed)
        except Exception:
            payout_obj = {}

    net_cash_str = str(
        quantize_inr(to_decimal(enriched.get("net_cash_payable_inr", "0.00"), "net_cash_payable_inr"))
    )
    tds_deducted_str = str(
        quantize_inr(to_decimal(enriched.get("tds_amount_inr", "0.00"), "tds_amount_inr"))
    )
    shortfall_str = str(
        quantize_inr(
            to_decimal(enriched.get("shortfall_recoverable_inr", "0.00"), "shortfall_recoverable_inr")
        )
    )
    paid_source = payout_obj.get("paid_amount_inr") or payout_obj.get("amount_inr") or net_cash_str
    paid_amount_str = str(quantize_inr(to_decimal(paid_source, "paid_amount_inr")))
    settled_at_iso = (
        enriched.get("settled_at_iso")
        or payout_obj.get("settled_at_iso")
        or (enriched.get("updated_at_iso") if bag_status == "SETTLED" else None)
    )
    upi_reference = str(
        payout_obj.get("upi_reference")
        or payout_obj.get("utr")
        or payout_obj.get("payout_id")
        or ""
    )

    enriched["paid_amount_inr"] = paid_amount_str
    enriched["net_cash_payable_inr"] = net_cash_str
    enriched["tds_deducted_inr"] = tds_deducted_str
    enriched["shortfall_recoverable_inr"] = shortfall_str
    enriched["settled_at_iso"] = settled_at_iso
    enriched["upi_reference"] = upi_reference
    enriched["utr"] = upi_reference

    payout_receipt: dict[str, Any] | None = None
    if bag_status == "SETTLED" or payout_obj:
        payout_receipt = {
            **payout_obj,
            "paid_amount_inr": paid_amount_str,
            "amount_inr": str(payout_obj.get("amount_inr") or paid_amount_str),
            "net_cash_payable_inr": net_cash_str,
            "tds_deducted_inr": tds_deducted_str,
            "shortfall_recoverable_inr": shortfall_str,
            "settled_at_iso": settled_at_iso,
            "upi_reference": upi_reference,
            "utr": str(payout_obj.get("utr") or upi_reference),
        }
        enriched["payout"] = payout_receipt
        enriched["payout_receipt"] = payout_receipt

    return enriched, payout_receipt


def _sanitize_settlement_for_read(
    settlement: dict[str, Any] | None,
    *,
    bag_status: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, bool, str | None]:
    """Strip plaintext voice_otp from read responses and expose voice_otp_pending / voice_otp_masked."""
    enriched, payout_receipt = _enrich_settlement_receipt(settlement, bag_status=bag_status)
    raw_otp = settlement.get("voice_otp") if settlement else None
    is_verified = bool(settlement.get("voice_otp_verified")) if settlement else False
    voice_otp_pending = bool(
        raw_otp
        and not is_verified
        and bag_status in ("AWAITING_VOICE_OTP", "DOOT_VERIFIED")
    )
    voice_otp_masked = "****" if voice_otp_pending else None

    if enriched is not None:
        enriched.pop("voice_otp", None)
        enriched["voice_otp_pending"] = voice_otp_pending
        enriched["voice_otp_masked"] = voice_otp_masked

    return enriched, payout_receipt, voice_otp_pending, voice_otp_masked


def _strip_plaintext_otp_from_traces(traces: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ensure read endpoints never leak plaintext voice_otp inside trace payloads."""
    sanitized_traces: list[dict[str, Any]] = []
    for trace in traces:
        entry = dict(trace)
        raw_payload = entry.get("payload")
        if isinstance(raw_payload, dict) and "voice_otp" in raw_payload:
            cleaned_payload = dict(raw_payload)
            cleaned_payload.pop("voice_otp", None)
            entry["payload"] = cleaned_payload
            entry["payload_json"] = json.dumps(cleaned_payload)
        elif isinstance(entry.get("payload_json"), str) and '"voice_otp"' in entry["payload_json"]:
            try:
                parsed = json.loads(entry["payload_json"])
                if isinstance(parsed, dict) and "voice_otp" in parsed:
                    parsed.pop("voice_otp", None)
                    entry["payload_json"] = json.dumps(parsed)
                    if "payload" in entry:
                        entry["payload"] = parsed
            except Exception:
                pass
        sanitized_traces.append(entry)
    return sanitized_traces


# ---------------------------------------------------------------------------
# Auxiliary Settlement & Voice-OTP Persistence (keeps Step 1A database.py pure)
# ---------------------------------------------------------------------------

AUX_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS job_bag_settlements (
    job_bag_id TEXT PRIMARY KEY,
    shop_id TEXT NOT NULL,
    karigar_id TEXT NOT NULL,
    voice_otp TEXT,
    voice_otp_verified INTEGER NOT NULL DEFAULT 0,
    majuri_bill_inr TEXT NOT NULL DEFAULT '0.00',
    tds_base_inr TEXT NOT NULL DEFAULT '0.00',
    tds_amount_inr TEXT NOT NULL DEFAULT '0.00',
    tds_rate_pct TEXT NOT NULL DEFAULT '0.00',
    tds_code TEXT,
    retroactive_crossing_trap INTEGER NOT NULL DEFAULT 0,
    net_cash_payable_inr TEXT NOT NULL DEFAULT '0.00',
    shortfall_recoverable_inr TEXT NOT NULL DEFAULT '0.00',
    payout_json TEXT,
    settled_at_iso TEXT,
    updated_at_iso TEXT NOT NULL
);
"""


def init_auxiliary_tables(db_path: str | Path) -> None:
    """Initialize auxiliary settlement/Voice-OTP table alongside Step 1A core tables."""
    with get_connection(db_path) as conn:
        conn.executescript(AUX_SCHEMA_SQL)
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(job_bag_settlements)").fetchall()
        }
        if "shortfall_recoverable_inr" not in cols:
            conn.execute(
                "ALTER TABLE job_bag_settlements ADD COLUMN shortfall_recoverable_inr TEXT NOT NULL DEFAULT '0.00'"
            )


def _upsert_settlement_state(
    db_path: str | Path,
    *,
    job_bag_id: str,
    shop_id: str,
    karigar_id: str,
    voice_otp: str | None = None,
    clear_voice_otp: bool = False,
    voice_otp_verified: bool = False,
    majuri_bill_inr: Decimal = Decimal("0.00"),
    tds_base_inr: Decimal = Decimal("0.00"),
    tds_amount_inr: Decimal = Decimal("0.00"),
    tds_rate_pct: Decimal = Decimal("0.00"),
    tds_code: str | None = None,
    retroactive_crossing_trap: bool = False,
    net_cash_payable_inr: Decimal = Decimal("0.00"),
    shortfall_recoverable_inr: Decimal = Decimal("0.00"),
    payout_json: str | None = None,
    settled_at_iso: str | None = None,
) -> dict[str, Any]:
    """Insert or update settlement and Voice-OTP state for a job bag."""
    now = utc_now_iso()
    otp_sql = (
        "voice_otp = NULL,"
        if clear_voice_otp
        else "voice_otp = COALESCE(excluded.voice_otp, job_bag_settlements.voice_otp),"
    )
    with get_connection(db_path) as conn:
        conn.execute(
            f"""
            INSERT INTO job_bag_settlements (
                job_bag_id, shop_id, karigar_id, voice_otp, voice_otp_verified,
                majuri_bill_inr, tds_base_inr, tds_amount_inr, tds_rate_pct, tds_code,
                retroactive_crossing_trap, net_cash_payable_inr, shortfall_recoverable_inr,
                payout_json, settled_at_iso, updated_at_iso
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_bag_id) DO UPDATE SET
                {otp_sql}
                voice_otp_verified = excluded.voice_otp_verified,
                majuri_bill_inr = excluded.majuri_bill_inr,
                tds_base_inr = excluded.tds_base_inr,
                tds_amount_inr = excluded.tds_amount_inr,
                tds_rate_pct = excluded.tds_rate_pct,
                tds_code = excluded.tds_code,
                retroactive_crossing_trap = excluded.retroactive_crossing_trap,
                net_cash_payable_inr = excluded.net_cash_payable_inr,
                shortfall_recoverable_inr = excluded.shortfall_recoverable_inr,
                payout_json = COALESCE(excluded.payout_json, job_bag_settlements.payout_json),
                settled_at_iso = COALESCE(excluded.settled_at_iso, job_bag_settlements.settled_at_iso),
                updated_at_iso = excluded.updated_at_iso
            """,
            (
                job_bag_id,
                shop_id,
                karigar_id,
                None if clear_voice_otp else voice_otp,
                1 if voice_otp_verified else 0,
                str(quantize_inr(to_decimal(majuri_bill_inr, "majuri_bill_inr"))),
                str(quantize_inr(to_decimal(tds_base_inr, "tds_base_inr"))),
                str(quantize_inr(to_decimal(tds_amount_inr, "tds_amount_inr"))),
                str(to_decimal(tds_rate_pct, "tds_rate_pct")),
                tds_code,
                1 if retroactive_crossing_trap else 0,
                str(quantize_inr(to_decimal(net_cash_payable_inr, "net_cash_payable_inr"))),
                str(
                    quantize_inr(
                        to_decimal(shortfall_recoverable_inr, "shortfall_recoverable_inr")
                    )
                ),
                payout_json,
                settled_at_iso,
                now,
            ),
        )
        if clear_voice_otp:
            conn.execute(
                "UPDATE job_bag_settlements SET voice_otp = NULL WHERE job_bag_id = ?",
                (job_bag_id,),
            )
    rec = _get_settlement_state(db_path, job_bag_id)
    assert rec is not None
    return rec


def _get_settlement_state(db_path: str | Path, job_bag_id: str) -> dict[str, Any] | None:
    """Retrieve stored settlement and Voice-OTP record for a job bag."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM job_bag_settlements WHERE job_bag_id = ?", (job_bag_id,)
        ).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["voice_otp_verified"] = bool(item["voice_otp_verified"])
    item["retroactive_crossing_trap"] = bool(item["retroactive_crossing_trap"])
    return item


def _list_settlements_for_shop(db_path: str | Path, shop_id: str) -> list[dict[str, Any]]:
    """List all recorded settlements for a shop enriched with karigar details for Form 140."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT s.*, k.name AS karigar_name, k.pan AS karigar_pan,
                   b.status AS status, b.status AS bag_status
            FROM job_bag_settlements s
            JOIN karigars k ON k.karigar_id = s.karigar_id
            JOIN job_bags b ON b.job_bag_id = s.job_bag_id
            WHERE s.shop_id = ?
            ORDER BY s.updated_at_iso DESC
            """,
            (shop_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def _list_all_karigars(db_path: str | Path) -> list[dict[str, Any]]:
    """Fetch all karigars from SQLite."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM karigars ORDER BY karigar_id ASC").fetchall()
    results: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["gst_registered"] = bool(item["gst_registered"])
        item["cumulative_fy_majuri_inr"] = Decimal(item["cumulative_fy_majuri_inr"])
        results.append(item)
    return results


def _get_job_bag_by_idempotency(db_path: str | Path, idempotency_key: str) -> dict[str, Any] | None:
    """Look up an existing job bag by its unique idempotency key."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT job_bag_id FROM job_bags WHERE idempotency_key = ?", (idempotency_key,)
        ).fetchone()
    if row is None:
        return None
    return get_job_bag(db_path, row["job_bag_id"])


def _list_job_bags_for_karigar(db_path: str | Path, karigar_id: str) -> list[dict[str, Any]]:
    """List all job bags associated with a specific karigar."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT job_bag_id FROM job_bags WHERE karigar_id = ? ORDER BY issued_at_iso DESC",
            (karigar_id,),
        ).fetchall()
    return [bag for r in rows if (bag := get_job_bag(db_path, r["job_bag_id"])) is not None]


def _list_all_traces(db_path: str | Path) -> list[dict[str, Any]]:
    """List all PRAMG trace rows across all job bags ordered chronologically."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM pramg_traces ORDER BY created_at_iso ASC").fetchall()
    results: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["cost_inr"] = Decimal(item["cost_inr"])
        try:
            item["payload"] = json.loads(item["payload_json"])
        except Exception:
            item["payload"] = {}
        results.append(item)
    return results


def _serialize_decimals(obj: Any) -> Any:
    """Recursively serialize Decimal objects to exact strings for clean JSON responses."""
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _serialize_decimals(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_serialize_decimals(v) for v in obj]
    return obj


# ---------------------------------------------------------------------------
# Idempotent Demo Seeding
# ---------------------------------------------------------------------------


def seed_demo_data(db_path: str | Path) -> dict[str, Any]:
    """Idempotently seed Shree Mahalaxmi Jewellers, 2 Karigars, 2 OPEN Bags, and 3 Historical SETTLED Bags."""
    init_db(db_path)
    init_auxiliary_tables(db_path)

    if get_shop(db_path, DEMO_SHOP_ID) is not None:
        return {"seeded": False, "message": "Demo data already present."}

    create_shop(
        db_path,
        shop_id=DEMO_SHOP_ID,
        shop_name="Shree Mahalaxmi Jewellers",
        entity_type="FIRM_LLP_COMPANY",
        prev_fy_turnover_inr=Decimal("21000000.00"),  # Rs 2.1 Cr
        gstin="22AABCS1429B1Z5",
        tan="RPRS14290B",
        private_vault_gold_g=Decimal("4250.500"),
        settlement_purity_convention="100.0",
        ghat_method="METHOD_A_PCT_FINE",
        default_language="hi",
        bis_hallmarking_district_mandatory=True,
    )

    # Karigar 1: Ramesh Swarnakar (Individual, NO PAN, Rs 80,000 prior FY majuri from 3 settled bags
    # each <= Rs 30,000 under ITA 2025 Sec 393(1) Sl. No. 6(i) so Rs 0.00 prior TDS is legally valid;
    # settling BAG_DEMO_BANGLE_01 with Rs 25,000 triggers exact Rs 1,00,000 crossing trap + 20% Sec 397 = Rs 21,000)
    create_karigar(
        db_path,
        karigar_id=DEMO_KARIGAR_RAMESH_ID,
        name="Ramesh Swarnakar",
        phone="+919826112233",
        pan=None,
        entity_type="INDIVIDUAL_HUF",
        gst_registered=False,
        preferred_language="hi",
        cumulative_fy_majuri_inr=Decimal("80000.00"),
    )

    # Karigar 2: Subhash Das (Individual, Valid Individual PAN ABCPD1234F -> Code 1023 1.00%, Bengali, unregistered GST)
    create_karigar(
        db_path,
        karigar_id=DEMO_KARIGAR_SUBHASH_ID,
        name="Subhash Das",
        phone="+919830445566",
        pan="ABCPD1234F",
        entity_type="INDIVIDUAL_HUF",
        gst_registered=False,
        preferred_language="bn",
        cumulative_fy_majuri_inr=Decimal("45000.00"),
    )

    # Seed initial DPDP voice consents (slightly backdated so any fresh test consent is strictly newer)
    seed_ts = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    for subject_id, lang in (
        (DEMO_KARIGAR_RAMESH_ID, "hi"),
        (DEMO_KARIGAR_SUBHASH_ID, "bn"),
    ):
        for purpose in ("PURP_BULLION_LEDGER", "PURP_VOICE_TRANSCRIPTION", "PURP_TAX_COMPLIANCE"):
            receipt = record_voice_consent(
                db_path,
                subject_id=subject_id,
                language=lang,
                purpose_id=purpose,
                transcript_or_audio_bytes=f"Haan, main {purpose} ke liye sahmat hoon.",
            )
            with get_connection(db_path) as conn:
                conn.execute(
                    "UPDATE dpdp_consents SET granted_at_iso = ? WHERE consent_id = ?",
                    (seed_ts, receipt.consent_id),
                )

    now = datetime.now(timezone.utc)

    # 3 Statutory Historical SETTLED Bags for Ramesh (FY 2026-27), each <= Rs 30,000 single-bill limit:
    #   BAG_HIST_01: 25.000g issued -> 24.250g returned 22K (91.6%) -> 22.213g finished fine, majuri Rs 25,000.00
    #   BAG_HIST_02: 30.000g issued -> 29.100g returned 22K (91.6%) -> 26.656g finished fine, majuri Rs 28,000.00
    #   BAG_HIST_03: 28.000g issued -> 27.160g returned 22K (91.6%) -> 24.879g finished fine, majuri Rs 27,000.00
    #   Totals: 73.748g verified finished fine gold crafted, Rs 80,000.00 cumulative FY majuri
    historical_seed_specs = (
        {
            "job_bag_id": DEMO_BAG_HIST_01_ID,
            "category": JewelleryCategory.PLAIN_BANGLES_CAST_RINGS.value,
            "issued_gross_g": Decimal("25.000"),
            "returned_gross_g": Decimal("24.250"),
            "majuri_inr": Decimal("25000.00"),
            "issued_at_iso": "2026-06-08T10:00:00Z",
            "due_at_iso": "2026-06-15T10:00:00Z",
            "settled_at_iso": "2026-06-14T11:20:00Z",
            "challan_number": "DC-2026-H001",
            "idempotency_key": "SEED-IDEM-BAG-HIST-01",
            "payout_id": "pout_hist_01",
            "upi_reference": "RZP-TEST-HIST-01",
        },
        {
            "job_bag_id": DEMO_BAG_HIST_02_ID,
            "category": JewelleryCategory.HANDCRAFTED_HOLLOW.value,
            "issued_gross_g": Decimal("30.000"),
            "returned_gross_g": Decimal("29.100"),
            "majuri_inr": Decimal("28000.00"),
            "issued_at_iso": "2026-08-16T10:00:00Z",
            "due_at_iso": "2026-08-23T10:00:00Z",
            "settled_at_iso": "2026-08-22T14:35:00Z",
            "challan_number": "DC-2026-H002",
            "idempotency_key": "SEED-IDEM-BAG-HIST-02",
            "payout_id": "pout_hist_02",
            "upi_reference": "RZP-TEST-HIST-02",
        },
        {
            "job_bag_id": DEMO_BAG_HIST_03_ID,
            "category": JewelleryCategory.PLAIN_BANGLES_CAST_RINGS.value,
            "issued_gross_g": Decimal("28.000"),
            "returned_gross_g": Decimal("27.160"),
            "majuri_inr": Decimal("27000.00"),
            "issued_at_iso": "2026-10-13T10:00:00Z",
            "due_at_iso": "2026-10-20T10:00:00Z",
            "settled_at_iso": "2026-10-19T16:10:00Z",
            "challan_number": "DC-2026-H003",
            "idempotency_key": "SEED-IDEM-BAG-HIST-03",
            "payout_id": "pout_hist_03",
            "upi_reference": "RZP-TEST-HIST-03",
        },
    )

    for spec in historical_seed_specs:
        hist_fine_g = calc_fine_gold_weight(spec["issued_gross_g"], Decimal("91.6"))
        majuri_str = str(quantize_inr(spec["majuri_inr"]))
        create_job_bag(
            db_path,
            job_bag_id=spec["job_bag_id"],
            shop_id=DEMO_SHOP_ID,
            karigar_id=DEMO_KARIGAR_RAMESH_ID,
            category=spec["category"],
            issued_gross_g=spec["issued_gross_g"],
            issued_touch_pct=Decimal("91.6"),
            issued_fine_g=hist_fine_g,
            status="SETTLED",
            issued_at_iso=spec["issued_at_iso"],
            due_at_iso=spec["due_at_iso"],
            challan_number=spec["challan_number"],
            idempotency_key=spec["idempotency_key"],
        )
        update_job_bag(
            db_path,
            spec["job_bag_id"],
            returned_gross_g=spec["returned_gross_g"],
            stone_carats=Decimal("0.000"),
            laakh_wax_g=Decimal("0.000"),
            returned_touch_pct=Decimal("91.6"),
            claimed_ghat_input=Decimal("3.0"),
            xrf_touch_pct=Decimal("91.6"),
        )
        _upsert_settlement_state(
            db_path,
            job_bag_id=spec["job_bag_id"],
            shop_id=DEMO_SHOP_ID,
            karigar_id=DEMO_KARIGAR_RAMESH_ID,
            voice_otp=None,
            clear_voice_otp=True,
            voice_otp_verified=True,
            majuri_bill_inr=spec["majuri_inr"],
            tds_base_inr=Decimal("0.00"),
            tds_amount_inr=Decimal("0.00"),
            tds_rate_pct=Decimal("0.00"),
            tds_code="PRIOR_FY_SETTLED",
            retroactive_crossing_trap=False,
            net_cash_payable_inr=spec["majuri_inr"],
            shortfall_recoverable_inr=Decimal("0.00"),
            payout_json=json.dumps(
                {
                    "payout_id": spec["payout_id"],
                    "utr": spec["upi_reference"],
                    "upi_reference": spec["upi_reference"],
                    "amount_inr": majuri_str,
                    "paid_amount_inr": majuri_str,
                    "net_cash_payable_inr": majuri_str,
                    "tds_deducted_inr": "0.00",
                    "shortfall_recoverable_inr": "0.00",
                    "settled_at_iso": spec["settled_at_iso"],
                    "status": "processed",
                    "is_simulated": True,
                    "sandbox_badge": "[TEST MODE]",
                }
            ),
            settled_at_iso=spec["settled_at_iso"],
        )

    # Pre-seeded OPEN Job Bag 1 for Ramesh: 72.000g 22K plain bangle -> 65.952g fine
    bangle_fine_g = calc_fine_gold_weight(Decimal("72.000"), Decimal("91.6"))
    create_job_bag(
        db_path,
        job_bag_id=DEMO_BAG_BANGLE_ID,
        shop_id=DEMO_SHOP_ID,
        karigar_id=DEMO_KARIGAR_RAMESH_ID,
        category=JewelleryCategory.PLAIN_BANGLES_CAST_RINGS.value,
        issued_gross_g=Decimal("72.000"),
        issued_touch_pct=Decimal("91.6"),
        issued_fine_g=bangle_fine_g,
        status="OPEN",
        issued_at_iso=now.isoformat(),
        due_at_iso=(now + timedelta(days=5)).isoformat(),
        challan_number="DC-2026-0001",
        idempotency_key="SEED-IDEM-BAG-0001",
    )

    # Pre-seeded OPEN Job Bag 2 for Subhash: Aged 295-day bag ready for GST Section 143 Day 300/330/366 alerts
    aged_fine_g = calc_fine_gold_weight(Decimal("100.000"), Decimal("91.6"))
    create_job_bag(
        db_path,
        job_bag_id=DEMO_BAG_AGED_ID,
        shop_id=DEMO_SHOP_ID,
        karigar_id=DEMO_KARIGAR_SUBHASH_ID,
        category=JewelleryCategory.HANDCRAFTED_HOLLOW.value,
        issued_gross_g=Decimal("100.000"),
        issued_touch_pct=Decimal("91.6"),
        issued_fine_g=aged_fine_g,
        status="OPEN",
        issued_at_iso=(now - timedelta(days=295)).isoformat(),
        due_at_iso=(now + timedelta(days=3)).isoformat(),
        challan_number="DC-2026-0002",
        idempotency_key="SEED-IDEM-BAG-0002",
    )

    return {
        "seeded": True,
        "shop_id": DEMO_SHOP_ID,
        "karigars": [DEMO_KARIGAR_RAMESH_ID, DEMO_KARIGAR_SUBHASH_ID],
        "job_bags": [
            DEMO_BAG_HIST_01_ID,
            DEMO_BAG_HIST_02_ID,
            DEMO_BAG_HIST_03_ID,
            DEMO_BAG_BANGLE_ID,
            DEMO_BAG_AGED_ID,
        ],
    }


def reset_demo_database(db_path: str | Path) -> dict[str, Any]:
    """Wipe all tables and simulated inbox, then re-seed a pristine demo environment."""
    init_db(db_path)
    init_auxiliary_tables(db_path)
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM pramg_traces;")
        conn.execute("DELETE FROM doot_ledger;")
        conn.execute("DELETE FROM job_bag_settlements;")
        conn.execute("DELETE FROM job_bags;")
        conn.execute("DELETE FROM dpdp_consents;")
        conn.execute("DELETE FROM karigars;")
        conn.execute("DELETE FROM shops;")
    clear_simulated_inbox()
    return seed_demo_data(db_path)


# ---------------------------------------------------------------------------
# FastAPI App Lifespan & Middleware
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Initialize SQLite schema and idempotently seed demo data on startup."""
    db_path = getattr(application.state, "db_path", None) or _get_default_db_path()
    application.state.db_path = db_path
    seed_demo_data(db_path)
    yield


app = FastAPI(
    title="TanchSetu Backend API",
    version="1.0.0",
    description="Voice-first Bullion, GST Sec 143, ITA 2025 & BIS HUID Ledger with PRAMG Agentic Orchestration.",
    lifespan=lifespan,
)

_allowed_origins: list[str] = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
_frontend_origin = os.getenv("FRONTEND_ORIGIN", "").strip().rstrip("/")
if _frontend_origin and _frontend_origin not in _allowed_origins:
    _allowed_origins.append(_frontend_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(media_router)


def _db_path() -> str:
    """Return active SQLite path configured on app state or environment."""
    return getattr(app.state, "db_path", None) or _get_default_db_path()


# ---------------------------------------------------------------------------
# Request Pydantic Schemas
# ---------------------------------------------------------------------------


class ShopConfigPatchRequest(BaseModel):
    settlement_purity_convention: str | None = None
    ghat_method: str | None = None
    default_language: str | None = None
    custom_ghat_bands_json: dict[str, list[str | int | float]] | None = None
    bis_hallmarking_district_mandatory: bool | None = None

    @field_validator("custom_ghat_bands_json")
    @classmethod
    def _validate_custom_ghat_bands(
        cls,
        value: dict[str, list[str | int | float]] | None,
    ) -> dict[str, list[str]] | None:
        if value is None:
            return None
        normalized: dict[str, list[str]] = {}
        for category, bounds in value.items():
            converted_bounds: list[str] = []
            for item in bounds:
                if isinstance(item, bool):
                    raise ValueError(f"Boolean value is not allowed in ghat band for {category}.")
                try:
                    dec = Decimal(str(item).strip())
                except (InvalidOperation, ValueError) as exc:
                    raise ValueError(f"Invalid ghat band bound '{item}' for {category}.") from exc
                if not dec.is_finite():
                    raise ValueError(f"Non-finite ghat band bound '{item}' for {category}.")
                converted_bounds.append(str(dec))
            normalized[category] = converted_bounds
        return normalized


class DpdpConsentCreateRequest(BaseModel):
    subject_id: str
    language: str = "hi"
    purpose_id: str = "PURP_BULLION_LEDGER"
    voice_transcript: str = "Haan, main sahmat hoon."


class IssueJobBagRequest(BaseModel):
    shop_id: str = DEMO_SHOP_ID
    karigar_id: str = DEMO_KARIGAR_RAMESH_ID
    category: str | None = None
    issued_gross_g: ApiDecimal | None = None
    issued_touch_pct: ApiDecimal | None = None
    voice_transcript: str | None = None
    scale_demo_preset: str | None = None
    due_days: int = 7
    idempotency_key: str | None = None
    simulate_timeout: bool = False


class CompareGhatRequest(BaseModel):
    net_g: ApiDecimal | None = None
    touch_pct: ApiDecimal | None = None
    ghat_value: ApiDecimal = Field(default=Decimal("3.0"))
    spot_rate_per_g: ApiDecimal = Field(default=DEFAULT_SPOT_RATE_INR)


class ReconcileReturnRequest(BaseModel):
    returned_gross_g: ApiDecimal
    stone_carats: ApiDecimal = Field(default=Decimal("0.000"))
    laakh_wax_g: ApiDecimal = Field(default=Decimal("0.000"))
    returned_touch_pct: ApiDecimal = Field(default=Decimal("91.6"))
    claimed_ghat_value: ApiDecimal = Field(default=Decimal("3.0"))
    scrap_fine_g: ApiDecimal = Field(default=Decimal("0.000"))
    xrf_touch_ppt: ApiDecimal | None = None
    majuri_inr: ApiDecimal = Field(default=Decimal("0.00"))
    cash_payment_today_inr: ApiDecimal = Field(default=Decimal("0.00"))
    spot_rate_per_g: ApiDecimal = Field(default=DEFAULT_SPOT_RATE_INR)
    simulate_timeout: bool = False


class FastForwardRequest(BaseModel):
    days_offset: int = 300
    hours_to_deadline: int | None = None
    spot_rate_per_g: ApiDecimal = Field(default=DEFAULT_SPOT_RATE_INR)


class SandboxPanRequest(BaseModel):
    pan: str


class SandboxHuidRequest(BaseModel):
    huid_code: str
    expected_touch_ppt: ApiDecimal = Field(default=Decimal("916.0"))
    measured_xrf_ppt: ApiDecimal = Field(default=Decimal("915.0"))
    article_weight_g: ApiDecimal = Field(default=Decimal("72.000"))
    article_count: int = 1
    category: str = JewelleryCategory.PLAIN_BANGLES_CAST_RINGS.value
    shop_turnover_inr: ApiDecimal = Field(default=Decimal("21000000.00"))


class VoiceOtpApproveRequest(BaseModel):
    voice_otp: str
    karigar_id: str | None = None


class DootVerifyRequest(BaseModel):
    doot_id: str = "DOOT_RAIPUR_01"
    reweigh_gross_g: ApiDecimal | None = None
    verified_xrf_touch_pct: ApiDecimal | None = None
    notes: str = "Neutral scale re-weigh and BIS AHC XRF voucher verified."


class FaultInjectionRequest(BaseModel):
    job_bag_id: str = DEMO_BAG_BANGLE_ID


class TtsSpeakRequest(BaseModel):
    text: str = Field(..., min_length=1)
    language_code: str = Field(default="hi-IN")


# ---------------------------------------------------------------------------
# Health, Demo Reset, On-Demand TTS & Automated /eval
# ---------------------------------------------------------------------------


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Return service health and live/fallback integration posture."""
    return {
        "status": "ok",
        "service": "TanchSetu Backend",
        "lyzr_mode": "LIVE_LYZR" if (os.getenv("LYZR_API_KEY") and os.getenv("LYZR_AGENT_ID")) else "LOCAL_FALLBACK",
        "sarvam_mode": "LIVE_SARVAM" if os.getenv("SARVAM_API_KEY") else "LOCAL_FALLBACK",
        "timestamp_iso": utc_now_iso(),
    }


@app.post("/api/demo/reset")
def api_demo_reset() -> dict[str, Any]:
    """Reset SQLite state and simulated inbox back to a clean hackathon demo seed."""
    result = reset_demo_database(_db_path())
    return {"status": "reset_complete", **result}


@app.post("/api/tts/speak")
def api_tts_speak(body: TtsSpeakRequest) -> dict[str, Any]:
    """Synthesize on-demand Bulbul TTS speech capped to 250 characters."""
    cleaned_text = body.text.strip()
    if not cleaned_text:
        raise HTTPException(status_code=400, detail="TTS text must not be empty.")
    raw_lang = body.language_code.strip()
    if "-" in raw_lang:
        resolved_lang_code = raw_lang
    else:
        _, resolved_lang_code = _normalize_language(raw_lang, default_lang="hi")
    capped_text = enforce_tts_cap(cleaned_text)
    return synthesize_bulbul_tts(capped_text, language_code=resolved_lang_code)


@app.get("/eval")
def api_eval() -> dict[str, Any]:
    """Run the 8-check deterministic evaluation suite and return JSON scorecard."""
    return run_eval_suite()


# ---------------------------------------------------------------------------
# Tab 1: Shop Config & DPDP Act 2023 / Rules 2025 Consent
# ---------------------------------------------------------------------------


@app.get("/api/shops/{shop_id}")
def api_get_shop(shop_id: str) -> dict[str, Any]:
    """Return shop profile and regional onboarding controls."""
    shop = get_shop(_db_path(), shop_id)
    if shop is None:
        raise HTTPException(status_code=404, detail=f"Shop not found: {shop_id}")
    return _serialize_decimals(shop)


@app.patch("/api/shops/{shop_id}/config")
def api_patch_shop_config(shop_id: str, body: ShopConfigPatchRequest) -> dict[str, Any]:
    """Update any of the 5 regional onboarding controls on a shop."""
    updates = body.model_dump(exclude_none=True)
    try:
        updated = update_shop_controls(_db_path(), shop_id, **updates)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_decimals(updated)


@app.get("/api/dpdp/notice")
def api_get_dpdp_notice(language: str = Query(default="hi")) -> dict[str, Any]:
    """Return standalone vernacular DPDP Rules 2025 Rule 3 notice."""
    try:
        notice = get_rule3_notice(language)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return notice.model_dump(mode="json")


@app.post("/api/dpdp/consent")
def api_record_dpdp_consent(body: DpdpConsentCreateRequest) -> dict[str, Any]:
    """Record SHA-256 voice consent receipt for a subject and purpose."""
    try:
        receipt = record_voice_consent(
            _db_path(),
            subject_id=body.subject_id,
            language=body.language,
            purpose_id=body.purpose_id,
            transcript_or_audio_bytes=body.voice_transcript,
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return receipt.model_dump(mode="json")


@app.post("/api/dpdp/consent/{consent_id}/revoke")
def api_revoke_dpdp_consent(consent_id: str) -> dict[str, Any]:
    """Perform 1-tap DPDP consent revocation blocking subsequent processing."""
    try:
        record = revoke_consent(_db_path(), consent_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return record


@app.get("/api/dpdp/consents/{subject_id}")
def api_list_dpdp_consents(subject_id: str) -> dict[str, Any]:
    """List itemized DPDP consent history for a subject."""
    records = list_consents_for_subject(_db_path(), subject_id)
    return {"subject_id": subject_id, "count": len(records), "consents": records}


# ---------------------------------------------------------------------------
# Tab 1: Karigars, Job Bags, Ghat Compare, Reconcile, Fast-Forward & Exports
# ---------------------------------------------------------------------------


@app.get("/api/karigars")
def api_list_karigars() -> dict[str, Any]:
    """List all registered karigars with exact Decimal cumulative FY majuri."""
    karigars = _list_all_karigars(_db_path())
    return {"count": len(karigars), "karigars": _serialize_decimals(karigars)}


@app.get("/api/job-bags")
def api_list_job_bags(shop_id: str = Query(default=DEMO_SHOP_ID)) -> dict[str, Any]:
    """List job bags for a shop."""
    bags = list_job_bags_for_shop(_db_path(), shop_id)
    return {"shop_id": shop_id, "count": len(bags), "job_bags": _serialize_decimals(bags)}


@app.get("/api/job-bags/{job_bag_id}")
def api_get_job_bag(job_bag_id: str) -> dict[str, Any]:
    """Fetch a single job bag with sanitized settlement metadata (no plaintext OTP) and PRAMG traces."""
    db_path = _db_path()
    bag = get_job_bag(db_path, job_bag_id)
    if bag is None:
        raise HTTPException(status_code=404, detail=f"Job bag not found: {job_bag_id}")
    raw_settlement = _get_settlement_state(db_path, job_bag_id)
    settlement, payout_receipt, voice_otp_pending, voice_otp_masked = _sanitize_settlement_for_read(
        raw_settlement,
        bag_status=bag["status"],
    )
    traces = _strip_plaintext_otp_from_traces(list_pramg_traces(db_path, job_bag_id))
    return _serialize_decimals(
        {
            "job_bag": bag,
            "settlement": settlement,
            "payout_receipt": payout_receipt,
            "voice_otp_pending": voice_otp_pending,
            "voice_otp_masked": voice_otp_masked,
            "traces": traces,
        }
    )


@app.post("/api/job-bags/issue")
def api_issue_job_bag(body: IssueJobBagRequest) -> dict[str, Any]:
    """Issue a new gold job bag via PRAMG with DPDP gate, concurrent idempotency, and monotonic Rule 55 challan."""
    db_path = _db_path()

    # Idempotency check BEFORE creating duplicate records
    idem_key = (body.idempotency_key or f"IDEM-{secrets.token_hex(8).upper()}").strip()
    existing = _get_job_bag_by_idempotency(db_path, idem_key)
    if existing is not None:
        return _serialize_decimals(
            {
                "idempotent_replay": True,
                "job_bag": existing,
                "traces": list_pramg_traces(db_path, existing["job_bag_id"]),
            }
        )

    shop = get_shop(db_path, body.shop_id)
    if shop is None:
        raise HTTPException(status_code=404, detail=f"Shop not found: {body.shop_id}")
    karigar = get_karigar(db_path, body.karigar_id)
    if karigar is None:
        raise HTTPException(status_code=404, detail=f"Karigar not found: {body.karigar_id}")

    # Mandatory DPDP Consent Gate
    _enforce_dpdp_consent(db_path, karigar["karigar_id"])

    # Resolve weights/touch from structured fields, scale photo preset, or Sarvam 105B transcript
    extracted_gross = body.issued_gross_g
    extracted_touch = body.issued_touch_pct
    extracted_category = body.category

    if body.scale_demo_preset and extracted_gross is None:
        vision = parse_scale_or_voucher_vision(None, doc_type="DIGITAL_SCALE", demo_preset=body.scale_demo_preset)
        extracted_gross = to_decimal(vision["gross_g"], "vision_gross_g")

    if body.voice_transcript and (extracted_gross is None or extracted_touch is None or extracted_category is None):
        parsed = extract_job_bag_intent_105b(body.voice_transcript, language=karigar["preferred_language"])
        if extracted_gross is None:
            extracted_gross = to_decimal(parsed["gross_g"], "parsed_gross_g")
        if extracted_touch is None:
            extracted_touch = to_decimal(parsed["touch_pct"], "parsed_touch_pct")
        if extracted_category is None:
            extracted_category = parsed["category"]

    gross_g = quantize_gold(extracted_gross if extracted_gross is not None else Decimal("72.000"))
    touch_pct = extracted_touch if extracted_touch is not None else Decimal("91.6")
    category = extracted_category or JewelleryCategory.PLAIN_BANGLES_CAST_RINGS.value

    try:
        purity_conv = PurityConvention(shop["settlement_purity_convention"])
        fine_g = calc_fine_gold_weight(gross_g, touch_pct, convention=purity_conv)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    job_bag_id = f"BAG-{secrets.token_hex(4).upper()}"
    challan_number = next_challan_number(db_path)

    try:
        create_job_bag(
            db_path,
            job_bag_id=job_bag_id,
            shop_id=shop["shop_id"],
            karigar_id=karigar["karigar_id"],
            category=category,
            issued_gross_g=gross_g,
            issued_touch_pct=touch_pct,
            issued_fine_g=fine_g,
            status="OPEN",
            issued_at_iso=now.isoformat(),
            due_at_iso=(now + timedelta(days=max(1, body.due_days))).isoformat(),
            challan_number=challan_number,
            idempotency_key=idem_key,
        )
    except sqlite3.IntegrityError as exc:
        existing_after_race = _get_job_bag_by_idempotency(db_path, idem_key)
        if existing_after_race is not None:
            return _serialize_decimals(
                {
                    "idempotent_replay": True,
                    "job_bag": existing_after_race,
                    "traces": list_pramg_traces(db_path, existing_after_race["job_bag_id"]),
                }
            )
        raise HTTPException(
            status_code=409,
            detail=f"Job bag integrity conflict: {exc}",
        ) from exc

    orchestrator = PramgOrchestrator(db_path)
    result = orchestrator.run_issue_pipeline(
        job_bag_id=job_bag_id,
        shop=shop,
        karigar=karigar,
        raw_voice_transcript=body.voice_transcript,
        scale_demo_preset=body.scale_demo_preset,
        simulate_timeout=body.simulate_timeout,
    )
    return _serialize_decimals({"idempotent_replay": False, **result})


@app.post("/api/job-bags/{job_bag_id}/compare-ghat")
def api_compare_ghat(job_bag_id: str, body: CompareGhatRequest) -> dict[str, Any]:
    """Run live side-by-side Method A (% of fine) vs Method B (touch points) comparison."""
    bag = get_job_bag(_db_path(), job_bag_id)
    if bag is None:
        raise HTTPException(status_code=404, detail=f"Job bag not found: {job_bag_id}")

    net_g = body.net_g if body.net_g is not None else bag["issued_gross_g"]
    touch_pct = body.touch_pct if body.touch_pct is not None else bag["issued_touch_pct"]
    comparison = compare_ghat_methods(
        net_g=net_g,
        touch_pct=touch_pct,
        ghat_value=body.ghat_value,
        spot_rate_per_g=body.spot_rate_per_g,
    )
    return {
        "job_bag_id": job_bag_id,
        "comparison": comparison.model_dump(mode="json"),
    }


@app.post("/api/job-bags/{job_bag_id}/reconcile-return")
def api_reconcile_return(job_bag_id: str, body: ReconcileReturnRequest) -> dict[str, Any]:
    """Reconcile karigar return with DPDP gate, Decimal math, anomaly pause, ITA 2025 TDS, and Voice-OTP."""
    db_path = _db_path()
    bag = get_job_bag(db_path, job_bag_id)
    if bag is None:
        raise HTTPException(status_code=404, detail=f"Job bag not found: {job_bag_id}")

    shop = get_shop(db_path, bag["shop_id"])
    karigar = get_karigar(db_path, bag["karigar_id"])
    assert shop is not None and karigar is not None

    # Mandatory DPDP Consent Gate
    _enforce_dpdp_consent(db_path, karigar["karigar_id"])

    orchestrator = PramgOrchestrator(db_path)
    try:
        result = orchestrator.run_reconcile_return_pipeline(
            job_bag_id=job_bag_id,
            shop=shop,
            karigar=karigar,
            returned_gross_g=body.returned_gross_g,
            stone_carats=body.stone_carats,
            laakh_wax_g=body.laakh_wax_g,
            returned_touch_pct=body.returned_touch_pct,
            claimed_ghat_value=body.claimed_ghat_value,
            scrap_fine_g=body.scrap_fine_g,
            xrf_touch_ppt=body.xrf_touch_ppt,
            majuri_inr=body.majuri_inr,
            cash_payment_today_inr=body.cash_payment_today_inr,
            spot_rate_per_g=body.spot_rate_per_g,
            simulate_timeout=body.simulate_timeout,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Persist settlement figures and Voice-OTP for Form 140 export & Tab 2 UPI unlock
    if result.get("tds") is not None:
        tds_data = result["tds"]
        majuri_bill = to_decimal(tds_data["majuri_bill_inr"], "majuri_bill_inr")
        tds_amount = to_decimal(tds_data["tds_amount_inr"], "tds_amount_inr")
        net_payable = max(
            Decimal("0.00"),
            to_decimal(tds_data["net_cash_payable_inr"], "net_cash_payable_inr"),
        )
        shortfall = to_decimal(
            tds_data.get(
                "shortfall_recoverable_inr",
                max(Decimal("0.00"), quantize_inr(tds_amount - majuri_bill)),
            ),
            "shortfall_recoverable_inr",
        )
        _upsert_settlement_state(
            db_path,
            job_bag_id=job_bag_id,
            shop_id=shop["shop_id"],
            karigar_id=karigar["karigar_id"],
            voice_otp=result.get("voice_otp"),
            voice_otp_verified=False,
            majuri_bill_inr=majuri_bill,
            tds_base_inr=to_decimal(tds_data["tds_base_inr"], "tds_base_inr"),
            tds_amount_inr=tds_amount,
            tds_rate_pct=to_decimal(tds_data["tds_rate_pct"], "tds_rate_pct"),
            tds_code=tds_data["tds_code"],
            retroactive_crossing_trap=bool(tds_data["retroactive_crossing_trap"]),
            net_cash_payable_inr=net_payable,
            shortfall_recoverable_inr=shortfall,
        )

    has_otp = bool(result.get("voice_otp"))
    result["voice_otp"] = None
    result["voice_otp_pending"] = has_otp
    result["voice_otp_masked"] = "****" if has_otp else None
    return _serialize_decimals(result)


@app.post("/api/job-bags/{job_bag_id}/fast-forward")
def api_fast_forward_job_bag(job_bag_id: str, body: FastForwardRequest) -> dict[str, Any]:
    """Simulate Day 300/330/366 GST Section 143 clock and 72-hr wedding deadline check-in."""
    db_path = _db_path()
    bag = get_job_bag(db_path, job_bag_id)
    if bag is None:
        raise HTTPException(status_code=404, detail=f"Job bag not found: {job_bag_id}")
    shop = get_shop(db_path, bag["shop_id"])
    karigar = get_karigar(db_path, bag["karigar_id"])
    assert shop is not None and karigar is not None

    # Mandatory DPDP Consent Gate
    _enforce_dpdp_consent(db_path, karigar["karigar_id"])

    orchestrator = PramgOrchestrator(db_path)
    result = orchestrator.run_fast_forward_pipeline(
        job_bag_id=job_bag_id,
        shop=shop,
        karigar=karigar,
        days_offset=body.days_offset,
        hours_to_deadline=body.hours_to_deadline,
        spot_rate_per_g=body.spot_rate_per_g,
    )
    return _serialize_decimals(result)


@app.get("/api/exports/form140/{shop_id}")
def api_export_form140(shop_id: str) -> dict[str, Any]:
    """Generate disclosed [SANDBOX MOCK] Income-tax Act, 2025 Form No. 140 & Form 131 JSON."""
    db_path = _db_path()
    shop = get_shop(db_path, shop_id)
    if shop is None:
        raise HTTPException(status_code=404, detail=f"Shop not found: {shop_id}")
    settlements = _list_settlements_for_shop(db_path, shop_id)
    return generate_traces_form140_payload(shop, settlements)


@app.get("/api/exports/itc04/{shop_id}")
def api_export_itc04(shop_id: str) -> dict[str, Any]:
    """Generate disclosed [SANDBOX MOCK] Form GST ITC-04 JSON with Table 4 & Table 5A."""
    db_path = _db_path()
    shop = get_shop(db_path, shop_id)
    if shop is None:
        raise HTTPException(status_code=404, detail=f"Shop not found: {shop_id}")
    bags = list_job_bags_for_shop(db_path, shop_id)
    return generate_gstn_itc04_payload(shop, bags)


@app.post("/api/sandbox/verify-pan")
def api_sandbox_verify_pan(body: SandboxPanRequest) -> dict[str, Any]:
    """Run disclosed [SANDBOX MOCK] API Setu PAN format & entity verification."""
    return verify_pan_api_setu(body.pan)


@app.post("/api/sandbox/verify-huid")
def api_sandbox_verify_huid(body: SandboxHuidRequest) -> dict[str, Any]:
    """Run disclosed [SANDBOX MOCK] BIS HUID Manakonline + deterministic XRF check."""
    return verify_bis_huid_manakonline(
        huid_code=body.huid_code,
        expected_touch_ppt=body.expected_touch_ppt,
        measured_xrf_ppt=body.measured_xrf_ppt,
        article_weight_g=body.article_weight_g,
        article_count=body.article_count,
        category=body.category,
        shop_turnover_inr=body.shop_turnover_inr,
    )


# ---------------------------------------------------------------------------
# Tab 2: Karigar Free View & Dual-Party Voice-OTP UPI Approval
# ---------------------------------------------------------------------------


@app.get("/api/karigars/{karigar_id}/ledger")
def api_karigar_ledger(
    karigar_id: str,
    language: str | None = Query(default=None),
    include_tts: bool = Query(default=False),
) -> dict[str, Any]:
    """Return strict settled finished_fine_g vs open fine gold accounting, portable history, and optional TTS."""
    db_path = _db_path()
    karigar = get_karigar(db_path, karigar_id)
    if karigar is None:
        raise HTTPException(status_code=404, detail=f"Karigar not found: {karigar_id}")

    bags = _list_job_bags_for_karigar(db_path, karigar_id)
    shop_cache: dict[str, dict[str, Any] | None] = {}
    total_issued_fine = Decimal("0.000")
    open_fine_gold_balance_g = Decimal("0.000")
    total_verified_fine_gold_crafted_g = Decimal("0.000")
    settled_bags_count = 0
    any_otp_pending = False

    enriched_bags: list[dict[str, Any]] = []
    for bag in bags:
        bag_fine = quantize_gold(bag["issued_fine_g"])
        total_issued_fine = quantize_gold(total_issued_fine + bag_fine)

        shop_id = bag["shop_id"]
        if shop_id not in shop_cache:
            shop_cache[shop_id] = get_shop(db_path, shop_id)
        shop = shop_cache[shop_id]
        purity_conv = PurityConvention(
            shop["settlement_purity_convention"] if shop else "100.0"
        )

        finished_fine_g: Decimal | None = None
        if bag["status"] == "SETTLED":
            settled_bags_count += 1
            finished_fine_g = _compute_finished_fine_gold_g(
                bag,
                purity_convention=purity_conv,
            )
            total_verified_fine_gold_crafted_g = quantize_gold(
                total_verified_fine_gold_crafted_g + finished_fine_g
            )
        else:
            open_fine_gold_balance_g = quantize_gold(open_fine_gold_balance_g + bag_fine)
            if bag.get("returned_gross_g") is not None:
                finished_fine_g = _compute_finished_fine_gold_g(
                    bag,
                    purity_convention=purity_conv,
                )

        raw_settlement = _get_settlement_state(db_path, bag["job_bag_id"])
        settlement, payout_receipt, voice_otp_pending, voice_otp_masked = (
            _sanitize_settlement_for_read(
                raw_settlement,
                bag_status=bag["status"],
            )
        )
        if voice_otp_pending:
            any_otp_pending = True

        enriched_bags.append(
            {
                **bag,
                "finished_fine_g": finished_fine_g,
                "settlement": settlement,
                "payout_receipt": payout_receipt,
                "voice_otp_pending": voice_otp_pending,
                "voice_otp_masked": voice_otp_masked,
            }
        )

    total_bags_count = len(bags)
    resolved_lang = language or karigar["preferred_language"]
    vernacular_summary, english_subtitle, tts_language_code = _build_vernacular_sarafa_summary(
        karigar_name=karigar["name"],
        open_fine_gold_g=open_fine_gold_balance_g,
        verified_fine_gold_g=total_verified_fine_gold_crafted_g,
        settled_bags_count=settled_bags_count,
        total_bags_count=total_bags_count,
        cumulative_fy_majuri_inr=karigar["cumulative_fy_majuri_inr"],
        language=resolved_lang,
    )
    tts_payload = (
        synthesize_bulbul_tts(vernacular_summary, language_code=tts_language_code)
        if include_tts
        else None
    )

    portable_work_history = {
        "credential_type": "TanchSetu Portable Artisan Work-History v1",
        "karigar_name": karigar["name"],
        "subscription_fee_inr": "0.00",
        "total_bags_handled": total_bags_count,
        "total_bags_count": total_bags_count,
        "settled_bags": settled_bags_count,
        "settled_bags_count": settled_bags_count,
        "total_fine_gold_crafted_g": str(total_verified_fine_gold_crafted_g),
        "total_verified_fine_gold_crafted_g": str(total_verified_fine_gold_crafted_g),
        "open_fine_gold_balance_g": str(open_fine_gold_balance_g),
        "cumulative_fy_majuri_inr": str(karigar["cumulative_fy_majuri_inr"]),
        "summary_text": (
            f"{karigar['name']} | {settled_bags_count}/{total_bags_count} bags settled | "
            f"{total_verified_fine_gold_crafted_g}g verified fine gold crafted | "
            f"FY Majuri Rs {karigar['cumulative_fy_majuri_inr']}"
        ),
        "exported_at_iso": utc_now_iso(),
    }

    return _serialize_decimals(
        {
            "karigar": karigar,
            "karigar_subscription_fee_inr": "0.00",
            "settled_bags_count": settled_bags_count,
            "total_bags_count": total_bags_count,
            "open_fine_gold_balance_g": open_fine_gold_balance_g,
            "fine_gold_open_balance_g": open_fine_gold_balance_g,
            "total_verified_fine_gold_crafted_g": total_verified_fine_gold_crafted_g,
            "total_fine_gold_issued_g": total_issued_fine,
            "cumulative_fy_majuri_inr": karigar["cumulative_fy_majuri_inr"],
            "voice_otp_pending": any_otp_pending,
            "voice_otp_masked": "****" if any_otp_pending else None,
            "job_bags": enriched_bags,
            "portable_work_history": portable_work_history,
            "vernacular_summary": vernacular_summary,
            "english_subtitle": english_subtitle,
            "tts_language_code": tts_language_code,
            "tts": tts_payload,
        }
    )


@app.post("/api/job-bags/{job_bag_id}/voice-otp-approve")
def api_voice_otp_approve(job_bag_id: str, body: VoiceOtpApproveRequest) -> dict[str, Any]:
    """Verify dual-party Voice-OTP, prevent double-settlement, handle zero-payout shortfall, and unlock UPI."""
    db_path = _db_path()
    bag = get_job_bag(db_path, job_bag_id)
    if bag is None:
        raise HTTPException(status_code=404, detail=f"Job bag not found: {job_bag_id}")

    # Mandatory DPDP Consent Gate
    _enforce_dpdp_consent(db_path, bag["karigar_id"])

    # Strict state-machine guard against double settlement or unverified bags
    if bag["status"] == "SETTLED":
        raise HTTPException(
            status_code=409,
            detail="ALREADY_SETTLED: Job bag has already been settled and cannot be settled again.",
        )
    if bag["status"] not in ("AWAITING_VOICE_OTP", "DOOT_VERIFIED"):
        raise HTTPException(
            status_code=409,
            detail=(
                f"INVALID_STATE: Job bag status '{bag['status']}' is not eligible for Voice-OTP "
                "approval (requires AWAITING_VOICE_OTP or DOOT_VERIFIED)."
            ),
        )

    settlement = _get_settlement_state(db_path, job_bag_id)
    expected_otp = settlement["voice_otp"] if settlement else None
    otp_verified = bool(expected_otp and body.voice_otp.strip() == str(expected_otp).strip())

    raw_net_payable = (
        to_decimal(settlement["net_cash_payable_inr"], "net_cash_payable_inr")
        if settlement
        else Decimal("0.00")
    )
    net_payable = max(Decimal("0.00"), quantize_inr(raw_net_payable))

    majuri_bill = (
        to_decimal(settlement["majuri_bill_inr"], "majuri_bill_inr")
        if settlement
        else Decimal("0.00")
    )
    tds_amount = (
        to_decimal(settlement["tds_amount_inr"], "tds_amount_inr")
        if settlement
        else Decimal("0.00")
    )
    stored_shortfall = (
        to_decimal(settlement.get("shortfall_recoverable_inr", "0.00"), "shortfall_recoverable_inr")
        if settlement
        else Decimal("0.00")
    )
    shortfall_recoverable_inr = max(
        quantize_inr(stored_shortfall),
        max(Decimal("0.00"), quantize_inr(tds_amount - majuri_bill)),
    )

    # Enforce strict HITL governance guardrail inside mock_dpi (cleanly supports Decimal("0.00"))
    try:
        payout = initiate_razorpay_test_upi_payout(
            karigar_id=bag["karigar_id"],
            net_payable_inr=net_payable,
            voice_otp_verified=otp_verified,
            job_bag_id=job_bag_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    settled_at = utc_now_iso()
    updated_bag = update_job_bag(db_path, job_bag_id, status="SETTLED")

    # Update karigar cumulative FY majuri
    karigar = get_karigar(db_path, bag["karigar_id"])
    assert karigar is not None
    new_cum = quantize_inr(karigar["cumulative_fy_majuri_inr"] + majuri_bill)
    update_karigar_cumulative_majuri(db_path, karigar["karigar_id"], new_cum)

    payout_utr = str(payout.get("utr") or payout.get("payout_id") or "ZERO-PAYOUT-TDS-ADJUSTED")
    with get_connection(db_path) as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(job_bags)").fetchall()}
        bag_settle_cols = {}
        if "majuri_bill_inr" in cols:
            bag_settle_cols["majuri_bill_inr"] = str(quantize_inr(majuri_bill))
        if "tds_amount_inr" in cols:
            bag_settle_cols["tds_amount_inr"] = str(quantize_inr(tds_amount))
        if "settled_at_iso" in cols:
            bag_settle_cols["settled_at_iso"] = settled_at
        if "upi_reference" in cols:
            bag_settle_cols["upi_reference"] = payout_utr
        if bag_settle_cols:
            set_clause = ", ".join(f"{k} = ?" for k in bag_settle_cols)
            conn.execute(
                f"UPDATE job_bags SET {set_clause} WHERE job_bag_id = ?",
                (*bag_settle_cols.values(), job_bag_id),
            )
    updated_bag = get_job_bag(db_path, job_bag_id)
    if settlement:
        enriched_payout_payload = {
            **payout,
            "paid_amount_inr": str(quantize_inr(net_payable)),
            "net_cash_payable_inr": str(quantize_inr(net_payable)),
            "tds_deducted_inr": str(quantize_inr(tds_amount)),
            "shortfall_recoverable_inr": str(shortfall_recoverable_inr),
            "settled_at_iso": settled_at,
            "upi_reference": payout_utr,
        }
        _upsert_settlement_state(
            db_path,
            job_bag_id=job_bag_id,
            shop_id=bag["shop_id"],
            karigar_id=bag["karigar_id"],
            voice_otp=None,
            clear_voice_otp=True,
            voice_otp_verified=True,
            majuri_bill_inr=majuri_bill,
            tds_base_inr=to_decimal(settlement["tds_base_inr"], "tds_base_inr"),
            tds_amount_inr=tds_amount,
            tds_rate_pct=to_decimal(settlement["tds_rate_pct"], "tds_rate_pct"),
            tds_code=settlement["tds_code"],
            retroactive_crossing_trap=settlement["retroactive_crossing_trap"],
            net_cash_payable_inr=net_payable,
            shortfall_recoverable_inr=shortfall_recoverable_inr,
            payout_json=json.dumps(enriched_payout_payload),
            settled_at_iso=settled_at,
        )
    else:
        with get_connection(db_path) as conn:
            conn.execute(
                "UPDATE job_bag_settlements SET voice_otp = NULL WHERE job_bag_id = ?",
                (job_bag_id,),
            )

    short_lang, tts_lang_code = _normalize_language(karigar["preferred_language"])
    if net_payable == Decimal("0.00") and shortfall_recoverable_inr > Decimal("0.00"):
        receipt_text = (
            f"Settlement complete for {job_bag_id}. Net UPI Rs 0.00; "
            f"retroactive TDS shortfall Rs {shortfall_recoverable_inr} recoverable."
        )
    else:
        receipt_text = (
            f"Settlement complete for {job_bag_id}. UPI Test payout Rs {net_payable} "
            f"sent (UTR {payout_utr})."
        )
    tts_out = synthesize_bulbul_tts(
        enforce_tts_cap(receipt_text),
        language_code=tts_lang_code,
    )
    wa_msg = dispatch_simulated_message(
        channel="WHATSAPP",
        recipient_masked=f"{mask_karigar_name(karigar['name'])} (Phone Masked)",
        language=short_lang,
        text=tts_out["text"],
        job_bag_id=job_bag_id,
    )

    orchestrator = PramgOrchestrator(db_path)
    orchestrator._log_trace(
        job_bag_id=job_bag_id,
        step_name="G_GOVERNANCE_VOICE_OTP_SETTLED",
        payload={
            "stage": "G",
            "new_status": "SETTLED",
            "voice_otp_verified": True,
            "payout_id": payout.get("payout_id"),
            "net_payable_inr": str(net_payable),
            "shortfall_recoverable_inr": str(shortfall_recoverable_inr),
            "sandbox_badge": payout.get("sandbox_badge", "[TEST MODE]"),
            "sarvam_model": tts_out["sarvam_model"],
            "tts_char_count": tts_out["tts_char_count"],
            "within_250_char_cap": tts_out["within_250_char_cap"],
            "latency_ms": tts_out["latency_ms"],
            "cost_components": {},
        },
        cost_inr=Decimal("0.00"),
    )

    return _serialize_decimals(
        {
            "job_bag": updated_bag,
            "voice_otp_verified": True,
            "net_cash_payable_inr": net_payable,
            "shortfall_recoverable_inr": shortfall_recoverable_inr,
            "payout": payout,
            "whatsapp_receipt": wa_msg,
            "tts": tts_out,
            "karigar_new_cumulative_fy_majuri_inr": new_cum,
        }
    )


# ---------------------------------------------------------------------------
# Tab 3: JanAI Café / Doot Scoped RBAC Console
# ---------------------------------------------------------------------------


@app.get("/api/doot/case/{case_token}")
def api_doot_get_case(case_token: str) -> dict[str, Any]:
    """Strict RBAC single-bag lookup for JanAI Doot — ZERO vault gold or PAN exposure."""
    try:
        scoped = get_scoped_doot_view(_db_path(), case_token)
    except InvalidCaseTokenError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DootInvalidStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except DootHandoffError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "rbac_scope": "SINGLE_JOB_BAG_READ_VERIFY",
        **scoped.model_dump(mode="json"),
    }


@app.post("/api/doot/case/{case_token}/verify")
def api_doot_verify_case(case_token: str, body: DootVerifyRequest) -> dict[str, Any]:
    """Re-weigh, re-run rules_engine guardrails/bullion/TDS, and only resume to DOOT_VERIFIED if XRF <= 5 ppt."""
    db_path = _db_path()
    try:
        scoped = get_scoped_doot_view(db_path, case_token)
    except InvalidCaseTokenError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DootInvalidStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except DootHandoffError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    bag = get_job_bag(db_path, scoped.job_bag_id)
    assert bag is not None

    if bag["status"] != "PAUSED_ANOMALY":
        raise HTTPException(
            status_code=409,
            detail=(
                f"INVALID_STATE: Job bag {bag['job_bag_id']} is in status '{bag['status']}', "
                "expected 'PAUSED_ANOMALY' for Doot verification."
            ),
        )

    shop = get_shop(db_path, bag["shop_id"])
    karigar = get_karigar(db_path, bag["karigar_id"])
    assert shop is not None and karigar is not None

    # Update re-weighed gross weight and verified XRF touch before re-evaluating rules_engine
    bag_updates: dict[str, Any] = {}
    if body.reweigh_gross_g is not None:
        bag_updates["returned_gross_g"] = quantize_gold(body.reweigh_gross_g)
    if body.verified_xrf_touch_pct is not None:
        xrf_input = body.verified_xrf_touch_pct
        normalized_xrf_pct = xrf_input / Decimal("10") if xrf_input > Decimal("100") else xrf_input
        bag_updates["xrf_touch_pct"] = normalized_xrf_pct
    if bag_updates:
        bag = update_job_bag(db_path, bag["job_bag_id"], **bag_updates)

    # Re-run deterministic bullion math
    purity_conv = PurityConvention(shop["settlement_purity_convention"])
    returned_gross_g = to_decimal(
        bag.get("returned_gross_g") if bag.get("returned_gross_g") is not None else bag["issued_gross_g"],
        "returned_gross_g",
    )
    stone_carats = to_decimal(bag.get("stone_carats") or Decimal("0.000"), "stone_carats")
    laakh_wax_g = to_decimal(bag.get("laakh_wax_g") or Decimal("0.000"), "laakh_wax_g")
    returned_touch_pct = to_decimal(
        bag.get("returned_touch_pct") or bag["issued_touch_pct"],
        "returned_touch_pct",
    )
    claimed_ghat_value = to_decimal(
        bag.get("claimed_ghat_input") or Decimal("0.0"),
        "claimed_ghat_input",
    )
    net_article_g = max(
        Decimal("0.000"),
        quantize_gold(returned_gross_g - (stone_carats * Decimal("0.200")) - laakh_wax_g),
    )
    finished_fine_g = calc_fine_gold_weight(
        net_article_g,
        returned_touch_pct,
        convention=purity_conv,
    )
    if shop["ghat_method"] == "METHOD_B_TOUCH_POINTS":
        ghat_fine_g = calc_fine_gold_weight(
            net_article_g,
            claimed_ghat_value,
            convention=purity_conv,
        )
    else:
        ghat_fine_g = quantize_gold(finished_fine_g * claimed_ghat_value / Decimal("100"))
    unexplained_variance_fine_g = quantize_gold(
        bag["issued_fine_g"] - finished_fine_g - ghat_fine_g
    )

    bullion_recalc = {
        "issued_fine_g": bag["issued_fine_g"],
        "returned_gross_g": quantize_gold(returned_gross_g),
        "net_article_g": net_article_g,
        "returned_touch_pct": returned_touch_pct,
        "finished_fine_g": finished_fine_g,
        "ghat_method": shop["ghat_method"],
        "claimed_ghat_value": claimed_ghat_value,
        "ghat_fine_g": ghat_fine_g,
        "unexplained_variance_fine_g": unexplained_variance_fine_g,
    }

    # Resolve XRF touch in pct & ppt and re-run rules_engine.evaluate_anomaly_guardrails
    expected_touch_ppt = returned_touch_pct * Decimal("10")
    raw_xrf = bag.get("xrf_touch_pct")
    xrf_pct: Decimal | None = None
    xrf_ppt: Decimal | None = None
    xrf_deviation_ppt = Decimal("0.0")
    if raw_xrf is not None:
        raw_xrf_dec = to_decimal(raw_xrf, "xrf_touch_pct")
        if raw_xrf_dec > Decimal("100"):
            xrf_ppt = raw_xrf_dec
            xrf_pct = raw_xrf_dec / Decimal("10")
        else:
            xrf_pct = raw_xrf_dec
            xrf_ppt = raw_xrf_dec * Decimal("10")
        xrf_deviation_ppt = abs(xrf_ppt - expected_touch_ppt)

    custom_bands = shop.get("custom_ghat_bands_json")
    if isinstance(custom_bands, str) and custom_bands.strip():
        try:
            custom_bands = json.loads(custom_bands)
        except Exception:
            custom_bands = None

    anomaly_obj = _call_with_param_aliases(
        evaluate_anomaly_guardrails,
        {
            "category": JewelleryCategory(bag["category"]),
            "jewellery_category": JewelleryCategory(bag["category"]),
            "claimed_ghat_value": claimed_ghat_value,
            "claimed_ghat_input": claimed_ghat_value,
            "claimed_ghat": claimed_ghat_value,
            "claimed_ghat_pct": claimed_ghat_value,
            "ghat_method": shop["ghat_method"],
            "shop_ghat_method": shop["ghat_method"],
            "custom_ghat_bands": custom_bands,
            "custom_ghat_bands_json": custom_bands,
            "custom_bands": custom_bands,
            "returned_touch_pct": returned_touch_pct,
            "declared_touch_pct": returned_touch_pct,
            "expected_touch_pct": returned_touch_pct,
            "touch_pct": returned_touch_pct,
            "issued_touch_pct": bag["issued_touch_pct"],
            "expected_touch_ppt": expected_touch_ppt,
            "declared_touch_ppt": expected_touch_ppt,
            "returned_touch_ppt": expected_touch_ppt,
            "touch_ppt": expected_touch_ppt,
            "xrf_touch_ppt": xrf_ppt,
            "measured_xrf_ppt": xrf_ppt,
            "verified_xrf_ppt": xrf_ppt,
            "actual_xrf_ppt": xrf_ppt,
            "xrf_ppt": xrf_ppt,
            "xrf_touch_pct": xrf_pct,
            "measured_xrf_pct": xrf_pct,
            "verified_xrf_touch_pct": xrf_pct,
            "xrf_pct": xrf_pct,
            "issued_gross_g": bag["issued_gross_g"],
            "issued_fine_g": bag["issued_fine_g"],
            "returned_gross_g": returned_gross_g,
            "net_article_g": net_article_g,
            "net_returned_g": net_article_g,
            "returned_net_g": net_article_g,
            "net_g": net_article_g,
            "finished_fine_g": finished_fine_g,
            "returned_fine_g": finished_fine_g,
            "ghat_fine_g": ghat_fine_g,
            "claimed_ghat_fine_g": ghat_fine_g,
            "ghat_allowance_fine_g": ghat_fine_g,
            "scrap_fine_g": Decimal("0.000"),
            "shortage_fine_g": unexplained_variance_fine_g,
            "variance_fine_g": unexplained_variance_fine_g,
            "fine_variance_g": unexplained_variance_fine_g,
            "unexplained_variance_fine_g": unexplained_variance_fine_g,
            "cash_payment_today_inr": Decimal("0.00"),
            "cash_payment_inr": Decimal("0.00"),
            "cash_paid_today_inr": Decimal("0.00"),
            "spot_rate_per_g": DEFAULT_SPOT_RATE_INR,
            "convention": purity_conv,
            "purity_convention": purity_conv,
            "settlement_purity_convention": purity_conv,
            "shop_entity_type": shop["entity_type"],
            "shop_prev_fy_turnover_inr": shop["prev_fy_turnover_inr"],
            "shop_turnover_inr": shop["prev_fy_turnover_inr"],
            "bis_hallmarking_district_mandatory": bool(
                shop.get("bis_hallmarking_district_mandatory", True)
            ),
        },
    )
    anomaly_finding = _dump_model_or_dict(anomaly_obj)

    # Re-run ITA 2025 TDS using current settled FY totals
    existing_settlement = _get_settlement_state(db_path, bag["job_bag_id"])
    majuri_bill_inr = (
        to_decimal(existing_settlement["majuri_bill_inr"], "majuri_bill_inr")
        if existing_settlement
        else Decimal("0.00")
    )
    prior_fy_majuri_inr, prior_fy_tds_deducted_inr = _extract_settled_fy_totals(db_path, karigar, shop["shop_id"])
    tds_obj = _call_with_param_aliases(
        evaluate_ita_2025_tds,
        {
            "shop_entity_type": shop["entity_type"],
            "payer_entity_type": shop["entity_type"],
            "deductor_entity_type": shop["entity_type"],
            "karigar_entity_type": karigar["entity_type"],
            "payee_entity_type": karigar["entity_type"],
            "deductee_entity_type": karigar["entity_type"],
            "shop_prev_fy_turnover_inr": shop["prev_fy_turnover_inr"],
            "payer_prev_fy_turnover_inr": shop["prev_fy_turnover_inr"],
            "prev_fy_turnover_inr": shop["prev_fy_turnover_inr"],
            "shop_turnover_inr": shop["prev_fy_turnover_inr"],
            "turnover_inr": shop["prev_fy_turnover_inr"],
            "karigar_pan": karigar.get("pan"),
            "payee_pan": karigar.get("pan"),
            "deductee_pan": karigar.get("pan"),
            "pan": karigar.get("pan"),
            "prior_fy_majuri_inr": prior_fy_majuri_inr,
            "cumulative_fy_majuri_inr": prior_fy_majuri_inr,
            "prior_cumulative_majuri_inr": prior_fy_majuri_inr,
            "prior_majuri_inr": prior_fy_majuri_inr,
            "ytd_majuri_inr": prior_fy_majuri_inr,
            "prior_fy_tds_deducted_inr": prior_fy_tds_deducted_inr,
            "prior_tds_deducted_inr": prior_fy_tds_deducted_inr,
            "cumulative_fy_tds_inr": prior_fy_tds_deducted_inr,
            "prior_fy_tds_inr": prior_fy_tds_deducted_inr,
            "already_deducted_tds_inr": prior_fy_tds_deducted_inr,
            "current_majuri_bill_inr": majuri_bill_inr,
            "majuri_bill_inr": majuri_bill_inr,
            "current_bill_inr": majuri_bill_inr,
            "majuri_inr": majuri_bill_inr,
            "current_majuri_inr": majuri_bill_inr,
            "bill_amount_inr": majuri_bill_inr,
            "cash_payment_today_inr": Decimal("0.00"),
            "cash_payment_inr": Decimal("0.00"),
        },
    )
    tds_data = _dump_model_or_dict(tds_obj)

    # Hard purity guardrail: if XRF still fails > 5 ppt, keep PAUSED_ANOMALY with zero commission & no OTP
    if xrf_ppt is not None and xrf_deviation_ppt > Decimal("5"):
        orchestrator = PramgOrchestrator(db_path)
        orchestrator._log_trace(
            job_bag_id=bag["job_bag_id"],
            step_name="G_GOVERNANCE_DOOT_REVERIFY_PAUSED_XRF",
            payload={
                "stage": "G",
                "doot_id": body.doot_id,
                "status": "PAUSED_ANOMALY",
                "xrf_failed": True,
                "xrf_deviation_ppt": str(xrf_deviation_ppt),
                "commission_credited_inr": "0.00",
                "voice_otp_issued": False,
                "latency_ms": 0.0,
                "cost_components": {},
            },
            cost_inr=Decimal("0.00"),
        )
        return _serialize_decimals(
            {
                "verification": {
                    "job_bag_id": bag["job_bag_id"],
                    "previous_status": "PAUSED_ANOMALY",
                    "new_status": "PAUSED_ANOMALY",
                    "doot_id": body.doot_id,
                    "commission_credited_inr": Decimal("0.00"),
                    "xrf_failed": True,
                },
                "status": "PAUSED_ANOMALY",
                "doot_verified": False,
                "xrf_failed": True,
                "xrf_deviation_ppt": xrf_deviation_ppt,
                "anomaly_finding": anomaly_finding,
                "bullion": bullion_recalc,
                "tds": tds_data,
                "commission_credited_inr": Decimal("0.00"),
                "voice_otp_issued": False,
                "job_bag": get_job_bag(db_path, bag["job_bag_id"]),
            }
        )

    webhook_payload: dict[str, Any] = {
        "job_bag_id": bag["job_bag_id"],
        "case_token": case_token.strip(),
        "doot_id": body.doot_id,
        "event_type": "DOOT_VERIFIED_MONTHLY_SHOP_ACCRUAL",
        "notes": body.notes,
    }
    if xrf_pct is not None:
        webhook_payload["verified_xrf_touch_pct"] = str(xrf_pct)

    secret = _get_webhook_secret()
    signature = sign_doot_webhook(webhook_payload, secret)

    try:
        resumed = verify_and_resume_doot_webhook(db_path, webhook_payload, signature, secret)
    except DootInvalidStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (DootHandoffError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Issue a 4-digit Voice-OTP and persist freshly recalculated TDS figures
    voice_otp = f"{secrets.randbelow(9000) + 1000}"
    if isinstance(tds_data, dict) and "tds_amount_inr" in tds_data:
        recalc_majuri = to_decimal(tds_data.get("majuri_bill_inr", majuri_bill_inr), "majuri_bill_inr")
        recalc_tds_base = to_decimal(tds_data.get("tds_base_inr", "0.00"), "tds_base_inr")
        recalc_tds_amount = to_decimal(tds_data.get("tds_amount_inr", "0.00"), "tds_amount_inr")
        recalc_tds_rate = to_decimal(tds_data.get("tds_rate_pct", "0.00"), "tds_rate_pct")
        recalc_tds_code = tds_data.get("tds_code")
        recalc_retro = bool(tds_data.get("retroactive_crossing_trap", False))
        recalc_net_cash = max(
            Decimal("0.00"),
            to_decimal(tds_data.get("net_cash_payable_inr", "0.00"), "net_cash_payable_inr"),
        )
        recalc_shortfall = to_decimal(
            tds_data.get(
                "shortfall_recoverable_inr",
                max(Decimal("0.00"), quantize_inr(recalc_tds_amount - recalc_majuri)),
            ),
            "shortfall_recoverable_inr",
        )
    else:
        recalc_majuri = majuri_bill_inr
        recalc_tds_base = (
            to_decimal(existing_settlement["tds_base_inr"], "tds_base_inr")
            if existing_settlement
            else Decimal("0.00")
        )
        recalc_tds_amount = (
            to_decimal(existing_settlement["tds_amount_inr"], "tds_amount_inr")
            if existing_settlement
            else Decimal("0.00")
        )
        recalc_tds_rate = (
            to_decimal(existing_settlement["tds_rate_pct"], "tds_rate_pct")
            if existing_settlement
            else Decimal("0.00")
        )
        recalc_tds_code = existing_settlement["tds_code"] if existing_settlement else None
        recalc_retro = (
            existing_settlement["retroactive_crossing_trap"] if existing_settlement else False
        )
        recalc_net_cash = (
            to_decimal(existing_settlement["net_cash_payable_inr"], "net_cash_payable_inr")
            if existing_settlement
            else Decimal("0.00")
        )
        recalc_shortfall = (
            to_decimal(
                existing_settlement.get("shortfall_recoverable_inr", "0.00"),
                "shortfall_recoverable_inr",
            )
            if existing_settlement
            else Decimal("0.00")
        )

    _upsert_settlement_state(
        db_path,
        job_bag_id=bag["job_bag_id"],
        shop_id=bag["shop_id"],
        karigar_id=bag["karigar_id"],
        voice_otp=voice_otp,
        voice_otp_verified=False,
        majuri_bill_inr=recalc_majuri,
        tds_base_inr=recalc_tds_base,
        tds_amount_inr=recalc_tds_amount,
        tds_rate_pct=recalc_tds_rate,
        tds_code=recalc_tds_code,
        retroactive_crossing_trap=recalc_retro,
        net_cash_payable_inr=recalc_net_cash,
        shortfall_recoverable_inr=recalc_shortfall,
    )

    orchestrator = PramgOrchestrator(db_path)
    orchestrator._log_trace(
        job_bag_id=bag["job_bag_id"],
        step_name="G_GOVERNANCE_DOOT_WEBHOOK_RESUMED",
        payload={
            "stage": "G",
            "doot_id": body.doot_id,
            "previous_status": resumed.previous_status,
            "new_status": resumed.new_status,
            "hmac_sha256_verified": True,
            "commission_credited_inr": str(resumed.commission_credited_inr),
            "voice_otp_issued": True,
            "latency_ms": 0.0,
            "cost_components": {},
        },
        cost_inr=Decimal("0.00"),
    )

    short_lang, _ = _normalize_language(karigar["preferred_language"])
    doot_otp_wa = dispatch_simulated_message(
        channel="WHATSAPP",
        recipient_masked=f"{mask_karigar_name(karigar['name'])} (Phone Masked)",
        language=short_lang,
        text=(
            f"TanchSetu Doot Verified Bag {bag['job_bag_id']}: "
            f"Net Pay Rs {recalc_net_cash}. Speak Voice-OTP {voice_otp} to unlock UPI."
        ),
        job_bag_id=bag["job_bag_id"],
    )

    return _serialize_decimals(
        {
            "verification": resumed.model_dump(mode="json"),
            "hmac_signature_prefix": signature[:16],
            "voice_otp": None,
            "voice_otp_pending": True,
            "voice_otp_masked": "****",
            "whatsapp_receipt": doot_otp_wa,
            "bullion": bullion_recalc,
            "anomaly_finding": anomaly_finding,
            "tds": tds_data,
            "job_bag": get_job_bag(db_path, bag["job_bag_id"]),
        }
    )


@app.get("/api/doot/ledger")
def api_doot_ledger(doot_id: str | None = Query(default=None)) -> dict[str, Any]:
    """Return live ₹279.65/shop JanAI Doot outcome ledger and reconciled unit economics."""
    entries = list_doot_ledger_entries(_db_path(), doot_id=doot_id)
    total_commission = quantize_inr(
        sum((e["commission_inr"] for e in entries), Decimal("0.00"))
    )
    econ = calc_bag_unit_economics()
    return _serialize_decimals(
        {
            "entry_count": len(entries),
            "total_commission_inr": total_commission,
            "entries": entries,
            "unit_economics": econ.model_dump(mode="json"),
        }
    )


# ---------------------------------------------------------------------------
# Tab 4: Live PRAMG Traces, Simulated Inbox & Fault-Injection Demo
# ---------------------------------------------------------------------------


@app.get("/api/traces")
def api_get_traces(job_bag_id: str | None = Query(default=None)) -> dict[str, Any]:
    """Return PRAMG trace records, telemetry rollups, and exact cost_components INR breakdown."""
    db_path = _db_path()
    if job_bag_id:
        raw_traces = list_pramg_traces(db_path, job_bag_id)
        traces: list[dict[str, Any]] = []
        for item in raw_traces:
            entry = dict(item)
            try:
                entry["payload"] = json.loads(entry["payload_json"])
            except Exception:
                entry["payload"] = {}
            traces.append(entry)
    else:
        traces = _list_all_traces(db_path)

    cost_breakdown_inr = _aggregate_trace_cost_breakdown(traces)
    cumulative_cost = quantize_inr(sum(cost_breakdown_inr.values(), Decimal("0.00")))

    total_latency_ms = 0.0
    latest_lyzr_session_id: str | None = job_bag_id
    latest_pii_redaction_proof: list[dict[str, str]] = []

    for t in traces:
        payload = t.get("payload") or {}
        lat = payload.get("latency_ms")
        if isinstance(lat, (int, float)):
            total_latency_ms += float(lat)
        if payload.get("lyzr_session_id"):
            latest_lyzr_session_id = str(payload["lyzr_session_id"])
        if isinstance(payload.get("pii_redaction_proof"), list) and payload["pii_redaction_proof"]:
            latest_pii_redaction_proof = payload["pii_redaction_proof"]

    return _serialize_decimals(
        {
            "job_bag_id": job_bag_id,
            "trace_count": len(traces),
            "cumulative_cost_inr": cumulative_cost,
            "total_logged_cost_inr": cumulative_cost,
            "benchmark_bag_cost_inr": STANDARD_BAG_COST_INR,
            "target_bag_cost_inr": quantize_inr(STANDARD_BAG_COST_INR),
            "western_gpt4o_benchmark_inr": quantize_inr(WESTERN_GPT4O_BENCHMARK_INR),
            "cost_breakdown_inr": cost_breakdown_inr,
            "latency_ms": round(total_latency_ms, 2),
            "lyzr_session_id": latest_lyzr_session_id,
            "pii_redaction_proof": latest_pii_redaction_proof,
            "traces": traces,
        }
    )


@app.get("/api/simulated-inbox")
def api_get_simulated_inbox(
    job_bag_id: str | None = Query(default=None),
    channel: str | None = Query(default=None),
) -> dict[str, Any]:
    """Return [SIMULATED WHATSAPP / 8kHz PLIVO IVR] messages for the frontend preview drawer."""
    messages = get_simulated_inbox(job_bag_id=job_bag_id, channel=channel)
    return {
        "count": len(messages),
        "messages": messages,
    }


@app.post("/api/fault-injection/simulate-timeout")
def api_fault_injection_timeout(body: FaultInjectionRequest) -> dict[str, Any]:
    """Trigger deterministic Retry x3 -> 8kHz IVR Fallback -> JanAI Doot Escalation trace with DPDP gate."""
    db_path = _db_path()
    bag = get_job_bag(db_path, body.job_bag_id)
    if bag is None:
        raise HTTPException(status_code=404, detail=f"Job bag not found: {body.job_bag_id}")
    shop = get_shop(db_path, bag["shop_id"])
    karigar = get_karigar(db_path, bag["karigar_id"])
    assert shop is not None and karigar is not None

    # Mandatory DPDP Consent Gate
    _enforce_dpdp_consent(db_path, karigar["karigar_id"])

    orchestrator = PramgOrchestrator(db_path)
    result = orchestrator.run_fault_injection_timeout(
        job_bag_id=body.job_bag_id,
        shop=shop,
        karigar=karigar,
    )
    return _serialize_decimals(result)