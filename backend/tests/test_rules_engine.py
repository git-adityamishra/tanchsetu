"""Comprehensive pytest suite for TanchSetu Step 1A Core Backend.

Covers:
1. Bullion math (stone carat & laakh/wax net weight, 100.0 vs 999.0 fine gold,
   dual ghat Method A vs B worked proof, karigar metal balance, float rejection).
2. Mandatory anomaly pause guardrails (ghat band breach & >5 ppt XRF purity drop).
3. Income-tax Act 2025 Section 393(1) Table Sl. No. 6(i) TDS engine (payer eligibility,
   Codes 1023/1024/Sec 397, retroactive Rs 1,00,000 crossing trap, ghat & GST exclusion,
   gold-in-kind inclusion, Sec 36(4) cash disallowance).
4. CGST Act 2017 Section 143 1-year clock (Day 200/300/330/365+), 5% SAC 998892 vs
   unregistered NO RCM, ITC-04 metadata.
5. BIS HUID Nov 2026 checker (fees, <2g & Kundan/WIP exemptions, >5 ppt XRF reject).
6. Unit economics reconciliation (Rs 9.50/bag, Rs 799/mo, Rs 279.65 Doot, Rs 424.35 GM).
7. DPDP Act 2023 & Rules 2025 Rule 3 notices, SHA-256 voice consent, 1-tap revoke,
   and Perception-layer PII redaction.
8. JanAI Doot 6-digit Case Token RBAC isolation, HMAC-SHA256 webhook resume, and ledger.
"""

from __future__ import annotations

