"""Disclosed Sandbox DPI, Payment & Telecom Adapters for TanchSetu.

All adapters in this module explicitly disclose their simulated status with:
  - "sandbox_badge": "[SANDBOX MOCK]" | "[TEST MODE]" | "[SIMULATED WHATSAPP / 8kHz PLIVO IVR]"
  - "is_simulated": True

Zero-Float Guarantee:
All bullion weights and INR amounts are validated strictly through `rules_engine.to_decimal`
and quantized using `Decimal` arithmetic.
"""

from __future__ import annotations

import secrets
import threading
from datetime import datetime
from decimal import Decimal
from typing import Any

from backend.database import DEFAULT_SHOP_TAN, utc_now_iso
from backend.rules_engine import (
    GST_ITC04_TURNOVER_LIMIT_INR,
    ITA_2025_STATUTE_LABEL,
    ITA_2025_TAX_YEAR,
    PAN_REGEX,
    BisArticleType,
    EntityType,
    NumericInput,
    evaluate_bis_huid,
    quantize_gold,
    quantize_inr,
    to_decimal,
)

# Disclosed badge constants
SANDBOX_MOCK_BADGE = "[SANDBOX MOCK]"
TEST_MODE_BADGE = "[TEST MODE]"
SIMULATED_TELECOM_BADGE = "[SIMULATED WHATSAPP / 8kHz PLIVO IVR]"

# Hard IVR TTS script ceiling (< 250 chars)
IVR_MAX_CHARS = 249

# Official Income Tax Department PAN 4th-character entity mapping
VALID_PAN_FOURTH_CHARS: dict[str, tuple[str, str, str, str]] = {
    "P": (EntityType.INDIVIDUAL_HUF.value, "1023", "1.00", "Individual"),
    "H": (EntityType.INDIVIDUAL_HUF.value, "1023", "1.00", "Hindu Undivided Family (HUF)"),
    "F": (EntityType.FIRM_LLP_COMPANY.value, "1024", "2.00", "Partnership Firm / LLP"),
    "C": (EntityType.FIRM_LLP_COMPANY.value, "1024", "2.00", "Company"),
    "A": (EntityType.FIRM_LLP_COMPANY.value, "1024", "2.00", "Association of Persons (AOP)"),
    "B": (EntityType.FIRM_LLP_COMPANY.value, "1024", "2.00", "Body of Individuals (BOI)"),
    "G": (EntityType.FIRM_LLP_COMPANY.value, "1024", "2.00", "Government"),
    "J": (EntityType.FIRM_LLP_COMPANY.value, "1024", "2.00", "Artificial Juridical Person"),
    "L": (EntityType.FIRM_LLP_COMPANY.value, "1024", "2.00", "Local Authority"),
    "T": (EntityType.FIRM_LLP_COMPANY.value, "1024", "2.00", "Trust"),
}

_FY_QUARTER_ORDER = ("Q1", "Q2", "Q3", "Q4")
_STATUTORY_TDS_CODES = frozenset({"1023", "1024", "SECTION_397"})
_DEFAULT_GOLD_SPOT_RATE_INR = Decimal("12600")

# Thread-safe in-memory simulated inbox for live WhatsApp & 8kHz IVR preview drawer
_INBOX_LOCK = threading.Lock()
_SIMULATED_INBOX: list[dict[str, Any]] = []


def _truncate_without_midword_break(text: str, max_chars: int = IVR_MAX_CHARS) -> str:
    """Strictly cap text to <= max_chars (< 250) without breaking mid-word."""
    limit = min(max_chars, IVR_MAX_CHARS)
    cleaned = " ".join(text.strip().split())
    if len(cleaned) <= limit:
        return cleaned
    ellipsis = "..."
    budget = limit - len(ellipsis)
    if budget <= 0:
        return cleaned[:limit]
    sliced = cleaned[: budget + 1]
    if " " in sliced:
        head = sliced.rsplit(" ", 1)[0].rstrip(" ,;:-")
        if head:
            return f"{head}{ellipsis}"
    return f"{cleaned[:budget]}{ellipsis}"


