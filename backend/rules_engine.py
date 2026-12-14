"""Deterministic Pure-Python Decimal Bullion, Compliance & Unit Economics Engine.

ZERO LLM MATH GUARANTEE:
Every bullion weight, purity touch conversion, wastage (ghat) comparison,
Income-tax Act 2025 TDS computation, CGST Section 143 deemed-supply clock,
BIS HUID Nov 2026 check, and unit-economics calculation uses Python's
`decimal.Decimal` exclusively. Python `float` inputs are rejected explicitly.

Precision Standards:
- Bullion weights: 0.001 g (ROUND_HALF_UP)
- Indian Rupees (INR): 0.01 (ROUND_HALF_UP)
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Mapping

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Quantization & Locked Statutory Constants
# ---------------------------------------------------------------------------

GOLD_QUANT = Decimal("0.001")
INR_QUANT = Decimal("0.01")
PCT_QUANT = Decimal("0.01")

CARAT_TO_GRAMS = Decimal("0.200")
CONVENTION_999_DIVISOR = Decimal("0.999")
HUNDRED = Decimal("100")

# BIS AHC XRF rejection threshold: strictly > 5 ppt (equivalent to > 0.5 percentage points)
XRF_MAX_ALLOWED_DROP_PPT = Decimal("5")

# Income-tax Act, 2025 (Tax Year 2026-27) locked constants
ITA_2025_STATUTE_LABEL = "Income-tax Act, 2025 — Section 393(1) Table Sl. No. 6(i)"
ITA_2025_TAX_YEAR = "2026-27"
ITA_2025_PAYER_ELIGIBILITY_TURNOVER_INR = Decimal("10000000")  # Rs 1 Crore (Sec 402(11))
ITA_2025_SINGLE_BILL_THRESHOLD_INR = Decimal("30000")
ITA_2025_CUMULATIVE_FY_THRESHOLD_INR = Decimal("100000")
ITA_2025_CASH_DAILY_LIMIT_INR = Decimal("10000")  # Sec 36(4)
PAN_REGEX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")

# GST Job-Work (CGST Act 2017) locked constants
GST_GOLD_DEEMED_SUPPLY_RATE = Decimal("0.03")  # 3% GST on gold
GST_SECTION_50_ANNUAL_INTEREST_RATE = Decimal("0.18")  # 18% p.a.
GST_JOB_WORK_REGISTERED_RATE_PCT = Decimal("5.00")  # SAC 998892
GST_ITC04_TURNOVER_LIMIT_INR = Decimal("50000000")  # Rs 5 Cr annual threshold

# BIS HUID Nov 2026 locked constants
BIS_TURNOVER_THRESHOLD_INR = Decimal("4000000")  # Rs 40 Lakh
BIS_MIN_WEIGHT_G = Decimal("2.000")
BIS_MIN_HALLMARKING_FEE_INR = Decimal("200.00")
BIS_PER_ARTICLE_FEE_INR = Decimal("75.00")
BIS_SECTION_29_MIN_PENALTY_INR = Decimal("100000.00")
BIS_MANDATORY_DISTRICT_COUNT = 398

# Unit Economics locked constants (Reconciled Rs 9.50/bag & Rs 799/mo SaaS)
COST_SARVAM_STT_INR = Decimal("1.00")
COST_SARVAM_TTS_INR = Decimal("2.40")
COST_SARVAM_105B_INR = Decimal("0.30")
COST_SARVAM_DOC_AI_INR = Decimal("1.00")
COST_WHATSAPP_INR = Decimal("0.56")
COST_LYZR_VPC_INR = Decimal("4.00")
COST_IVR_BUFFER_INR = Decimal("0.24")
STANDARD_BAG_COST_INR = Decimal("9.50")

KARIGAR_SUBSCRIPTION_FEE_INR = Decimal("0.00")
JEWELLER_SUBSCRIPTION_FEE_INR = Decimal("799.00")
DOOT_COMMISSION_RATE_PCT = Decimal("35.00")
DOOT_COMMISSION_PER_SHOP_INR = Decimal("279.65")
STANDARD_MONTHLY_BAGS_PER_SHOP = 10
NET_PLATFORM_GM_PER_SHOP_INR = Decimal("424.35")
NET_PLATFORM_GM_PCT = Decimal("53.1")


# ---------------------------------------------------------------------------
# Enums & Reference Bands
# ---------------------------------------------------------------------------


class EntityType(str, Enum):
    INDIVIDUAL_HUF = "INDIVIDUAL_HUF"
    FIRM_LLP_COMPANY = "FIRM_LLP_COMPANY"


class PurityConvention(str, Enum):
    PURE_100 = "100.0"
    BULLION_999 = "999.0"


class GhatMethod(str, Enum):
    METHOD_A_PCT_FINE = "METHOD_A_PCT_FINE"
    METHOD_B_TOUCH_PTS = "METHOD_B_TOUCH_PTS"


class JewelleryCategory(str, Enum):
    REFINING_MELTING = "REFINING_MELTING"
    MACHINE_CHAINS = "MACHINE_CHAINS"
    PLAIN_BANGLES_CAST_RINGS = "PLAIN_BANGLES_CAST_RINGS"
    HANDCRAFTED_HOLLOW = "HANDCRAFTED_HOLLOW"
    ANTIQUE_FILIGREE_NAKSHI = "ANTIQUE_FILIGREE_NAKSHI"
    KUNDAN_POLKI_STUDDED = "KUNDAN_POLKI_STUDDED"


class BisArticleType(str, Enum):
    STANDARD_JEWELLERY = "STANDARD_JEWELLERY"
    KUNDAN_POLKI_JADAU = "KUNDAN_POLKI_JADAU"
    WIP = "WIP"


class GstClockStatus(str, Enum):
    COMPLIANT = "COMPLIANT"
    WARNING_DAY_300_ALERT = "WARNING_DAY_300_ALERT"
    CRITICAL_DAY_330_ALERT = "CRITICAL_DAY_330_ALERT"
    BREACHED_DEEMED_SUPPLY = "BREACHED_DEEMED_SUPPLY"


# Default B2B Ghat Reference Bands (min_pct, max_pct) — overridable per shop
DEFAULT_GHAT_BANDS: dict[JewelleryCategory, tuple[Decimal, Decimal]] = {
    JewelleryCategory.REFINING_MELTING: (Decimal("0.3"), Decimal("0.7")),
    JewelleryCategory.MACHINE_CHAINS: (Decimal("1.0"), Decimal("2.0")),
    JewelleryCategory.PLAIN_BANGLES_CAST_RINGS: (Decimal("2.0"), Decimal("4.0")),
    JewelleryCategory.HANDCRAFTED_HOLLOW: (Decimal("4.0"), Decimal("6.0")),
    JewelleryCategory.ANTIQUE_FILIGREE_NAKSHI: (Decimal("6.0"), Decimal("8.0")),
    JewelleryCategory.KUNDAN_POLKI_STUDDED: (Decimal("6.0"), Decimal("10.0")),
}


# ---------------------------------------------------------------------------
# Strict Decimal Helpers
# ---------------------------------------------------------------------------


NumericInput = Decimal | int | str


def to_decimal(value: NumericInput, field_name: str = "value") -> Decimal:
    """Strictly convert Decimal/int/str to Decimal while rejecting Python float."""
    if isinstance(value, float):
        raise TypeError(
            f"Float value rejected for '{field_name}'. Pass Decimal, int, or str to preserve exact precision."
        )
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError(f"Empty string is not a valid Decimal for '{field_name}'.")
        return Decimal(stripped)
    raise TypeError(f"Unsupported type {type(value).__name__} for '{field_name}'.")


def quantize_gold(value: Decimal) -> Decimal:
    """Round bullion weight to 0.001 g using ROUND_HALF_UP."""
    return value.quantize(GOLD_QUANT, rounding=ROUND_HALF_UP)


def quantize_inr(value: Decimal) -> Decimal:
    """Round INR monetary value to 0.01 (paise) using ROUND_HALF_UP."""
    return value.quantize(INR_QUANT, rounding=ROUND_HALF_UP)


def quantize_pct(value: Decimal) -> Decimal:
    """Round percentage figure to 0.01 using ROUND_HALF_UP."""
    return value.quantize(PCT_QUANT, rounding=ROUND_HALF_UP)


def _coerce_date(value: date | datetime | str) -> date:
    """Parse an ISO date/datetime string or date object into a `datetime.date`."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        if "T" in cleaned:
            return datetime.fromisoformat(cleaned.replace("Z", "+00:00")).date()
        return date.fromisoformat(cleaned)
    raise TypeError(f"Unsupported date input type: {type(value).__name__}")


