"""DPDP Act 2023 & DPDP Rules 2025 (G.S.R. 846(E)) Consent & Perception PII Guard.

Implements:
1. Standalone vernacular Rule 3 consent notices in hi, bn, kn, te, en with localized purpose labels
   and preserved machine purpose IDs for cryptographic hashing & API backwards compatibility.
2. SHA-256 voice consent receipt generation bound to subject_id, purpose_id, and UTC timestamp.
3. 1-tap consent revocation that immediately blocks further data processing for that subject.
4. Perception-layer PII tokenization (PAN, missing/NONE PAN, karigar names, 10-digit Indian phone
   numbers, private_vault_gold_g) BEFORE any payload is sent to an external LLM.
"""

from __future__ import annotations

import copy
import hashlib
import re
import secrets
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.database import (
    get_dpdp_consent,
    insert_dpdp_consent,
    list_consents_for_subject,
    mark_dpdp_consent_revoked,
    utc_now_iso,
)

DPDP_NOTICE_VERSION = "DPDP-RULES-2025-GSR-846E-R3-v1.0"

# Explicit statutory machine purpose IDs for granular consent & SHA-256 receipt hashing
PURPOSE_DESCRIPTIONS: dict[str, str] = {
    "PURP_BULLION_LEDGER": "Recording karigar gold job-work weights, purity touch, and settlement balance.",
    "PURP_VOICE_TRANSCRIPTION": "Transcribing vernacular voice entries for job-bag accounting via speech AI.",
    "PURP_TAX_COMPLIANCE": "Computing Income-tax Act 2025 TDS, CGST Section 143 challan clock, and BIS HUID alerts.",
    "PURP_DOOT_VERIFICATION": "Sharing a single anomaly job-bag view with a verified JanAI Doot for XRF check.",
}

# Localized human-readable purpose labels (zero raw uppercase snake_case enums)
LOCALIZED_PURPOSE_LABELS: dict[str, dict[str, str]] = {
    "hi": {
        "PURP_BULLION_LEDGER": "शुद्ध सोना बहीखाता",
        "PURP_VOICE_TRANSCRIPTION": "आवाज़ से लिखाई",
        "PURP_TAX_COMPLIANCE": "जीएसटी व टैक्स नियम",
        "PURP_DOOT_VERIFICATION": "जनएआई दूत सत्यापन",
    },
    "bn": {
        "PURP_BULLION_LEDGER": "খাঁটি সোনার খাতা",
        "PURP_VOICE_TRANSCRIPTION": "ভয়েস থেকে লেখা",
        "PURP_TAX_COMPLIANCE": "জিএসটি ও কর নিয়ম",
        "PURP_DOOT_VERIFICATION": "জনএআই দূত যাচাইকরণ",
    },
    "kn": {
        "PURP_BULLION_LEDGER": "ಶುದ್ಧ ಚಿನ್ನದ ಲೆಡ್ಜರ್",
        "PURP_VOICE_TRANSCRIPTION": "ಧ್ವನಿ ಲಿಪ್ಯಂತರ",
        "PURP_TAX_COMPLIANCE": "ಜಿಎಸ್‌ಟಿ ಮತ್ತು ತೆರಿಗೆ ನಿಯಮ",
        "PURP_DOOT_VERIFICATION": "ಜನ್‌ಎಐ ದೂತ್ ಪರಿಶೀಲನೆ",
    },
    "te": {
        "PURP_BULLION_LEDGER": "స్వచ్ఛమైన బంగారం ఖాతా",
        "PURP_VOICE_TRANSCRIPTION": "వాయిస్ ట్రాన్స్‌క్రిప్షన్",
        "PURP_TAX_COMPLIANCE": "జీఎస్‌టీ మరియు పన్ను నియమాలు",
        "PURP_DOOT_VERIFICATION": "జన్ఏఐ దూత్ ధృవీకరణ",
    },
    "en": {
        "PURP_BULLION_LEDGER": "Fine Gold Ledger",
        "PURP_VOICE_TRANSCRIPTION": "Voice Transcription",
        "PURP_TAX_COMPLIANCE": "GST & Tax Compliance",
        "PURP_DOOT_VERIFICATION": "JanAI Doot Verification",
    },
}

