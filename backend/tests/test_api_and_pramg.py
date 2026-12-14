"""End-to-End FastAPI & PRAMG Integration Tests for TanchSetu.

Covers:
  1. Startup demo seed (including Ramesh's 3 statutory <= Rs 30,000 historical SETTLED bags) + /health
  2. Strict Karigar Ledger accounting (settled vs open fine gold), non-empty payout receipts,
     include_tts=False default, & vernacular Sarafa TTS when include_tts=True
  3. DPDP Rule 3 localized purpose_labels (zero uppercase enums in display text) + consent grant ->
     issue job bag -> idempotent duplicate UUID dedup -> 1-tap revoke blocks next issue
  4. Return reconciliation with XRF >5 ppt anomaly pause -> Doot 6-digit RBAC isolation ->
     Doot HMAC verify & resume (with plaintext voice_otp stripped from HTTP responses) ->
     Karigar Voice-OTP approval -> Razorpay Test Mode UPI payout
     (and verifies payout strictly fails without valid Voice-OTP!)
  5. ITA 2025 crossing trap end-to-end on Ramesh Swarnakar + Form 140 & ITC-04 [SANDBOX MOCK] exports
  6. Fast-Forward Clock Day 300 & Day 366 GST Sec 143 alerts
  7. Fault-Injection simulate_timeout=True asserting exactly 3 retry traces + 8kHz IVR fallback + Doot token
  8. Verifiable Lyzr/Sarvam telemetry (`latency_ms`, `lyzr_session_id`, `pii_redaction_proof`, `cost_breakdown_inr`)
  9. GET /eval returning pass_rate_pct == 100.0
  10. Media voice transcribe & vision parse endpoints
  11. Hardening Invariant (a): Double-settlement returns HTTP 409 and invalidates voice_otp
  12. Hardening Invariant (b): Negative net payout clamps upi_payout_inr == "0.00" & emits shortfall_recoverable_inr
  13. Hardening Invariant (c): Doot repeat-verify returns HTTP 409 without duplicate commission;
      Doot re-verify with still-failing >5 ppt XRF stays PAUSED_ANOMALY
  14. Hardening Invariant (d): Form No. 140 excludes AWAITING_VOICE_OTP / OPEN bags, includes tan,
      and uses valid FY quarters without "PRIOR_FY_SETTLED"
  15. Hardening Invariant (e): Subhash PAN ABCPD1234F verifies as INDIVIDUAL_HUF -> Code 1023 (1.00%)
  16. Hardening Invariant (f): DPDP revocation blocks reconcile-return, fast-forward,
      voice-otp-approve, and simulate-timeout with HTTP 403
  17. Hardening Invariant (g): Zero plaintext karigar_name or "NONE" PAN in Lyzr redacted_payload,
      and Lyzr receives anomaly_status / xrf_drop_ppt from pre-evaluation
"""

from __future__ import annotations

import copy
import inspect
import json
import re
import sqlite3
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

import backend.mock_dpi as mock_dpi
from backend.main import (
    DEMO_BAG_AGED_ID,
    DEMO_BAG_BANGLE_ID,
    DEMO_BAG_HIST_01_ID,
    DEMO_BAG_HIST_02_ID,
    DEMO_BAG_HIST_03_ID,
    DEMO_KARIGAR_RAMESH_ID,
    DEMO_KARIGAR_SUBHASH_ID,
    DEMO_SHOP_ID,
    app,
    reset_demo_database,
)
from backend.mock_dpi import initiate_razorpay_test_upi_payout

_UPPERCASE_SNAKE_ENUM_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
_OTP_INBOX_RE = re.compile(
    r"(?:voice[-\s]*otp|otp|ओटीपी|ওটিপি|ಒಟಿಪಿ|ఓటీపీ)[^\d]{0,20}(\d{4})\b",
    re.IGNORECASE,
)
_VALID_FY_QUARTER_RE = re.compile(r"^Q[1-4](?:\b|\s|-|_|$)", re.IGNORECASE)