def _resolve_category(category: JewelleryCategory | str) -> JewelleryCategory:
    """Normalize category string or enum into JewelleryCategory."""
    if isinstance(category, JewelleryCategory):
        return category
    return JewelleryCategory(category)


def _resolve_entity_type(entity_type: EntityType | str) -> EntityType:
    """Normalize entity_type string or enum into EntityType."""
    if isinstance(entity_type, EntityType):
        return entity_type
    return EntityType(entity_type)


# ---------------------------------------------------------------------------
# Pydantic Result Models
# ---------------------------------------------------------------------------


class GhatComparisonResult(BaseModel):
    """Side-by-side comparison of Method A (% of fine) vs Method B (touch pts)."""

    model_config = ConfigDict(frozen=True)

    net_g: Decimal
    touch_pct: Decimal
    ghat_value: Decimal
    spot_rate_per_g: Decimal
    method_a_fine_g: Decimal
    method_b_fine_g: Decimal
    diff_g: Decimal
    diff_inr: Decimal
    higher_cost_method: GhatMethod


class AnomalyFinding(BaseModel):
    """Individual anomaly trigger with deterministic reason code and severity."""

    model_config = ConfigDict(frozen=True)

    code: str
    severity: str
    message: str
    observed_value: Decimal
    threshold_value: Decimal


class AnomalyGuardrailResult(BaseModel):
    """Outcome of the mandatory anomaly pause guardrail check."""

    model_config = ConfigDict(frozen=True)

    status: str  # "CLEAR" | "PAUSED_ANOMALY"
    should_pause: bool
    escalate_to_doot: bool
    category: JewelleryCategory
    allowed_ghat_band: tuple[Decimal, Decimal]
    findings: list[AnomalyFinding] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)


class Ita2025TdsResult(BaseModel):
    """Complete deterministic Income-tax Act, 2025 Section 393(1) Table Sl. No. 6(i) evaluation."""

    model_config = ConfigDict(frozen=True)

    statute: str
    tax_year: str
    payer_eligibility_section: str
    payer_eligible_to_deduct: bool
    tds_applicable: bool
    retroactive_crossing_trap: bool
    tds_code: str | None
    tds_rate_pct: Decimal
    majuri_bill_inr: Decimal
    gold_in_kind_value_inr: Decimal
    excluded_ghat_value_inr: Decimal
    excluded_gst_inr: Decimal
    ghat_exclusion_precedent: str
    taxable_current_bill_inr: Decimal
    prior_fy_cumulative_inr: Decimal
    cumulative_fy_after_bill_inr: Decimal
    tds_base_inr: Decimal
    tds_amount_inr: Decimal
    tds_pct_of_current_bill: Decimal
    net_cash_payable_inr: Decimal
    upi_payout_inr: Decimal
    shortfall_recoverable_inr: Decimal = Decimal("0.00")
    quarterly_return_form: str
    tds_certificate_form: str
    section_35bi_disallowance_risk_inr: Decimal
    section_398_late_deduction_interest_mo_inr: Decimal
    section_398_late_deposit_interest_mo_inr: Decimal
    cash_payment_warning: bool
    cash_payment_section: str | None
    cash_disallowance_risk_inr: Decimal
    notes: list[str] = Field(default_factory=list)


class GstJobWorkResult(BaseModel):
    """Complete deterministic CGST Act 2017 Section 143 & Rule 55 job-work evaluation."""

    model_config = ConfigDict(frozen=True)

    challan_statute: str
    challan_copy_requirement: str
    challan_tax_status: str
    hsn_codes: list[str]
    eway_bill_exempt: bool
    eway_bill_note: str
    days_elapsed: int
    days_remaining: int
    clock_status: GstClockStatus
    fine_gold_g: Decimal
    gold_value_inr: Decimal
    deemed_supply_gst_inr: Decimal
    section_50_interest_inr: Decimal
    total_deemed_supply_liability_inr: Decimal
    karigar_gst_registered: bool
    job_work_labour_sac: str
    job_work_gst_rate_pct: Decimal
    job_work_gst_inr: Decimal
    rcm_applicable: bool
    rcm_note: str
    itc04_form: str
    itc04_tables: list[str]
    itc04_filing_frequency: str
    itc04_annual_due_date: str


class BisHuidResult(BaseModel):
    """BIS HUID Nov 2026 compliance evaluation."""

    model_config = ConfigDict(frozen=True)

    is_mandatory: bool
    exemption_reason: str | None
    covered_districts_count: int
    article_count: int
    hallmarking_fee_inr: Decimal
    xrf_drop_ppt: Decimal | None
    xrf_rejected: bool
    section_29_min_penalty_inr: Decimal
    section_29_max_penalty_inr: Decimal
    penalty_reference: str


class BagUnitEconomicsResult(BaseModel):
    """Per-bag and monthly shop SaaS unit economics breakdown."""

    model_config = ConfigDict(frozen=True)

    sarvam_stt_inr: Decimal
    sarvam_tts_inr: Decimal
    sarvam_105b_inr: Decimal
    sarvam_doc_ai_inr: Decimal
    whatsapp_inr: Decimal
    lyzr_vpc_inr: Decimal
    ivr_buffer_inr: Decimal
    total_cost_per_bag_inr: Decimal
    karigar_fee_inr: Decimal
    jeweller_subscription_inr: Decimal
    doot_commission_per_shop_inr: Decimal
    assumed_bags_per_month: int
    monthly_variable_ai_cost_inr: Decimal
    net_platform_gm_per_shop_inr: Decimal
    net_platform_gm_pct: Decimal