import json
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from backend.database import (
    create_job_bag,
    create_karigar,
    create_shop,
    get_job_bag,
    init_db,
    insert_pramg_trace,
    list_doot_ledger_entries,
    list_pramg_traces,
)
from backend.doot_handoff import (
    InvalidCaseTokenError,
    InvalidWebhookSignatureError,
    create_doot_case_token,
    get_scoped_doot_view,
    sign_doot_webhook,
    verify_and_resume_doot_webhook,
)
from backend.dpdp_consent import (
    ConsentRequiredError,
    ConsentRevokedError,
    assert_processing_allowed,
    get_rule3_notice,
    record_voice_consent,
    redact_pii_for_perception,
    revoke_consent,
)
from backend.rules_engine import (
    BisArticleType,
    EntityType,
    GhatMethod,
    GstClockStatus,
    JewelleryCategory,
    PurityConvention,
    calc_bag_unit_economics,
    calc_fine_gold_weight,
    calc_ghat_fine_gold,
    calc_karigar_metal_balance,
    calc_net_metal_weight,
    compare_ghat_methods,
    evaluate_anomaly_guardrails,
    evaluate_bis_huid,
    evaluate_gst_job_work,
    evaluate_ita_2025_tds,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    """Provision an isolated SQLite database for each test."""
    path = tmp_path / "tanchsetu_test.db"
    init_db(path)
    return path


@pytest.fixture()
def seeded_db(db_path: Path) -> dict[str, str | Path]:
    """Seed one shop, one karigar, and two job bags for RBAC isolation testing."""
    create_shop(
        db_path,
        shop_id="SHOP-001",
        shop_name="Shree Mahalaxmi Jewellers",
        entity_type="FIRM_LLP_COMPANY",
        prev_fy_turnover_inr=Decimal("25000000.00"),
        gstin="22AAAAA0000A1Z5",
        private_vault_gold_g=Decimal("4850.250"),
        settlement_purity_convention="100.0",
        ghat_method="METHOD_A_PCT_FINE",
        default_language="hi",
        bis_hallmarking_district_mandatory=True,
    )
    create_karigar(
        db_path,
        karigar_id="KAR-001",
        name="Ramesh Verma",
        phone="+919876543210",
        pan="ABCDE1234F",
        entity_type="INDIVIDUAL_HUF",
        gst_registered=False,
        preferred_language="hi",
        cumulative_fy_majuri_inr=Decimal("80000.00"),
    )
    create_job_bag(
        db_path,
        job_bag_id="BAG-001",
        shop_id="SHOP-001",
        karigar_id="KAR-001",
        category=JewelleryCategory.PLAIN_BANGLES_CAST_RINGS.value,
        status="PAUSED_ANOMALY",
        issued_gross_g=Decimal("72.000"),
        issued_touch_pct=Decimal("91.60"),
        issued_fine_g=Decimal("65.952"),
        returned_gross_g=Decimal("71.800"),
        returned_touch_pct=Decimal("90.80"),
        claimed_ghat_input=Decimal("5.50"),
        xrf_touch_pct=Decimal("90.80"),
        challan_number="CH-2026-0001",
        idempotency_key=str(uuid.uuid4()),
        pause_reason="GHAT_BAND_UPPER_BREACH;XRF_PURITY_DROP_EXCEEDS_5_PPT",
    )
    create_job_bag(
        db_path,
        job_bag_id="BAG-002-SECRET",
        shop_id="SHOP-001",
        karigar_id="KAR-001",
        category=JewelleryCategory.ANTIQUE_FILIGREE_NAKSHI.value,
        status="OPEN",
        issued_gross_g=Decimal("150.000"),
        issued_touch_pct=Decimal("91.60"),
        issued_fine_g=Decimal("137.400"),
        challan_number="CH-2026-0002",
        idempotency_key=str(uuid.uuid4()),
    )
    return {
        "db_path": db_path,
        "shop_id": "SHOP-001",
        "karigar_id": "KAR-001",
        "job_bag_id": "BAG-001",
        "other_bag_id": "BAG-002-SECRET",
    }


# ---------------------------------------------------------------------------
# 1. Bullion & Wastage Math Tests
# ---------------------------------------------------------------------------


def test_net_metal_weight_with_stones_and_laakh() -> None:
    # 50.000 g gross - (0.200 * 12.5 ct = 2.500 g) - 1.350 g laakh = 46.150 g
    net = calc_net_metal_weight(
        gross_g=Decimal("50.000"),
        stone_carats=Decimal("12.5"),
        laakh_wax_g=Decimal("1.350"),
    )
    assert net == Decimal("46.150")


def test_net_metal_weight_rejects_negative_result_and_floats() -> None:
    with pytest.raises(ValueError, match="cannot be negative"):
        calc_net_metal_weight(
            gross_g=Decimal("5.000"),
            stone_carats=Decimal("20"),  # 4.000 g
            laakh_wax_g=Decimal("1.500"),
        )

    with pytest.raises(TypeError, match="Float value rejected"):
        calc_net_metal_weight(gross_g=50.0)  # type: ignore[arg-type]


def test_fine_gold_weight_100_vs_999_convention() -> None:
    # 100 g @ 91.6% touch -> 91.600 g pure 100%
    fine_100 = calc_fine_gold_weight(Decimal("100"), Decimal("91.6"), PurityConvention.PURE_100)
    assert fine_100 == Decimal("91.600")

    # 999.0 bullion equivalent: 91.6 / 0.999 = 91.691691... -> 91.692 g
    fine_999 = calc_fine_gold_weight(Decimal("100"), Decimal("91.6"), PurityConvention.BULLION_999)
    assert fine_999 == Decimal("91.692")


def test_dual_ghat_method_worked_proof_72g_22k() -> None:
    # Locked worked proof: 72 g @ 91.6% touch, value 3, spot Rs 12,600/g
    method_a = calc_ghat_fine_gold(
        Decimal("72"), Decimal("91.6"), Decimal("3"), GhatMethod.METHOD_A_PCT_FINE
    )
    method_b = calc_ghat_fine_gold(
        Decimal("72"), Decimal("91.6"), Decimal("3"), GhatMethod.METHOD_B_TOUCH_PTS
    )
    assert method_a == Decimal("1.979")  # 72 * 0.03 * 0.916 = 1.97856 -> 1.979
    assert method_b == Decimal("2.160")  # 72 * 0.03 = 2.160

    comp = compare_ghat_methods(
        net_g=Decimal("72"),
        touch_pct=Decimal("91.6"),
        ghat_value=Decimal("3"),
        spot_rate_per_g=Decimal("12600"),
    )
    assert comp.method_a_fine_g == Decimal("1.979")
    assert comp.method_b_fine_g == Decimal("2.160")
    assert comp.diff_g == Decimal("0.181")
    assert comp.diff_inr == Decimal("2286.14")
    assert comp.higher_cost_method == GhatMethod.METHOD_B_TOUCH_PTS


def test_karigar_metal_balance_positive_owed_and_negative_credit() -> None:
    # Karigar owes fine gold (positive)
    bal_pos = calc_karigar_metal_balance(
        total_issued_fine_g=Decimal("100.000"),
        finished_fine_g=Decimal("85.250"),
        scrap_fine_g=Decimal("10.000"),
        allowed_ghat_fine_g=Decimal("2.500"),
    )
    assert bal_pos == Decimal("2.250")

    # Jeweller owes fine gold credit to karigar (negative)
    bal_neg = calc_karigar_metal_balance(
        total_issued_fine_g=Decimal("100.000"),
        finished_fine_g=Decimal("95.000"),
        scrap_fine_g=Decimal("4.000"),
        allowed_ghat_fine_g=Decimal("2.500"),
    )
    assert bal_neg == Decimal("-1.500")


# ---------------------------------------------------------------------------
# 2. Anomaly Guardrail Tests
# ---------------------------------------------------------------------------


def test_anomaly_guardrail_clear_within_band_and_xrf_ok() -> None:
    res = evaluate_anomaly_guardrails(
        category=JewelleryCategory.PLAIN_BANGLES_CAST_RINGS,
        claimed_ghat_pct=Decimal("3.5"),
        expected_touch_ppt=Decimal("916"),
        measured_xrf_ppt=Decimal("911"),  # exactly 5 ppt drop is within tolerance (not > 5)
    )
    assert res.status == "CLEAR"
    assert res.should_pause is False
    assert res.escalate_to_doot is False
    assert res.findings == []


def test_anomaly_guardrail_triggers_on_ghat_breach_and_xrf_drop() -> None:
    res = evaluate_anomaly_guardrails(
        category=JewelleryCategory.MACHINE_CHAINS,  # band (1.0, 2.0)
        claimed_ghat_pct=Decimal("2.8"),
        expected_touch_ppt=Decimal("916"),
        measured_xrf_ppt=Decimal("910"),  # 6 ppt drop > 5 ppt threshold
    )
    assert res.status == "PAUSED_ANOMALY"
    assert res.should_pause is True
    assert res.escalate_to_doot is True
    assert "GHAT_BAND_UPPER_BREACH" in res.reason_codes
    assert "XRF_PURITY_DROP_EXCEEDS_5_PPT" in res.reason_codes


def test_anomaly_guardrail_honors_custom_shop_ghat_override() -> None:
    custom_bands = {"MACHINE_CHAINS": [Decimal("1.0"), Decimal("3.0")]}
    res = evaluate_anomaly_guardrails(
        category=JewelleryCategory.MACHINE_CHAINS,
        claimed_ghat_pct=Decimal("2.8"),
        custom_ghat_bands=custom_bands,
    )
    assert res.status == "CLEAR"
    assert res.allowed_ghat_band == (Decimal("1.0"), Decimal("3.0"))


# ---------------------------------------------------------------------------
# 3. Income-tax Act, 2025 TDS Watchdog Tests
# ---------------------------------------------------------------------------


def test_ita_2025_payer_eligibility_individual_under_1cr_exempt_vs_firm_deducts() -> None:
    exempt_res = evaluate_ita_2025_tds(
        payer_entity_type=EntityType.INDIVIDUAL_HUF,
        payer_prev_fy_turnover_inr=Decimal("9500000"),  # <= Rs 1 Cr
        karigar_entity_type=EntityType.INDIVIDUAL_HUF,
        karigar_pan="ABCDE1234F",
        majuri_bill_inr=Decimal("45000"),
    )
    assert exempt_res.statute == "Income-tax Act, 2025 — Section 393(1) Table Sl. No. 6(i)"
    assert "Sl. No. 4" not in exempt_res.statute
    assert exempt_res.payer_eligible_to_deduct is False
    assert exempt_res.tds_applicable is False
    assert exempt_res.tds_amount_inr == Decimal("0.00")

    firm_res = evaluate_ita_2025_tds(
        payer_entity_type=EntityType.FIRM_LLP_COMPANY,
        payer_prev_fy_turnover_inr=Decimal("2000000"),  # Firms always deduct regardless of turnover
        karigar_entity_type=EntityType.INDIVIDUAL_HUF,
        karigar_pan="ABCDE1234F",
        majuri_bill_inr=Decimal("45000"),
    )
    assert firm_res.payer_eligible_to_deduct is True
    assert firm_res.tds_applicable is True
    assert firm_res.tds_code == "1023"
    assert firm_res.tds_rate_pct == Decimal("1.00")
    assert firm_res.tds_amount_inr == Decimal("450.00")
    assert firm_res.quarterly_return_form == "Form No. 140"
    assert firm_res.tds_certificate_form == "Form No. 131"


def test_ita_2025_code_1024_firm_karigar_2pct() -> None:
    res = evaluate_ita_2025_tds(
        payer_entity_type=EntityType.INDIVIDUAL_HUF,
        payer_prev_fy_turnover_inr=Decimal("15000000"),  # > Rs 1 Cr
        karigar_entity_type=EntityType.FIRM_LLP_COMPANY,
        karigar_pan="AABCU9603R",
        majuri_bill_inr=Decimal("50000"),
    )
    assert res.tds_applicable is True
    assert res.tds_code == "1024"
    assert res.tds_rate_pct == Decimal("2.00")
    assert res.tds_amount_inr == Decimal("1000.00")
    assert res.section_35bi_disallowance_risk_inr == Decimal("15000.00")
    assert res.section_398_late_deduction_interest_mo_inr == Decimal("10.00")
    assert res.section_398_late_deposit_interest_mo_inr == Decimal("15.00")


def test_ita_2025_retroactive_1lakh_crossing_trap_without_pan() -> None:
    # Worked scenario: Rs 80,000 prior untaxed + Rs 25,000 Bill 4 without PAN
    # -> Rs 1,05,000 * 20% = Rs 21,000 TDS = 84.00% of Bill 4!
    res = evaluate_ita_2025_tds(
        payer_entity_type=EntityType.FIRM_LLP_COMPANY,
        payer_prev_fy_turnover_inr=Decimal("30000000"),
        karigar_entity_type=EntityType.INDIVIDUAL_HUF,
        karigar_pan=None,
        majuri_bill_inr=Decimal("25000"),
        prior_fy_cumulative_inr=Decimal("80000"),
        prior_tds_deducted_inr=Decimal("0"),
    )
    assert res.tds_applicable is True
    assert res.retroactive_crossing_trap is True
    assert res.tds_code == "SECTION_397"
    assert res.tds_rate_pct == Decimal("20.00")
    assert res.tds_base_inr == Decimal("105000.00")
    assert res.tds_amount_inr == Decimal("21000.00")
    assert res.tds_pct_of_current_bill == Decimal("84.00")
    assert res.net_cash_payable_inr == Decimal("4000.00")


def test_ita_2025_excludes_ghat_and_gst_includes_gold_in_kind_and_flags_cash() -> None:
    # Majuri cash bill Rs 20,000 + gold-in-kind 1.000 g @ Rs 12,600 = Rs 32,600 (> Rs 30,000!)
    # Ghat Rs 25,000 and GST Rs 1,000 must be excluded from TDS base.
    res = evaluate_ita_2025_tds(
        payer_entity_type=EntityType.FIRM_LLP_COMPANY,
        payer_prev_fy_turnover_inr=Decimal("20000000"),
        karigar_entity_type=EntityType.INDIVIDUAL_HUF,
        karigar_pan="ABCDE1234F",
        majuri_bill_inr=Decimal("20000"),
        gold_in_kind_g=Decimal("1.000"),
        spot_rate_per_g=Decimal("12600"),
        ghat_gold_value_inr=Decimal("25000"),
        itemized_gst_inr=Decimal("1000"),
        cash_payment_today_inr=Decimal("15000"),  # > Rs 10,000 -> Sec 36(4)
    )
    assert res.gold_in_kind_value_inr == Decimal("12600.00")
    assert res.excluded_ghat_value_inr == Decimal("25000.00")
    assert res.excluded_gst_inr == Decimal("1000.00")
    assert res.taxable_current_bill_inr == Decimal("32600.00")
    assert res.tds_applicable is True
    assert res.tds_amount_inr == Decimal("326.00")  # 1% of 32,600
    assert res.cash_payment_warning is True
    assert res.cash_payment_section == "Section 36(4)"
    assert res.cash_disallowance_risk_inr == Decimal("15000.00")


# ---------------------------------------------------------------------------
# 4. CGST Act 2017 Section 143 Job-Work Watchdog Tests
# ---------------------------------------------------------------------------


def test_gst_section_143_clock_day_200_300_330_and_365_deemed_supply() -> None:
    issue = date(2025, 1, 1)

    day_200 = evaluate_gst_job_work(
        issued_date=issue,
        as_of_date=date(2025, 7, 20),  # 200 days
        net_gold_g=Decimal("100"),
        touch_pct=Decimal("91.6"),
        spot_rate_per_g=Decimal("12600"),
    )
    assert day_200.days_elapsed == 200
    assert day_200.clock_status == GstClockStatus.COMPLIANT
    assert day_200.total_deemed_supply_liability_inr == Decimal("0.00")
    assert day_200.eway_bill_exempt is True
    assert day_200.hsn_codes == ["7108", "7113"]

    day_300 = evaluate_gst_job_work(
        issued_date=issue,
        as_of_date=date(2025, 10, 28),  # 300 days
        net_gold_g=Decimal("100"),
        touch_pct=Decimal("91.6"),
        spot_rate_per_g=Decimal("12600"),
    )
    assert day_300.days_elapsed == 300
    assert day_300.clock_status == GstClockStatus.WARNING_DAY_300_ALERT

    day_330 = evaluate_gst_job_work(
        issued_date=issue,
        as_of_date=date(2025, 11, 27),  # 330 days
        net_gold_g=Decimal("100"),
        touch_pct=Decimal("91.6"),
        spot_rate_per_g=Decimal("12600"),
    )
    assert day_330.days_elapsed == 330
    assert day_330.clock_status == GstClockStatus.CRITICAL_DAY_330_ALERT

    day_365 = evaluate_gst_job_work(
        issued_date=issue,
        as_of_date=date(2026, 1, 1),  # 365 days
        net_gold_g=Decimal("100"),
        touch_pct=Decimal("91.6"),
        spot_rate_per_g=Decimal("12600"),
    )
    assert day_365.days_elapsed == 365
    assert day_365.clock_status == GstClockStatus.BREACHED_DEEMED_SUPPLY
    assert day_365.gold_value_inr == Decimal("1154160.00")
    assert day_365.deemed_supply_gst_inr == Decimal("34624.80")
    assert day_365.section_50_interest_inr == Decimal("6232.46")
    assert day_365.total_deemed_supply_liability_inr == Decimal("40857.26")


def test_gst_labour_sac_998892_registered_vs_unregistered_no_rcm() -> None:
    reg = evaluate_gst_job_work(
        issued_date="2026-01-01",
        as_of_date="2026-02-01",
        net_gold_g=Decimal("50"),
        touch_pct=Decimal("91.6"),
        karigar_gst_registered=True,
        majuri_bill_inr=Decimal("10000"),
        shop_turnover_inr=Decimal("30000000"),
    )
    assert reg.job_work_labour_sac == "SAC 998892"
    assert reg.job_work_gst_rate_pct == Decimal("5.00")
    assert reg.job_work_gst_inr == Decimal("500.00")
    assert reg.rcm_applicable is False
    assert reg.itc04_form == "Form GST ITC-04"
    assert reg.itc04_tables == ["4", "5A"]
    assert reg.itc04_annual_due_date == "25 April"

    unreg = evaluate_gst_job_work(
        issued_date="2026-01-01",
        as_of_date="2026-02-01",
        net_gold_g=Decimal("50"),
        touch_pct=Decimal("91.6"),
        karigar_gst_registered=False,
        majuri_bill_inr=Decimal("10000"),
    )
    assert unreg.job_work_gst_rate_pct == Decimal("0.00")
    assert unreg.job_work_gst_inr == Decimal("0.00")
    assert unreg.rcm_applicable is False


# ---------------------------------------------------------------------------
# 5. BIS HUID Nov 2026 Checker Tests
# ---------------------------------------------------------------------------


def test_bis_huid_fee_min_200_vs_75_per_article_and_xrf_reject() -> None:
    two_articles = evaluate_bis_huid(
        shop_turnover_inr=Decimal("6000000"),
        article_weight_g=Decimal("12.500"),
        article_count=2,
        expected_touch_ppt=Decimal("916"),
        measured_xrf_ppt=Decimal("909"),  # 7 ppt drop -> rejected
        article_value_inr=Decimal("150000"),
    )
    assert two_articles.is_mandatory is True
    assert two_articles.hallmarking_fee_inr == Decimal("200.00")  # max(200, 150)
    assert two_articles.xrf_rejected is True
    assert two_articles.xrf_drop_ppt == Decimal("7")
    assert two_articles.section_29_min_penalty_inr == Decimal("100000.00")
    assert two_articles.section_29_max_penalty_inr == Decimal("750000.00")

    five_articles = evaluate_bis_huid(
        shop_turnover_inr=Decimal("6000000"),
        article_weight_g=Decimal("12.500"),
        article_count=5,
    )
    assert five_articles.hallmarking_fee_inr == Decimal("375.00")  # 5 * 75


def test_bis_huid_exemptions_under_2g_kundan_and_wip() -> None:
    light = evaluate_bis_huid(
        shop_turnover_inr=Decimal("8000000"),
        article_weight_g=Decimal("1.999"),
        article_count=3,
    )
    assert light.is_mandatory is False
    assert light.hallmarking_fee_inr == Decimal("0.00")

    kundan = evaluate_bis_huid(
        shop_turnover_inr=Decimal("8000000"),
        article_weight_g=Decimal("25.000"),
        article_type=BisArticleType.KUNDAN_POLKI_JADAU,
    )
    assert kundan.is_mandatory is False

    wip = evaluate_bis_huid(
        shop_turnover_inr=Decimal("8000000"),
        article_weight_g=Decimal("25.000"),
        article_type=BisArticleType.WIP,
    )
    assert wip.is_mandatory is False


# ---------------------------------------------------------------------------
# 6. Unit Economics Tests
# ---------------------------------------------------------------------------


def test_unit_economics_reconciliation() -> None:
    econ = calc_bag_unit_economics()
    assert econ.total_cost_per_bag_inr == Decimal("9.50")
    assert econ.karigar_fee_inr == Decimal("0.00")
    assert econ.jeweller_subscription_inr == Decimal("799.00")
    assert econ.doot_commission_per_shop_inr == Decimal("279.65")
    assert econ.monthly_variable_ai_cost_inr == Decimal("95.00")
    assert econ.net_platform_gm_per_shop_inr == Decimal("424.35")
    assert econ.net_platform_gm_pct == Decimal("53.1")


# ---------------------------------------------------------------------------
# 7. DPDP Consent & PII Redaction Tests
# ---------------------------------------------------------------------------


def test_dpdp_rule3_notices_all_languages() -> None:
    for lang in ("hi", "bn", "kn", "te", "en"):
        notice = get_rule3_notice(lang)
        assert notice.language == lang
        assert "G.S.R. 846(E)" in notice.notice_text
        assert "PURP_BULLION_LEDGER" in notice.purposes


def test_dpdp_voice_consent_sha256_and_one_tap_revoke(db_path: Path) -> None:
    with pytest.raises(ConsentRequiredError):
        assert_processing_allowed(db_path, "KAR-001", "PURP_BULLION_LEDGER")

    receipt = record_voice_consent(
        db_path,
        subject_id="KAR-001",
        language="hi",
        purpose_id="PURP_BULLION_LEDGER",
        transcript_or_audio_bytes="Haan, main TanchSetu ko hisaab rakhne ki anumati deta hoon.",
    )
    assert len(receipt.voice_consent_sha256) == 64
    assert receipt.status == "ACTIVE"
    assert receipt.revoke_token.startswith(f"REVOKE:{receipt.consent_id}:")

    active = assert_processing_allowed(db_path, "KAR-001", "PURP_BULLION_LEDGER")
    assert active["consent_id"] == receipt.consent_id

    revoked = revoke_consent(db_path, receipt.consent_id)
    assert revoked["status"] == "REVOKED"
    assert revoked["revoked_at_iso"] is not None

    with pytest.raises(ConsentRevokedError):
        assert_processing_allowed(db_path, "KAR-001", "PURP_BULLION_LEDGER")


def test_dpdp_perception_pii_redaction_blocks_pan_phone_and_vault_gold() -> None:
    raw_payload = {
        "shop_name": "Shree Mahalaxmi Jewellers",
        "private_vault_gold_g": "4850.250",
        "karigar": {
            "name": "Ramesh Verma",
            "pan": "ABCDE1234F",
            "phone": "+91 9876543210",
            "notes": "Call 9123456789 if PAN ABCDE1234F mismatches.",
        },
    }
    redacted, token_map = redact_pii_for_perception(raw_payload)

    # Original payload must remain untouched
    assert raw_payload["private_vault_gold_g"] == "4850.250"
    assert raw_payload["karigar"]["pan"] == "ABCDE1234F"

    # Serialized redacted payload must contain ZERO leaked secrets
    serialized = json.dumps(redacted)
    assert "ABCDE1234F" not in serialized
    assert "9876543210" not in serialized
    assert "9123456789" not in serialized
    assert "4850.250" not in serialized

    assert redacted["karigar"]["pan"] == "[PAN_TOKEN_1]"
    assert redacted["private_vault_gold_g"] == "[VAULT_GOLD_TOKEN_1]"
    assert token_map["[PAN_TOKEN_1]"] == "ABCDE1234F"
    assert token_map["[VAULT_GOLD_TOKEN_1]"] == "4850.250"


# ---------------------------------------------------------------------------
# 8. JanAI Doot RBAC Handoff, Signed Webhook & Ledger Tests
# ---------------------------------------------------------------------------


def test_doot_case_token_rbac_isolation_and_webhook_resume(
    seeded_db: dict[str, str | Path],
) -> None:
    db_path = Path(seeded_db["db_path"])
    job_bag_id = str(seeded_db["job_bag_id"])
    webhook_secret = "test_hmac_secret_key_for_pytest_only"

    # Create 6-digit token bound strictly to BAG-001
    bundle = create_doot_case_token(db_path, job_bag_id)
    assert len(bundle.case_token) == 6
    assert bundle.case_token.isdigit()
    qr = json.loads(bundle.qr_payload_json)
    assert qr["job_bag_id"] == job_bag_id
    assert qr["case_token"] == bundle.case_token

    # Verify strict RBAC isolation on Doot view
    view = get_scoped_doot_view(db_path, bundle.case_token)
    view_dict = view.model_dump()
    view_json = json.dumps(view_dict, default=str)

    assert view.job_bag_id == job_bag_id
    assert view.karigar_masked_name == "R***** V****"
    assert "private_vault_gold_g" not in view_dict
    assert "4850.250" not in view_json
    assert "ABCDE1234F" not in view_json
    assert "9876543210" not in view_json
    assert "25000000" not in view_json
    assert "BAG-002-SECRET" not in view_json

    with pytest.raises(InvalidCaseTokenError):
        get_scoped_doot_view(db_path, "999999")

    # Reject invalid webhook signature without mutating DB
    webhook_payload = {
        "job_bag_id": job_bag_id,
        "case_token": bundle.case_token,
        "doot_id": "DOOT-RAIPUR-07",
        "verified_xrf_touch_pct": "91.55",
    }
    with pytest.raises(InvalidWebhookSignatureError):
        verify_and_resume_doot_webhook(
            db_path,
            webhook_payload,
            signature="deadbeef0000",
            secret=webhook_secret,
        )
    bag_unchanged = get_job_bag(db_path, job_bag_id)
    assert bag_unchanged is not None
    assert bag_unchanged["status"] == "PAUSED_ANOMALY"

    # Accept validly signed HMAC-SHA256 webhook, transition status, and credit Rs 279.65 ledger
    valid_sig = sign_doot_webhook(webhook_payload, webhook_secret)
    resume = verify_and_resume_doot_webhook(
        db_path,
        webhook_payload,
        signature=valid_sig,
        secret=webhook_secret,
    )
    assert resume.previous_status == "PAUSED_ANOMALY"
    assert resume.new_status == "DOOT_VERIFIED"
    assert resume.verified_xrf_touch_pct == Decimal("91.55")
    assert resume.commission_credited_inr == Decimal("279.65")

    bag_updated = get_job_bag(db_path, job_bag_id)
    assert bag_updated is not None
    assert bag_updated["status"] == "DOOT_VERIFIED"
    assert bag_updated["xrf_touch_pct"] == Decimal("91.55")

    ledger_entries = list_doot_ledger_entries(db_path, doot_id="DOOT-RAIPUR-07")
    assert len(ledger_entries) == 1
    assert ledger_entries[0]["commission_inr"] == Decimal("279.65")
    assert ledger_entries[0]["job_bag_id"] == job_bag_id

    # Verify PRAMG trace persistence works cleanly alongside bag lifecycle
    insert_pramg_trace(
        db_path,
        trace_id="TRACE-001",
        job_bag_id=job_bag_id,
        step_name="ANOMALY_DOOT_RESUME",
        payload={"doot_id": "DOOT-RAIPUR-07", "verified_touch": "91.55"},
        cost_inr=Decimal("9.50"),
    )
    traces = list_pramg_traces(db_path, job_bag_id)
    assert len(traces) == 1
    assert traces[0]["cost_inr"] == Decimal("9.50")