def _get_db_row(table: str, pk_col: str, pk_val: str) -> dict[str, Any]:
    """Read a single row from the isolated test SQLite database."""
    conn = sqlite3.connect(app.state.db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(f"SELECT * FROM {table} WHERE {pk_col} = ?", (pk_val,)).fetchone()
        return dict(row) if row is not None else {}
    finally:
        conn.close()


def _fetch_voice_otp(client: TestClient, job_bag_id: str) -> str:
    """Retrieve the active 4-digit Voice-OTP from SQLite or the simulated Karigar inbox.

    Used because plaintext `voice_otp` is stripped from HTTP API responses.
    """
    row = _get_db_row("job_bags", "job_bag_id", job_bag_id)
    for col in ("voice_otp", "pending_voice_otp", "voice_otp_code"):
        val = row.get(col)
        if val is not None and re.fullmatch(r"\d{4}", str(val).strip()):
            return str(val).strip()

    inbox_resp = client.get(f"/api/simulated-inbox?job_bag_id={job_bag_id}")
    assert inbox_resp.status_code == 200
    messages = inbox_resp.json().get("messages", [])
    for msg in messages:
        for v in msg.values():
            if isinstance(v, str):
                match = _OTP_INBOX_RE.search(v)
                if match:
                    return match.group(1)

    raise AssertionError(
        f"Could not locate 4-digit voice_otp for {job_bag_id} in SQLite or /api/simulated-inbox"
    )


def _extract_form140_rows(f140: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the list of deductee/transaction row dicts from a Form No. 140 export payload."""
    for key in (
        "deductee_records",
        "deductee_rows",
        "records",
        "entries",
        "rows",
        "transactions",
        "deductions",
    ):
        val = f140.get(key)
        if isinstance(val, list):
            return val
    for val in f140.values():
        if isinstance(val, list) and (not val or isinstance(val[0], dict)):
            return val
    return []


def _iter_nested_kv(obj: Any) -> Iterator[tuple[str, Any]]:
    """Yield all (key, value) pairs recursively from nested dicts/lists."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k), v
            yield from _iter_nested_kv(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _iter_nested_kv(item)


def _install_lyzr_payload_spy(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Spy on any backend function accepting `redacted_payload` to capture exact Lyzr inputs."""
    captured: list[dict[str, Any]] = []
    wrappers_by_id: dict[int, Any] = {}

    for mod in list(sys.modules.values()):
        mod_name = getattr(mod, "__name__", "")
        if not mod_name.startswith("backend.") or mod_name.startswith("backend.tests"):
            continue
        for attr_name, obj in list(vars(mod).items()):
            if not inspect.isfunction(obj):
                continue
            if getattr(obj, "_is_lyzr_payload_spy", False):
                continue
            if not getattr(obj, "__module__", "").startswith("backend."):
                continue
            try:
                sig = inspect.signature(obj)
            except (TypeError, ValueError):
                continue
            if "redacted_payload" not in sig.parameters:
                continue

            orig_id = id(obj)
            if orig_id not in wrappers_by_id:
                orig_fn = obj
                orig_sig = sig

                if inspect.iscoroutinefunction(orig_fn):

                    async def _async_wrapper(
                        *args: Any,
                        _orig: Any = orig_fn,
                        _sig: inspect.Signature = orig_sig,
                        **kwargs: Any,
                    ) -> Any:
                        bound = _sig.bind_partial(*args, **kwargs)
                        rp = bound.arguments.get("redacted_payload")
                        if isinstance(rp, dict):
                            captured.append(copy.deepcopy(rp))
                        return await _orig(*args, **kwargs)

                    _async_wrapper._is_lyzr_payload_spy = True  # type: ignore[attr-defined]
                    wrappers_by_id[orig_id] = _async_wrapper
                else:

                    def _sync_wrapper(
                        *args: Any,
                        _orig: Any = orig_fn,
                        _sig: inspect.Signature = orig_sig,
                        **kwargs: Any,
                    ) -> Any:
                        bound = _sig.bind_partial(*args, **kwargs)
                        rp = bound.arguments.get("redacted_payload")
                        if isinstance(rp, dict):
                            captured.append(copy.deepcopy(rp))
                        return _orig(*args, **kwargs)

                    _sync_wrapper._is_lyzr_payload_spy = True  # type: ignore[attr-defined]
                    wrappers_by_id[orig_id] = _sync_wrapper

            monkeypatch.setattr(mod, attr_name, wrappers_by_id[orig_id])

    return captured


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Provide an isolated FastAPI TestClient backed by a fresh temporary SQLite database."""
    test_db = tmp_path / "tanchsetu_api_test.db"
    monkeypatch.setenv("DATABASE_URL", str(test_db))
    monkeypatch.delenv("LYZR_API_KEY", raising=False)
    monkeypatch.delenv("LYZR_AGENT_ID", raising=False)
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    app.state.db_path = str(test_db)
    reset_demo_database(test_db)

    with TestClient(app) as tc:
        yield tc


def test_health_and_demo_seed(client: TestClient) -> None:
    """Verify /health and idempotent demo seeding of shop, 2 karigars, 2 open bags, and 3 historical settled bags."""
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["lyzr_mode"] == "LOCAL_FALLBACK"
    assert body["sarvam_mode"] == "LOCAL_FALLBACK"

    shop_resp = client.get(f"/api/shops/{DEMO_SHOP_ID}")
    assert shop_resp.status_code == 200
    shop = shop_resp.json()
    assert shop["shop_name"] == "Shree Mahalaxmi Jewellers"
    assert shop["private_vault_gold_g"] == "4250.500"

    karigars_resp = client.get("/api/karigars")
    assert karigars_resp.status_code == 200
    assert karigars_resp.json()["count"] == 2

    bags_resp = client.get("/api/job-bags")
    assert bags_resp.status_code == 200
    bags_data = bags_resp.json()
    assert bags_data["count"] == 5
    bags_by_id = {b["job_bag_id"]: b for b in bags_data["job_bags"]}
    assert bags_by_id[DEMO_BAG_HIST_01_ID]["status"] == "SETTLED"
    assert bags_by_id[DEMO_BAG_HIST_01_ID]["issued_fine_g"] == "22.900"
    assert bags_by_id[DEMO_BAG_HIST_02_ID]["status"] == "SETTLED"
    assert bags_by_id[DEMO_BAG_HIST_02_ID]["issued_fine_g"] == "27.480"
    assert bags_by_id[DEMO_BAG_HIST_03_ID]["status"] == "SETTLED"
    assert bags_by_id[DEMO_BAG_HIST_03_ID]["issued_fine_g"] == "25.648"
    assert bags_by_id[DEMO_BAG_BANGLE_ID]["status"] == "OPEN"
    assert bags_by_id[DEMO_BAG_BANGLE_ID]["issued_fine_g"] == "65.952"
    assert bags_by_id[DEMO_BAG_AGED_ID]["status"] == "OPEN"
    # Plaintext voice_otp must never leak in list responses
    assert all(b.get("voice_otp") is None for b in bags_data["job_bags"])


def test_ramesh_strict_ledger_accounting_and_vernacular_bulbul_tts(client: TestClient) -> None:
    """Verify strict settled vs open fine gold accounting, include_tts=False default, and vernacular TTS."""
    # Default include_tts=False must skip Bulbul TTS synthesis on ledger reads
    resp_default = client.get(f"/api/karigars/{DEMO_KARIGAR_RAMESH_ID}/ledger?language=hi")
    assert resp_default.status_code == 200
    default_ledger = resp_default.json()
    assert default_ledger.get("tts") is None
    assert default_ledger.get("tts_playback") is None

    # Explicit include_tts=true synthesizes vernacular Bulbul TTS
    resp_hi = client.get(f"/api/karigars/{DEMO_KARIGAR_RAMESH_ID}/ledger?language=hi&include_tts=true")
    assert resp_hi.status_code == 200
    ledger = resp_hi.json()

    # Strict ledger accounting: 3 settled bags (22.900 + 27.480 + 25.648 = 76.028g), 1 open bag (65.952g), total 4
    assert ledger["settled_bags_count"] == 3
    assert ledger["total_bags_count"] == 4
    assert ledger["open_fine_gold_balance_g"] == "65.952"
    assert ledger["total_verified_fine_gold_crafted_g"] == "73.748"
    assert ledger["cumulative_fy_majuri_inr"] == "80000.00"

    # Each historical settled bag must be <= Rs 30,000 (ITA 2025 Sec 393(1) Sl. No. 6(i)) with non-empty receipt metadata
    expected_hist = {
        DEMO_BAG_HIST_01_ID: ("25000.00", "2026-06-14T11:20:00Z", "RZP-TEST-HIST-01"),
        DEMO_BAG_HIST_02_ID: ("28000.00", "2026-08-22T14:35:00Z", "RZP-TEST-HIST-02"),
        DEMO_BAG_HIST_03_ID: ("27000.00", "2026-10-19T16:10:00Z", "RZP-TEST-HIST-03"),
    }
    settled_bags = [b for b in ledger["job_bags"] if b["status"] == "SETTLED"]
    assert len(settled_bags) == 3

    settled_majuri_sum = Decimal("0.00")
    for bag in settled_bags:
        bag_id = bag["job_bag_id"]
        assert bag_id in expected_hist
        exp_amount, exp_settled_iso, exp_upi_ref = expected_hist[bag_id]

        settlement = bag["settlement"]
        assert settlement is not None
        majuri = Decimal(settlement["majuri_bill_inr"])
        assert majuri <= Decimal("30000.00")
        assert settlement["paid_amount_inr"] == exp_amount
        assert settlement["net_cash_payable_inr"] == exp_amount
        assert settlement["tds_deducted_inr"] == "0.00"
        assert settlement["tds_amount_inr"] == "0.00"
        assert settlement["settled_at_iso"] == exp_settled_iso
        assert settlement["upi_reference"] == exp_upi_ref

        receipt = bag["payout_receipt"]
        assert receipt is not None
        assert receipt["paid_amount_inr"] == exp_amount
        assert receipt["net_cash_payable_inr"] == exp_amount
        assert receipt["tds_deducted_inr"] == "0.00"
        assert receipt["settled_at_iso"] == exp_settled_iso
        assert receipt["upi_reference"] == exp_upi_ref

        settled_majuri_sum += majuri

    assert settled_majuri_sum == Decimal("80000.00")

    # Genuine Devanagari summary (< 250 chars) & language-matched Bulbul TTS telemetry
    summary_hi = ledger["vernacular_summary"]
    assert any("\u0900" <= ch <= "\u097f" for ch in summary_hi)
    assert len(summary_hi) < 250
    assert ledger["tts_language_code"] == "hi-IN"
    assert ledger["english_subtitle"] and "Ramesh Swarnakar" in ledger["english_subtitle"]
    assert ledger["tts"]["text"] == summary_hi
    assert ledger["tts"]["tts_char_count"] == len(summary_hi) < 250
    assert ledger["tts"]["within_250_char_cap"] is True
    assert ledger["tts"]["sarvam_model"] == "bulbul:v3"
    assert isinstance(ledger["tts"]["latency_ms"], (int, float))
    assert ledger["tts"]["latency_ms"] >= 0
    assert ledger["tts"]["execution_mode"] in {"LIVE_SARVAM", "LOCAL_FALLBACK"}

    # Verify all remaining regional scripts & BCP-47 mappings
    script_checks = [
        ("bn", "bn-IN", "\u0980", "\u09ff"),
        ("kn", "kn-IN", "\u0c80", "\u0cff"),
        ("te", "te-IN", "\u0c00", "\u0c7f"),
        ("en", "en-IN", "A", "z"),
    ]
    for lang, expected_bcp47, low_cp, high_cp in script_checks:
        r = client.get(f"/api/karigars/{DEMO_KARIGAR_RAMESH_ID}/ledger?language={lang}&include_tts=true")
        assert r.status_code == 200
        d = r.json()
        assert d["tts_language_code"] == expected_bcp47
        assert len(d["vernacular_summary"]) < 250
        assert d["tts"]["text"] == d["vernacular_summary"]
        assert any(low_cp <= ch <= high_cp for ch in d["vernacular_summary"])


def test_dpdp_consent_issue_idempotency_and_revoke_blocks_next_issue(client: TestClient) -> None:
    """Verify DPDP localized Rule 3 notices, consent -> issue -> UUID dedup -> 1-tap revoke blocks next issue."""
    # 1. Fetch vernacular Rule 3 notices across all 5 languages & assert zero raw uppercase snake_case enums
    expected_label_snippets = {
        "hi": "शुद्ध सोना बहीखाता",
        "bn": "খাঁটি সোনার খাতা",
        "kn": "ಶುದ್ಧ ಚಿನ್ನದ ಲೆಡ್ಜರ್",
        "te": "స్వచ్ఛమైన బంగారం ఖాతా",
        "en": "Fine Gold Ledger",
    }
    for lang, expected_label in expected_label_snippets.items():
        notice_resp = client.get(f"/api/dpdp/notice?language={lang}")
        assert notice_resp.status_code == 200
        notice = notice_resp.json()
        assert "G.S.R. 846(E)" in notice["notice_text"]
        assert _UPPERCASE_SNAKE_ENUM_RE.search(notice["notice_text"]) is None
        assert isinstance(notice["purpose_labels"], list)
        assert len(notice["purpose_labels"]) == len(notice["purposes"]) == 4
        assert expected_label in notice["purpose_labels"]
        assert all(_UPPERCASE_SNAKE_ENUM_RE.search(lbl) is None for lbl in notice["purpose_labels"])
        # Machine purposes dict preserved for cryptographic hashing / backwards compatibility
        assert "PURP_BULLION_LEDGER" in notice["purposes"]
        assert "PURP_VOICE_TRANSCRIPTION" in notice["purposes"]
        assert "PURP_TAX_COMPLIANCE" in notice["purposes"]

    # 2. Record fresh voice consent for Subhash Das
    consent_resp = client.post(
        "/api/dpdp/consent",
        json={
            "subject_id": DEMO_KARIGAR_SUBHASH_ID,
            "language": "bn",
            "purpose_id": "PURP_BULLION_LEDGER",
            "voice_transcript": "Haan, ami ledger processing-e sammati dichhi.",
        },
    )
    assert consent_resp.status_code == 200
    consent_id = consent_resp.json()["consent_id"]
    assert len(consent_resp.json()["voice_consent_sha256"]) == 64

    # 3. Issue a new job bag with deterministic idempotency key
    idem_uuid = "550e8400-e29b-41d4-a716-446655440099"
    issue_payload = {
        "shop_id": DEMO_SHOP_ID,
        "karigar_id": DEMO_KARIGAR_SUBHASH_ID,
        "voice_transcript": "72 gram 22k bangle 3% ghat",
        "idempotency_key": idem_uuid,
    }
    first_issue = client.post("/api/job-bags/issue", json=issue_payload)
    assert first_issue.status_code == 200
    first_data = first_issue.json()
    assert first_data["idempotent_replay"] is False
    assert first_data["job_bag"]["issued_gross_g"] == "72.000"
    assert first_data["job_bag"]["issued_fine_g"] == "65.952"
    assert first_data["pii_tokens_masked"] >= 3

    # Verify /api/traces exposes telemetry, DPDP-safe PII redaction proof, and itemized cost breakdown
    issued_bag_id = first_data["job_bag"]["job_bag_id"]
    traces_resp = client.get(f"/api/traces?job_bag_id={issued_bag_id}")
    assert traces_resp.status_code == 200
    t_body = traces_resp.json()
    assert isinstance(t_body["latency_ms"], (int, float)) and t_body["latency_ms"] >= 0
    assert t_body["lyzr_session_id"] == issued_bag_id
    assert len(t_body["pii_redaction_proof"]) >= 2
    assert t_body["target_bag_cost_inr"] == "9.50"
    assert t_body["western_gpt4o_benchmark_inr"] == "54.00"

    # Confirm no raw PII (including Subhash's new PAN ABCPD1234F) leaked into /api/traces JSON
    assert "ABCPD1234F" not in traces_resp.text
    assert "ABCDE1234F" not in traces_resp.text
    assert "9830445566" not in traces_resp.text
    assert "4250.500" not in traces_resp.text

    breakdown = t_body["cost_breakdown_inr"]
    for key in (
        "sarvam_stt",
        "sarvam_tts",
        "sarvam_105b",
        "sarvam_doc_ai",
        "lyzr_vpc",
        "whatsapp",
        "ivr_buffer",
    ):
        assert key in breakdown
    breakdown_total = sum((Decimal(v) for v in breakdown.values()), Decimal("0.00"))
    assert breakdown_total == Decimal(t_body["total_logged_cost_inr"])

    # Verify individual trace payload fields
    traces_by_step = {t["step_name"]: t["payload"] for t in t_body["traces"]}
    assert "pii_redaction_proof" in traces_by_step["P_PERCEPTION_PII_REDACT"]
    assert traces_by_step["R_REASONING_ATTEMPT_1"]["lyzr_session_id"] == issued_bag_id
    assert "lyzr_agent_id" in traces_by_step["R_REASONING_ATTEMPT_1"]
    assert "execution_mode" in traces_by_step["R_REASONING_ATTEMPT_1"]
    assert isinstance(traces_by_step["R_REASONING_ATTEMPT_1"]["latency_ms"], (int, float))
    assert traces_by_step["M_CASE_MEMORY_COMMIT"]["sarvam_model"] == "bulbul:v3"
    assert traces_by_step["M_CASE_MEMORY_COMMIT"]["tts_char_count"] < 250

    # 4. Duplicate UUID must replay existing job bag without creating a second bag
    dup_issue = client.post("/api/job-bags/issue", json=issue_payload)
    assert dup_issue.status_code == 200
    dup_data = dup_issue.json()
    assert dup_data["idempotent_replay"] is True
    assert dup_data["job_bag"]["job_bag_id"] == issued_bag_id

    # 5. 1-tap revoke blocks the next job-bag issue for that karigar
    revoke_resp = client.post(f"/api/dpdp/consent/{consent_id}/revoke")
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["status"] == "REVOKED"

    blocked_resp = client.post(
        "/api/job-bags/issue",
        json={
            "shop_id": DEMO_SHOP_ID,
            "karigar_id": DEMO_KARIGAR_SUBHASH_ID,
            "issued_gross_g": "50.000",
            "issued_touch_pct": "91.6",
            "idempotency_key": "550e8400-e29b-41d4-a716-446655440100",
        },
    )
    assert blocked_resp.status_code == 403
    assert "REVOKED" in blocked_resp.json()["detail"]


def test_anomaly_pause_doot_rbac_hmac_resume_and_voice_otp_upi_payout(client: TestClient) -> None:
    """Verify full HITL governance loop: XRF drop -> Doot RBAC -> HMAC resume -> Voice-OTP -> UPI."""
    # Direct unit guardrail assertion: payout MUST raise PermissionError without Voice-OTP
    with pytest.raises(PermissionError):
        initiate_razorpay_test_upi_payout(
            karigar_id=DEMO_KARIGAR_SUBHASH_ID,
            net_payable_inr=Decimal("10000.00"),
            voice_otp_verified=False,
            job_bag_id=DEMO_BAG_AGED_ID,
        )

    # 1. Reconcile return on Subhash's bag with 8 ppt XRF drop (916 -> 908 ppt) -> PAUSED_ANOMALY
    recon_resp = client.post(
        f"/api/job-bags/{DEMO_BAG_AGED_ID}/reconcile-return",
        json={
            "returned_gross_g": "97.000",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "4.5",
            "xrf_touch_ppt": "908.0",
            "majuri_inr": "15000.00",
        },
    )
    assert recon_resp.status_code == 200
    recon = recon_resp.json()
    assert recon["paused_for_anomaly"] is True
    assert recon["job_bag"]["status"] == "PAUSED_ANOMALY"
    assert recon.get("voice_otp") is None
    assert recon["job_bag"].get("voice_otp") is None
    case_token = recon["doot_bundle"]["case_token"]
    assert len(case_token) == 6 and case_token.isdigit()

    # Attempting Voice-OTP while PAUSED_ANOMALY must fail
    blocked_otp = client.post(
        f"/api/job-bags/{DEMO_BAG_AGED_ID}/voice-otp-approve",
        json={"voice_otp": "0000"},
    )
    assert blocked_otp.status_code == 409

    # 2. Doot 6-digit token RBAC lookup — MUST NOT leak vault gold or full PAN (ABCPD1234F)
    doot_view_resp = client.get(f"/api/doot/case/{case_token}")
    assert doot_view_resp.status_code == 200
    raw_text = doot_view_resp.text
    assert "private_vault_gold_g" not in raw_text
    assert "4250.500" not in raw_text
    assert "ABCPD1234F" not in raw_text
    assert "ABCDE1234F" not in raw_text
    assert "9830445566" not in raw_text
    assert doot_view_resp.json()["job_bag_id"] == DEMO_BAG_AGED_ID

    # 3. Doot verifies neutral re-weigh & AHC XRF -> HMAC resume -> DOOT_VERIFIED + ₹279.65 ledger
    verify_resp = client.post(
        f"/api/doot/case/{case_token}/verify",
        json={
            "doot_id": "DOOT_RAIPUR_01",
            "reweigh_gross_g": "97.100",
            "verified_xrf_touch_pct": "91.50",
            "notes": "Re-assayed at Raipur BIS AHC; variance cleared.",
        },
    )
    assert verify_resp.status_code == 200
    verify_data = verify_resp.json()
    assert verify_data["verification"]["new_status"] == "DOOT_VERIFIED"
    assert verify_data["verification"]["commission_credited_inr"] == "279.65"
    # Plaintext voice_otp must be stripped from HTTP response payloads
    assert verify_data.get("voice_otp") is None
    assert (verify_data.get("job_bag") or {}).get("voice_otp") is None

    issued_voice_otp = _fetch_voice_otp(client, DEMO_BAG_AGED_ID)
    assert len(issued_voice_otp) == 4 and issued_voice_otp.isdigit()

    # Verify Doot outcome ledger reflects ₹279.65
    ledger_resp = client.get("/api/doot/ledger")
    assert ledger_resp.status_code == 200
    assert ledger_resp.json()["total_commission_inr"] == "279.65"

    # 4. Wrong Voice-OTP MUST fail with 403 PermissionError
    wrong_otp = "9999" if issued_voice_otp != "9999" else "1111"
    bad_approve = client.post(
        f"/api/job-bags/{DEMO_BAG_AGED_ID}/voice-otp-approve",
        json={"voice_otp": wrong_otp},
    )
    assert bad_approve.status_code == 403

    # 5. Valid Voice-OTP approves settlement & executes Razorpay Test Mode UPI payout
    good_approve = client.post(
        f"/api/job-bags/{DEMO_BAG_AGED_ID}/voice-otp-approve",
        json={"voice_otp": issued_voice_otp},
    )
    assert good_approve.status_code == 200
    approved = good_approve.json()
    assert approved["job_bag"]["status"] == "SETTLED"
    assert approved["voice_otp_verified"] is True
    assert approved["payout"]["sandbox_badge"] == "[TEST MODE]"
    assert approved["payout"]["is_simulated"] is True


def test_ita_2025_crossing_trap_and_sandbox_exports(client: TestClient) -> None:
    """Verify Ramesh Swarnakar ₹80k + ₹25k no-PAN crossing trap (₹21,000 TDS) & Form 140/ITC-04."""
    # Reconcile Ramesh's 72g bangle bag with Rs 25,000 majuri (clean ghat 3%, no XRF drop)
    recon_resp = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/reconcile-return",
        json={
            "returned_gross_g": "69.800",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "majuri_inr": "25000.00",
        },
    )
    assert recon_resp.status_code == 200
    data = recon_resp.json()
    assert data["paused_for_anomaly"] is False
    assert data["job_bag"]["status"] == "AWAITING_VOICE_OTP"
    assert data.get("voice_otp") is None
    assert data["job_bag"].get("voice_otp") is None
    tds = data["tds"]
    assert tds["retroactive_crossing_trap"] is True
    assert tds["tds_code"] == "SECTION_397"
    assert tds["tds_amount_inr"] == "21000.00"
    assert tds["tds_pct_of_current_bill"] == "84.00"
    assert tds["net_cash_payable_inr"] == "4000.00"
    assert tds["quarterly_return_form"] == "Form No. 140"

    # Before Voice-OTP settlement, Form 140 excludes the AWAITING_VOICE_OTP bag
    pre_form140 = client.get(f"/api/exports/form140/{DEMO_SHOP_ID}")
    assert pre_form140.status_code == 200
    assert pre_form140.json()["totals"]["total_tds_deducted_inr"] == "0.00"

    # Settle via Voice-OTP so Ramesh's crossing-trap TDS is finalized for Form 140
    otp = _fetch_voice_otp(client, DEMO_BAG_BANGLE_ID)
    settle_resp = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/voice-otp-approve",
        json={"voice_otp": otp},
    )
    assert settle_resp.status_code == 200
    assert settle_resp.json()["job_bag"]["status"] == "SETTLED"

    # Form 140 export now includes Ramesh's settled crossing trap record with [SANDBOX MOCK] badge
    form140_resp = client.get(f"/api/exports/form140/{DEMO_SHOP_ID}")
    assert form140_resp.status_code == 200
    f140 = form140_resp.json()
    assert f140["sandbox_badge"] == "[SANDBOX MOCK]"
    assert f140["is_simulated"] is True
    assert f140["form"] == "Form No. 140"
    assert f140["totals"]["total_tds_deducted_inr"] == "21000.00"

    # ITC-04 export includes Table 4 & Table 5A with [SANDBOX MOCK] badge
    itc04_resp = client.get(f"/api/exports/itc04/{DEMO_SHOP_ID}")
    assert itc04_resp.status_code == 200
    itc04 = itc04_resp.json()
    assert itc04["sandbox_badge"] == "[SANDBOX MOCK]"
    assert itc04["is_simulated"] is True
    assert itc04["due_date"] == "25 April"
    assert len(itc04["table_4"]) >= 5
    assert len(itc04["table_5A"]) >= 4

    # Karigar Tab 2 ledger returns <250 char TTS when include_tts=true
    k_ledger = client.get(f"/api/karigars/{DEMO_KARIGAR_RAMESH_ID}/ledger?include_tts=true")
    assert k_ledger.status_code == 200
    assert k_ledger.json()["tts"]["tts_char_count"] < 250
    assert k_ledger.json().get("tts_playback") is None


def test_fast_forward_clock_day_300_and_day_366(client: TestClient) -> None:
    """Verify Day 300 warning and Day 366 deemed supply (3% GST + 18% Sec 50 interest)."""
    ff300 = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/fast-forward",
        json={"days_offset": 300, "hours_to_deadline": 72},
    )
    assert ff300.status_code == 200
    d300 = ff300.json()
    assert d300["gst_evaluation"]["clock_status"] == "WARNING_DAY_300_ALERT"
    assert d300["gst_evaluation"]["rcm_applicable"] is False
    assert d300["wedding_72hr_checkin_triggered"] is True

    ff366 = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/fast-forward",
        json={"days_offset": 366},
    )
    assert ff366.status_code == 200
    d366 = ff366.json()
    assert d366["gst_evaluation"]["clock_status"] == "BREACHED_DEEMED_SUPPLY"
    assert Decimal(d366["gst_evaluation"]["deemed_supply_gst_inr"]) > Decimal("0.00")
    assert Decimal(d366["gst_evaluation"]["section_50_interest_inr"]) > Decimal("0.00")