# ---------------------------------------------------------------------------
# A. Bullion & Wastage Math (0.001 g precision)
# ---------------------------------------------------------------------------


def calc_net_metal_weight(
    gross_g: NumericInput,
    stone_carats: NumericInput = Decimal("0"),
    laakh_wax_g: NumericInput = Decimal("0"),
) -> Decimal:
    """Calculate net metal weight after deducting stones (1 ct = 0.200 g) and laakh/wax/enamel.

    Formula:
        W_net = W_gross - (0.200 * W_stones_ct) - W_laakh_wax_enamel

    Raises ValueError if inputs are negative or resulting net weight is negative.
    """
    gross = to_decimal(gross_g, "gross_g")
    stones_ct = to_decimal(stone_carats, "stone_carats")
    laakh_wax = to_decimal(laakh_wax_g, "laakh_wax_g")

    if gross < 0:
        raise ValueError("gross_g cannot be negative.")
    if stones_ct < 0:
        raise ValueError("stone_carats cannot be negative.")
    if laakh_wax < 0:
        raise ValueError("laakh_wax_g cannot be negative.")

    stone_weight_g = CARAT_TO_GRAMS * stones_ct
    net_weight = gross - stone_weight_g - laakh_wax
    if net_weight < 0:
        raise ValueError(
            f"Net metal weight cannot be negative (gross={gross}g, stones={stone_weight_g}g, laakh_wax={laakh_wax}g)."
        )
    return quantize_gold(net_weight)


def calc_fine_gold_weight(
    net_g: NumericInput,
    touch_pct: NumericInput,
    convention: PurityConvention | str = PurityConvention.PURE_100,
) -> Decimal:
    """Compute fine gold equivalent under 100.0% pure or 999.0 bullion settlement convention.

    Standard (100.0):
        F = W_net * (touch_pct / 100)
    999.0 Bullion Convention:
        F_999 = F_100 / 0.999
    """
    net = to_decimal(net_g, "net_g")
    touch = to_decimal(touch_pct, "touch_pct")
    conv = PurityConvention(convention) if not isinstance(convention, PurityConvention) else convention

    if net < 0:
        raise ValueError("net_g cannot be negative.")
    if touch < 0 or touch > HUNDRED:
        raise ValueError("touch_pct must be between 0 and 100.")

    fine_100 = net * (touch / HUNDRED)
    if conv == PurityConvention.BULLION_999:
        fine_999 = fine_100 / CONVENTION_999_DIVISOR
        return quantize_gold(fine_999)
    return quantize_gold(fine_100)


def _calc_ghat_raw(
    net: Decimal,
    touch: Decimal,
    ghat_val: Decimal,
    method: GhatMethod,
) -> Decimal:
    """Return unrounded fine gold wastage for exact intermediate comparisons."""
    if method == GhatMethod.METHOD_A_PCT_FINE:
        return net * (ghat_val / HUNDRED) * (touch / HUNDRED)
    if method == GhatMethod.METHOD_B_TOUCH_PTS:
        return net * (ghat_val / HUNDRED)
    raise ValueError(f"Unsupported ghat method: {method}")


def calc_ghat_fine_gold(
    net_g: NumericInput,
    touch_pct: NumericInput,
    ghat_value: NumericInput,
    method: GhatMethod | str = GhatMethod.METHOD_A_PCT_FINE,
) -> Decimal:
    """Compute fine gold wastage (ghat) under Method A (% of fine) or Method B (touch points).

    - METHOD_A_PCT_FINE: F_ghat = W_net * (ghat_pct / 100) * (touch_pct / 100)
    - METHOD_B_TOUCH_PTS: F_ghat = W_net * (touch_pts / 100)
    """
    net = to_decimal(net_g, "net_g")
    touch = to_decimal(touch_pct, "touch_pct")
    ghat_val = to_decimal(ghat_value, "ghat_value")
    resolved_method = GhatMethod(method) if not isinstance(method, GhatMethod) else method

    if net < 0:
        raise ValueError("net_g cannot be negative.")
    if touch < 0 or touch > HUNDRED:
        raise ValueError("touch_pct must be between 0 and 100.")
    if ghat_val < 0:
        raise ValueError("ghat_value cannot be negative.")

    return quantize_gold(_calc_ghat_raw(net, touch, ghat_val, resolved_method))


def compare_ghat_methods(
    net_g: NumericInput,
    touch_pct: NumericInput,
    ghat_value: NumericInput,
    spot_rate_per_g: NumericInput = Decimal("12600"),
) -> GhatComparisonResult:
    """Compare Method A (% of fine) vs Method B (touch pts) and quantify exact INR discrepancy.

    Note: `diff_inr` is computed from the exact unrounded weight difference multiplied
    by `spot_rate_per_g` and quantized once to 0.01 INR so no intermediate rounding drift occurs.
    """
    net = to_decimal(net_g, "net_g")
    touch = to_decimal(touch_pct, "touch_pct")
    ghat_val = to_decimal(ghat_value, "ghat_value")
    spot_rate = to_decimal(spot_rate_per_g, "spot_rate_per_g")

    if net < 0 or ghat_val < 0 or spot_rate < 0:
        raise ValueError("net_g, ghat_value, and spot_rate_per_g must be non-negative.")
    if touch < 0 or touch > HUNDRED:
        raise ValueError("touch_pct must be between 0 and 100.")

    raw_a = _calc_ghat_raw(net, touch, ghat_val, GhatMethod.METHOD_A_PCT_FINE)
    raw_b = _calc_ghat_raw(net, touch, ghat_val, GhatMethod.METHOD_B_TOUCH_PTS)
    raw_diff = abs(raw_b - raw_a)

    method_a_q = quantize_gold(raw_a)
    method_b_q = quantize_gold(raw_b)
    diff_g_q = quantize_gold(raw_diff)
    diff_inr_q = quantize_inr(raw_diff * spot_rate)

    higher = (
        GhatMethod.METHOD_B_TOUCH_PTS if raw_b >= raw_a else GhatMethod.METHOD_A_PCT_FINE
    )
    return GhatComparisonResult(
        net_g=quantize_gold(net),
        touch_pct=quantize_pct(touch),
        ghat_value=quantize_pct(ghat_val),
        spot_rate_per_g=quantize_inr(spot_rate),
        method_a_fine_g=method_a_q,
        method_b_fine_g=method_b_q,
        diff_g=diff_g_q,
        diff_inr=diff_inr_q,
        higher_cost_method=higher,
    )