# Standalone concise vernacular Rule 3 notices (DPDP Rules 2025 G.S.R. 846(E)) — zero raw uppercase enums
RULE3_NOTICES: dict[str, str] = {
    "hi": (
        "DPDP नियम 2025 (G.S.R. 846(E)) नियम 3 सूचना: टंचसेतु आपके सोने के जॉब-वर्क वजन, "
        "टच शुद्धता और आवाज प्रविष्टि को केवल शुद्ध सोना बहीखाता, आवाज़ से लिखाई "
        "और जीएसटी व टैक्स नियम हेतु संसाधित करेगा। "
        "आप 1-टैप में कभी भी सहमति वापस ले सकते हैं।"
    ),
    "bn": (
        "DPDP বিধি ২০২৫ (G.S.R. 846(E)) বিধি ৩ বিজ্ঞপ্তি: টঞ্চসেতু আপনার সোনার জব-ওয়ার্ক ওজন, "
        "টাচ শুদ্ধতা ও ভয়েস এন্ট্রি শুধুমাত্র খাঁটি সোনার খাতা, ভয়েস থেকে লেখা "
        "ও জিএসটি ও কর নিয়মের জন্য প্রক্রিয়া করবে। "
        "আপনি ১-ট্যাপে যেকোনো সময় সম্মতি প্রত্যাহার করতে পারেন।"
    ),
    "kn": (
        "DPDP ನಿಯಮಗಳು 2025 (G.S.R. 846(E)) ನಿಯಮ 3 ಸೂಚನೆ: ಟಂಚ್‌ಸೇತು ನಿಮ್ಮ ಚಿನ್ನದ ಜಾಬ್-ವರ್ಕ್ ತೂಕ, "
        "ಟಚ್ ಶುದ್ಧತೆ ಮತ್ತು ಧ್ವನಿ ದಾಖಲೆಯನ್ನು ಕೇವಲ ಶುದ್ಧ ಚಿನ್ನದ ಲೆಡ್ಜರ್, ಧ್ವನಿ ಲಿಪ್ಯಂತರ "
        "ಮತ್ತು ಜಿಎಸ್‌ಟಿ ಮತ್ತು ತೆರಿಗೆ ನಿಯಮಗಳಿಗಾಗಿ ಮಾತ್ರ ಬಳಸುತ್ತದೆ. "
        "ನೀವು 1-ಟ್ಯಾಪ್ ಮೂಲಕ ಯಾವಾಗ ಬೇಕಾದರೂ ಸಮ್ಮತಿಯನ್ನು ಹಿಂಪಡೆಯಬಹುದು."
    ),
    "te": (
        "DPDP నియమాలు 2025 (G.S.R. 846(E)) నియమం 3 నోటీసు: టంచ్‌సేతు మీ బంగారం జాబ్-వర్క్ బరువు, "
        "టచ్ స్వచ్ఛత మరియు వాయిస్ ఎంట్రీని కేవలం స్వచ్ఛమైన బంగారం ఖాతా, వాయిస్ ట్రాన్స్‌క్రిప్షన్ "
        "మరియు జీఎస్‌టీ మరియు పన్ను నియమాల కోసం మాత్రమే ఉపయోగిస్తుంది. "
        "మీరు 1-ట్యాప్‌తో ఎప్పుడైనా సమ్మతిని ఉపసంహరించుకోవచ్చు."
    ),
    "en": (
        "DPDP Rules 2025 (G.S.R. 846(E)) Rule 3 Notice: TanchSetu processes your gold job-work weights, "
        "purity touch, and voice entries strictly for Fine Gold Ledger, "
        "Voice Transcription, and GST & Tax Compliance. "
        "You may withdraw consent anytime with 1-tap revocation."
    ),
}