def test_fault_injection_retry_x3_ivr_fallback_and_doot_escalation(client: TestClient) -> None:
    """Verify simulate_timeout triggers exactly 3 retry traces, 8kHz IVR inbox message, and Doot token."""
    fi_resp = client.post(
        "/api/fault-injection/simulate-timeout",
        json={"job_bag_id": DEMO_BAG_BANGLE_ID},
    )
    assert fi_resp.status_code == 200
    fi = fi_resp.json()
    assert fi["retry_attempts_logged"] == 3
    assert fi["fallback_triggered"] is True
    assert fi["doot_bundle"] is not None
    assert len(fi["doot_bundle"]["case_token"]) == 6

    # Assert exactly 3 retry traces + full telemetry in /api/traces
    traces_resp = client.get(f"/api/traces?job_bag_id={DEMO_BAG_BANGLE_ID}")
    assert traces_resp.status_code == 200
    t_data = traces_resp.json()
    traces = t_data["traces"]
    retry_traces = [t for t in traces if t["step_name"].startswith("R_REASONING_ATTEMPT_")]
    assert len(retry_traces) == 3
    assert all(t["payload"]["lyzr_session_id"] == DEMO_BAG_BANGLE_ID for t in retry_traces)
    assert all(isinstance(t["payload"]["latency_ms"], (int, float)) for t in retry_traces)
    assert t_data["lyzr_session_id"] == DEMO_BAG_BANGLE_ID
    assert isinstance(t_data["latency_ms"], (int, float))
    assert len(t_data["pii_redaction_proof"]) >= 2
    assert Decimal(t_data["cost_breakdown_inr"]["ivr_buffer"]) > Decimal("0.00")

    # Assert 8kHz IVR message landed in /api/simulated-inbox with <250 chars
    inbox_resp = client.get(f"/api/simulated-inbox?job_bag_id={DEMO_BAG_BANGLE_ID}&channel=IVR_8KHZ")
    assert inbox_resp.status_code == 200
    msgs = inbox_resp.json()["messages"]
    assert len(msgs) >= 1
    assert msgs[0]["char_count"] < 250
    assert msgs[0]["sandbox_badge"] == "[SIMULATED WHATSAPP / 8kHz PLIVO IVR]"


