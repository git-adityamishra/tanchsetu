"""Standalone FastAPI Media Routes for Sarvam Voice (STT + 105B Intent) & Vision Parsing.

Guarantees:
1. Safe base64 decoding (supports optional data-URI prefixes, rejects malformed input with HTTP 400).
2. ZERO LLM MATH: `/api/voice/transcribe` strictly returns raw extracted strings from
   `extract_job_bag_intent_105b`; all bullion, ghat, and tax arithmetic remains in `rules_engine.py`.
3. Seamless live/sandbox execution via `backend/sarvam_bridge.py`.
"""

from __future__ import annotations

import base64
import binascii
from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend import sarvam_bridge

media_router = APIRouter(prefix="/api", tags=["media"])


class VoiceTranscribeRequest(BaseModel):
    audio_base64: Optional[str] = Field(
        default=None,
        description="Optional base64-encoded audio payload (raw or data URI).",
    )
    language_code: str = Field(
        default="hi-IN",
        description="BCP-47 Indian language code supported by Sarvam Saaras v4.",
    )
    fallback_transcript: Optional[str] = Field(
        default=None,
        description="Optional fallback transcript for keyless/offline deterministic demos.",
    )


class VisionParseRequest(BaseModel):
    image_base64: Optional[str] = Field(
        default=None,
        description="Optional base64-encoded image payload (raw or data URI).",
    )
    doc_type: Literal["DIGITAL_SCALE", "BIS_AHC_VOUCHER"] = Field(
        default="DIGITAL_SCALE",
        description="Target document type for weighing scale or BIS AHC XRF voucher parsing.",
    )
    demo_preset: Optional[str] = Field(
        default=None,
        description="Optional deterministic demo preset (e.g., RETURN, 100, DROP, ANOMALY).",
    )


def _decode_base64_safely(raw_b64: Optional[str], field_name: str) -> Optional[bytes]:
    """Safely decode optional base64 input, stripping any RFC 2397 data URI prefix."""
    if raw_b64 is None:
        return None
    stripped = raw_b64.strip()
    if not stripped:
        return None

    if "," in stripped and stripped.lower().startswith("data:"):
        _, stripped = stripped.split(",", 1)

    compact = "".join(stripped.split())
    try:
        return base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid base64 encoding in `{field_name}`.",
        ) from exc


@media_router.post("/voice/transcribe")
def transcribe_voice_endpoint(payload: VoiceTranscribeRequest) -> dict[str, Any]:
    """Transcribe vernacular/codemix audio and extract raw job-bag fields (strictly zero math)."""
    audio_bytes = _decode_base64_safely(payload.audio_base64, "audio_base64")

    stt_result = sarvam_bridge.transcribe_saaras_v4(
        audio_bytes=audio_bytes,
        language_code=payload.language_code,
        fallback_transcript=payload.fallback_transcript,
    )

    short_lang = (payload.language_code.split("-")[0].strip().lower() or "hi")
    intent_result = sarvam_bridge.extract_job_bag_intent_105b(
        redacted_transcript=stt_result["transcript"],
        language=short_lang,
    )

    extracted_fields = {
        "action": str(intent_result["action"]),
        "gross_g": str(intent_result["gross_g"]),
        "touch_pct": str(intent_result["touch_pct"]),
        "stone_carats": str(intent_result["stone_carats"]),
        "laakh_wax_g": str(intent_result["laakh_wax_g"]),
        "claimed_ghat_value": str(intent_result["claimed_ghat_value"]),
        "category": str(intent_result["category"]),
        "majuri_inr": str(intent_result["majuri_inr"]),
    }

    stt_mode = str(stt_result["execution_mode"])
    intent_mode = str(intent_result["execution_mode"])
    combined_execution_mode = (
        "LIVE_SARVAM"
        if stt_mode == "LIVE_SARVAM" and intent_mode == "LIVE_SARVAM"
        else ("HYBRID_LIVE_FALLBACK" if "LIVE_SARVAM" in (stt_mode, intent_mode) else "LOCAL_FALLBACK")
    )

    return {
        "transcript": str(stt_result["transcript"]),
        "language_code": str(stt_result["language_code"]),
        "extracted_fields": extracted_fields,
        "execution_mode": combined_execution_mode,
        "stt_execution_mode": stt_mode,
        "intent_execution_mode": intent_mode,
        "is_simulated": bool(stt_result["is_simulated"] or intent_result["is_simulated"]),
        "sandbox_badge": stt_result.get("sandbox_badge") or intent_result.get("sandbox_badge"),
        "ws_config": stt_result["ws_config"],
        "audio_bytes_received": len(audio_bytes) if audio_bytes else 0,
        "stt_cost_inr": str(stt_result["cost_inr"]),
        "intent_cost_inr": str(intent_result["cost_inr"]),
        "transcribed_at_iso": str(stt_result["transcribed_at_iso"]),
        "extracted_at_iso": str(intent_result["extracted_at_iso"]),
        "zero_llm_math_enforced": True,
    }


@media_router.post("/vision/parse")
def parse_vision_endpoint(payload: VisionParseRequest) -> dict[str, Any]:
    """Parse digital weighing scale photos or BIS AHC XRF vouchers via Sarvam Vision bridge."""
    image_bytes = _decode_base64_safely(payload.image_base64, "image_base64")

    # Map public API enum `BIS_AHC_VOUCHER` to bridge internal token `AHC_VOUCHER`
    bridge_doc_type = (
        "AHC_VOUCHER" if payload.doc_type == "BIS_AHC_VOUCHER" else "DIGITAL_SCALE"
    )

    parsed = sarvam_bridge.parse_scale_or_voucher_vision(
        image_bytes=image_bytes,
        doc_type=bridge_doc_type,
        demo_preset=payload.demo_preset,
    )

    return {
        "doc_type": payload.doc_type,
        "bridge_doc_type": str(parsed["doc_type"]),
        "gross_g": str(parsed["gross_g"]) if "gross_g" in parsed else None,
        "unit": str(parsed["unit"]) if "unit" in parsed else None,
        "tare_zero_verified": parsed.get("tare_zero_verified"),
        "xrf_touch_ppt": str(parsed["xrf_touch_ppt"]) if "xrf_touch_ppt" in parsed else None,
        "huid_code": str(parsed["huid_code"]) if "huid_code" in parsed else None,
        "ahc_center": str(parsed["ahc_center"]) if "ahc_center" in parsed else None,
        "confidence": str(parsed["confidence"]),
        "image_bytes_received": int(parsed["image_bytes_received"]),
        "execution_mode": str(parsed["execution_mode"]),
        "is_simulated": bool(parsed["is_simulated"]),
        "sandbox_badge": parsed.get("sandbox_badge"),
        "cost_inr": str(parsed["cost_inr"]),
        "parsed_at_iso": str(parsed["parsed_at_iso"]),
    }