# Regexes and field sets for Perception-layer PII masking
_PAN_PATTERN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_INDIAN_PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+91[\-\s]?|91[\-\s]?|0)?([6-9]\d{9})(?!\d)")
_SENSITIVE_VAULT_KEYS = frozenset({"private_vault_gold_g"})
_KARIGAR_NAME_KEYS = frozenset({"karigar_name", "karigarname", "karigar_full_name", "karigar_display_name"})
_PAN_FIELD_KEYS = frozenset({"karigar_pan", "karigarpan", "pan", "pan_number", "pan_no"})
_MISSING_PAN_SENTINELS = frozenset({"", "NONE", "NULL", "N/A", "NA", "MISSING", "UNAVAILABLE"})
_NO_PAN_REDACTED_TOKEN = "[NO_PAN_REDACTED]"


def _key_tokens(key: str) -> set[str]:
    """Split a snake_case or camelCase dictionary key into lowercase alphanumeric tokens."""
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key.strip()).lower()
    return {part for part in re.split(r"[^a-z0-9]+", normalized) if part}


def _is_karigar_name_key(key: str, parent_key: str | None = None) -> bool:
    """Return True when a key represents a karigar name field."""
    lower = key.strip().lower()
    if lower in _KARIGAR_NAME_KEYS:
        return True
    tokens = _key_tokens(key)
    if "karigar" in tokens and "name" in tokens:
        return True
    if parent_key is not None and "karigar" in _key_tokens(parent_key) and "name" in tokens:
        return True
    return False


def _is_pan_key(key: str) -> bool:
    """Return True when a key represents a PAN field."""
    lower = key.strip().lower()
    if lower in _PAN_FIELD_KEYS:
        return True
    return "pan" in _key_tokens(key)


class ConsentError(Exception):
    """Base error raised for DPDP consent enforcement failures."""


class ConsentRevokedError(ConsentError):
    """Raised when processing is attempted for a subject who revoked consent."""


class ConsentRequiredError(ConsentError):
    """Raised when no active DPDP consent exists for the requested subject/purpose."""


class Rule3Notice(BaseModel):
    """Structured DPDP Rules 2025 Rule 3 standalone notice."""

    model_config = ConfigDict(frozen=True)

    language: str
    notice_version: str
    statute_reference: str
    notice_text: str
    purposes: dict[str, str]
    purpose_labels: list[str]


class ConsentReceipt(BaseModel):
    """Itemized DPDP consent receipt returned upon voice consent capture."""

    model_config = ConfigDict(frozen=True)

    consent_id: str
    subject_id: str
    language: str
    purpose_id: str
    purpose_label: str
    purpose_description: str
    notice_version: str
    voice_consent_sha256: str
    granted_at_iso: str
    status: str
    revoke_token: str


def get_rule3_notice(language: str) -> Rule3Notice:
    """Return a concise standalone vernacular DPDP Rules 2025 Rule 3 notice."""
    lang = language.strip().lower()
    if lang not in RULE3_NOTICES:
        raise ValueError(f"Unsupported language '{language}'. Supported: {sorted(RULE3_NOTICES.keys())}")
    localized_map = LOCALIZED_PURPOSE_LABELS[lang]
    purpose_labels = [localized_map[pid] for pid in PURPOSE_DESCRIPTIONS]
    return Rule3Notice(
        language=lang,
        notice_version=DPDP_NOTICE_VERSION,
        statute_reference="DPDP Act 2023 & DPDP Rules 2025 (G.S.R. 846(E)) — Rule 3",
        notice_text=RULE3_NOTICES[lang],
        purposes=dict(PURPOSE_DESCRIPTIONS),
        purpose_labels=purpose_labels,
    )