def _indian_fy_quarter(iso_timestamp: str) -> str:
    """Derive Indian Financial Year quarter from an ISO-8601 date/timestamp string.

    Q1: Apr–Jun | Q2: Jul–Sep | Q3: Oct–Dec | Q4: Jan–Mar
    """
    cleaned = str(iso_timestamp).strip()
    dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    month = dt.month
    if 4 <= month <= 6:
        return "Q1"
    if 7 <= month <= 9:
        return "Q2"
    if 10 <= month <= 12:
        return "Q3"
    return "Q4"


def _summarize_fy_quarters(quarters: set[str]) -> str:
    """Return single quarter ('Q3') or YTD range ('Q1-Q3 YTD') in Indian FY order."""
    if not quarters:
        return _indian_fy_quarter(utc_now_iso())
    ordered = [q for q in _FY_QUARTER_ORDER if q in quarters]
    if len(ordered) == 1:
        return ordered[0]
    return f"{ordered[0]}-{ordered[-1]} YTD"


def get_simulated_inbox(
    job_bag_id: str | None = None,
    channel: str | None = None,
) -> list[dict[str, Any]]:
    """Return simulated WhatsApp and 8kHz Plivo IVR messages (newest first)."""
    with _INBOX_LOCK:
        items = list(_SIMULATED_INBOX)
    if job_bag_id is not None:
        items = [m for m in items if m["job_bag_id"] == job_bag_id]
    if channel is not None:
        target = channel.strip().upper()
        items = [m for m in items if m["channel"].upper() == target]
    return list(reversed(items))


def clear_simulated_inbox() -> None:
    """Clear the in-memory simulated telecom inbox (used by demo reset and tests)."""
    with _INBOX_LOCK:
        _SIMULATED_INBOX.clear()


# ---------------------------------------------------------------------------
# 1. API Setu PAN Verification Adapter ([SANDBOX MOCK])
# ---------------------------------------------------------------------------


def verify_pan_api_setu(pan: str) -> dict[str, Any]:
    """Validate Indian PAN regex + 4th-character entity code and infer TDS rate/code.

    4th-character mapping (Income Tax Department standard):
      - 'P' (Individual) / 'H' (HUF) -> INDIVIDUAL_HUF (TDS Code 1023, 1.00%)
      - 'F', 'C', 'A', 'B', 'G', 'J', 'L', 'T' -> FIRM_LLP_COMPANY (TDS Code 1024, 2.00%)
      - Any other 4th character (e.g., 'D') -> flagged invalid; Section 397 20.00% applies.
    """
    normalized = (pan or "").strip().upper()
    is_valid = bool(PAN_REGEX.match(normalized))

    if not is_valid:
        return {
            "sandbox_badge": SANDBOX_MOCK_BADGE,
            "is_simulated": True,
            "provider": "API Setu — Income Tax PAN Verification (Sandbox)",
            "pan_input_masked": f"{normalized[:2]}******{normalized[-1:]}" if len(normalized) >= 3 else "***",
            "valid": False,
            "status": "INVALID_FORMAT",
            "fourth_character": normalized[3] if len(normalized) >= 4 else None,
            "entity_type": None,
            "tds_code_hint": "SECTION_397",
            "tds_rate_pct_hint": "20.00",
            "message": "Invalid PAN format. Expected ^[A-Z]{5}[0-9]{4}[A-Z]$; Section 397 20% TDS applies.",
            "verified_at_iso": utc_now_iso(),
        }

    fourth_char = normalized[3]
    mapping = VALID_PAN_FOURTH_CHARS.get(fourth_char)
    if mapping is None:
        return {
            "sandbox_badge": SANDBOX_MOCK_BADGE,
            "is_simulated": True,
            "provider": "API Setu — Income Tax PAN Verification (Sandbox)",
            "pan_input_masked": f"{normalized[:2]}******{normalized[-1:]}",
            "valid": False,
            "status": "INVALID_FOURTH_CHARACTER",
            "fourth_character": fourth_char,
            "entity_type": None,
            "tds_code_hint": "SECTION_397",
            "tds_rate_pct_hint": "20.00",
            "message": (
                f"Invalid PAN 4th character '{fourth_char}'. Allowed Income Tax entity codes are "
                f"{sorted(VALID_PAN_FOURTH_CHARS.keys())}; Section 397 20% TDS applies."
            ),
            "verified_at_iso": utc_now_iso(),
        }

    entity_type, tds_code, tds_rate, holder_category = mapping

    return {
        "sandbox_badge": SANDBOX_MOCK_BADGE,
        "is_simulated": True,
        "provider": "API Setu — Income Tax PAN Verification (Sandbox)",
        "pan_masked": f"{normalized[:2]}XXXXX{normalized[7:]}",
        "valid": True,
        "status": "ACTIVE_AND_OPERATIVE",
        "fourth_character": fourth_char,
        "holder_category": holder_category,
        "entity_type": entity_type,
        "tds_code_hint": tds_code,
        "tds_rate_pct_hint": tds_rate,
        "aadhaar_seeding_status": "LINKED_SANDBOX",
        "verified_at_iso": utc_now_iso(),
    }