def calc_karigar_metal_balance(
    total_issued_fine_g: NumericInput,
    finished_fine_g: NumericInput,
    scrap_fine_g: NumericInput,
    allowed_ghat_fine_g: NumericInput,
) -> Decimal:
    """Compute fine gold metal balance between jeweller and karigar.

    Formula:
        Balance = total_issued_fine_g - (finished_fine_g + scrap_fine_g + allowed_ghat_fine_g)

    Sign convention:
        Positive (> 0) -> Karigar holds/owes fine gold to the jeweller.
        Negative (< 0) -> Jeweller owes fine gold credit to the karigar.
    """
    issued = to_decimal(total_issued_fine_g, "total_issued_fine_g")
    finished = to_decimal(finished_fine_g, "finished_fine_g")
    scrap = to_decimal(scrap_fine_g, "scrap_fine_g")
    ghat = to_decimal(allowed_ghat_fine_g, "allowed_ghat_fine_g")

    if issued < 0 or finished < 0 or scrap < 0 or ghat < 0:
        raise ValueError("Fine gold ledger components cannot be negative.")

    balance = issued - (finished + scrap + ghat)
    return quantize_gold(balance)


def get_ghat_band(
    category: JewelleryCategory | str,
    custom_ghat_bands: Mapping[str, tuple[NumericInput, NumericInput] | list[NumericInput]] | None = None,
) -> tuple[Decimal, Decimal]:
    """Resolve (min_pct, max_pct) B2B ghat reference band, honoring per-shop overrides."""
    cat_enum = _resolve_category(category)
    if custom_ghat_bands and cat_enum.value in custom_ghat_bands:
        raw_band = custom_ghat_bands[cat_enum.value]
        if len(raw_band) != 2:
            raise ValueError(f"Custom ghat band for {cat_enum.value} must have exactly 2 elements.")
        low = to_decimal(raw_band[0], "custom_ghat_low")
        high = to_decimal(raw_band[1], "custom_ghat_high")
        if low < 0 or high < low:
            raise ValueError(f"Invalid custom ghat band ({low}, {high}) for {cat_enum.value}.")
        return (low, high)
    return DEFAULT_GHAT_BANDS[cat_enum]


def evaluate_anomaly_guardrails(
    *,
    category: JewelleryCategory | str,
    claimed_ghat_pct: NumericInput,
    expected_touch_ppt: NumericInput | None = None,
    measured_xrf_ppt: NumericInput | None = None,
    custom_ghat_bands: Mapping[str, tuple[NumericInput, NumericInput] | list[NumericInput]] | None = None,
    flag_below_min_ghat: bool = False,
) -> AnomalyGuardrailResult:
    """Evaluate mandatory anomaly pause guardrails and JanAI Doot escalation triggers.

    Triggers PAUSED_ANOMALY if:
      1. claimed_ghat_pct < 0 (invalid negative wastage) OR claimed_ghat_pct > category upper bound
         (and optionally < category lower bound when `flag_below_min_ghat=True`), OR
      2. XRF purity drops strictly more than 5 ppt (`expected_touch_ppt - measured_xrf_ppt > 5`,
         i.e. > 0.5 percentage points, BIS AHC rejection threshold).
    """
    cat_enum = _resolve_category(category)
    min_band, max_band = get_ghat_band(cat_enum, custom_ghat_bands=custom_ghat_bands)
    claimed_ghat = to_decimal(claimed_ghat_pct, "claimed_ghat_pct")

    findings: list[AnomalyFinding] = []

    if claimed_ghat < 0:
        findings.append(
            AnomalyFinding(
                code="GHAT_NEGATIVE_INVALID",
                severity="CRITICAL",
                message=f"Claimed ghat ({claimed_ghat}%) cannot be negative.",
                observed_value=claimed_ghat,
                threshold_value=Decimal("0"),
            )
        )
    elif claimed_ghat > max_band:
        findings.append(
            AnomalyFinding(
                code="GHAT_BAND_UPPER_BREACH",
                severity="HIGH",
                message=(
                    f"Claimed ghat {claimed_ghat}% exceeds {cat_enum.value} upper B2B band ({max_band}%)."
                ),
                observed_value=claimed_ghat,
                threshold_value=max_band,
            )
        )
    elif flag_below_min_ghat and claimed_ghat < min_band:
        findings.append(
            AnomalyFinding(
                code="GHAT_BAND_LOWER_ANOMALY",
                severity="MEDIUM",
                message=(
                    f"Claimed ghat {claimed_ghat}% is below {cat_enum.value} lower B2B band ({min_band}%)."
                ),
                observed_value=claimed_ghat,
                threshold_value=min_band,
            )
        )

    if expected_touch_ppt is not None and measured_xrf_ppt is not None:
        exp_ppt = to_decimal(expected_touch_ppt, "expected_touch_ppt")
        meas_ppt = to_decimal(measured_xrf_ppt, "measured_xrf_ppt")
        if exp_ppt < 0 or exp_ppt > Decimal("1000") or meas_ppt < 0 or meas_ppt > Decimal("1000"):
            raise ValueError("Touch values in ppt must be between 0 and 1000.")
        xrf_drop_ppt = exp_ppt - meas_ppt
        if xrf_drop_ppt > XRF_MAX_ALLOWED_DROP_PPT:
            findings.append(
                AnomalyFinding(
                    code="XRF_PURITY_DROP_EXCEEDS_5_PPT",
                    severity="CRITICAL",
                    message=(
                        f"XRF purity drop of {xrf_drop_ppt} ppt (expected {exp_ppt} ppt, measured {meas_ppt} ppt) "
                        f"exceeds BIS AHC 5 ppt tolerance."
                    ),
                    observed_value=xrf_drop_ppt,
                    threshold_value=XRF_MAX_ALLOWED_DROP_PPT,
                )
            )

    should_pause = len(findings) > 0
    return AnomalyGuardrailResult(
        status="PAUSED_ANOMALY" if should_pause else "CLEAR",
        should_pause=should_pause,
        escalate_to_doot=should_pause,
        category=cat_enum,
        allowed_ghat_band=(min_band, max_band),
        findings=findings,
        reason_codes=[f.code for f in findings],
    )


# ---------------------------------------------------------------------------
# B. Verified 2026 Income-tax Act, 2025 Watchdog
# ---------------------------------------------------------------------------


def is_valid_pan(pan: str | None) -> bool:
    """Validate 10-character Indian Permanent Account Number (PAN) format."""
    if not pan:
        return False
    return bool(PAN_REGEX.match(pan.strip().upper()))