def test_eval_endpoint_returns_100_percent(client: TestClient) -> None:
    """Verify GET /eval executes all 8 automated checks and achieves 100.0% pass rate."""
    resp = client.get("/eval")
    assert resp.status_code == 200
    scorecard = resp.json()
    assert scorecard["suite"] == "TanchSetu Automated Eval v1"
    assert scorecard["total"] == 8
    assert scorecard["passed"] == 8
    assert scorecard["pass_rate_pct"] == 100.0


def test_media_voice_transcribe_endpoint(client: TestClient) -> None:
    """Verify /api/voice/transcribe decodes base64 safely, extracts raw strings (zero math), and rejects corrupt base64."""
    sample_b64 = "UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA="
    resp = client.post(
        "/api/voice/transcribe",
        json={
            "audio_base64": f"data:audio/wav;base64,{sample_b64}",
            "language_code": "hi-IN",
            "fallback_transcript": "72 gram 22k bangle 3% ghat 15000 majuri",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["transcript"] == "72 gram 22k bangle 3% ghat 15000 majuri"
    assert body["zero_llm_math_enforced"] is True
    assert body["execution_mode"] in {"LIVE_SARVAM", "HYBRID_LIVE_FALLBACK", "LOCAL_FALLBACK"}
    fields = body["extracted_fields"]
    assert fields["gross_g"] == "72"
    assert fields["touch_pct"] == "91.6"
    assert fields["claimed_ghat_value"] == "3"
    assert fields["majuri_inr"] == "15000"
    assert "fine_g" not in fields

    bad_resp = client.post(
        "/api/voice/transcribe",
        json={"audio_base64": "%%%NOT_VALID_BASE64%%%"},
    )
    assert bad_resp.status_code == 400


def test_media_vision_parse_endpoint(client: TestClient) -> None:
    """Verify /api/vision/parse handles both DIGITAL_SCALE and BIS_AHC_VOUCHER payloads."""
    scale_resp = client.post(
        "/api/vision/parse",
        json={
            "image_base64": None,
            "doc_type": "DIGITAL_SCALE",
            "demo_preset": "RETURN",
        },
    )
    assert scale_resp.status_code == 200
    scale_body = scale_resp.json()
    assert scale_body["doc_type"] == "DIGITAL_SCALE"
    assert scale_body["gross_g"] == "69.800"
    assert scale_body["tare_zero_verified"] is True
    assert scale_body["sandbox_badge"] == "[SANDBOX MOCK]"

    ahc_resp = client.post(
        "/api/vision/parse",
        json={
            "image_base64": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
            "doc_type": "BIS_AHC_VOUCHER",
            "demo_preset": "DROP",
        },
    )
    assert ahc_resp.status_code == 200
    ahc_body = ahc_resp.json()
    assert ahc_body["doc_type"] == "BIS_AHC_VOUCHER"
    assert ahc_body["xrf_touch_ppt"] == "908.0"
    assert ahc_body["huid_code"] == "TS26X9"
    assert ahc_body["image_bytes_received"] > 0
    assert ahc_body["sandbox_badge"] == "[SANDBOX MOCK]"


# ---------------------------------------------------------------------------
# Hardening Audit Invariants (a) – (g)
# ---------------------------------------------------------------------------


def test_double_settlement_returns_409_and_invalidates_voice_otp(client: TestClient) -> None:
    """(a) Double-settlement returns HTTP 409 and invalidates voice_otp after first settlement."""
    recon_resp = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/reconcile-return",
        json={
            "returned_gross_g": "69.800",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "majuri_inr": "25000.00",
        },
    )
    assert recon_resp.status_code == 200
    recon_data = recon_resp.json()
    assert recon_data["job_bag"]["status"] == "AWAITING_VOICE_OTP"
    assert recon_data.get("voice_otp") is None
    assert recon_data["job_bag"].get("voice_otp") is None

    otp = _fetch_voice_otp(client, DEMO_BAG_BANGLE_ID)
    assert len(otp) == 4 and otp.isdigit()

    # First settlement succeeds
    first_approve = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/voice-otp-approve",
        json={"voice_otp": otp},
    )
    assert first_approve.status_code == 200
    assert first_approve.json()["job_bag"]["status"] == "SETTLED"

    # voice_otp must be invalidated (cleared) in SQLite immediately upon settlement
    settled_row = _get_db_row("job_bags", "job_bag_id", DEMO_BAG_BANGLE_ID)
    for col in ("voice_otp", "voice_otp_hash", "pending_voice_otp", "voice_otp_code"):
        if col in settled_row:
            assert settled_row[col] in (None, "")

    # Replay / double-settlement with the previously valid OTP must return HTTP 409
    second_approve = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/voice-otp-approve",
        json={"voice_otp": otp},
    )
    assert second_approve.status_code == 409

    # Cumulative FY majuri must only reflect a single ₹25,000 settlement (₹80k + ₹25k = ₹105k)
    ledger = client.get(f"/api/karigars/{DEMO_KARIGAR_RAMESH_ID}/ledger").json()
    assert ledger["cumulative_fy_majuri_inr"] == "105000.00"