def record_voice_consent(
    db_path: str | Path,
    subject_id: str,
    language: str,
    purpose_id: str,
    transcript_or_audio_bytes: str | bytes,
) -> ConsentReceipt:
    """Hash affirmative voice consent via SHA-256 with UTC ISO timestamp & purpose ID, and persist.

    Returns an itemized ConsentReceipt containing a `revoke_token` for 1-tap withdrawal.
    """
    lang = language.strip().lower()
    if lang not in RULE3_NOTICES:
        raise ValueError(f"Unsupported language: {language}")
    if purpose_id not in PURPOSE_DESCRIPTIONS:
        raise ValueError(
            f"Unknown purpose_id '{purpose_id}'. Valid purposes: {sorted(PURPOSE_DESCRIPTIONS.keys())}"
        )
    if not subject_id or not subject_id.strip():
        raise ValueError("subject_id must be non-empty.")

    if isinstance(transcript_or_audio_bytes, str):
        raw_voice_bytes = transcript_or_audio_bytes.strip().encode("utf-8")
    elif isinstance(transcript_or_audio_bytes, (bytes, bytearray)):
        raw_voice_bytes = bytes(transcript_or_audio_bytes)
    else:
        raise TypeError("transcript_or_audio_bytes must be str or bytes.")

    if not raw_voice_bytes:
        raise ValueError("Affirmative voice transcript or audio bytes cannot be empty.")

    granted_at_iso = utc_now_iso()
    consent_id = f"CONSENT-{secrets.token_hex(8).upper()}"

    # Bind SHA-256 hash cryptographically to subject, purpose, notice version, timestamp, and voice artifact
    hasher = hashlib.sha256()
    hasher.update(subject_id.encode("utf-8"))
    hasher.update(b"|")
    hasher.update(purpose_id.encode("utf-8"))
    hasher.update(b"|")
    hasher.update(DPDP_NOTICE_VERSION.encode("utf-8"))
    hasher.update(b"|")
    hasher.update(granted_at_iso.encode("utf-8"))
    hasher.update(b"|")
    hasher.update(raw_voice_bytes)
    voice_sha256 = hasher.hexdigest()

    insert_dpdp_consent(
        db_path,
        consent_id=consent_id,
        subject_id=subject_id,
        language=lang,
        purpose_id=purpose_id,
        notice_version=DPDP_NOTICE_VERSION,
        voice_consent_sha256=voice_sha256,
        granted_at_iso=granted_at_iso,
        status="ACTIVE",
    )

    revoke_token = f"REVOKE:{consent_id}:{voice_sha256[:12]}"
    return ConsentReceipt(
        consent_id=consent_id,
        subject_id=subject_id,
        language=lang,
        purpose_id=purpose_id,
        purpose_label=LOCALIZED_PURPOSE_LABELS[lang][purpose_id],
        purpose_description=PURPOSE_DESCRIPTIONS[purpose_id],
        notice_version=DPDP_NOTICE_VERSION,
        voice_consent_sha256=voice_sha256,
        granted_at_iso=granted_at_iso,
        status="ACTIVE",
        revoke_token=revoke_token,
    )


def revoke_consent(db_path: str | Path, consent_id: str) -> dict[str, Any]:
    """Perform 1-tap DPDP consent revocation and immediately block further processing."""
    existing = get_dpdp_consent(db_path, consent_id)
    if existing is None:
        raise KeyError(f"Consent record not found: {consent_id}")
    if existing["status"] == "REVOKED":
        return existing
    return mark_dpdp_consent_revoked(db_path, consent_id)


def assert_processing_allowed(
    db_path: str | Path,
    subject_id: str,
    purpose_id: str | None = None,
) -> dict[str, Any]:
    """Enforce DPDP consent gate before processing a subject's data.

    Raises:
      - ConsentRevokedError if the subject has revoked consent (latest record is REVOKED,
        or any revocation exists blocking that subject/purpose).
      - ConsentRequiredError if no consent exists at all.
    """
    records = list_consents_for_subject(db_path, subject_id, purpose_id=purpose_id)
    if not records:
        raise ConsentRequiredError(
            f"No DPDP consent found for subject '{subject_id}' (purpose={purpose_id or 'ANY'})."
        )

    latest = records[0]
    if latest["status"] == "REVOKED":
        raise ConsentRevokedError(
            f"DPDP consent '{latest['consent_id']}' was REVOKED at {latest['revoked_at_iso']}; "
            f"processing blocked for subject '{subject_id}'."
        )
    return latest