def evaluate_ita_2025_tds(
    *,
    payer_entity_type: EntityType | str,
    payer_prev_fy_turnover_inr: NumericInput,
    karigar_entity_type: EntityType | str,
    karigar_pan: str | None,
    majuri_bill_inr: NumericInput,
    prior_fy_cumulative_inr: NumericInput = Decimal("0"),
    prior_tds_deducted_inr: NumericInput = Decimal("0"),
    gold_in_kind_g: NumericInput = Decimal("0"),
    spot_rate_per_g: NumericInput = Decimal("12600"),
    ghat_gold_value_inr: NumericInput = Decimal("0"),
    itemized_gst_inr: NumericInput = Decimal("0"),
    cash_payment_today_inr: NumericInput = Decimal("0"),
) -> Ita2025TdsResult:
    """Evaluate TDS liability under Income-tax Act, 2025 — Section 393(1) Table Sl. No. 6(i).

    Key statutory rules enforced:
    1. Payer Eligibility (Section 402(11)): FIRM_LLP_COMPANY always deducts;
       INDIVIDUAL_HUF deducts strictly if previous FY turnover > Rs 1,00,00,000.
    2. Taxable Base: Excludes physical gold wastage (ghat, per P.R. Gold and Silver Craft)
       and itemized GST; INCLUDES gold-in-kind majuri valued at spot rate.
    3. Thresholds & Retroactive Crossing Trap:
       Triggered when current taxable bill > Rs 30,000 OR cumulative FY > Rs 1,00,000.
       If crossing Rs 1,00,000 for the first time in the FY with Rs 0 prior TDS deducted,
       TDS is computed retroactively on the ENTIRE cumulative FY sum.
    4. Negative Net Payout Clamp:
       Whenever TDS exceeds `majuri_bill_inr`, `net_cash_payable_inr` and `upi_payout_inr`
       are clamped to Rs 0.00 and `shortfall_recoverable_inr` captures `abs(majuri - tds)`.
    5. Rates & Codes:
       - No / invalid PAN: 20% (Section 397)
       - Valid PAN + INDIVIDUAL_HUF: 1% (Code 1023)
       - Valid PAN + FIRM_LLP_COMPANY: 2% (Code 1024)
    6. Daily Cash Disallowance Flag: Section 36(4) if cash_payment_today_inr > Rs 10,000.
    """
    payer_type = _resolve_entity_type(payer_entity_type)
    karigar_type = _resolve_entity_type(karigar_entity_type)

    turnover = to_decimal(payer_prev_fy_turnover_inr, "payer_prev_fy_turnover_inr")
    majuri = to_decimal(majuri_bill_inr, "majuri_bill_inr")
    prior_cum = to_decimal(prior_fy_cumulative_inr, "prior_fy_cumulative_inr")
    prior_tds = to_decimal(prior_tds_deducted_inr, "prior_tds_deducted_inr")
    gold_kind_g = to_decimal(gold_in_kind_g, "gold_in_kind_g")
    spot_rate = to_decimal(spot_rate_per_g, "spot_rate_per_g")
    ghat_val = to_decimal(ghat_gold_value_inr, "ghat_gold_value_inr")
    gst_val = to_decimal(itemized_gst_inr, "itemized_gst_inr")
    cash_today = to_decimal(cash_payment_today_inr, "cash_payment_today_inr")

    for name, val in (
        ("payer_prev_fy_turnover_inr", turnover),
        ("majuri_bill_inr", majuri),
        ("prior_fy_cumulative_inr", prior_cum),
        ("prior_tds_deducted_inr", prior_tds),
        ("gold_in_kind_g", gold_kind_g),
        ("spot_rate_per_g", spot_rate),
        ("ghat_gold_value_inr", ghat_val),
        ("itemized_gst_inr", gst_val),
        ("cash_payment_today_inr", cash_today),
    ):
        if val < 0:
            raise ValueError(f"{name} cannot be negative.")

    notes: list[str] = []

    # Step 1: Taxable base calculation (exclude ghat & GST, include gold-in-kind majuri)
    majuri_q = quantize_inr(majuri)
    gold_in_kind_val = quantize_inr(gold_kind_g * spot_rate)
    taxable_current_bill = quantize_inr(majuri + gold_in_kind_val)
    excluded_ghat = quantize_inr(ghat_val)
    excluded_gst = quantize_inr(gst_val)
    cumulative_after_bill = quantize_inr(prior_cum + taxable_current_bill)

    if excluded_ghat > 0:
        notes.append(
            "Excluded genuine physical gold wastage (ghat) from TDS base per P.R. Gold and Silver Craft precedent."
        )
    if excluded_gst > 0:
        notes.append("Excluded itemized GST component from TDS taxable base.")
    if gold_in_kind_val > 0:
        notes.append(
            f"Included gold-in-kind majuri ({quantize_gold(gold_kind_g)} g @ Rs {quantize_inr(spot_rate)}/g = Rs {gold_in_kind_val}) in TDS taxable base."
        )

    # Step 2: Section 36(4) daily cash payment disallowance warning (independent of TDS)
    cash_warning = cash_today > ITA_2025_CASH_DAILY_LIMIT_INR
    cash_section = "Section 36(4)" if cash_warning else None
    cash_disallowance_risk = quantize_inr(cash_today) if cash_warning else Decimal("0.00")
    if cash_warning:
        notes.append(
            f"Section 36(4) alert: Daily cash payment Rs {quantize_inr(cash_today)} exceeds Rs 10,000 limit; full cash outlay risks disallowance."
        )

    # Step 3: Payer eligibility check under Section 402(11)
    if payer_type == EntityType.FIRM_LLP_COMPANY:
        payer_eligible = True
    else:
        payer_eligible = turnover > ITA_2025_PAYER_ELIGIBILITY_TURNOVER_INR

    if not payer_eligible:
        notes.append(
            "Payer is Individual/HUF with previous FY turnover <= Rs 1 Cr; exempt from TDS deduction under Section 402(11)."
        )
        return Ita2025TdsResult(
            statute=ITA_2025_STATUTE_LABEL,
            tax_year=ITA_2025_TAX_YEAR,
            payer_eligibility_section="Section 402(11)",
            payer_eligible_to_deduct=False,
            tds_applicable=False,
            retroactive_crossing_trap=False,
            tds_code=None,
            tds_rate_pct=Decimal("0.00"),
            majuri_bill_inr=majuri_q,
            gold_in_kind_value_inr=gold_in_kind_val,
            excluded_ghat_value_inr=excluded_ghat,
            excluded_gst_inr=excluded_gst,
            ghat_exclusion_precedent="P.R. Gold and Silver Craft",
            taxable_current_bill_inr=taxable_current_bill,
            prior_fy_cumulative_inr=quantize_inr(prior_cum),
            cumulative_fy_after_bill_inr=cumulative_after_bill,
            tds_base_inr=Decimal("0.00"),
            tds_amount_inr=Decimal("0.00"),
            tds_pct_of_current_bill=Decimal("0.00"),
            net_cash_payable_inr=majuri_q,
            upi_payout_inr=majuri_q,
            shortfall_recoverable_inr=Decimal("0.00"),
            quarterly_return_form="Form No. 140",
            tds_certificate_form="Form No. 131",
            section_35bi_disallowance_risk_inr=Decimal("0.00"),
            section_398_late_deduction_interest_mo_inr=Decimal("0.00"),
            section_398_late_deposit_interest_mo_inr=Decimal("0.00"),
            cash_payment_warning=cash_warning,
            cash_payment_section=cash_section,
            cash_disallowance_risk_inr=cash_disallowance_risk,
            notes=notes,
        )

    # Step 4: Threshold & retroactive crossing trap evaluation
    single_bill_triggered = taxable_current_bill > ITA_2025_SINGLE_BILL_THRESHOLD_INR
    cumulative_triggered = cumulative_after_bill > ITA_2025_CUMULATIVE_FY_THRESHOLD_INR
    tds_applicable = single_bill_triggered or cumulative_triggered

    retroactive_trap = (
        prior_cum > Decimal("0")
        and prior_cum <= ITA_2025_CUMULATIVE_FY_THRESHOLD_INR
        and cumulative_after_bill > ITA_2025_CUMULATIVE_FY_THRESHOLD_INR
        and prior_tds == Decimal("0")
    )

    if not tds_applicable:
        notes.append(
            "Current bill <= Rs 30,000 and cumulative FY majuri <= Rs 1,00,000; no TDS triggered."
        )
        return Ita2025TdsResult(
            statute=ITA_2025_STATUTE_LABEL,
            tax_year=ITA_2025_TAX_YEAR,
            payer_eligibility_section="Section 402(11)",
            payer_eligible_to_deduct=True,
            tds_applicable=False,
            retroactive_crossing_trap=False,
            tds_code=None,
            tds_rate_pct=Decimal("0.00"),
            majuri_bill_inr=majuri_q,
            gold_in_kind_value_inr=gold_in_kind_val,
            excluded_ghat_value_inr=excluded_ghat,
            excluded_gst_inr=excluded_gst,
            ghat_exclusion_precedent="P.R. Gold and Silver Craft",
            taxable_current_bill_inr=taxable_current_bill,
            prior_fy_cumulative_inr=quantize_inr(prior_cum),
            cumulative_fy_after_bill_inr=cumulative_after_bill,
            tds_base_inr=Decimal("0.00"),
            tds_amount_inr=Decimal("0.00"),
            tds_pct_of_current_bill=Decimal("0.00"),
            net_cash_payable_inr=majuri_q,
            upi_payout_inr=majuri_q,
            shortfall_recoverable_inr=Decimal("0.00"),
            quarterly_return_form="Form No. 140",
            tds_certificate_form="Form No. 131",
            section_35bi_disallowance_risk_inr=Decimal("0.00"),
            section_398_late_deduction_interest_mo_inr=Decimal("0.00"),
            section_398_late_deposit_interest_mo_inr=Decimal("0.00"),
            cash_payment_warning=cash_warning,
            cash_payment_section=cash_section,
            cash_disallowance_risk_inr=cash_disallowance_risk,
            notes=notes,
        )

    # Step 5: Rate & Statutory Code selection
    if not is_valid_pan(karigar_pan):
        tds_rate_pct = Decimal("20.00")
        tds_code = "SECTION_397"
        notes.append("No valid PAN on file: mandatory 20% TDS under Section 397.")
    elif karigar_type == EntityType.INDIVIDUAL_HUF:
        tds_rate_pct = Decimal("1.00")
        tds_code = "1023"
    else:
        tds_rate_pct = Decimal("2.00")
        tds_code = "1024"

    # Step 6: Compute TDS base, TDS amount, negative net payout clamp, and penalty risks
    tds_base = cumulative_after_bill if retroactive_trap else taxable_current_bill
    if retroactive_trap:
        notes.append(
            f"RETROACTIVE CROSSING TRAP: First-time breach of Rs 1,00,000 FY aggregate with Rs 0 prior TDS; "
            f"TDS applies to full cumulative Rs {tds_base}."
        )

    tds_amount = quantize_inr(tds_base * (tds_rate_pct / HUNDRED))
    if taxable_current_bill > Decimal("0"):
        tds_pct_of_bill = quantize_pct((tds_amount / taxable_current_bill) * HUNDRED)
    else:
        tds_pct_of_bill = Decimal("0.00")

    raw_net_cash = quantize_inr(majuri - tds_amount)
    if raw_net_cash < Decimal("0.00"):
        net_cash_payable = Decimal("0.00")
        upi_payout = Decimal("0.00")
        shortfall_recoverable = quantize_inr(abs(raw_net_cash))
        notes.append(
            f"TDS shortfall clamp applied: TDS Rs {tds_amount} exceeds current majuri bill Rs {majuri_q}; "
            f"net cash/UPI payout clamped to Rs 0.00 with Rs {shortfall_recoverable} recoverable shortfall."
        )
    else:
        net_cash_payable = raw_net_cash
        upi_payout = raw_net_cash
        shortfall_recoverable = Decimal("0.00")

    # Penalty / disallowance risk estimator if non-compliant
    disallowance_35bi = quantize_inr(tds_base * Decimal("0.30"))
    late_deduction_mo = quantize_inr(tds_amount * Decimal("0.01"))
    late_deposit_mo = quantize_inr(tds_amount * Decimal("0.015"))

    return Ita2025TdsResult(
        statute=ITA_2025_STATUTE_LABEL,
        tax_year=ITA_2025_TAX_YEAR,
        payer_eligibility_section="Section 402(11)",
        payer_eligible_to_deduct=True,
        tds_applicable=True,
        retroactive_crossing_trap=retroactive_trap,
        tds_code=tds_code,
        tds_rate_pct=tds_rate_pct,
        majuri_bill_inr=majuri_q,
        gold_in_kind_value_inr=gold_in_kind_val,
        excluded_ghat_value_inr=excluded_ghat,
        excluded_gst_inr=excluded_gst,
        ghat_exclusion_precedent="P.R. Gold and Silver Craft",
        taxable_current_bill_inr=taxable_current_bill,
        prior_fy_cumulative_inr=quantize_inr(prior_cum),
        cumulative_fy_after_bill_inr=cumulative_after_bill,
        tds_base_inr=tds_base,
        tds_amount_inr=tds_amount,
        tds_pct_of_current_bill=tds_pct_of_bill,
        net_cash_payable_inr=net_cash_payable,
        upi_payout_inr=upi_payout,
        shortfall_recoverable_inr=shortfall_recoverable,
        quarterly_return_form="Form No. 140",
        tds_certificate_form="Form No. 131",
        section_35bi_disallowance_risk_inr=disallowance_35bi,
        section_398_late_deduction_interest_mo_inr=late_deduction_mo,
        section_398_late_deposit_interest_mo_inr=late_deposit_mo,
        cash_payment_warning=cash_warning,
        cash_payment_section=cash_section,
        cash_disallowance_risk_inr=cash_disallowance_risk,
        notes=notes,
    )


