"""Automated Evaluation Harness for TanchSetu (`python -m eval.run_eval` & `GET /eval`).

Executes 8 deterministic benchmark checks against an isolated temporary SQLite database
and an isolated in-memory simulated inbox covering:
  1. bullion_decimal_precision
  2. ita_2025_retroactive_crossing_trap
  3. gst_sec143_fast_forward_clock
  4. dpdp_zero_pii_leak_perception
  5. doot_rbac_strict_isolation
  6. anomaly_pause_and_hmac_resume
  7. fault_injection_retry_x3_fallback
  8. bulbul_tts_250_char_cap_and_unit_econ
"""

from __future__ import annotations

import json
import secrets
import tempfile
import threading
from contextlib import ExitStack, contextmanager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterator
from unittest.mock import patch

from backend import lyzr_client as lyzr_client_module
from backend import mock_dpi as mock_dpi_module
from backend.database import (
    create_job_bag,
    create_karigar,
    create_shop,
    init_db,
    list_doot_ledger_entries,
    list_pramg_traces,
    utc_now_iso,
)
from backend.doot_handoff import (
    create_doot_case_token,
    get_scoped_doot_view,
    sign_doot_webhook,
    verify_and_resume_doot_webhook,
)
from backend.dpdp_consent import redact_pii_for_perception
from backend.lyzr_client import PramgOrchestrator
from backend.rules_engine import (
    DOOT_COMMISSION_PER_SHOP_INR,
    NET_PLATFORM_GM_PCT,
    STANDARD_BAG_COST_INR,
    GstClockStatus,
    JewelleryCategory,
    calc_bag_unit_economics,
    calc_fine_gold_weight,
    compare_ghat_methods,
    evaluate_gst_job_work,
    evaluate_ita_2025_tds,
)
from backend.sarvam_bridge import enforce_tts_cap, synthesize_bulbul_tts

_EVAL_INBOX_LOCK = threading.Lock()


@contextmanager
def _isolated_eval_inbox() -> Iterator[Callable[..., list[dict[str, Any]]]]:
    """Temporarily route simulated WhatsApp/IVR dispatches to a private eval-only list.

    Prevents `GET /eval` calls from polluting the live `/api/simulated-inbox` preview
    drawer and keeps repeated eval runs strictly deterministic.
    """
    eval_messages: list[dict[str, Any]] = []

    def _eval_dispatch(
        channel: str,
        recipient_masked: str,
        language: str,
        text: str,
        job_bag_id: str,
        **_: Any,
    ) -> dict[str, Any]:
        channel_upper = channel.strip().upper()
        is_ivr = channel_upper == "IVR_8KHZ"
        final_text = enforce_tts_cap(text) if is_ivr else text
        msg = {
            "sandbox_badge": "[SIMULATED WHATSAPP / 8kHz PLIVO IVR]",
            "is_simulated": True,
            "message_id": f"SIMMSG-{secrets.token_hex(6).upper()}",
            "channel": channel_upper,
            "recipient_masked": recipient_masked,
            "language": language,
            "text": final_text,
            "char_count": len(final_text),
            "ivr_cap_enforced": is_ivr,
            "job_bag_id": job_bag_id,
            "dispatched_at_iso": utc_now_iso(),
        }
        eval_messages.insert(0, msg)
        return msg

    def _eval_get_inbox(
        job_bag_id: str | None = None,
        channel: str | None = None,
    ) -> list[dict[str, Any]]:
        results = list(eval_messages)
        if job_bag_id is not None:
            results = [m for m in results if m["job_bag_id"] == job_bag_id]
        if channel is not None:
            ch = channel.strip().upper()
            results = [m for m in results if m["channel"] == ch]
        return results

    with _EVAL_INBOX_LOCK, ExitStack() as stack:
        stack.enter_context(
            patch.object(mock_dpi_module, "dispatch_simulated_message", _eval_dispatch)
        )
        stack.enter_context(
            patch.object(mock_dpi_module, "get_simulated_inbox", _eval_get_inbox)
        )
        if hasattr(lyzr_client_module, "dispatch_simulated_message"):
            stack.enter_context(
                patch.object(lyzr_client_module, "dispatch_simulated_message", _eval_dispatch)
            )
        yield _eval_get_inbox