def redact_pii_for_perception(payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Redact PAN, missing/NONE PAN, karigar names, Indian phones, and private_vault_gold_g before LLM Perception.

    Does NOT mutate the caller's input dictionary.
    Returns:
      (redacted_payload, token_map) where token_map maps each placeholder token back to its original value.
    """
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dictionary.")

    redacted = copy.deepcopy(payload)
    token_map: dict[str, Any] = {}
    reverse_lookup: dict[tuple[str, str], str] = {}
    counters: dict[str, int] = {"PAN": 0, "PHONE": 0, "VAULT_GOLD": 0, "KARIGAR_NAME": 0}
    karigar_name_tokens: list[tuple[str, str]] = []

    def _get_or_create_token(category: str, raw_value: Any) -> str:
        lookup_val = str(raw_value).strip() if category == "KARIGAR_NAME" else str(raw_value)
        lookup_key = (category, lookup_val)
        if lookup_key in reverse_lookup:
            return reverse_lookup[lookup_key]
        counters[category] += 1
        if category == "KARIGAR_NAME":
            token = f"[KARIGAR_NAME_{counters[category]}]"
        else:
            token = f"[{category}_TOKEN_{counters[category]}]"
        reverse_lookup[lookup_key] = token
        token_map[token] = raw_value
        if category == "KARIGAR_NAME" and len(lookup_val) >= 3:
            karigar_name_tokens.append((lookup_val, token))
        return token

    def _collect_karigar_names(node: Any, parent_key: str | None = None) -> None:
        if isinstance(node, dict):
            for key, val in node.items():
                if isinstance(key, str) and _is_karigar_name_key(key, parent_key):
                    if isinstance(val, str) and val.strip():
                        _get_or_create_token("KARIGAR_NAME", val)
                else:
                    _collect_karigar_names(val, key if isinstance(key, str) else None)
        elif isinstance(node, (list, tuple)):
            for item in node:
                _collect_karigar_names(item, parent_key)

    _collect_karigar_names(redacted)
    # Match longer karigar names first when redacting occurrences embedded in free-text fields
    karigar_name_patterns = [
        (re.compile(rf"\b{re.escape(raw_name)}\b", re.IGNORECASE), token)
        for raw_name, token in sorted(karigar_name_tokens, key=lambda pair: len(pair[0]), reverse=True)
    ]

    def _redact_string(text: str) -> str:
        def _pan_sub(match: re.Match[str]) -> str:
            return _get_or_create_token("PAN", match.group(0))

        def _phone_sub(match: re.Match[str]) -> str:
            return _get_or_create_token("PHONE", match.group(0))

        masked = _PAN_PATTERN.sub(_pan_sub, text)
        masked = _INDIAN_PHONE_PATTERN.sub(_phone_sub, masked)
        for name_pattern, name_token in karigar_name_patterns:
            masked = name_pattern.sub(name_token, masked)
        return masked

    def _redact_pan_field_value(val: Any) -> Any:
        if val is None:
            token_map.setdefault(_NO_PAN_REDACTED_TOKEN, val)
            return _NO_PAN_REDACTED_TOKEN
        if isinstance(val, str):
            stripped = val.strip()
            if stripped.upper() in _MISSING_PAN_SENTINELS:
                token_map.setdefault(_NO_PAN_REDACTED_TOKEN, val)
                return _NO_PAN_REDACTED_TOKEN
            if _PAN_PATTERN.fullmatch(stripped.upper()):
                return _get_or_create_token("PAN", val)
            return _redact_string(val)
        return _walk(val)

    def _walk(node: Any, parent_key: str | None = None) -> Any:
        if isinstance(node, dict):
            cleaned: dict[str, Any] = {}
            for key, val in node.items():
                key_str = key if isinstance(key, str) else ""
                if key_str in _SENSITIVE_VAULT_KEYS:
                    cleaned[key] = _get_or_create_token("VAULT_GOLD", val)
                elif key_str and _is_karigar_name_key(key_str, parent_key):
                    if isinstance(val, str) and val.strip():
                        cleaned[key] = _get_or_create_token("KARIGAR_NAME", val)
                    else:
                        cleaned[key] = val
                elif key_str and _is_pan_key(key_str):
                    cleaned[key] = _redact_pan_field_value(val)
                else:
                    cleaned[key] = _walk(val, key_str or None)
            return cleaned
        if isinstance(node, list):
            return [_walk(item, parent_key) for item in node]
        if isinstance(node, tuple):
            return tuple(_walk(item, parent_key) for item in node)
        if isinstance(node, str):
            return _redact_string(node)
        return node

    result = _walk(redacted)
    assert isinstance(result, dict)
    return result, token_map