def test_negative_net_payout_clamps_upi_to_zero_and_emits_shortfall(client: TestClient) -> None:
    """(b) Retroactive TDS > current bill clamps upi_payout_inr == '0.00' & emits shortfall_recoverable_inr without HTTP 500."""
    # Step 1: Advance Ramesh from ₹80,000 -> ₹95,000 (still <= ₹1,00,000 threshold, ₹0 TDS)
    issue_resp = client.post(
        "/api/job-bags/issue",
        json={
            "shop_id": DEMO_SHOP_ID,
            "karigar_id": DEMO_KARIGAR_RAMESH_ID,
            "issued_gross_g": "50.000",
            "issued_touch_pct": "91.6",
            "idempotency_key": "550e8400-e29b-41d4-a716-446655440201",
        },
    )
    assert issue_resp.status_code == 200
    mid_bag_id = issue_resp.json()["job_bag"]["job_bag_id"]

    mid_recon = client.post(
        f"/api/job-bags/{mid_bag_id}/reconcile-return",
        json={
            "returned_gross_g": "48.500",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "majuri_inr": "15000.00",
        },
    )
    assert mid_recon.status_code == 200
    assert mid_recon.json()["tds"]["tds_amount_inr"] == "0.00"

    mid_otp = _fetch_voice_otp(client, mid_bag_id)
    mid_settle = client.post(
        f"/api/job-bags/{mid_bag_id}/voice-otp-approve",
        json={"voice_otp": mid_otp},
    )
    assert mid_settle.status_code == 200
    assert mid_settle.json()["job_bag"]["status"] == "SETTLED"

    # Step 2: Reconcile Ramesh's bangle bag for ₹10,000 -> crosses ₹1,00,000 (₹1,05,000 total).
    # 20% retroactive Section 397 TDS = ₹21,000 > ₹10,000 current bill -> ₹11,000 shortfall.
    trap_recon = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/reconcile-return",
        json={
            "returned_gross_g": "69.800",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "majuri_inr": "10000.00",
        },
    )
    assert trap_recon.status_code == 200
    trap_tds = trap_recon.json()["tds"]
    assert trap_tds["retroactive_crossing_trap"] is True
    assert trap_tds["tds_amount_inr"] == "21000.00"
    assert trap_tds["upi_payout_inr"] == "0.00"
    assert trap_tds["shortfall_recoverable_inr"] == "11000.00"

    # Step 3: Voice-OTP settlement must complete cleanly without HTTP 500 and clamp UPI payout to ₹0.00
    trap_otp = _fetch_voice_otp(client, DEMO_BAG_BANGLE_ID)
    trap_approve = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/voice-otp-approve",
        json={"voice_otp": trap_otp},
    )
    assert trap_approve.status_code == 200
    approved = trap_approve.json()
    assert approved["job_bag"]["status"] == "SETTLED"

    payout = approved["payout"]
    for key in ("upi_payout_inr", "amount_inr", "net_payable_inr"):
        if key in payout and payout[key] is not None:
            assert Decimal(str(payout[key])) == Decimal("0.00")
    if "shortfall_recoverable_inr" in approved:
        assert approved["shortfall_recoverable_inr"] == "11000.00"