# ---------------------------------------------------------------------------
# 2. BIS HUID / Manakonline Adapter ([SANDBOX MOCK])
# ---------------------------------------------------------------------------


def _map_category_to_bis_article_type(category: str) -> BisArticleType:
    """Map jewellery job-work category string into BisArticleType."""
    upper = (category or "").strip().upper()
    if upper in {"KUNDAN_POLKI_STUDDED", "KUNDAN_POLKI_JADAU"}:
        return BisArticleType.KUNDAN_POLKI_JADAU
    if upper == "WIP":
        return BisArticleType.WIP
    return BisArticleType.STANDARD_JEWELLERY


def verify_bis_huid_manakonline(
    huid_code: str,
    expected_touch_ppt: NumericInput,
    measured_xrf_ppt: NumericInput,
    article_weight_g: NumericInput,
    article_count: int,
    category: str,
    shop_turnover_inr: NumericInput,
) -> dict[str, Any]:
    """Verify BIS HUID status and XRF assay via deterministic rules_engine + mock AHC voucher.

    Explicitly discloses that manakonline.in has no public developer API.
    """
    exp_ppt = to_decimal(expected_touch_ppt, "expected_touch_ppt")
    meas_ppt = to_decimal(measured_xrf_ppt, "measured_xrf_ppt")
    weight_g = to_decimal(article_weight_g, "article_weight_g")
    turnover_inr = to_decimal(shop_turnover_inr, "shop_turnover_inr")

    normalized_huid = (huid_code or "").strip().upper()
    huid_format_valid = len(normalized_huid) == 6 and normalized_huid.isalnum()

    article_type = _map_category_to_bis_article_type(category)
    bis_eval = evaluate_bis_huid(
        shop_turnover_inr=turnover_inr,
        article_weight_g=weight_g,
        article_count=article_count,
        article_type=article_type,
        district_mandatory=True,
        expected_touch_ppt=exp_ppt,
        measured_xrf_ppt=meas_ppt,
    )

    xrf_status = "REJECTED_XRF_DROP_EXCEEDS_5_PPT" if bis_eval.xrf_rejected else "PASS_WITHIN_BIS_TOLERANCE"
    voucher_id = f"AHC-VCH-{secrets.token_hex(4).upper()}"

    return {
        "sandbox_badge": SANDBOX_MOCK_BADGE,
        "is_simulated": True,
        "provider": "BIS Manakonline HUID & AHC XRF Adapter (Sandbox)",
        "api_availability_note": (
            "manakonline.in has no public developer API; AHC voucher & HUID lookup are simulated "
            "while statutory applicability, fees, and 5 ppt XRF tolerance are computed deterministically."
        ),
        "huid_code": normalized_huid,
        "huid_format_valid": huid_format_valid,
        "xrf_status": xrf_status,
        "ahc_voucher": {
            "voucher_id": voucher_id,
            "ahc_center_code": "BIS-AHC-CG-RPR-04",
            "ahc_center_name": "Raipur Assaying & Hallmarking Centre (Sandbox)",
            "expected_touch_ppt": str(exp_ppt),
            "measured_xrf_ppt": str(meas_ppt),
            "xrf_drop_ppt": str(bis_eval.xrf_drop_ppt) if bis_eval.xrf_drop_ppt is not None else "0",
            "xrf_rejected": bis_eval.xrf_rejected,
            "assayed_weight_g": str(quantize_gold(weight_g)),
            "article_count": article_count,
            "hallmarking_fee_inr": str(bis_eval.hallmarking_fee_inr),
            "assayed_at_iso": utc_now_iso(),
        },
        "bis_evaluation": bis_eval.model_dump(mode="json"),
    }