# ---------------------------------------------------------------------------
# C. Verified 2026 GST Job-Work Watchdog
# ---------------------------------------------------------------------------


def evaluate_gst_job_work(
    *,
    issued_date: date | datetime | str,
    as_of_date: date | datetime | str,
    net_gold_g: NumericInput,
    touch_pct: NumericInput,
    spot_rate_per_g: NumericInput = Decimal("12600"),
    karigar_gst_registered: bool = False,
    majuri_bill_inr: NumericInput = Decimal("0"),
    shop_turnover_inr: NumericInput = Decimal("20000000"),
) -> GstJobWorkResult:
    """Evaluate CGST Act 2017 Section 143 1-year return clock, labour GST, and ITC-04 metadata.

    Clock thresholds:
      - days_elapsed >= 365: BREACHED_DEEMED_SUPPLY -> 3% GST on fine gold value +
        18% p.a. Section 50 interest from issue date (`days_elapsed / 365`).
      - 330 <= days_elapsed < 365: CRITICAL_DAY_330_ALERT
      - 300 <= days_elapsed < 330: WARNING_DAY_300_ALERT
      - < 300: COMPLIANT

    Job-work labour GST:
      - Registered karigar: 5% under SAC 998892
      - Unregistered karigar: 0% and explicitly rcm_applicable = False (NO Section 9(4) RCM)
    """
    issue_dt = _coerce_date(issued_date)
    eval_dt = _coerce_date(as_of_date)
    days_elapsed = (eval_dt - issue_dt).days
    if days_elapsed < 0:
        raise ValueError("as_of_date cannot be earlier than issued_date.")

    net_g = to_decimal(net_gold_g, "net_gold_g")
    touch = to_decimal(touch_pct, "touch_pct")
    spot_rate = to_decimal(spot_rate_per_g, "spot_rate_per_g")
    majuri = to_decimal(majuri_bill_inr, "majuri_bill_inr")
    turnover = to_decimal(shop_turnover_inr, "shop_turnover_inr")

    if net_g < 0 or spot_rate < 0 or majuri < 0 or turnover < 0:
        raise ValueError("Gold weight, spot rate, majuri, and turnover must be non-negative.")
    if touch < 0 or touch > HUNDRED:
        raise ValueError("touch_pct must be between 0 and 100.")

    fine_gold = calc_fine_gold_weight(net_g, touch, PurityConvention.PURE_100)
    raw_fine = net_g * (touch / HUNDRED)
    gold_value_inr = quantize_inr(raw_fine * spot_rate)

    if days_elapsed >= 365:
        clock_status = GstClockStatus.BREACHED_DEEMED_SUPPLY
        deemed_gst = quantize_inr(gold_value_inr * GST_GOLD_DEEMED_SUPPLY_RATE)
        # Exact Section 50 interest from issue date based on days_elapsed / 365
        sec50_interest = quantize_inr(
            deemed_gst * GST_SECTION_50_ANNUAL_INTEREST_RATE * (Decimal(days_elapsed) / Decimal("365"))
        )
        total_liability = quantize_inr(deemed_gst + sec50_interest)
    elif days_elapsed >= 330:
        clock_status = GstClockStatus.CRITICAL_DAY_330_ALERT
        deemed_gst = Decimal("0.00")
        sec50_interest = Decimal("0.00")
        total_liability = Decimal("0.00")
    elif days_elapsed >= 300:
        clock_status = GstClockStatus.WARNING_DAY_300_ALERT
        deemed_gst = Decimal("0.00")
        sec50_interest = Decimal("0.00")
        total_liability = Decimal("0.00")
    else:
        clock_status = GstClockStatus.COMPLIANT
        deemed_gst = Decimal("0.00")
        sec50_interest = Decimal("0.00")
        total_liability = Decimal("0.00")

    days_remaining = max(0, 365 - days_elapsed)

    # Job-work labour GST vs unregistered karigar (strictly NO Section 9(4) RCM)
    if karigar_gst_registered:
        labour_rate_pct = GST_JOB_WORK_REGISTERED_RATE_PCT
        labour_gst_inr = quantize_inr(majuri * (labour_rate_pct / HUNDRED))
        rcm_note = "Registered karigar charges 5% forward-charge GST under SAC 998892; RCM not applicable."
    else:
        labour_rate_pct = Decimal("0.00")
        labour_gst_inr = Decimal("0.00")
        rcm_note = "Unregistered karigar job-work labour attracts 0% GST; Section 9(4) RCM is NOT applicable."

    # Form GST ITC-04 filing schedule
    if turnover <= GST_ITC04_TURNOVER_LIMIT_INR:
        itc04_freq = "ANNUAL (Turnover <= Rs 5 Cr)"
        itc04_due = "25 April"
    else:
        itc04_freq = "HALF_YEARLY (Turnover > Rs 5 Cr)"
        itc04_due = "25 October & 25 April"

    return GstJobWorkResult(
        challan_statute="CGST Act 2017 Section 143 & Rule 55",
        challan_copy_requirement="Triplicate serially numbered",
        challan_tax_status="Nil tax",
        hsn_codes=["7108", "7113"],
        eway_bill_exempt=True,
        eway_bill_note="E-Way Bill exempt nationwide for gold & jewellery under Chapter 71 (Rule 138(14)).",
        days_elapsed=days_elapsed,
        days_remaining=days_remaining,
        clock_status=clock_status,
        fine_gold_g=fine_gold,
        gold_value_inr=gold_value_inr,
        deemed_supply_gst_inr=deemed_gst,
        section_50_interest_inr=sec50_interest,
        total_deemed_supply_liability_inr=total_liability,
        karigar_gst_registered=karigar_gst_registered,
        job_work_labour_sac="SAC 998892",
        job_work_gst_rate_pct=labour_rate_pct,
        job_work_gst_inr=labour_gst_inr,
        rcm_applicable=False,
        rcm_note=rcm_note,
        itc04_form="Form GST ITC-04",
        itc04_tables=["4", "5A"],
        itc04_filing_frequency=itc04_freq,
        itc04_annual_due_date=itc04_due,
    )