def test_doot_repeat_verify_returns_409_and_failing_xrf_stays_paused_anomaly(client: TestClient) -> None:
    """(c) Doot repeat-verify returns HTTP 409 without duplicate commission; failing >5 ppt XRF stays PAUSED_ANOMALY."""
    # Part 1: Trigger anomaly on Subhash's bag -> verify once -> repeat-verify returns HTTP 409
    recon1 = client.post(
        f"/api/job-bags/{DEMO_BAG_AGED_ID}/reconcile-return",
        json={
            "returned_gross_g": "97.000",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "4.5",
            "xrf_touch_ppt": "908.0",
            "majuri_inr": "15000.00",
        },
    )
    assert recon1.status_code == 200
    assert recon1.json()["job_bag"]["status"] == "PAUSED_ANOMALY"
    token1 = recon1.json()["doot_bundle"]["case_token"]

    first_verify = client.post(
        f"/api/doot/case/{token1}/verify",
        json={
            "doot_id": "DOOT_RAIPUR_01",
            "reweigh_gross_g": "97.100",
            "verified_xrf_touch_pct": "91.50",
            "notes": "Initial verified AHC re-assay.",
        },
    )
    assert first_verify.status_code == 200
    assert first_verify.json()["verification"]["new_status"] == "DOOT_VERIFIED"
    assert first_verify.json()["verification"]["commission_credited_inr"] == "279.65"

    ledger_before = client.get("/api/doot/ledger").json()
    assert ledger_before["total_commission_inr"] == "279.65"

    # Repeat verification on the already-verified case token must fail with HTTP 409
    repeat_verify = client.post(
        f"/api/doot/case/{token1}/verify",
        json={
            "doot_id": "DOOT_RAIPUR_01",
            "reweigh_gross_g": "97.100",
            "verified_xrf_touch_pct": "91.50",
            "notes": "Duplicate replay attempt.",
        },
    )
    assert repeat_verify.status_code == 409

    # Doot ledger must NOT credit duplicate commission
    ledger_after = client.get("/api/doot/ledger").json()
    assert ledger_after["total_commission_inr"] == "279.65"

    # Part 2: Trigger anomaly on Ramesh's bag -> Doot re-verifies with still-failing >5 ppt XRF -> stays PAUSED_ANOMALY
    recon2 = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/reconcile-return",
        json={
            "returned_gross_g": "69.800",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "xrf_touch_ppt": "908.0",
            "majuri_inr": "15000.00",
        },
    )
    assert recon2.status_code == 200
    assert recon2.json()["job_bag"]["status"] == "PAUSED_ANOMALY"
    token2 = recon2.json()["doot_bundle"]["case_token"]

    # Issued touch is 91.6% (916 ppt); verified 90.50% (905 ppt) is an 11 ppt drop (> 5 ppt tolerance)
    failing_verify = client.post(
        f"/api/doot/case/{token2}/verify",
        json={
            "doot_id": "DOOT_RAIPUR_02",
            "reweigh_gross_g": "69.800",
            "verified_xrf_touch_pct": "90.50",
            "notes": "AHC assay confirms persistent 11 ppt purity drop.",
        },
    )
    assert failing_verify.status_code == 200
    failing_data = failing_verify.json()
    assert failing_data["verification"]["new_status"] == "PAUSED_ANOMALY"
    assert failing_data.get("voice_otp") is None

    # Persisted job bag status must remain PAUSED_ANOMALY and Voice-OTP approval must remain blocked
    bags_by_id = {b["job_bag_id"]: b for b in client.get("/api/job-bags").json()["job_bags"]}
    assert bags_by_id[DEMO_BAG_BANGLE_ID]["status"] == "PAUSED_ANOMALY"
    blocked_otp = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/voice-otp-approve",
        json={"voice_otp": "1234"},
    )
    assert blocked_otp.status_code == 409