def _seed_isolated_eval_db(db_path: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Create a fresh isolated SQLite fixture for deterministic eval runs."""
    init_db(db_path)
    shop = create_shop(
        db_path,
        shop_id="EVAL_SHOP_01",
        shop_name="Shree Mahalaxmi Jewellers",
        entity_type="FIRM_LLP_COMPANY",
        prev_fy_turnover_inr=Decimal("21000000.00"),
        gstin="22AABCS1429B1Z5",
        private_vault_gold_g=Decimal("4250.500"),
    )
    karigar = create_karigar(
        db_path,
        karigar_id="EVAL_KARIGAR_01",
        name="Subhash Das",
        phone="+919830445566",
        pan="ABCDE1234F",
        entity_type="INDIVIDUAL_HUF",
        gst_registered=False,
        preferred_language="bn",
        cumulative_fy_majuri_inr=Decimal("80000.00"),
    )
    fine_g = calc_fine_gold_weight(Decimal("72.000"), Decimal("91.6"))
    bag = create_job_bag(
        db_path,
        job_bag_id="EVAL_BAG_01",
        shop_id=shop["shop_id"],
        karigar_id=karigar["karigar_id"],
        category=JewelleryCategory.PLAIN_BANGLES_CAST_RINGS.value,
        issued_gross_g=Decimal("72.000"),
        issued_touch_pct=Decimal("91.6"),
        issued_fine_g=fine_g,
        challan_number="DC-EVAL-001",
        idempotency_key="EVAL-IDEM-001",
    )
    return shop, karigar, bag


def run_eval_suite() -> dict[str, Any]:
    """Execute all 8 deterministic TanchSetu evaluation benchmarks and return scorecard JSON."""
    checks: list[dict[str, Any]] = []

    def _record(name: str, passed: bool, details: dict[str, Any]) -> None:
        checks.append({"name": name, "passed": bool(passed), "details": details})

    # 1. bullion_decimal_precision
    ghat_cmp = compare_ghat_methods(
        net_g=Decimal("72"),
        touch_pct=Decimal("91.6"),
        ghat_value=Decimal("3"),
        spot_rate_per_g=Decimal("12600"),
    )
    c1_pass = ghat_cmp.diff_g == Decimal("0.181") and ghat_cmp.diff_inr == Decimal("2286.14")
    _record(
        "bullion_decimal_precision",
        c1_pass,
        {
            "method_a_fine_g": str(ghat_cmp.method_a_fine_g),
            "method_b_fine_g": str(ghat_cmp.method_b_fine_g),
            "diff_g": str(ghat_cmp.diff_g),
            "diff_inr": str(ghat_cmp.diff_inr),
        },
    )

    # 2. ita_2025_retroactive_crossing_trap
    tds_res = evaluate_ita_2025_tds(
        payer_entity_type="FIRM_LLP_COMPANY",
        payer_prev_fy_turnover_inr=Decimal("21000000"),
        karigar_entity_type="INDIVIDUAL_HUF",
        karigar_pan=None,
        majuri_bill_inr=Decimal("25000"),
        prior_fy_cumulative_inr=Decimal("80000"),
    )
    c2_pass = (
        tds_res.retroactive_crossing_trap is True
        and tds_res.tds_amount_inr == Decimal("21000.00")
        and "Section 393(1) Table Sl. No. 6(i)" in tds_res.statute
        and tds_res.quarterly_return_form == "Form No. 140"
    )
    _record(
        "ita_2025_retroactive_crossing_trap",
        c2_pass,
        {
            "tds_amount_inr": str(tds_res.tds_amount_inr),
            "tds_pct_of_current_bill": str(tds_res.tds_pct_of_current_bill),
            "statute": tds_res.statute,
            "quarterly_return_form": tds_res.quarterly_return_form,
        },
    )

    # 3. gst_sec143_fast_forward_clock
    issue_dt = date(2025, 1, 1)
    gst_day300 = evaluate_gst_job_work(
        issued_date=issue_dt,
        as_of_date=issue_dt + timedelta(days=300),
        net_gold_g=Decimal("72.000"),
        touch_pct=Decimal("91.6"),
        karigar_gst_registered=False,
    )
    gst_day366 = evaluate_gst_job_work(
        issued_date=issue_dt,
        as_of_date=issue_dt + timedelta(days=366),
        net_gold_g=Decimal("72.000"),
        touch_pct=Decimal("91.6"),
        karigar_gst_registered=False,
    )
    c3_pass = (
        gst_day300.clock_status == GstClockStatus.WARNING_DAY_300_ALERT
        and gst_day366.clock_status == GstClockStatus.BREACHED_DEEMED_SUPPLY
        and gst_day366.deemed_supply_gst_inr > Decimal("0.00")
        and gst_day366.section_50_interest_inr > Decimal("0.00")
        and gst_day366.rcm_applicable is False
    )
    _record(
        "gst_sec143_fast_forward_clock",
        c3_pass,
        {
            "day300_status": gst_day300.clock_status.value,
            "day366_status": gst_day366.clock_status.value,
            "day366_deemed_gst_inr": str(gst_day366.deemed_supply_gst_inr),
            "day366_sec50_interest_inr": str(gst_day366.section_50_interest_inr),
            "rcm_applicable": gst_day366.rcm_applicable,
        },
    )

    # 4. dpdp_zero_pii_leak_perception
    raw_pii = {
        "karigar_pan": "ABCDE1234F",
        "karigar_phone": "+919826112233",
        "private_vault_gold_g": "4250.500",
        "notes": "Call 9826112233 with PAN ABCDE1234F",
    }
    redacted, token_map = redact_pii_for_perception(raw_pii)
    redacted_serialized = json.dumps(redacted)
    c4_pass = (
        "ABCDE1234F" not in redacted_serialized
        and "9826112233" not in redacted_serialized
        and "4250.500" not in redacted_serialized
        and len(token_map) >= 3
    )
    _record(
        "dpdp_zero_pii_leak_perception",
        c4_pass,
        {"masked_token_count": len(token_map), "redacted_keys": list(redacted.keys())},
    )

    # Checks 5, 6, 7 run on an isolated temporary SQLite DB AND isolated simulated inbox
    with tempfile.TemporaryDirectory() as tmpdir, _isolated_eval_inbox() as get_eval_inbox:
        eval_db = Path(tmpdir) / "eval.db"
        shop, karigar, bag = _seed_isolated_eval_db(eval_db)
        orchestrator = PramgOrchestrator(eval_db)

        # 5. doot_rbac_strict_isolation
        token_bundle = create_doot_case_token(eval_db, bag["job_bag_id"])
        scoped_view = get_scoped_doot_view(eval_db, token_bundle.case_token)
        scoped_json = scoped_view.model_dump_json()
        c5_pass = (
            "private_vault_gold_g" not in scoped_json
            and "4250.500" not in scoped_json
            and "ABCDE1234F" not in scoped_json
            and "9830445566" not in scoped_json
        )
        _record(
            "doot_rbac_strict_isolation",
            c5_pass,
            {"case_token": token_bundle.case_token, "exposed_fields": sorted(scoped_view.model_dump().keys())},
        )

        # 6. anomaly_pause_and_hmac_resume
        recon = orchestrator.run_reconcile_return_pipeline(
            job_bag_id=bag["job_bag_id"],
            shop=shop,
            karigar=karigar,
            returned_gross_g=Decimal("70.000"),
            returned_touch_pct=Decimal("91.6"),
            claimed_ghat_value=Decimal("3.0"),
            xrf_touch_ppt=Decimal("908.0"),  # 8 ppt drop (>5 ppt BIS AHC limit)
            majuri_inr=Decimal("12000.00"),
        )
        paused_ok = recon["paused_for_anomaly"] is True and recon["job_bag"]["status"] == "PAUSED_ANOMALY"
        case_tok = recon["doot_bundle"]["case_token"]
        secret = "eval-hmac-secret-2026"
        webhook_payload = {
            "job_bag_id": bag["job_bag_id"],
            "case_token": case_tok,
            "doot_id": "DOOT_EVAL_01",
            "verified_xrf_touch_pct": "91.50",
        }
        sig = sign_doot_webhook(webhook_payload, secret)
        resumed = verify_and_resume_doot_webhook(eval_db, webhook_payload, sig, secret)
        ledger = list_doot_ledger_entries(eval_db, doot_id="DOOT_EVAL_01")
        c6_pass = (
            paused_ok
            and resumed.new_status == "DOOT_VERIFIED"
            and resumed.commission_credited_inr == DOOT_COMMISSION_PER_SHOP_INR
            and len(ledger) == 1
            and ledger[0]["commission_inr"] == DOOT_COMMISSION_PER_SHOP_INR
        )
        _record(
            "anomaly_pause_and_hmac_resume",
            c6_pass,
            {
                "paused_status": recon["job_bag"]["status"],
                "resumed_status": resumed.new_status,
                "commission_credited_inr": str(resumed.commission_credited_inr),
            },
        )

        # 7. fault_injection_retry_x3_fallback
        bag2 = create_job_bag(
            eval_db,
            job_bag_id="EVAL_BAG_TIMEOUT_02",
            shop_id=shop["shop_id"],
            karigar_id=karigar["karigar_id"],
            category=JewelleryCategory.PLAIN_BANGLES_CAST_RINGS.value,
            issued_gross_g=Decimal("50.000"),
            issued_touch_pct=Decimal("91.6"),
            issued_fine_g=calc_fine_gold_weight(Decimal("50.000"), Decimal("91.6")),
            challan_number="DC-EVAL-002",
            idempotency_key="EVAL-IDEM-002",
        )
        fi_res = orchestrator.run_fault_injection_timeout(
            job_bag_id=bag2["job_bag_id"],
            shop=shop,
            karigar=karigar,
        )
        traces_2 = list_pramg_traces(eval_db, bag2["job_bag_id"])
        retry_steps = [t for t in traces_2 if t["step_name"].startswith("R_REASONING_ATTEMPT_")]
        ivr_inbox = get_eval_inbox(job_bag_id=bag2["job_bag_id"], channel="IVR_8KHZ")
        c7_pass = (
            len(retry_steps) == 3
            and fi_res["fallback_triggered"] is True
            and len(ivr_inbox) == 1
            and fi_res["doot_bundle"] is not None
        )
        _record(
            "fault_injection_retry_x3_fallback",
            c7_pass,
            {
                "retry_trace_count": len(retry_steps),
                "ivr_fallback_messages": len(ivr_inbox),
                "doot_case_token": fi_res["doot_bundle"]["case_token"] if fi_res["doot_bundle"] else None,
            },
        )

    # 8. bulbul_tts_250_char_cap_and_unit_econ
    long_prompt = (
        "Namaste Ramesh ji, aapke 72 gram 22K bangle job bag ka hisab poora ho gaya hai. "
        "Income-tax Act 2025 Section 393(1) Table Sl. No. 6(i) aur CGST Section 143 ke tahat "
        "aapki poori jaankari, BIS HUID report, aur Form No. 140 TDS vivaran surakshit darj hai. "
        "Kripya UPI payment unlock karne ke liye Voice OTP bolein."
    )
    capped = enforce_tts_cap(long_prompt)
    tts_payload = synthesize_bulbul_tts(long_prompt, language_code="hi-IN")
    econ = calc_bag_unit_economics()
    c8_pass = (
        len(capped) < 250
        and tts_payload["tts_char_count"] < 250
        and econ.total_cost_per_bag_inr == STANDARD_BAG_COST_INR
        and econ.net_platform_gm_pct == NET_PLATFORM_GM_PCT
    )
    _record(
        "bulbul_tts_250_char_cap_and_unit_econ",
        c8_pass,
        {
            "capped_tts_len": len(capped),
            "bag_cost_inr": str(econ.total_cost_per_bag_inr),
            "platform_gm_pct": str(econ.net_platform_gm_pct),
        },
    )

    total = len(checks)
    passed_count = sum(1 for c in checks if c["passed"])
    pass_rate = round((passed_count / total) * 100.0, 2) if total else 0.0

    return {
        "suite": "TanchSetu Automated Eval v1",
        "total": total,
        "passed": passed_count,
        "pass_rate_pct": pass_rate,
        "checks": checks,
    }


def main() -> None:
    """CLI entrypoint for `python -m eval.run_eval`."""
    result = run_eval_suite()
    print(json.dumps(result, indent=2))
    if result["passed"] != result["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