# ---------------------------------------------------------------------------
# D. BIS HUID Nov 2026 Checker
# ---------------------------------------------------------------------------


def evaluate_bis_huid(
    *,
    shop_turnover_inr: NumericInput,
    article_weight_g: NumericInput,
    article_count: int = 1,
    article_type: BisArticleType | str = BisArticleType.STANDARD_JEWELLERY,
    district_mandatory: bool = True,
    expected_touch_ppt: NumericInput | None = None,
    measured_xrf_ppt: NumericInput | None = None,
    article_value_inr: NumericInput = Decimal("0"),
) -> BisHuidResult:
    """Evaluate BIS HUID Nov 2026 mandatory hallmarking rules, fees, and XRF rejection.

    Mandatory across 398 notified districts when:
      - district_mandatory is True
      - shop_turnover_inr > Rs 40,00,000 (Rs 40L)
      - article_weight_g >= 2.000 g
      - article_type is NOT KUNDAN_POLKI_JADAU and NOT WIP

    Fee formula: max(Rs 200.00, article_count * Rs 75.00)
    XRF rejection: negative variance strictly > 5 ppt.
    Penalty reference: BIS Act Section 29 (Rs 1,00,000 min up to 5x article value).
    """
    turnover = to_decimal(shop_turnover_inr, "shop_turnover_inr")
    weight_g = to_decimal(article_weight_g, "article_weight_g")
    value_inr = to_decimal(article_value_inr, "article_value_inr")
    art_type = (
        article_type
        if isinstance(article_type, BisArticleType)
        else BisArticleType(article_type)
    )

    if turnover < 0 or weight_g < 0 or value_inr < 0:
        raise ValueError("turnover, article_weight_g, and article_value_inr must be non-negative.")
    if article_count < 0:
        raise ValueError("article_count cannot be negative.")

    exemption_reason: str | None = None
    if not district_mandatory:
        exemption_reason = "Shop district is outside the 398 BIS mandatory hallmarking districts."
    elif turnover <= BIS_TURNOVER_THRESHOLD_INR:
        exemption_reason = "Shop annual turnover <= Rs 40,00,000 exemption threshold."
    elif weight_g < BIS_MIN_WEIGHT_G:
        exemption_reason = "Article weight is below 2.000 g exemption threshold."
    elif art_type == BisArticleType.KUNDAN_POLKI_JADAU:
        exemption_reason = "Kundan / Polki / Jadau jewellery is exempt from BIS HUID."
    elif art_type == BisArticleType.WIP:
        exemption_reason = "Work-in-progress (WIP) karigar job-work articles are exempt until finished retail stage."

    is_mandatory = exemption_reason is None
    if is_mandatory and article_count > 0:
        computed_fee = quantize_inr(Decimal(article_count) * BIS_PER_ARTICLE_FEE_INR)
        fee = max(BIS_MIN_HALLMARKING_FEE_INR, computed_fee)
    else:
        fee = Decimal("0.00")

    xrf_drop: Decimal | None = None
    xrf_rejected = False
    if expected_touch_ppt is not None and measured_xrf_ppt is not None:
        exp_ppt = to_decimal(expected_touch_ppt, "expected_touch_ppt")
        meas_ppt = to_decimal(measured_xrf_ppt, "measured_xrf_ppt")
        if exp_ppt < 0 or exp_ppt > Decimal("1000") or meas_ppt < 0 or meas_ppt > Decimal("1000"):
            raise ValueError("Touch values in ppt must be between 0 and 1000.")
        xrf_drop = exp_ppt - meas_ppt
        xrf_rejected = xrf_drop > XRF_MAX_ALLOWED_DROP_PPT

    max_penalty = max(
        BIS_SECTION_29_MIN_PENALTY_INR,
        quantize_inr(value_inr * Decimal("5")),
    )

    return BisHuidResult(
        is_mandatory=is_mandatory,
        exemption_reason=exemption_reason,
        covered_districts_count=BIS_MANDATORY_DISTRICT_COUNT,
        article_count=article_count,
        hallmarking_fee_inr=fee,
        xrf_drop_ppt=xrf_drop,
        xrf_rejected=xrf_rejected,
        section_29_min_penalty_inr=BIS_SECTION_29_MIN_PENALTY_INR,
        section_29_max_penalty_inr=max_penalty,
        penalty_reference="BIS Act Section 29: Rs 1,00,000 minimum penalty up to 5x article value (or imprisonment up to 1 year).",
    )