def test_form140_excludes_unsettled_includes_tan_and_valid_fy_quarters(client: TestClient) -> None:
    """(d) Form No. 140 excludes AWAITING_VOICE_OTP / OPEN bags, includes tan, and uses valid FY quarters."""
    # 1. Fresh seed: OPEN bags must be excluded; TAN must be present; zero "PRIOR_FY_SETTLED"
    initial_resp = client.get(f"/api/exports/form140/{DEMO_SHOP_ID}")
    assert initial_resp.status_code == 200
    assert "PRIOR_FY_SETTLED" not in initial_resp.text
    f140_initial = initial_resp.json()

    tan = f140_initial.get("tan") or (f140_initial.get("deductor") or {}).get("tan")
    assert isinstance(tan, str) and len(tan.strip()) == 10

    initial_rows = _extract_form140_rows(f140_initial)
    initial_bag_ids = {r.get("job_bag_id") for r in initial_rows if isinstance(r, dict)}
    assert DEMO_BAG_BANGLE_ID not in initial_bag_ids
    assert DEMO_BAG_AGED_ID not in initial_bag_ids
    assert DEMO_BAG_BANGLE_ID not in initial_resp.text
    assert DEMO_BAG_AGED_ID not in initial_resp.text

    for k, v in _iter_nested_kv(f140_initial):
        if "quarter" in k.lower() and isinstance(v, str) and v.strip():
            assert v != "PRIOR_FY_SETTLED"
            assert _VALID_FY_QUARTER_RE.match(v.strip()), f"Invalid FY quarter value: {v!r}"

    # 2. Reconcile Ramesh's bag into AWAITING_VOICE_OTP (unsettled) -> MUST still be excluded from Form 140
    recon_resp = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/reconcile-return",
        json={
            "returned_gross_g": "69.800",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "majuri_inr": "25000.00",
        },
    )
    assert recon_resp.status_code == 200
    assert recon_resp.json()["job_bag"]["status"] == "AWAITING_VOICE_OTP"

    awaiting_resp = client.get(f"/api/exports/form140/{DEMO_SHOP_ID}")
    assert awaiting_resp.status_code == 200
    assert "PRIOR_FY_SETTLED" not in awaiting_resp.text
    f140_awaiting = awaiting_resp.json()
    awaiting_bag_ids = {
        r.get("job_bag_id") for r in _extract_form140_rows(f140_awaiting) if isinstance(r, dict)
    }
    assert DEMO_BAG_BANGLE_ID not in awaiting_bag_ids
    assert DEMO_BAG_AGED_ID not in awaiting_bag_ids
    assert f140_awaiting["totals"]["total_tds_deducted_inr"] == "0.00"

    # 3. Settle via Voice-OTP -> MUST now appear in Form 140 with valid FY quarter and ₹21,000.00 TDS
    otp = _fetch_voice_otp(client, DEMO_BAG_BANGLE_ID)
    approve_resp = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/voice-otp-approve",
        json={"voice_otp": otp},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["job_bag"]["status"] == "SETTLED"

    settled_resp = client.get(f"/api/exports/form140/{DEMO_SHOP_ID}")
    assert settled_resp.status_code == 200
    assert "PRIOR_FY_SETTLED" not in settled_resp.text
    f140_settled = settled_resp.json()
    assert f140_settled["totals"]["total_tds_deducted_inr"] == "21000.00"
    assert DEMO_BAG_BANGLE_ID in settled_resp.text
    assert DEMO_BAG_AGED_ID not in settled_resp.text

    quarters_seen: list[str] = []
    for k, v in _iter_nested_kv(f140_settled):
        if "quarter" in k.lower() and isinstance(v, str) and v.strip():
            quarters_seen.append(v.strip())
            assert v.strip() != "PRIOR_FY_SETTLED"
            assert _VALID_FY_QUARTER_RE.match(v.strip()), f"Invalid FY quarter value: {v!r}"
    assert len(quarters_seen) >= 1


def test_subhash_pan_verifies_as_individual_huf_code_1023(client: TestClient) -> None:
    """(e) Subhash PAN ABCPD1234F verifies as INDIVIDUAL_HUF -> Code 1023 (1.00% TDS)."""
    # Verify Subhash's seeded PAN in SQLite is ABCPD1234F (4th char 'P' = Individual)
    subhash_row = _get_db_row("karigars", "karigar_id", DEMO_KARIGAR_SUBHASH_ID)
    pan_val = subhash_row.get("pan") or subhash_row.get("pan_number")
    assert pan_val == "ABCPD1234F"

    # If mock_dpi exposes a direct PAN verification helper, verify it classifies ABCPD1234F as INDIVIDUAL_HUF
    pan_verifier = next(
        (
            getattr(mock_dpi, name)
            for name in dir(mock_dpi)
            if "pan" in name.lower()
            and ("verif" in name.lower() or "classif" in name.lower() or "lookup" in name.lower())
            and callable(getattr(mock_dpi, name))
        ),
        None,
    )
    direct_pan_verified = False
    if pan_verifier is not None:
        pan_result = pan_verifier("ABCPD1234F")
        assert "INDIVIDUAL_HUF" in json.dumps(pan_result)
        direct_pan_verified = True

    # Reconcile Subhash's bag with ₹35,000 majuri (> ₹30,000 single-payment threshold) -> Code 1023 @ 1.00% = ₹350.00
    recon_resp = client.post(
        f"/api/job-bags/{DEMO_BAG_AGED_ID}/reconcile-return",
        json={
            "returned_gross_g": "97.000",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "xrf_touch_ppt": "916.0",
            "majuri_inr": "35000.00",
        },
    )
    assert recon_resp.status_code == 200
    recon = recon_resp.json()
    assert recon["paused_for_anomaly"] is False
    tds = recon["tds"]
    assert tds["tds_code"] == "1023"
    assert Decimal(str(tds["tds_rate_pct"])) == Decimal("1.00")
    assert tds["tds_amount_inr"] == "350.00"
    assert tds["net_cash_payable_inr"] == "34650.00"

    # Confirm INDIVIDUAL_HUF classification surfaced via direct PAN verifier, reconciliation payload, or traces
    traces_resp = client.get(f"/api/traces?job_bag_id={DEMO_BAG_AGED_ID}")
    assert traces_resp.status_code == 200
    assert (
        direct_pan_verified
        or "INDIVIDUAL_HUF" in recon_resp.text
        or "INDIVIDUAL_HUF" in traces_resp.text
    )


