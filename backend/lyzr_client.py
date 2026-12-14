"""Lyzr Agent Studio PRAMG Orchestrator with Deterministic Retry x3 & HITL Governance.

Implements the 5-stage PRAMG agentic lifecycle:
  P — Perception: Runs `dpdp_consent.redact_pii_for_perception` FIRST so PAN, phone,
                  and `private_vault_gold_g` NEVER reach Lyzr or Sarvam. Emits a
                  DPDP-safe `pii_redaction_proof` list with zero raw PII leakage.
  R — Reasoning:  Calls live Lyzr Agent Studio Inference API inside a deterministic
                  `Loop Until` Retry x3 wrapper with real `latency_ms`, `lyzr_session_id`,
                  and masked `lyzr_agent_id` telemetry. On 3 consecutive failures/timeouts,
                  triggers 8kHz Plivo IVR Fallback + JanAI Doot escalation automatically.
  A — Action:     Executes deterministic `rules_engine.py` Decimal tools (Zero LLM Math).
  M — Memory:     Persists every step & exact INR cost into `pramg_traces` in SQLite.
  G — Governance: Auto-pauses on anomaly (`PAUSED_ANOMALY` -> Doot 6-digit Case Token)
                  and enforces dual-party Voice-OTP before UPI payout.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

from backend.database import (
    get_job_bag,
    get_karigar_settled_fy_totals,
    insert_pramg_trace,
    list_pramg_traces,
    update_job_bag,
    utc_now_iso,
)
from backend.doot_handoff import create_doot_case_token, mask_karigar_name
from backend.dpdp_consent import redact_pii_for_perception
from backend.mock_dpi import dispatch_simulated_message
from backend.rules_engine import (
    COST_IVR_BUFFER_INR,
    COST_LYZR_VPC_INR,
    COST_SARVAM_105B_INR,
    COST_SARVAM_DOC_AI_INR,
    COST_SARVAM_STT_INR,
    COST_SARVAM_TTS_INR,
    COST_WHATSAPP_INR,
    STANDARD_BAG_COST_INR,
    GhatMethod,
    PurityConvention,
    calc_fine_gold_weight,
    calc_ghat_fine_gold,
    calc_karigar_metal_balance,
    calc_net_metal_weight,
    evaluate_anomaly_guardrails,
    evaluate_bis_huid,
    evaluate_gst_job_work,
    evaluate_ita_2025_tds,
    quantize_gold,
    quantize_inr,
)
from backend.sarvam_bridge import (
    extract_job_bag_intent_105b,
    parse_scale_or_voucher_vision,
    synthesize_bulbul_tts,
    transcribe_saaras_v4,
)

load_dotenv()

LYZR_INFERENCE_URL = "https://agent-prod.studio.lyzr.ai/v3/inference/chat/"
MAX_RETRY_ATTEMPTS = 3
DEFAULT_SPOT_RATE_INR = Decimal("12600")
MAX_TTS_ALERT_CHARS = 245

_LOCALIZED_ANOMALY_REASONS: dict[str, dict[str, str]] = {
    "hi": {
        "XRF": "XRF शुद्धता में कमी",
        "GHAT": "घाट सीमा से अधिक",
        "DEFAULT": "वजन या शुद्धता में अंतर",
    },
    "bn": {
        "XRF": "XRF বিশুদ্ধতা কম",
        "GHAT": "ঘাট সীমার বেশি",
        "DEFAULT": "ওজন বা বিশুদ্ধতায় অমিল",
    },
    "kn": {
        "XRF": "XRF ಶುದ್ಧತೆ ಕಡಿಮೆ",
        "GHAT": "ಘಾಟ್ ಮಿತಿಗಿಂತ ಹೆಚ್ಚು",
        "DEFAULT": "ತೂಕ ಅಥವಾ ಶುದ್ಧತೆಯಲ್ಲಿ ವ್ಯತ್ಯಾಸ",
    },
    "te": {
        "XRF": "XRF స్వచ్ఛత తగ్గింది",
        "GHAT": "ఘాట్ పరిమితి మించింది",
        "DEFAULT": "బరువు లేదా స్వచ్ఛతలో తేడా",
    },
    "en": {
        "XRF": "XRF purity drop",
        "GHAT": "excess ghat loss",
        "DEFAULT": "weight or purity mismatch",
    },
}

_LOCALIZED_ALERT_TEMPLATES: dict[str, dict[str, str]] = {
    "issue_challan": {
        "hi": "तंचसेतु बैग {job_bag_id}: {gross_g} ग्राम, {touch_pct}% टंच (फाइन {fine_g} ग्राम) चालान {challan_number} पर जारी।",
        "bn": "তঞ্চসেতু ব্যাগ {job_bag_id}: {gross_g} গ্রাম, {touch_pct}% টাচ (ফাইন {fine_g} গ্রাম) চালান {challan_number}-এ জারি।",
        "kn": "ತಂಚ್‌ಸೇತು ಬ್ಯಾಗ್ {job_bag_id}: {gross_g} ಗ್ರಾಂ, {touch_pct}% ಟಚ್ (ಫೈನ್ {fine_g} ಗ್ರಾಂ) ಚಲನ್ {challan_number} ಅಡಿ ನೀಡಲಾಗಿದೆ.",
        "te": "తంచ్‌సేతు బ్యాగ్ {job_bag_id}: {gross_g} గ్రా, {touch_pct}% టచ్ (ఫైన్ {fine_g} గ్రా) చలాన్ {challan_number} పై జారీ అయింది.",
        "en": "TanchSetu Bag {job_bag_id}: {gross_g}g at {touch_pct}% touch (Fine {fine_g}g) issued on Rule 55 Challan {challan_number}.",
    },
    "anomaly_pause": {
        "hi": "तंचसेतु अलर्ट: बैग {job_bag_id} रोका गया ({reason})। निष्पक्ष XRF जांच के लिए जनएआई दूत को टोकन {case_token} दिखाएं।",
        "bn": "তঞ্চসেতু সতর্কতা: ব্যাগ {job_bag_id} স্থগিত ({reason})। নিরপেক্ষ XRF যাচাইয়ের জন্য জনএআই দূতকে টোকেন {case_token} দেখান।",
        "kn": "ತಂಚ್‌ಸೇತು ಎಚ್ಚರಿಕೆ: ಬ್ಯಾಗ್ {job_bag_id} ತಡೆಯಲಾಗಿದೆ ({reason}). ನಿಷ್ಪಕ್ಷ XRF ಪರೀಕ್ಷೆಗೆ ಜನ್‌ಎಐ ದೂತ್‌ಗೆ ಟೋಕನ್ {case_token} ತೋರಿಸಿ.",
        "te": "తంచ్‌సేతు హెచ్చరిక: బ్యాగ్ {job_bag_id} నిలిపివేయబడింది ({reason}). తటస్థ XRF తనిఖీకి జన్‌ఏఐ దూత్‌కు టోకెన్ {case_token} చూపండి.",
        "en": "TanchSetu Alert: Bag {job_bag_id} paused ({reason}). Show Case Token {case_token} to JanAI Doot for neutral XRF re-weigh.",
    },
    "voice_otp": {
        "hi": "तंचसेतु बैग {job_bag_id} तैयार: नेट {net_metal_g} ग्राम, TDS ₹{tds_inr}, भुगतान ₹{net_pay_inr}। UPI के लिए वॉइस-OTP {voice_otp} बोलें।",
        "bn": "তঞ্চসেতু ব্যাগ {job_bag_id} প্রস্তুত: নেট {net_metal_g} গ্রাম, TDS ₹{tds_inr}, প্রাপ্য ₹{net_pay_inr}। UPI-এর জন্য ভয়েস-OTP {voice_otp} বলুন।",
        "kn": "ತಂಚ್‌ಸೇತು ಬ್ಯಾಗ್ {job_bag_id} ಸಿದ್ಧ: ನೆಟ್ {net_metal_g} ಗ್ರಾಂ, TDS ₹{tds_inr}, ಪಾವತಿ ₹{net_pay_inr}. UPI ಗಾಗಿ ವಾಯ್ಸ್-OTP {voice_otp} ಹೇಳಿ.",
        "te": "తంచ్‌సేతు బ్యాగ్ {job_bag_id} సిద్ధం: నెట్ {net_metal_g} గ్రా, TDS ₹{tds_inr}, చెల్లింపు ₹{net_pay_inr}. UPI కోసం వాయిస్-OTP {voice_otp} చెప్పండి.",
        "en": "TanchSetu Bag {job_bag_id} ready: Net {net_metal_g}g, TDS Rs {tds_inr}, Net Pay Rs {net_pay_inr}. Speak Voice-OTP {voice_otp} to unlock UPI.",
    },
    "ivr_fallback": {
        "hi": "तंचसेतु अलर्ट: बैग {job_bag_id} के लिए नेटवर्क 3 बार विफल रहा। निष्पक्ष जांच के लिए जनएआई दूत से टोकन {case_token} के साथ मिलें।",
        "bn": "তঞ্চসেতু সতর্কতা: ব্যাগ {job_bag_id}-এর নেটওয়ার্ক ৩ বার ব্যর্থ। নিরপেক্ষ যাচাইয়ের জন্য টোকেন {case_token} নিয়ে জনএআই দূতের কাছে যান।",
        "kn": "ತಂಚ್‌ಸೇತು ಎಚ್ಚರಿಕೆ: ಬ್ಯಾಗ್ {job_bag_id} ನೆಟ್‌ವರ್ಕ್ 3 ಬಾರಿ ವಿಫಲವಾಗಿದೆ. ನಿಷ್ಪಕ್ಷ ಪರಿಶೀಲನೆಗೆ ಟೋಕನ್ {case_token} ಜೊತೆ ಜನ್‌ಎಐ ದೂತ್ ಭೇಟಿಯಾಗಿ.",
        "te": "తంచ్‌సేతు హెచ్చరిక: బ్యాగ్ {job_bag_id} నెట్‌వర్క్ 3 సార్లు విఫలమైంది. తటస్థ తనిఖీ కోసం టోకెన్ {case_token} తో జన్‌ఏఐ దూత్‌ను కలవండి.",
        "en": "TanchSetu Alert: Network retry failed 3 times for bag {job_bag_id}. Visit JanAI Doot with Case Token {case_token} for neutral verification.",
    },
}


def _measure_ms(start_perf: float) -> float:
    """Compute elapsed wall-clock latency in milliseconds."""
    return round((time.perf_counter() - start_perf) * 1000.0, 2)


def _new_trace_id() -> str:
    """Generate a unique trace identifier."""
    return f"TRC-{secrets.token_hex(6).upper()}"


def _generate_voice_otp() -> str:
    """Generate a 4-digit numeric dual-party Voice-OTP."""
    return f"{secrets.randbelow(9000) + 1000}"


def _normalize_lang(lang: str | None) -> str:
    """Normalize language tag (e.g., 'hi-IN' -> 'hi') to a supported template key."""
    code = (lang or "en").strip().lower().split("-")[0]
    return code if code in {"hi", "bn", "kn", "te", "en"} else "en"


def _localize_anomaly_reasons(reason_codes: list[str], lang: str | None) -> str:
    """Translate raw anomaly enum codes into concise regional phrases."""
    lang_key = _normalize_lang(lang)
    labels = _LOCALIZED_ANOMALY_REASONS[lang_key]
    localized: list[str] = []
    for code in reason_codes:
        upper = str(code or "").upper()
        if "XRF" in upper or "PURITY" in upper or "TOUCH" in upper:
            phrase = labels["XRF"]
        elif "GHAT" in upper or "LOSS" in upper or "WASTAGE" in upper:
            phrase = labels["GHAT"]
        else:
            phrase = labels["DEFAULT"]
        if phrase not in localized:
            localized.append(phrase)
    return ", ".join(localized) if localized else labels["DEFAULT"]


def _render_localized_alert(alert_type: str, lang: str | None, **kwargs: Any) -> str:
    """Render a localized alert strictly under 250 characters for bulbul:v3 TTS."""
    lang_key = _normalize_lang(lang)
    templates = _LOCALIZED_ALERT_TEMPLATES[alert_type]
    template = templates.get(lang_key, templates["en"])
    rendered = template.format(**kwargs).strip()
    if len(rendered) >= 250:
        return f"{rendered[:MAX_TTS_ALERT_CHARS - 3].rstrip()}..."
    return rendered


def _is_live_sarvam(adapter_result: dict[str, Any] | None) -> bool:
    """Return True only when a Sarvam adapter executed live against Sarvam API."""
    return bool(adapter_result and adapter_result.get("execution_mode") == "LIVE_SARVAM")


def _finalize_costs(components: dict[str, Decimal]) -> tuple[dict[str, str], Decimal]:
    """Return itemized non-zero cost_components dict whose values sum exactly to cost_inr."""
    itemized: dict[str, str] = {}
    total = Decimal("0.00")
    for key, raw_amount in components.items():
        amt = quantize_inr(raw_amount)
        if amt > Decimal("0.00"):
            itemized[key] = str(amt)
            total += amt
    return itemized, quantize_inr(total)


def _map_category_to_bis_article_type(category: str | None) -> str:
    """Map job-bag jewellery category to valid BisArticleType enum values."""
    normalized = (category or "").strip().upper()
    if any(k in normalized for k in ("KUNDAN", "POLKI", "JADAU")):
        return "KUNDAN_POLKI_JADAU"
    if "WIP" in normalized or "WORK_IN_PROGRESS" in normalized:
        return "WIP"
    return "STANDARD_JEWELLERY"


def _resolve_allowed_ghat_band(
    category: str,
    custom_bands: dict[str, list[Any]] | None,
    anomaly_eval: Any,
) -> list[str] | str | None:
    """Resolve allowed ghat band for Lyzr context without breaking zero-float Decimal guards."""
    band = getattr(anomaly_eval, "allowed_ghat_band", None)
    if band is not None:
        if isinstance(band, (list, tuple)):
            return [str(x) for x in band]
        return str(band)

    key = (category or "").strip()
    if custom_bands:
        for candidate in (key, key.upper(), key.lower()):
            if candidate in custom_bands:
                val = custom_bands[candidate]
                return [str(x) for x in val] if isinstance(val, (list, tuple)) else str(val)

    from backend import rules_engine as _re

    for attr_name in ("DEFAULT_GHAT_BANDS", "CATEGORY_GHAT_BANDS", "GHAT_BANDS"):
        table = getattr(_re, attr_name, None)
        if isinstance(table, dict):
            for candidate in (key, key.upper(), key.lower()):
                if candidate in table:
                    val = table[candidate]
                    return [str(x) for x in val] if isinstance(val, (list, tuple)) else str(val)
    return None


def _extract_fy_totals(
    fy_totals: Any,
    fallback_cumulative: Decimal,
) -> tuple[Decimal, Decimal]:
    """Extract (prior_fy_cumulative_inr, prior_tds_deducted_inr) as quantized Decimals."""
    if isinstance(fy_totals, dict):
        raw_cum = fy_totals.get("prior_fy_cumulative_inr")
        if raw_cum is None:
            raw_cum = fy_totals.get("cumulative_fy_majuri_inr")
        if raw_cum is None:
            raw_cum = fallback_cumulative

        raw_tds = fy_totals.get("prior_tds_deducted_inr")
        if raw_tds is None:
            raw_tds = fy_totals.get("tds_deducted_inr")
        if raw_tds is None:
            raw_tds = Decimal("0.00")

        return quantize_inr(Decimal(str(raw_cum))), quantize_inr(Decimal(str(raw_tds)))

    cum_val, tds_val = fy_totals
    settled_cum = quantize_inr(Decimal(str(cum_val if cum_val is not None else Decimal("0.00"))))
    fb_cum = quantize_inr(Decimal(str(fallback_cumulative if fallback_cumulative is not None else Decimal("0.00"))))
    return (
        max(settled_cum, fb_cum),
        quantize_inr(Decimal(str(tds_val if tds_val is not None else Decimal("0.00")))),
    )


def _parse_custom_ghat_bands(shop: dict[str, Any]) -> dict[str, list[Any]] | None:
    """Decode custom_ghat_bands_json stored on shop record, if present."""
    raw = shop.get("custom_ghat_bands_json")
    if not raw:
        return None
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _safe_masked_token(candidate: Any, fallback_token: str) -> str:
    """Guarantee proof entries ONLY emit bracketed redaction tokens, never raw values."""
    text = str(candidate or "").strip()
    if text.startswith("[") and text.endswith("]"):
        return text
    return fallback_token


def _build_pii_redaction_proof(
    raw_payload: dict[str, Any],
    redacted_payload: dict[str, Any],
) -> list[dict[str, str]]:
    """Build DPDP-safe before/after masking proof without ever storing raw PII in SQLite."""
    proof: list[dict[str, str]] = []

    if "karigar_pan" in raw_payload:
        raw_pan = str(raw_payload.get("karigar_pan") or "").strip().upper()
        if raw_pan and raw_pan != "NONE":
            after_pan = _safe_masked_token(redacted_payload.get("karigar_pan"), "[PAN_TOKEN_1]")
            before_pan = "10-char Indian PAN (redacted from logs)"
        else:
            after_pan = "[NO_PAN_REDACTED]"
            before_pan = "PAN Status (none on file — withheld from LLM)"
        proof.append(
            {
                "field": "karigar_pan",
                "before_type": before_pan,
                "after_token": after_pan,
            }
        )

    if "karigar_phone" in raw_payload:
        proof.append(
            {
                "field": "karigar_phone",
                "before_type": "10-digit Indian Mobile Number (redacted from logs)",
                "after_token": _safe_masked_token(
                    redacted_payload.get("karigar_phone"), "[PHONE_TOKEN_1]"
                ),
            }
        )

    if "private_vault_gold_g" in raw_payload:
        proof.append(
            {
                "field": "private_vault_gold_g",
                "before_type": "Shop Vault Total (redacted from logs)",
                "after_token": _safe_masked_token(
                    redacted_payload.get("private_vault_gold_g"), "[VAULT_REDACTED]"
                ),
            }
        )

    return proof


class PramgOrchestrator:
    """Deterministic PRAMG orchestrator bridging Lyzr Agent Studio, Sarvam AI, and rules_engine."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = db_path
        self.lyzr_api_key = os.getenv("LYZR_API_KEY", "").strip() or None
        self.lyzr_agent_id = os.getenv("LYZR_AGENT_ID", "").strip() or None

    def _masked_lyzr_agent_id(self) -> str:
        """Return masked Lyzr agent ID (last 6 chars) when live, or LOCAL_FALLBACK."""
        if not (self.lyzr_api_key and self.lyzr_agent_id):
            return "LOCAL_FALLBACK"
        if len(self.lyzr_agent_id) <= 6:
            return self.lyzr_agent_id
        return f"***{self.lyzr_agent_id[-6:]}"

    def _log_trace(
        self,
        job_bag_id: str,
        step_name: str,
        payload: dict[str, Any],
        cost_inr: Decimal = Decimal("0.00"),
    ) -> dict[str, Any]:
        """Persist a single auditable PRAMG trace record into SQLite."""
        if "cost_components" not in payload:
            payload = {**payload, "cost_components": {}}
        return insert_pramg_trace(
            self.db_path,
            trace_id=_new_trace_id(),
            job_bag_id=job_bag_id,
            step_name=step_name,
            payload=payload,
            cost_inr=quantize_inr(cost_inr),
        )

    def _run_perception(
        self,
        job_bag_id: str,
        raw_payload: dict[str, Any],
        cost_inr: Decimal = Decimal("0.00"),
        stt_result: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        """Stage P (Perception): Redact PAN, phone, and private_vault_gold_g BEFORE LLM."""
        t0 = time.perf_counter()
        redacted_payload, token_map = redact_pii_for_perception(raw_payload)
        pii_redaction_proof = _build_pii_redaction_proof(raw_payload, redacted_payload)
        masked_categories = sorted({tok.split("_TOKEN_")[0].lstrip("[") for tok in token_map})
        perception_latency_ms = _measure_ms(t0)

        stt_live = _is_live_sarvam(stt_result)
        effective_stt_cost = quantize_inr(cost_inr) if stt_live else Decimal("0.00")
        cost_components, final_cost = _finalize_costs({"sarvam_stt": effective_stt_cost})
        execution_mode = "LIVE_SARVAM" if stt_live else "DETERMINISTIC_LOCAL"

        trace_payload: dict[str, Any] = {
            "stage": "P",
            "execution_mode": execution_mode,
            "pii_redacted": True,
            "masked_token_count": len(token_map),
            "masked_categories": masked_categories,
            "pii_redaction_proof": pii_redaction_proof,
            "redacted_payload": redacted_payload,
            "latency_ms": stt_result["latency_ms"] if stt_result else perception_latency_ms,
            "cost_components": cost_components,
        }
        if stt_result:
            trace_payload["sarvam_model"] = stt_result.get("sarvam_model", "saaras:v4")
            trace_payload["stt_execution_mode"] = stt_result.get("execution_mode", "LOCAL_FALLBACK")

        trace = self._log_trace(
            job_bag_id=job_bag_id,
            step_name="P_PERCEPTION_PII_REDACT",
            payload=trace_payload,
            cost_inr=final_cost,
        )
        return redacted_payload, token_map, trace

    def _invoke_lyzr_once(
        self,
        job_bag_id: str,
        user_id: str,
        redacted_context: dict[str, Any],
        simulate_timeout: bool = False,
    ) -> tuple[str, dict[str, Any], float]:
        """Execute one Reasoning attempt against Live Lyzr Studio or deterministic local planner."""
        t0 = time.perf_counter()
        if simulate_timeout:
            raise TimeoutError("Simulated Lyzr Agent Studio inference timeout (fault injection).")

        if self.lyzr_api_key and self.lyzr_agent_id:
            headers = {
                "x-api-key": self.lyzr_api_key,
                "Content-Type": "application/json",
            }
            body = {
                "user_id": user_id,
                "agent_id": self.lyzr_agent_id,
                "session_id": job_bag_id,
                "message": json.dumps(redacted_context, default=str, sort_keys=True),
            }
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(LYZR_INFERENCE_URL, headers=headers, json=body)
                resp.raise_for_status()
                data = resp.json()
            return (
                "LIVE_LYZR",
                {
                    "agent_response": data.get("response") or data.get("message") or data,
                    "planned_tools": ["rules_engine", "dpdp_guard", "hitl_governance"],
                },
                _measure_ms(t0),
            )

        # Deterministic offline/keyless PRAMG planner
        plan = {
            "planner": "TanchSetu-Local-PRAMG-Planner-v1",
            "action": redacted_context.get("action", "PROCESS_JOB_BAG"),
            "zero_llm_math_enforced": True,
            "planned_tools": [
                "rules_engine.calc_net_metal_weight",
                "rules_engine.calc_fine_gold_weight",
                "rules_engine.evaluate_anomaly_guardrails",
                "rules_engine.evaluate_ita_2025_tds",
                "rules_engine.evaluate_gst_job_work",
            ],
        }
        return "LOCAL_FALLBACK", plan, _measure_ms(t0)

    def _run_reasoning_with_retry_x3(
        self,
        *,
        job_bag_id: str,
        shop: dict[str, Any],
        karigar: dict[str, Any],
        redacted_context: dict[str, Any],
        simulate_timeout: bool = False,
    ) -> dict[str, Any]:
        """Stage R (Reasoning): Deterministic Loop Until Retry x3 -> 8kHz IVR Fallback -> Doot Escalation."""
        attempt_traces: list[dict[str, Any]] = []
        last_error: str | None = None
        masked_agent_id = self._masked_lyzr_agent_id()

        for attempt in range(1, MAX_RETRY_ATTEMPTS + 1):
            attempt_t0 = time.perf_counter()
            try:
                exec_mode, plan_output, latency_ms = self._invoke_lyzr_once(
                    job_bag_id=job_bag_id,
                    user_id=karigar["karigar_id"],
                    redacted_context=redacted_context,
                    simulate_timeout=simulate_timeout,
                )
                reasoning_cost_components, reasoning_cost = _finalize_costs(
                    {"lyzr_vpc": COST_LYZR_VPC_INR}
                )
                trace = self._log_trace(
                    job_bag_id=job_bag_id,
                    step_name=f"R_REASONING_ATTEMPT_{attempt}",
                    payload={
                        "stage": "R",
                        "attempt": attempt,
                        "max_attempts": MAX_RETRY_ATTEMPTS,
                        "status": "SUCCESS",
                        "execution_mode": exec_mode,
                        "lyzr_session_id": job_bag_id,
                        "lyzr_agent_id": masked_agent_id,
                        "latency_ms": latency_ms,
                        "plan": plan_output,
                        "cost_components": reasoning_cost_components,
                    },
                    cost_inr=reasoning_cost,
                )
                attempt_traces.append(trace)
                return {
                    "succeeded": True,
                    "execution_mode": exec_mode,
                    "attempts_used": attempt,
                    "lyzr_session_id": job_bag_id,
                    "lyzr_agent_id": masked_agent_id,
                    "latency_ms": latency_ms,
                    "plan": plan_output,
                    "fallback_triggered": False,
                    "ivr_message": None,
                    "doot_bundle": None,
                    "traces": attempt_traces,
                }
            except Exception as exc:
                last_error = str(exc)
                err_latency_ms = _measure_ms(attempt_t0)
                if simulate_timeout:
                    err_exec_mode = "FAULT_INJECTED"
                else:
                    err_exec_mode = (
                        "LIVE_LYZR" if (self.lyzr_api_key and self.lyzr_agent_id) else "LOCAL_FALLBACK"
                    )
                err_trace = self._log_trace(
                    job_bag_id=job_bag_id,
                    step_name=f"R_REASONING_ATTEMPT_{attempt}",
                    payload={
                        "stage": "R",
                        "attempt": attempt,
                        "max_attempts": MAX_RETRY_ATTEMPTS,
                        "status": "FAILED_TIMEOUT",
                        "execution_mode": err_exec_mode,
                        "lyzr_session_id": job_bag_id,
                        "lyzr_agent_id": masked_agent_id,
                        "latency_ms": err_latency_ms,
                        "error": last_error,
                        "cost_components": {},
                    },
                    cost_inr=Decimal("0.00"),
                )
                attempt_traces.append(err_trace)

        # All 3 attempts failed -> Automatic 8kHz IVR Fallback + JanAI Doot Escalation
        doot_bundle = create_doot_case_token(self.db_path, job_bag_id)
        pause_reason = (
            f"LYZR_RETRY_X3_EXHAUSTED: {last_error}; auto-routed to 8kHz IVR & JanAI Doot token {doot_bundle.case_token}"
        )
        update_job_bag(
            self.db_path,
            job_bag_id,
            status="PAUSED_ANOMALY",
            pause_reason=pause_reason,
        )

        lang = karigar.get("preferred_language") or shop.get("default_language") or "hi"
        masked_name = mask_karigar_name(karigar["name"])
        ivr_script = _render_localized_alert(
            "ivr_fallback",
            lang,
            job_bag_id=job_bag_id,
            case_token=doot_bundle.case_token,
        )
        tts_out = synthesize_bulbul_tts(ivr_script, language_code=f"{lang}-IN" if len(lang) == 2 else lang)
        ivr_msg = dispatch_simulated_message(
            channel="IVR_8KHZ",
            recipient_masked=f"{masked_name} (Phone Masked)",
            language=lang,
            text=tts_out["text"],
            job_bag_id=job_bag_id,
        )

        tts_live = _is_live_sarvam(tts_out)
        ivr_cost_components, ivr_total_cost = _finalize_costs(
            {
                "sarvam_tts": COST_SARVAM_TTS_INR if tts_live else Decimal("0.00"),
                "ivr_buffer": COST_IVR_BUFFER_INR,
            }
        )

        ivr_trace = self._log_trace(
            job_bag_id=job_bag_id,
            step_name="R_FALLBACK_IVR_8KHZ",
            payload={
                "stage": "R_FALLBACK",
                "execution_mode": tts_out.get("execution_mode", "LOCAL_FALLBACK"),
                "trigger": "RETRY_X3_EXHAUSTED",
                "ivr_message_id": ivr_msg["message_id"],
                "ivr_char_count": ivr_msg["char_count"],
                "ivr_script": ivr_msg["text"],
                "sarvam_model": tts_out["sarvam_model"],
                "tts_char_count": tts_out["tts_char_count"],
                "within_250_char_cap": tts_out["within_250_char_cap"],
                "latency_ms": tts_out["latency_ms"],
                "cost_components": ivr_cost_components,
            },
            cost_inr=ivr_total_cost,
        )
        doot_trace = self._log_trace(
            job_bag_id=job_bag_id,
            step_name="G_ESCALATE_DOOT_TIMEOUT",
            payload={
                "stage": "G",
                "execution_mode": "DETERMINISTIC_LOCAL",
                "new_status": "PAUSED_ANOMALY",
                "doot_case_token": doot_bundle.case_token,
                "reason": pause_reason,
                "latency_ms": 0.0,
                "cost_components": {},
            },
            cost_inr=Decimal("0.00"),
        )
        attempt_traces.extend([ivr_trace, doot_trace])

        return {
            "succeeded": False,
            "execution_mode": "LOCAL_FALLBACK",
            "attempts_used": MAX_RETRY_ATTEMPTS,
            "lyzr_session_id": job_bag_id,
            "lyzr_agent_id": masked_agent_id,
            "plan": None,
            "fallback_triggered": True,
            "ivr_message": ivr_msg,
            "doot_bundle": doot_bundle.model_dump(mode="json"),
            "pause_reason": pause_reason,
            "traces": attempt_traces,
        }

    # -----------------------------------------------------------------------
    # Pipeline 1: Job-Bag Issue (Voice / Scale Photo / Structured)
    # -----------------------------------------------------------------------

    def run_issue_pipeline(
        self,
        *,
        job_bag_id: str,
        shop: dict[str, Any],
        karigar: dict[str, Any],
        raw_voice_transcript: str | None = None,
        scale_demo_preset: str | None = None,
        simulate_timeout: bool = False,
    ) -> dict[str, Any]:
        """Execute full PRAMG pipeline for a newly created job bag."""
        bag = get_job_bag(self.db_path, job_bag_id)
        assert bag is not None

        lang = karigar.get("preferred_language") or shop.get("default_language") or "hi"
        lang_code = f"{lang}-IN" if len(lang) == 2 else lang

        # Optional Sarvam STT + Vision inputs
        stt_result = None
        if raw_voice_transcript:
            stt_result = transcribe_saaras_v4(None, language_code=lang_code, fallback_transcript=raw_voice_transcript)

        vision_result = None
        if scale_demo_preset:
            vision_result = parse_scale_or_voucher_vision(
                None, doc_type="DIGITAL_SCALE", demo_preset=scale_demo_preset
            )

        # Stage P — Perception (PII redaction BEFORE any LLM/Lyzr call)
        raw_perception_payload = {
            "action": "ISSUE_JOB_BAG",
            "job_bag_id": job_bag_id,
            "shop_name": shop["shop_name"],
            "private_vault_gold_g": str(shop["private_vault_gold_g"]),
            "karigar_name": karigar["name"],
            "karigar_phone": karigar["phone"],
            "karigar_pan": karigar["pan"] or "NONE",
            "category": bag["category"],
            "issued_gross_g": str(bag["issued_gross_g"]),
            "issued_touch_pct": str(bag["issued_touch_pct"]),
            "transcript": stt_result["transcript"] if stt_result else "",
        }
        perception_cost = COST_SARVAM_STT_INR if _is_live_sarvam(stt_result) else Decimal("0.00")
        redacted_payload, token_map, _ = self._run_perception(
            job_bag_id=job_bag_id,
            raw_payload=raw_perception_payload,
            cost_inr=perception_cost,
            stt_result=stt_result,
        )

        # Optional Sarvam 105B intent extraction strictly on redacted transcript
        intent_result = None
        if stt_result:
            intent_result = extract_job_bag_intent_105b(
                redacted_transcript=redacted_payload["transcript"],
                language=lang,
            )

        # Stage R — Reasoning / Planning with Retry x3
        reasoning = self._run_reasoning_with_retry_x3(
            job_bag_id=job_bag_id,
            shop=shop,
            karigar=karigar,
            redacted_context=redacted_payload,
            simulate_timeout=simulate_timeout,
        )
        if reasoning["fallback_triggered"]:
            traces = list_pramg_traces(self.db_path, job_bag_id)
            return {
                "job_bag": get_job_bag(self.db_path, job_bag_id),
                "execution_mode": reasoning["execution_mode"],
                "fallback_triggered": True,
                "doot_bundle": reasoning["doot_bundle"],
                "ivr_message": reasoning["ivr_message"],
                "challan": None,
                "whatsapp_receipt": None,
                "tts": None,
                "vision": vision_result,
                "intent": intent_result,
                "pii_tokens_masked": len(token_map),
                "traces": traces,
            }

        # Stage A — Deterministic Action (rules_engine.py only)
        action_t0 = time.perf_counter()
        gst_eval = evaluate_gst_job_work(
            issued_date=bag["issued_at_iso"],
            as_of_date=bag["issued_at_iso"],
            net_gold_g=bag["issued_gross_g"],
            touch_pct=bag["issued_touch_pct"],
            spot_rate_per_g=DEFAULT_SPOT_RATE_INR,
            karigar_gst_registered=karigar["gst_registered"],
            majuri_bill_inr=Decimal("0.00"),
            shop_turnover_inr=shop["prev_fy_turnover_inr"],
        )

        challan_payload = {
            "challan_number": bag["challan_number"],
            "statute": gst_eval.challan_statute,
            "copy_requirement": gst_eval.challan_copy_requirement,
            "tax_status": gst_eval.challan_tax_status,
            "hsn_code": "7108",
            "eway_bill_exempt": gst_eval.eway_bill_exempt,
            "issued_gross_g": str(bag["issued_gross_g"]),
            "issued_touch_pct": str(bag["issued_touch_pct"]),
            "issued_fine_g": str(bag["issued_fine_g"]),
            "purity_convention": shop["settlement_purity_convention"],
            "ghat_method": shop["ghat_method"],
            "issued_at_iso": bag["issued_at_iso"],
        }

        intent_live = _is_live_sarvam(intent_result)
        vision_live = _is_live_sarvam(vision_result)
        action_cost_components, action_cost = _finalize_costs(
            {
                "sarvam_105b": COST_SARVAM_105B_INR if intent_live else Decimal("0.00"),
                "sarvam_doc_ai": COST_SARVAM_DOC_AI_INR if vision_live else Decimal("0.00"),
            }
        )
        action_exec_mode = "LIVE_SARVAM" if (intent_live or vision_live) else "DETERMINISTIC_LOCAL"

        action_latency_ms = round(
            _measure_ms(action_t0)
            + (intent_result["latency_ms"] if intent_result else 0.0)
            + (vision_result["latency_ms"] if vision_result else 0.0),
            2,
        )
        action_model = (
            intent_result["sarvam_model"]
            if intent_live and intent_result
            else (
                vision_result["sarvam_model"]
                if vision_live and vision_result
                else "rules_engine_decimal_v1"
            )
        )

        self._log_trace(
            job_bag_id=job_bag_id,
            step_name="A_ACTION_ISSUE_CHALLAN",
            payload={
                "stage": "A",
                "execution_mode": action_exec_mode,
                "challan": challan_payload,
                "gst_clock_status": gst_eval.clock_status.value,
                "vision": vision_result,
                "sarvam_model": action_model,
                "latency_ms": action_latency_ms,
                "cost_components": action_cost_components,
            },
            cost_inr=action_cost,
        )

        # Vernacular TTS summary (<250 chars) + Simulated WhatsApp receipt
        summary_text = _render_localized_alert(
            "issue_challan",
            lang,
            job_bag_id=job_bag_id,
            gross_g=bag["issued_gross_g"],
            touch_pct=bag["issued_touch_pct"],
            fine_g=bag["issued_fine_g"],
            challan_number=bag["challan_number"],
        )
        tts_out = synthesize_bulbul_tts(summary_text, language_code=lang_code)
        wa_receipt = dispatch_simulated_message(
            channel="WHATSAPP",
            recipient_masked=f"{mask_karigar_name(karigar['name'])} (Phone Masked)",
            language=lang,
            text=tts_out["text"],
            job_bag_id=job_bag_id,
        )

        commit_cost_components, commit_cost = _finalize_costs(
            {
                "sarvam_tts": COST_SARVAM_TTS_INR if _is_live_sarvam(tts_out) else Decimal("0.00"),
                "whatsapp": COST_WHATSAPP_INR,
            }
        )

        # Stage M & G — Memory commit & Governance summary
        self._log_trace(
            job_bag_id=job_bag_id,
            step_name="M_CASE_MEMORY_COMMIT",
            payload={
                "stage": "M",
                "execution_mode": tts_out["execution_mode"],
                "status": "OPEN",
                "whatsapp_message_id": wa_receipt["message_id"],
                "sarvam_model": tts_out["sarvam_model"],
                "tts_char_count": tts_out["tts_char_count"],
                "within_250_char_cap": tts_out["within_250_char_cap"],
                "latency_ms": tts_out["latency_ms"],
                "standard_bag_cost_benchmark_inr": str(STANDARD_BAG_COST_INR),
                "cost_components": commit_cost_components,
            },
            cost_inr=commit_cost,
        )

        traces = list_pramg_traces(self.db_path, job_bag_id)
        return {
            "job_bag": get_job_bag(self.db_path, job_bag_id),
            "execution_mode": reasoning["execution_mode"],
            "fallback_triggered": False,
            "doot_bundle": None,
            "ivr_message": None,
            "challan": challan_payload,
            "whatsapp_receipt": wa_receipt,
            "tts": tts_out,
            "vision": vision_result,
            "intent": intent_result,
            "pii_tokens_masked": len(token_map),
            "traces": traces,
        }

    # -----------------------------------------------------------------------
    # Pipeline 2: Return Reconciliation, Anomaly Pause, ITA 2025 TDS & Voice-OTP
    # -----------------------------------------------------------------------

    def run_reconcile_return_pipeline(
        self,
        *,
        job_bag_id: str,
        shop: dict[str, Any],
        karigar: dict[str, Any],
        returned_gross_g: Decimal,
        stone_carats: Decimal = Decimal("0.000"),
        laakh_wax_g: Decimal = Decimal("0.000"),
        returned_touch_pct: Decimal,
        claimed_ghat_value: Decimal,
        scrap_fine_g: Decimal = Decimal("0.000"),
        xrf_touch_ppt: Decimal | None = None,
        majuri_inr: Decimal = Decimal("0.00"),
        cash_payment_today_inr: Decimal = Decimal("0.00"),
        spot_rate_per_g: Decimal = DEFAULT_SPOT_RATE_INR,
        simulate_timeout: bool = False,
    ) -> dict[str, Any]:
        """Reconcile karigar gold return via PRAMG, deterministic Decimal math, and HITL governance."""
        bag = get_job_bag(self.db_path, job_bag_id)
        assert bag is not None

        lang = karigar.get("preferred_language") or shop.get("default_language") or "hi"
        lang_code = f"{lang}-IN" if len(lang) == 2 else lang

        # Deterministic rules_engine Pre-Evaluation BEFORE Lyzr Stage R
        action_t0 = time.perf_counter()
        net_metal_g = calc_net_metal_weight(
            gross_g=returned_gross_g,
            stone_carats=stone_carats,
            laakh_wax_g=laakh_wax_g,
        )
        purity_conv = PurityConvention(shop["settlement_purity_convention"])
        finished_fine_g = calc_fine_gold_weight(
            net_g=net_metal_g,
            touch_pct=returned_touch_pct,
            convention=purity_conv,
        )
        ghat_method = GhatMethod(shop["ghat_method"])
        allowed_ghat_fine_g = calc_ghat_fine_gold(
            net_g=net_metal_g,
            touch_pct=returned_touch_pct,
            ghat_value=claimed_ghat_value,
            method=ghat_method,
        )
        karigar_balance_fine_g = calc_karigar_metal_balance(
            total_issued_fine_g=bag["issued_fine_g"],
            finished_fine_g=finished_fine_g,
            scrap_fine_g=scrap_fine_g,
            allowed_ghat_fine_g=allowed_ghat_fine_g,
        )

        # Convert percentage touch to ppt (e.g., 91.6% -> 916.0 ppt)
        expected_touch_ppt = quantize_inr(bag["issued_touch_pct"] * Decimal("10"))
        xrf_drop_ppt: Decimal | None = (
            quantize_inr(expected_touch_ppt - xrf_touch_ppt)
            if xrf_touch_ppt is not None
            else None
        )
        custom_bands = _parse_custom_ghat_bands(shop)
        anomaly_eval = evaluate_anomaly_guardrails(
            category=bag["category"],
            claimed_ghat_pct=claimed_ghat_value,
            expected_touch_ppt=expected_touch_ppt if xrf_touch_ppt is not None else None,
            measured_xrf_ppt=xrf_touch_ppt,
            custom_ghat_bands=custom_bands,
        )
        allowed_ghat_band = _resolve_allowed_ghat_band(
            bag["category"], custom_bands, anomaly_eval
        )

        ghat_value_inr = quantize_inr(allowed_ghat_fine_g * spot_rate_per_g)
        gst_eval = evaluate_gst_job_work(
            issued_date=bag["issued_at_iso"],
            as_of_date=utc_now_iso(),
            net_gold_g=net_metal_g,
            touch_pct=returned_touch_pct,
            spot_rate_per_g=spot_rate_per_g,
            karigar_gst_registered=karigar["gst_registered"],
            majuri_bill_inr=majuri_inr,
            shop_turnover_inr=shop["prev_fy_turnover_inr"],
        )

        fy_totals = get_karigar_settled_fy_totals(
            self.db_path, shop["shop_id"], karigar["karigar_id"]
        )
        prior_fy_cumulative_inr, prior_tds_deducted_inr = _extract_fy_totals(
            fy_totals, karigar["cumulative_fy_majuri_inr"]
        )

        tds_eval = evaluate_ita_2025_tds(
            payer_entity_type=shop["entity_type"],
            payer_prev_fy_turnover_inr=shop["prev_fy_turnover_inr"],
            karigar_entity_type=karigar["entity_type"],
            karigar_pan=karigar["pan"],
            majuri_bill_inr=majuri_inr,
            prior_fy_cumulative_inr=prior_fy_cumulative_inr,
            prior_tds_deducted_inr=prior_tds_deducted_inr,
            ghat_gold_value_inr=ghat_value_inr,
            itemized_gst_inr=gst_eval.job_work_gst_inr,
            cash_payment_today_inr=cash_payment_today_inr,
            spot_rate_per_g=spot_rate_per_g,
        )
        bis_eval = evaluate_bis_huid(
            shop_turnover_inr=shop["prev_fy_turnover_inr"],
            article_weight_g=net_metal_g,
            article_count=1,
            district_mandatory=shop["bis_hallmarking_district_mandatory"],
            expected_touch_ppt=expected_touch_ppt if xrf_touch_ppt is not None else None,
            measured_xrf_ppt=xrf_touch_ppt,
            article_value_inr=quantize_inr(finished_fine_g * spot_rate_per_g),
            article_type=_map_category_to_bis_article_type(bag["category"]),
        )
        pre_eval_latency_ms = _measure_ms(action_t0)

        # Stage P — Perception (PII Redaction FIRST; includes deterministic pre-eval signals for Lyzr)
        raw_payload = {
            "action": "RECONCILE_RETURN",
            "job_bag_id": job_bag_id,
            "shop_name": shop["shop_name"],
            "private_vault_gold_g": str(shop["private_vault_gold_g"]),
            "karigar_name": karigar["name"],
            "karigar_phone": karigar["phone"],
            "karigar_pan": karigar["pan"] or "NONE",
            "category": bag["category"],
            "allowed_ghat_band": allowed_ghat_band,
            "xrf_drop_ppt": str(xrf_drop_ppt) if xrf_drop_ppt is not None else None,
            "anomaly_status": anomaly_eval.status,
            "anomaly_codes": list(anomaly_eval.reason_codes),
            "tds_crossing_trap": bool(tds_eval.retroactive_crossing_trap),
            "returned_gross_g": str(returned_gross_g),
            "stone_carats": str(stone_carats),
            "laakh_wax_g": str(laakh_wax_g),
            "returned_touch_pct": str(returned_touch_pct),
            "claimed_ghat_value": str(claimed_ghat_value),
            "majuri_inr": str(majuri_inr),
        }
        redacted_payload, token_map, _ = self._run_perception(
            job_bag_id=job_bag_id,
            raw_payload=raw_payload,
            cost_inr=Decimal("0.00"),
        )

        # Stage R — Reasoning with Retry x3
        reasoning = self._run_reasoning_with_retry_x3(
            job_bag_id=job_bag_id,
            shop=shop,
            karigar=karigar,
            redacted_context=redacted_payload,
            simulate_timeout=simulate_timeout,
        )
        if reasoning["fallback_triggered"]:
            return {
                "job_bag": get_job_bag(self.db_path, job_bag_id),
                "execution_mode": reasoning["execution_mode"],
                "fallback_triggered": True,
                "paused_for_anomaly": True,
                "doot_bundle": reasoning["doot_bundle"],
                "ivr_message": reasoning["ivr_message"],
                "bullion": None,
                "anomaly": None,
                "tds": None,
                "gst": None,
                "bis": None,
                "voice_otp": None,
                "tts": None,
                "pii_tokens_masked": len(token_map),
                "traces": list_pramg_traces(self.db_path, job_bag_id),
            }

        # Stage A — Deterministic Action Trace & Ledger Update (Zero LLM Math / Zero Sarvam 105B)
        bullion_summary = {
            "returned_gross_g": str(quantize_gold(returned_gross_g)),
            "stone_carats": str(quantize_gold(stone_carats)),
            "laakh_wax_g": str(quantize_gold(laakh_wax_g)),
            "net_metal_g": str(net_metal_g),
            "returned_touch_pct": str(returned_touch_pct),
            "purity_convention": purity_conv.value,
            "finished_fine_g": str(finished_fine_g),
            "ghat_method": ghat_method.value,
            "claimed_ghat_value": str(claimed_ghat_value),
            "allowed_ghat_fine_g": str(allowed_ghat_fine_g),
            "karigar_metal_balance_fine_g": str(karigar_balance_fine_g),
        }

        self._log_trace(
            job_bag_id=job_bag_id,
            step_name="A_ACTION_RULES_ENGINE_RECONCILE",
            payload={
                "stage": "A",
                "execution_mode": "DETERMINISTIC_LOCAL",
                "bullion": bullion_summary,
                "anomaly_status": anomaly_eval.status,
                "anomaly_codes": anomaly_eval.reason_codes,
                "tds_amount_inr": str(tds_eval.tds_amount_inr),
                "retroactive_crossing_trap": tds_eval.retroactive_crossing_trap,
                "gst_clock_status": gst_eval.clock_status.value,
                "sarvam_model": "rules_engine_decimal_v1",
                "latency_ms": pre_eval_latency_ms,
                "cost_components": {},
            },
            cost_inr=Decimal("0.00"),
        )

        # Persist returned measurements
        xrf_pct_value = quantize_inr(xrf_touch_ppt / Decimal("10")) if xrf_touch_ppt is not None else None
        update_job_bag(
            self.db_path,
            job_bag_id,
            returned_gross_g=quantize_gold(returned_gross_g),
            stone_carats=quantize_gold(stone_carats),
            laakh_wax_g=quantize_gold(laakh_wax_g),
            returned_touch_pct=returned_touch_pct,
            claimed_ghat_input=claimed_ghat_value,
            xrf_touch_pct=xrf_pct_value,
        )

        # Stage G — Governance / HITL Branching
        if anomaly_eval.should_pause:
            doot_bundle = create_doot_case_token(self.db_path, job_bag_id)
            pause_reason = "; ".join(f.message for f in anomaly_eval.findings)
            update_job_bag(
                self.db_path,
                job_bag_id,
                status="PAUSED_ANOMALY",
                pause_reason=pause_reason,
            )

            localized_reason = _localize_anomaly_reasons(anomaly_eval.reason_codes, lang)
            alert_text = _render_localized_alert(
                "anomaly_pause",
                lang,
                job_bag_id=job_bag_id,
                reason=localized_reason,
                case_token=doot_bundle.case_token,
            )
            tts_out = synthesize_bulbul_tts(alert_text, language_code=lang_code)
            wa_msg = dispatch_simulated_message(
                channel="WHATSAPP",
                recipient_masked=f"{mask_karigar_name(karigar['name'])} (Phone Masked)",
                language=lang,
                text=tts_out["text"],
                job_bag_id=job_bag_id,
            )

            pause_cost_components, pause_cost = _finalize_costs(
                {
                    "sarvam_tts": COST_SARVAM_TTS_INR if _is_live_sarvam(tts_out) else Decimal("0.00"),
                    "whatsapp": COST_WHATSAPP_INR,
                }
            )

            self._log_trace(
                job_bag_id=job_bag_id,
                step_name="G_GOVERNANCE_PAUSED_ANOMALY",
                payload={
                    "stage": "G",
                    "execution_mode": tts_out["execution_mode"],
                    "new_status": "PAUSED_ANOMALY",
                    "doot_case_token": doot_bundle.case_token,
                    "reason_codes": anomaly_eval.reason_codes,
                    "whatsapp_message_id": wa_msg["message_id"],
                    "sarvam_model": tts_out["sarvam_model"],
                    "tts_char_count": tts_out["tts_char_count"],
                    "within_250_char_cap": tts_out["within_250_char_cap"],
                    "latency_ms": tts_out["latency_ms"],
                    "cost_components": pause_cost_components,
                },
                cost_inr=pause_cost,
            )

            return {
                "job_bag": get_job_bag(self.db_path, job_bag_id),
                "execution_mode": reasoning["execution_mode"],
                "fallback_triggered": False,
                "paused_for_anomaly": True,
                "doot_bundle": doot_bundle.model_dump(mode="json"),
                "ivr_message": None,
                "whatsapp_receipt": wa_msg,
                "bullion": bullion_summary,
                "anomaly": anomaly_eval.model_dump(mode="json"),
                "tds": tds_eval.model_dump(mode="json"),
                "gst": gst_eval.model_dump(mode="json"),
                "bis": bis_eval.model_dump(mode="json"),
                "voice_otp": None,
                "tts": tts_out,
                "pii_tokens_masked": len(token_map),
                "traces": list_pramg_traces(self.db_path, job_bag_id),
            }

        # Clear path -> Generate Dual-Party Voice-OTP and move to AWAITING_VOICE_OTP
        voice_otp = _generate_voice_otp()
        update_job_bag(
            self.db_path,
            job_bag_id,
            status="AWAITING_VOICE_OTP",
            pause_reason=None,
        )

        otp_text = _render_localized_alert(
            "voice_otp",
            lang,
            job_bag_id=job_bag_id,
            net_metal_g=net_metal_g,
            tds_inr=tds_eval.tds_amount_inr,
            net_pay_inr=tds_eval.net_cash_payable_inr,
            voice_otp=voice_otp,
        )
        tts_out = synthesize_bulbul_tts(otp_text, language_code=lang_code)
        wa_msg = dispatch_simulated_message(
            channel="WHATSAPP",
            recipient_masked=f"{mask_karigar_name(karigar['name'])} (Phone Masked)",
            language=lang,
            text=tts_out["text"],
            job_bag_id=job_bag_id,
        )

        otp_cost_components, otp_cost = _finalize_costs(
            {
                "sarvam_tts": COST_SARVAM_TTS_INR if _is_live_sarvam(tts_out) else Decimal("0.00"),
                "whatsapp": COST_WHATSAPP_INR,
            }
        )

        self._log_trace(
            job_bag_id=job_bag_id,
            step_name="G_GOVERNANCE_AWAITING_VOICE_OTP",
            payload={
                "stage": "G",
                "execution_mode": tts_out["execution_mode"],
                "new_status": "AWAITING_VOICE_OTP",
                "voice_otp_issued": True,
                "net_cash_payable_inr": str(tds_eval.net_cash_payable_inr),
                "whatsapp_message_id": wa_msg["message_id"],
                "sarvam_model": tts_out["sarvam_model"],
                "tts_char_count": tts_out["tts_char_count"],
                "within_250_char_cap": tts_out["within_250_char_cap"],
                "latency_ms": tts_out["latency_ms"],
                "cost_components": otp_cost_components,
            },
            cost_inr=otp_cost,
        )

        return {
            "job_bag": get_job_bag(self.db_path, job_bag_id),
            "execution_mode": reasoning["execution_mode"],
            "fallback_triggered": False,
            "paused_for_anomaly": False,
            "doot_bundle": None,
            "ivr_message": None,
            "whatsapp_receipt": wa_msg,
            "bullion": bullion_summary,
            "anomaly": anomaly_eval.model_dump(mode="json"),
            "tds": tds_eval.model_dump(mode="json"),
            "gst": gst_eval.model_dump(mode="json"),
            "bis": bis_eval.model_dump(mode="json"),
            "voice_otp": voice_otp,
            "tts": tts_out,
            "pii_tokens_masked": len(token_map),
            "traces": list_pramg_traces(self.db_path, job_bag_id),
        }

    # -----------------------------------------------------------------------
    # Pipeline 3: Fast-Forward Clock (GST Sec 143 & 72-hr Wedding Check-in)
    # -----------------------------------------------------------------------

    def run_fast_forward_pipeline(
        self,
        *,
        job_bag_id: str,
        shop: dict[str, Any],
        karigar: dict[str, Any],
        days_offset: int = 0,
        hours_to_deadline: int | None = None,
        spot_rate_per_g: Decimal = DEFAULT_SPOT_RATE_INR,
    ) -> dict[str, Any]:
        """Evaluate GST Section 143 clock & 72-hr wedding deadline alert live."""
        t0 = time.perf_counter()
        bag = get_job_bag(self.db_path, job_bag_id)
        assert bag is not None

        issued_dt = datetime.fromisoformat(bag["issued_at_iso"].replace("Z", "+00:00"))
        if days_offset > 0:
            simulated_as_of = issued_dt + timedelta(days=days_offset)
        else:
            simulated_as_of = datetime.now(timezone.utc)

        gst_eval = evaluate_gst_job_work(
            issued_date=issued_dt.date(),
            as_of_date=simulated_as_of.date(),
            net_gold_g=bag["issued_gross_g"],
            touch_pct=bag["issued_touch_pct"],
            spot_rate_per_g=spot_rate_per_g,
            karigar_gst_registered=karigar["gst_registered"],
            majuri_bill_inr=Decimal("0.00"),
            shop_turnover_inr=shop["prev_fy_turnover_inr"],
        )

        wedding_checkin_triggered = hours_to_deadline is not None and hours_to_deadline <= 72
        lang = karigar.get("preferred_language") or shop.get("default_language") or "hi"
        lang_code = f"{lang}-IN" if len(lang) == 2 else lang

        alerts: list[dict[str, Any]] = []
        last_tts: dict[str, Any] | None = None
        live_tts_count = 0
        whatsapp_count = 0
        ivr_count = 0

        if gst_eval.clock_status.value != "COMPLIANT":
            gst_msg_text = (
                f"GST Sec 143 Alert (Day {gst_eval.days_elapsed}) for {job_bag_id}: "
                f"{gst_eval.clock_status.value}. Deemed GST Rs {gst_eval.deemed_supply_gst_inr}, "
                f"Sec 50 Int Rs {gst_eval.section_50_interest_inr}."
            )
            last_tts = synthesize_bulbul_tts(gst_msg_text, language_code=lang_code)
            if _is_live_sarvam(last_tts):
                live_tts_count += 1
            whatsapp_count += 1
            alerts.append(
                dispatch_simulated_message(
                    channel="WHATSAPP",
                    recipient_masked=f"{shop['shop_name']} / {mask_karigar_name(karigar['name'])}",
                    language=lang,
                    text=last_tts["text"],
                    job_bag_id=job_bag_id,
                )
            )

        if wedding_checkin_triggered:
            checkin_text = (
                f"72-hr Wedding Deadline Check-in for {job_bag_id}: {hours_to_deadline}h left. "
                f"Confirm finishing status or request JanAI Doot pickup."
            )
            last_tts = synthesize_bulbul_tts(checkin_text, language_code=lang_code)
            if _is_live_sarvam(last_tts):
                live_tts_count += 1
            ivr_count += 1
            alerts.append(
                dispatch_simulated_message(
                    channel="IVR_8KHZ",
                    recipient_masked=f"{mask_karigar_name(karigar['name'])} (Phone Masked)",
                    language=lang,
                    text=last_tts["text"],
                    job_bag_id=job_bag_id,
                )
            )

        ff_cost_components, ff_cost = _finalize_costs(
            {
                "sarvam_tts": COST_SARVAM_TTS_INR * Decimal(live_tts_count),
                "whatsapp": COST_WHATSAPP_INR * Decimal(whatsapp_count),
                "ivr_buffer": COST_IVR_BUFFER_INR * Decimal(ivr_count),
            }
        )
        ff_exec_mode = "LIVE_SARVAM" if live_tts_count > 0 else "DETERMINISTIC_LOCAL"

        trace_payload: dict[str, Any] = {
            "stage": "A",
            "execution_mode": ff_exec_mode,
            "days_offset": days_offset,
            "simulated_as_of_date": simulated_as_of.date().isoformat(),
            "clock_status": gst_eval.clock_status.value,
            "days_elapsed": gst_eval.days_elapsed,
            "deemed_supply_gst_inr": str(gst_eval.deemed_supply_gst_inr),
            "section_50_interest_inr": str(gst_eval.section_50_interest_inr),
            "wedding_72hr_checkin_triggered": wedding_checkin_triggered,
            "alerts_dispatched": len(alerts),
            "latency_ms": _measure_ms(t0),
            "cost_components": ff_cost_components,
        }
        if last_tts:
            trace_payload["sarvam_model"] = last_tts["sarvam_model"]
            trace_payload["tts_char_count"] = last_tts["tts_char_count"]
            trace_payload["within_250_char_cap"] = last_tts["within_250_char_cap"]

        self._log_trace(
            job_bag_id=job_bag_id,
            step_name="A_ACTION_FAST_FORWARD_CLOCK",
            payload=trace_payload,
            cost_inr=ff_cost,
        )

        return {
            "job_bag_id": job_bag_id,
            "days_offset": days_offset,
            "simulated_as_of_date": simulated_as_of.date().isoformat(),
            "gst_evaluation": gst_eval.model_dump(mode="json"),
            "wedding_72hr_checkin_triggered": wedding_checkin_triggered,
            "alerts_dispatched": alerts,
            "traces": list_pramg_traces(self.db_path, job_bag_id),
        }

    # -----------------------------------------------------------------------
    # Pipeline 4: Standalone Fault-Injection Demo (Retry x3 -> IVR -> Doot)
    # -----------------------------------------------------------------------

    def run_fault_injection_timeout(
        self,
        *,
        job_bag_id: str,
        shop: dict[str, Any],
        karigar: dict[str, Any],
    ) -> dict[str, Any]:
        """Trigger deterministic Retry x3 -> 8kHz IVR Fallback -> Doot Escalation trace."""
        raw_payload = {
            "action": "FAULT_INJECTION_DEMO",
            "job_bag_id": job_bag_id,
            "shop_name": shop["shop_name"],
            "private_vault_gold_g": str(shop["private_vault_gold_g"]),
            "karigar_phone": karigar["phone"],
            "karigar_pan": karigar["pan"] or "NONE",
        }
        redacted_payload, token_map, _ = self._run_perception(
            job_bag_id=job_bag_id,
            raw_payload=raw_payload,
            cost_inr=Decimal("0.00"),
        )
        reasoning = self._run_reasoning_with_retry_x3(
            job_bag_id=job_bag_id,
            shop=shop,
            karigar=karigar,
            redacted_context=redacted_payload,
            simulate_timeout=True,
        )
        return {
            "job_bag_id": job_bag_id,
            "fault_injected": "LYZR_API_TIMEOUT",
            "retry_attempts_logged": reasoning["attempts_used"],
            "lyzr_session_id": reasoning["lyzr_session_id"],
            "lyzr_agent_id": reasoning["lyzr_agent_id"],
            "fallback_triggered": reasoning["fallback_triggered"],
            "ivr_message": reasoning["ivr_message"],
            "doot_bundle": reasoning["doot_bundle"],
            "pause_reason": reasoning.get("pause_reason"),
            "pii_tokens_masked": len(token_map),
            "traces": list_pramg_traces(self.db_path, job_bag_id),
        }