# ---------------------------------------------------------------------------
# 3. GSTN Form GST ITC-04 Export Adapter ([SANDBOX MOCK])
# ---------------------------------------------------------------------------


def generate_gstn_itc04_payload(
    shop: dict[str, Any],
    job_bags: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate schema-faithful Form GST ITC-04 JSON with Table 4 and Table 5A.

    Table 5A strictly includes only SETTLED or DOOT_VERIFIED job bags
    (excludes OPEN, AWAITING_VOICE_OTP, and PAUSED_ANOMALY bags).
    """
    turnover = to_decimal(shop.get("prev_fy_turnover_inr", Decimal("0")), "prev_fy_turnover_inr")
    if turnover <= GST_ITC04_TURNOVER_LIMIT_INR:
        filing_frequency = "ANNUAL (Turnover <= Rs 5 Cr)"
        due_date = "25 April"
    else:
        filing_frequency = "HALF_YEARLY (Turnover > Rs 5 Cr)"
        due_date = "25 October & 25 April"

    shop_gstin = str(shop.get("gstin") or "").strip().upper()
    default_state_code = (
        shop_gstin[:2] if len(shop_gstin) >= 2 and shop_gstin[:2].isdigit() else "22"
    )
    default_spot_rate = to_decimal(
        shop.get("spot_rate_per_g", _DEFAULT_GOLD_SPOT_RATE_INR), "spot_rate_per_g"
    )

    table_4: list[dict[str, Any]] = []
    table_5a: list[dict[str, Any]] = []

    for bag in job_bags:
        issued_gross = quantize_gold(to_decimal(bag["issued_gross_g"], "issued_gross_g"))
        issued_fine = quantize_gold(to_decimal(bag["issued_fine_g"], "issued_fine_g"))
        challan_no = bag.get("challan_number") or f"DC-{bag['job_bag_id']}"
        bag_spot_rate = to_decimal(
            bag.get("spot_rate_per_g", default_spot_rate), "spot_rate_per_g"
        )

        raw_karigar_gstin = str(
            bag.get("karigar_gstin") or bag.get("karigar_gst_status") or ""
        ).strip().upper()
        if raw_karigar_gstin and raw_karigar_gstin != "UNREGISTERED":
            karigar_gst_status = raw_karigar_gstin
        else:
            karigar_gst_status = "UNREGISTERED"

        karigar_state_code = str(
            bag.get("karigar_state_code")
            or (
                karigar_gst_status[:2]
                if karigar_gst_status != "UNREGISTERED" and karigar_gst_status[:2].isdigit()
                else default_state_code
            )
        )

        if bag.get("taxable_value_inr") is not None:
            issued_taxable_value = quantize_inr(
                to_decimal(bag["taxable_value_inr"], "taxable_value_inr")
            )
        else:
            issued_taxable_value = quantize_inr(issued_fine * bag_spot_rate)

        table_4.append(
            {
                "job_bag_id": bag["job_bag_id"],
                "challan_number": challan_no,
                "challan_date": str(bag["issued_at_iso"])[:10],
                "karigar_state_code": karigar_state_code,
                "karigar_gst_status": karigar_gst_status,
                "goods_type": "INPUTS_GOLD_BULLION",
                "hsn_code": "7108",
                "description": f"Gold job-work issue ({bag['category']})",
                "uqc": "GMS",
                "gross_quantity_g": str(issued_gross),
                "fine_gold_equivalent_g": str(issued_fine),
                "taxable_value_inr": str(issued_taxable_value),
                "challan_tax_status": "Nil tax (Rule 55 Delivery Challan)",
                "eway_bill_required": False,
            }
        )

        bag_status = str(bag.get("status", "")).strip().upper()
        if bag.get("returned_gross_g") is not None and bag_status in {"SETTLED", "DOOT_VERIFIED"}:
            ret_gross = quantize_gold(to_decimal(bag["returned_gross_g"], "returned_gross_g"))
            claimed_ghat = (
                str(to_decimal(bag["claimed_ghat_input"], "claimed_ghat_input"))
                if bag.get("claimed_ghat_input") is not None
                else "0"
            )
            if bag.get("taxable_value_inr") is not None:
                return_taxable_value = quantize_inr(
                    to_decimal(bag["taxable_value_inr"], "taxable_value_inr")
                )
            elif bag.get("finished_fine_g") is not None:
                finished_fine = to_decimal(bag["finished_fine_g"], "finished_fine_g")
                return_taxable_value = quantize_inr(finished_fine * bag_spot_rate)
            elif bag.get("returned_touch_pct") is not None:
                ret_touch = to_decimal(bag["returned_touch_pct"], "returned_touch_pct")
                return_taxable_value = quantize_inr(
                    ret_gross * (ret_touch / Decimal("100")) * bag_spot_rate
                )
            else:
                return_taxable_value = issued_taxable_value

            return_date = str(
                bag.get("settled_at_iso")
                or bag.get("returned_at_iso")
                or bag["issued_at_iso"]
            )[:10]

            table_5a.append(
                {
                    "job_bag_id": bag["job_bag_id"],
                    "original_challan_number": challan_no,
                    "original_challan_date": str(bag["issued_at_iso"])[:10],
                    "return_date": return_date,
                    "karigar_state_code": karigar_state_code,
                    "karigar_gst_status": karigar_gst_status,
                    "received_hsn_code": "7113",
                    "job_work_service_sac": "998892",
                    "uqc": "GMS",
                    "returned_gross_quantity_g": str(ret_gross),
                    "taxable_value_inr": str(return_taxable_value),
                    "nature_of_job_work": bag["category"],
                    "wastage_ghat_input": claimed_ghat,
                    "status": bag_status,
                }
            )

    return {
        "sandbox_badge": SANDBOX_MOCK_BADGE,
        "is_simulated": True,
        "provider": "GSTN Form GST ITC-04 Offline JSON Generator (Sandbox)",
        "form": "Form GST ITC-04",
        "statute": "CGST Act 2017 Section 143 & Rule 55",
        "gstin": shop_gstin or "UNREGISTERED",
        "legal_name": shop.get("shop_name", ""),
        "financial_year": "2026-27",
        "filing_frequency": filing_frequency,
        "due_date": due_date,
        "hsn_codes": ["7108", "7113"],
        "job_work_sac": "998892",
        "eway_bill_exempt": True,
        "table_4": table_4,
        "table_5A": table_5a,
        "summary": {
            "total_challans_sent_table_4": len(table_4),
            "total_returns_received_table_5A": len(table_5a),
        },
        "generated_at_iso": utc_now_iso(),
    }


# ---------------------------------------------------------------------------
# 4. TRACES Income-tax Act, 2025 Form No. 140 & Form No. 131 ([SANDBOX MOCK])
# ---------------------------------------------------------------------------


def generate_traces_form140_payload(
    shop: dict[str, Any],
    settlements: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate Income-tax Act, 2025 Form No. 140 quarterly TDS return & Form No. 131 summary.

    Statutory Guards:
      - Filters strictly to SETTLED records with a real `settled_at_iso`.
      - Never fabricates `settled_at_iso` or emits Form No. 131 for unsettled bags.
      - Dynamically derives Indian FY quarter(s) from `settled_at_iso`.
      - Includes 10-char deductor TAN and strips non-statutory codes such as 'PRIOR_FY_SETTLED'.
    """
    deductee_rows: list[dict[str, Any]] = []
    form_131_certificates: list[dict[str, Any]] = []
    observed_quarters: set[str] = set()
    total_taxable_paid = Decimal("0.00")
    total_tds_deducted = Decimal("0.00")

    for item in settlements:
        bag_status = str(item.get("status") or item.get("bag_status") or "").strip().upper()
        settled_at = item.get("settled_at_iso")
        if bag_status != "SETTLED" or not settled_at or not str(settled_at).strip():
            continue

        settled_at_str = str(settled_at).strip()
        row_quarter = _indian_fy_quarter(settled_at_str)
        observed_quarters.add(row_quarter)

        tds_base = quantize_inr(to_decimal(item.get("tds_base_inr", "0.00"), "tds_base_inr"))
        tds_amt = quantize_inr(to_decimal(item.get("tds_amount_inr", "0.00"), "tds_amount_inr"))
        tds_rate = to_decimal(item.get("tds_rate_pct", "0.00"), "tds_rate_pct")

        raw_tds_code = item.get("tds_code")
        if raw_tds_code in _STATUTORY_TDS_CODES:
            tds_code: str | None = str(raw_tds_code)
        elif tds_amt == Decimal("0.00"):
            tds_code = "BELOW_THRESHOLD_EXEMPT"
        else:
            tds_code = None

        karigar_pan = item.get("karigar_pan")
        pan_display = karigar_pan if karigar_pan else "PANNOTAVBL"

        total_taxable_paid = quantize_inr(total_taxable_paid + tds_base)
        total_tds_deducted = quantize_inr(total_tds_deducted + tds_amt)

        serial_no = len(deductee_rows) + 1
        row = {
            "serial_no": serial_no,
            "job_bag_id": item.get("job_bag_id"),
            "karigar_id": item.get("karigar_id"),
            "deductee_name": item.get("karigar_name", "Karigar"),
            "deductee_pan": pan_display,
            "section_code": "393(1) Table Sl. No. 6(i)",
            "tds_code": tds_code,
            "section_397_no_pan_applied": tds_code == "SECTION_397",
            "retroactive_crossing_trap": bool(item.get("retroactive_crossing_trap", False)),
            "tds_rate_pct": str(tds_rate),
            "tds_base_inr": str(tds_base),
            "tds_amount_inr": str(tds_amt),
            "majuri_bill_inr": str(
                quantize_inr(to_decimal(item.get("majuri_bill_inr", "0.00"), "majuri_bill_inr"))
            ),
            "net_cash_payable_inr": str(
                quantize_inr(to_decimal(item.get("net_cash_payable_inr", "0.00"), "net_cash_payable_inr"))
            ),
            "quarter": row_quarter,
            "settled_at_iso": settled_at_str,
        }
        deductee_rows.append(row)

        if tds_amt > Decimal("0.00"):
            form_131_certificates.append(
                {
                    "certificate_form": "Form No. 131",
                    "certificate_number": f"F131-2026-{serial_no:04d}",
                    "deductee_name": row["deductee_name"],
                    "deductee_pan": pan_display,
                    "tds_code": tds_code,
                    "tax_deducted_inr": str(tds_amt),
                    "quarter": row_quarter,
                    "tax_year": ITA_2025_TAX_YEAR,
                }
            )

    deductor_tan = str(shop.get("tan") or DEFAULT_SHOP_TAN).strip().upper()

    return {
        "sandbox_badge": SANDBOX_MOCK_BADGE,
        "is_simulated": True,
        "provider": "TRACES Income-tax Act, 2025 Quarterly Return Adapter (Sandbox)",
        "form": "Form No. 140",
        "certificate_form": "Form No. 131",
        "statute": ITA_2025_STATUTE_LABEL,
        "section_reference": "Section 393(1) Table Sl. No. 6(i)",
        "supported_tds_codes": ["1023", "1024", "SECTION_397"],
        "tax_year": ITA_2025_TAX_YEAR,
        "quarter": _summarize_fy_quarters(observed_quarters),
        "deductor": {
            "shop_id": shop.get("shop_id"),
            "shop_name": shop.get("shop_name"),
            "entity_type": shop.get("entity_type"),
            "gstin": shop.get("gstin"),
            "tan": deductor_tan,
        },
        "deductee_records": deductee_rows,
        "form_131_summary": {
            "certificate_count": len(form_131_certificates),
            "certificates": form_131_certificates,
        },
        "totals": {
            "record_count": len(deductee_rows),
            "total_tds_base_inr": str(total_taxable_paid),
            "total_tds_deducted_inr": str(total_tds_deducted),
        },
        "generated_at_iso": utc_now_iso(),
    }


# ---------------------------------------------------------------------------
# 5. RazorpayX Test Mode UPI Payout Adapter ([TEST MODE] + HITL Guardrail)
# ---------------------------------------------------------------------------


def initiate_razorpay_test_upi_payout(
    karigar_id: str,
    net_payable_inr: NumericInput,
    voice_otp_verified: bool,
    job_bag_id: str,
) -> dict[str, Any]:
    """Execute a simulated Razorpay Test Mode UPI payout strictly gated by Voice-OTP.

    HITL Governance Guardrail:
      - Raises PermissionError unconditionally unless `voice_otp_verified is True`.
      - Raises ValueError if `net_payable_inr < Decimal("0.00")`.
      - Returns a clean `ZERO_CASH_TDS_OFFSET` receipt when `net_payable_inr == Decimal("0.00")`.
    """
    if voice_otp_verified is not True:
        raise PermissionError(
            "HITL Governance Guardrail: Razorpay UPI payout refused because dual-party Voice-OTP is not verified."
        )

    payable = quantize_inr(to_decimal(net_payable_inr, "net_payable_inr"))
    if payable < Decimal("0.00"):
        raise ValueError("net_payable_inr cannot be negative for UPI payout.")

    if payable == Decimal("0.00"):
        return {
            "sandbox_badge": TEST_MODE_BADGE,
            "is_simulated": True,
            "provider": "RazorpayX Test Mode UPI Payout",
            "payout_id": f"pout_zero_{secrets.token_hex(6)}",
            "utr": "ZERO_CASH_TDS_OFFSET",
            "mode": "TDS_OFFSET_NO_UPI_TRANSFER",
            "currency": "INR",
            "karigar_id": karigar_id,
            "job_bag_id": job_bag_id,
            "net_payable_inr": "0.00",
            "voice_otp_verified": True,
            "status": "ZERO_CASH_TDS_OFFSET",
            "note": "Net cash payable is Rs 0.00 after TDS offset/clamp; no UPI transfer required.",
            "processed_at_iso": utc_now_iso(),
        }

    payout_id = f"pout_test_{secrets.token_hex(6)}"
    utr = f"TESTUTR{secrets.randbelow(900000000) + 100000000}"

    return {
        "sandbox_badge": TEST_MODE_BADGE,
        "is_simulated": True,
        "provider": "RazorpayX Test Mode UPI Payout",
        "payout_id": payout_id,
        "utr": utr,
        "mode": "UPI",
        "currency": "INR",
        "karigar_id": karigar_id,
        "job_bag_id": job_bag_id,
        "net_payable_inr": str(payable),
        "voice_otp_verified": True,
        "status": "PROCESSED_TEST_MODE",
        "processed_at_iso": utc_now_iso(),
    }


# ---------------------------------------------------------------------------
# 6. Simulated WhatsApp & 8kHz Plivo IVR Dispatcher
# ---------------------------------------------------------------------------


def dispatch_simulated_message(
    channel: str,
    recipient_masked: str,
    language: str,
    text: str,
    job_bag_id: str,
) -> dict[str, Any]:
    """Record a simulated WhatsApp receipt or 8kHz Plivo IVR voice script into the live inbox.

    Enforces a strict `< 250 chars` cap on all IVR voice scripts.
    """
    normalized_channel = (channel or "WHATSAPP").strip().upper()
    is_ivr = "IVR" in normalized_channel
    final_text = _truncate_without_midword_break(text, IVR_MAX_CHARS) if is_ivr else text.strip()

    record = {
        "sandbox_badge": SIMULATED_TELECOM_BADGE,
        "is_simulated": True,
        "message_id": f"SIMMSG-{secrets.token_hex(6).upper()}",
        "channel": normalized_channel,
        "recipient_masked": recipient_masked,
        "language": language,
        "text": final_text,
        "char_count": len(final_text),
        "ivr_cap_enforced": is_ivr,
        "job_bag_id": job_bag_id,
        "dispatched_at_iso": utc_now_iso(),
    }
    with _INBOX_LOCK:
        _SIMULATED_INBOX.append(record)
    return dict(record)