def test_dpdp_revocation_blocks_reconcile_fast_forward_otp_and_timeout_with_403(
    client: TestClient,
) -> None:
    """(f) DPDP revocation blocks reconcile-return, fast-forward, voice-otp-approve, and simulate-timeout with HTTP 403."""
    # 1. Move Ramesh's bag into AWAITING_VOICE_OTP while consent is active, then revoke Ramesh's consent
    prep_recon = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/reconcile-return",
        json={
            "returned_gross_g": "69.800",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "majuri_inr": "15000.00",
        },
    )
    assert prep_recon.status_code == 200
    assert prep_recon.json()["job_bag"]["status"] == "AWAITING_VOICE_OTP"
    valid_ramesh_otp = _fetch_voice_otp(client, DEMO_BAG_BANGLE_ID)

    ramesh_consent = client.post(
        "/api/dpdp/consent",
        json={
            "subject_id": DEMO_KARIGAR_RAMESH_ID,
            "language": "hi",
            "purpose_id": "PURP_BULLION_LEDGER",
            "voice_transcript": "Haan, ledger ke liye sammati hai.",
        },
    )
    assert ramesh_consent.status_code == 200
    ramesh_revoke = client.post(f"/api/dpdp/consent/{ramesh_consent.json()['consent_id']}/revoke")
    assert ramesh_revoke.status_code == 200
    assert ramesh_revoke.json()["status"] == "REVOKED"

    # voice-otp-approve MUST return HTTP 403 even with a valid OTP on an AWAITING_VOICE_OTP bag
    blocked_otp = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/voice-otp-approve",
        json={"voice_otp": valid_ramesh_otp},
    )
    assert blocked_otp.status_code == 403

    # 2. Revoke Subhash's consent while DEMO_BAG_AGED_ID is OPEN
    subhash_consent = client.post(
        "/api/dpdp/consent",
        json={
            "subject_id": DEMO_KARIGAR_SUBHASH_ID,
            "language": "bn",
            "purpose_id": "PURP_BULLION_LEDGER",
            "voice_transcript": "Haan, ami sammati dichhi.",
        },
    )
    assert subhash_consent.status_code == 200
    subhash_revoke = client.post(f"/api/dpdp/consent/{subhash_consent.json()['consent_id']}/revoke")
    assert subhash_revoke.status_code == 200
    assert subhash_revoke.json()["status"] == "REVOKED"

    # reconcile-return MUST return HTTP 403
    blocked_recon = client.post(
        f"/api/job-bags/{DEMO_BAG_AGED_ID}/reconcile-return",
        json={
            "returned_gross_g": "97.000",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "majuri_inr": "15000.00",
        },
    )
    assert blocked_recon.status_code == 403

    # fast-forward MUST return HTTP 403
    blocked_ff = client.post(
        f"/api/job-bags/{DEMO_BAG_AGED_ID}/fast-forward",
        json={"days_offset": 300, "hours_to_deadline": 72},
    )
    assert blocked_ff.status_code == 403

    # simulate-timeout MUST return HTTP 403
    blocked_timeout = client.post(
        "/api/fault-injection/simulate-timeout",
        json={"job_bag_id": DEMO_BAG_AGED_ID},
    )
    assert blocked_timeout.status_code == 403


def test_lyzr_redacted_payload_strips_karigar_name_and_none_pan_and_receives_pre_eval_anomaly(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """(g) Zero plaintext karigar_name or 'NONE' PAN in Lyzr redacted_payload; receives pre-eval anomaly_status & xrf_drop_ppt."""
    captured_payloads = _install_lyzr_payload_spy(monkeypatch)

    # Reconcile Ramesh Swarnakar's bag (no PAN) with an 8.0 ppt XRF drop (916 -> 908 ppt)
    recon_resp = client.post(
        f"/api/job-bags/{DEMO_BAG_BANGLE_ID}/reconcile-return",
        json={
            "returned_gross_g": "69.800",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "xrf_touch_ppt": "908.0",
            "majuri_inr": "25000.00",
        },
    )
    assert recon_resp.status_code == 200
    assert recon_resp.json()["paused_for_anomaly"] is True

    traces_resp = client.get(f"/api/traces?job_bag_id={DEMO_BAG_BANGLE_ID}")
    assert traces_resp.status_code == 200
    traces_data = traces_resp.json()

    observed_payloads: list[dict[str, Any]] = list(captured_payloads)
    for tr in traces_data["traces"]:
        rp = (tr.get("payload") or {}).get("redacted_payload")
        if isinstance(rp, dict):
            observed_payloads.append(rp)

    assert len(observed_payloads) >= 1, "Expected at least one Lyzr redacted_payload to be captured or traced"

    saw_anomaly_status = False
    saw_xrf_drop_ppt = False

    for payload in observed_payloads:
        serialized = json.dumps(payload)
        # Zero plaintext karigar_name in Lyzr redacted_payload
        assert "Ramesh Swarnakar" not in serialized
        assert "Ramesh" not in serialized
        assert "Swarnakar" not in serialized

        for k, v in _iter_nested_kv(payload):
            kl = k.lower()
            # Zero "NONE" PAN in Lyzr redacted_payload
            if "pan" in kl and v is not None:
                assert str(v).strip().upper() != "NONE"
                assert "NONE" not in str(v).upper()
            if kl == "karigar_name":
                assert "ramesh" not in str(v).lower()
            if kl == "anomaly_status" and v is not None:
                status_str = str(v).strip().upper()
                assert status_str not in {"", "NONE", "OK", "CLEAN", "NORMAL"}
                saw_anomaly_status = True
            if kl == "xrf_drop_ppt" and v is not None:
                assert Decimal(str(v)) == Decimal("8.0")
                saw_xrf_drop_ppt = True

    assert saw_anomaly_status, "Lyzr redacted_payload must include pre-evaluated anomaly_status"
    assert saw_xrf_drop_ppt, "Lyzr redacted_payload must include pre-evaluated xrf_drop_ppt == 8.0"

    # Also verify no plaintext name or PAN appears in PII redaction proof / Subhash's Lyzr redacted_payload
    proof_text = json.dumps(traces_data.get("pii_redaction_proof", []))
    assert "Ramesh Swarnakar" not in proof_text
    assert '"NONE"' not in proof_text

    captured_payloads.clear()
    subhash_recon = client.post(
        f"/api/job-bags/{DEMO_BAG_AGED_ID}/reconcile-return",
        json={
            "returned_gross_g": "97.000",
            "stone_carats": "0",
            "laakh_wax_g": "0",
            "returned_touch_pct": "91.6",
            "claimed_ghat_value": "3.0",
            "xrf_touch_ppt": "908.0",
            "majuri_inr": "15000.00",
        },
    )
    assert subhash_recon.status_code == 200
    subhash_traces = client.get(f"/api/traces?job_bag_id={DEMO_BAG_AGED_ID}").json()["traces"]
    subhash_payloads = list(captured_payloads) + [
        tr["payload"]["redacted_payload"]
        for tr in subhash_traces
        if isinstance((tr.get("payload") or {}).get("redacted_payload"), dict)
    ]
    assert len(subhash_payloads) >= 1
    for payload in subhash_payloads:
        serialized = json.dumps(payload)
        assert "Subhash Das" not in serialized
        assert "Subhash" not in serialized
        assert "ABCPD1234F" not in serialized
        assert "9830445566" not in serialized