# ---------------------------------------------------------------------------
# E. Reconciled Unit Economics Tracker
# ---------------------------------------------------------------------------


def calc_bag_unit_economics(
    *,
    bags_per_month: int = STANDARD_MONTHLY_BAGS_PER_SHOP,
    sarvam_stt_inr: NumericInput = COST_SARVAM_STT_INR,
    sarvam_tts_inr: NumericInput = COST_SARVAM_TTS_INR,
    sarvam_105b_inr: NumericInput = COST_SARVAM_105B_INR,
    sarvam_doc_ai_inr: NumericInput = COST_SARVAM_DOC_AI_INR,
    whatsapp_inr: NumericInput = COST_WHATSAPP_INR,
    lyzr_vpc_inr: NumericInput = COST_LYZR_VPC_INR,
    ivr_buffer_inr: NumericInput = COST_IVR_BUFFER_INR,
) -> BagUnitEconomicsResult:
    """Compute exact per-bag AI/telecom cost (Rs 9.50 standard) and monthly shop unit economics.

    Standard monthly SaaS reconciliation (10 bags/shop/mo):
      - Karigar fee: Rs 0.00
      - Jeweller subscription: Rs 799.00/mo
      - JanAI Doot share (35%): Rs 279.65/shop
      - Variable bag cost (10 x Rs 9.50): Rs 95.00/shop
      - Net Platform Gross Margin: Rs 424.35/shop (53.1%)
    """
    if bags_per_month < 0:
        raise ValueError("bags_per_month cannot be negative.")

    c_stt = quantize_inr(to_decimal(sarvam_stt_inr, "sarvam_stt_inr"))
    c_tts = quantize_inr(to_decimal(sarvam_tts_inr, "sarvam_tts_inr"))
    c_105b = quantize_inr(to_decimal(sarvam_105b_inr, "sarvam_105b_inr"))
    c_doc = quantize_inr(to_decimal(sarvam_doc_ai_inr, "sarvam_doc_ai_inr"))
    c_wa = quantize_inr(to_decimal(whatsapp_inr, "whatsapp_inr"))
    c_lyzr = quantize_inr(to_decimal(lyzr_vpc_inr, "lyzr_vpc_inr"))
    c_ivr = quantize_inr(to_decimal(ivr_buffer_inr, "ivr_buffer_inr"))

    for label, cost in (
        ("sarvam_stt_inr", c_stt),
        ("sarvam_tts_inr", c_tts),
        ("sarvam_105b_inr", c_105b),
        ("sarvam_doc_ai_inr", c_doc),
        ("whatsapp_inr", c_wa),
        ("lyzr_vpc_inr", c_lyzr),
        ("ivr_buffer_inr", c_ivr),
    ):
        if cost < 0:
            raise ValueError(f"{label} cannot be negative.")

    total_bag_cost = quantize_inr(c_stt + c_tts + c_105b + c_doc + c_wa + c_lyzr + c_ivr)
    monthly_var_cost = quantize_inr(total_bag_cost * Decimal(bags_per_month))
    doot_share = quantize_inr(JEWELLER_SUBSCRIPTION_FEE_INR * (DOOT_COMMISSION_RATE_PCT / HUNDRED))
    net_gm_inr = quantize_inr(JEWELLER_SUBSCRIPTION_FEE_INR - doot_share - monthly_var_cost)
    net_gm_pct = (
        (net_gm_inr / JEWELLER_SUBSCRIPTION_FEE_INR) * HUNDRED
    ).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

    return BagUnitEconomicsResult(
        sarvam_stt_inr=c_stt,
        sarvam_tts_inr=c_tts,
        sarvam_105b_inr=c_105b,
        sarvam_doc_ai_inr=c_doc,
        whatsapp_inr=c_wa,
        lyzr_vpc_inr=c_lyzr,
        ivr_buffer_inr=c_ivr,
        total_cost_per_bag_inr=total_bag_cost,
        karigar_fee_inr=KARIGAR_SUBSCRIPTION_FEE_INR,
        jeweller_subscription_inr=JEWELLER_SUBSCRIPTION_FEE_INR,
        doot_commission_per_shop_inr=doot_share,
        assumed_bags_per_month=bags_per_month,
        monthly_variable_ai_cost_inr=monthly_var_cost,
        net_platform_gm_per_shop_inr=net_gm_inr,
        net_platform_gm_pct=net_gm_pct,
    )