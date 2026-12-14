"""JanAI Doot Scoped RBAC Handoff, Signed Webhook Verification & Outcome Ledger.

Enforces strict security boundaries when an anomaly-paused job bag is escalated
to a local JanAI Doot (field verifier with XRF / hallmarking desk):
1. 6-digit spoken numeric Case Token + QR JSON bound strictly to ONE job_bag_id.
2. Scoped RBAC view strips private_vault_gold_g, full PAN, phone numbers, shop turnover,
   GSTIN, and all other job bags.
3. Webhook resumption requires valid HMAC-SHA256 signature verified with `hmac.compare_digest`.
4. Strict state-machine guard (`status == 'PAUSED_ANOMALY'`) and `(job_bag_id, event_type)`
   deduplication prevent commission farming via replayed webhooks.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.database import (
    get_job_bag,
    get_job_bag_by_token,
    get_karigar,
    get_shop,
    has_doot_ledger_entry,
    insert_doot_ledger_entry,
    update_job_bag,
    utc_now_iso,
)
from backend.rules_engine import DOOT_COMMISSION_PER_SHOP_INR, to_decimal


class DootHandoffError(Exception):
    """Base exception for JanAI Doot handoff and webhook verification errors."""


class InvalidCaseTokenError(DootHandoffError):
    """Raised when a 6-digit case token does not map to any job bag."""


class InvalidWebhookSignatureError(DootHandoffError):
    """Raised when HMAC-SHA256 webhook verification fails."""


class DootInvalidStateError(DootHandoffError, ValueError):
    """Raised when a job bag is not in PAUSED_ANOMALY state (maps to HTTP 409)."""


class DootCaseTokenBundle(BaseModel):
    """6-digit spoken token and structured QR JSON bound strictly to one job bag."""

    model_config = ConfigDict(frozen=True)

    job_bag_id: str
    case_token: str
    qr_payload_json: str
    issued_at_iso: str


class ScopedDootView(BaseModel):
    """RBAC-filtered job bag view exposed to JanAI Doot — ZERO vault/PAN/turnover leakage."""

    model_config = ConfigDict(frozen=True)

    job_bag_id: str
    case_token: str
    shop_name: str
    karigar_masked_name: str
    category: str
    status: str
    challan_number: str | None
    issued_gross_g: Decimal
    issued_touch_pct: Decimal
    issued_fine_g: Decimal
    returned_gross_g: Decimal | None
    returned_touch_pct: Decimal | None
    claimed_ghat_input: Decimal | None
    xrf_touch_pct: Decimal | None
    pause_reason: str | None


class DootWebhookResumeResult(BaseModel):
    """Result of verified Doot webhook resumption and outcome ledger credit."""

    model_config = ConfigDict(frozen=True)

    job_bag_id: str
    previous_status: str
    new_status: str
    doot_id: str
    verified_xrf_touch_pct: Decimal | None
    ledger_entry_id: str
    commission_credited_inr: Decimal
    verified_at_iso: str


def mask_karigar_name(full_name: str) -> str:
    """Mask karigar name for Doot RBAC display (e.g., 'Ramesh Kumar' -> 'R***** K****')."""
    parts = [p for p in full_name.strip().split() if p]
    if not parts:
        return "***"
    masked_parts: list[str] = []
    for part in parts:
        if len(part) == 1:
            masked_parts.append("*")
        else:
            masked_parts.append(part[0] + ("*" * (len(part) - 1)))
    return " ".join(masked_parts)


def create_doot_case_token(db_path: str | Path, job_bag_id: str) -> DootCaseTokenBundle:
    """Generate a collision-free 6-digit numeric spoken Case Token & QR JSON for ONE job_bag_id."""
    bag = get_job_bag(db_path, job_bag_id)
    if bag is None:
        raise KeyError(f"Job bag not found: {job_bag_id}")

    token: str | None = None
    for _ in range(50):
        candidate = f"{secrets.randbelow(900000) + 100000}"
        if get_job_bag_by_token(db_path, candidate) is None:
            token = candidate
            break
    if token is None:
        raise RuntimeError("Unable to allocate unique 6-digit Doot case token.")

    update_job_bag(db_path, job_bag_id, doot_case_token=token)
    issued_at = utc_now_iso()

    qr_data = {
        "protocol": "TANCHSETU_DOOT_V1",
        "job_bag_id": job_bag_id,
        "case_token": token,
        "scope": "SINGLE_JOB_BAG_READ_VERIFY",
        "issued_at_iso": issued_at,
    }
    return DootCaseTokenBundle(
        job_bag_id=job_bag_id,
        case_token=token,
        qr_payload_json=json.dumps(qr_data, sort_keys=True, separators=(",", ":")),
        issued_at_iso=issued_at,
    )


def get_scoped_doot_view(db_path: str | Path, case_token: str) -> ScopedDootView:
    """Return strict RBAC-scoped view for the single job bag bound to `case_token`.

    Security Guarantee:
      - NEVER returns `private_vault_gold_g`, `prev_fy_turnover_inr`, `gstin`,
        karigar `pan`, karigar `phone`, `cumulative_fy_majuri_inr`, or any other job bag.
    """
    cleaned_token = case_token.strip()
    if len(cleaned_token) != 6 or not cleaned_token.isdigit():
        raise InvalidCaseTokenError("Case token must be a 6-digit numeric code.")

    bag = get_job_bag_by_token(db_path, cleaned_token)
    if bag is None:
        raise InvalidCaseTokenError(f"No job bag found for Doot case token '{cleaned_token}'.")

    shop = get_shop(db_path, bag["shop_id"])
    karigar = get_karigar(db_path, bag["karigar_id"])
    if shop is None or karigar is None:
        raise DootHandoffError("Referential integrity error: shop or karigar missing for job bag.")

    return ScopedDootView(
        job_bag_id=bag["job_bag_id"],
        case_token=cleaned_token,
        shop_name=shop["shop_name"],
        karigar_masked_name=mask_karigar_name(karigar["name"]),
        category=bag["category"],
        status=bag["status"],
        challan_number=bag["challan_number"],
        issued_gross_g=bag["issued_gross_g"],
        issued_touch_pct=bag["issued_touch_pct"],
        issued_fine_g=bag["issued_fine_g"],
        returned_gross_g=bag["returned_gross_g"],
        returned_touch_pct=bag["returned_touch_pct"],
        claimed_ghat_input=bag["claimed_ghat_input"],
        xrf_touch_pct=bag["xrf_touch_pct"],
        pause_reason=bag["pause_reason"],
    )


def _canonical_payload_bytes(payload_dict: dict[str, Any]) -> bytes:
    """Serialize payload deterministically for HMAC-SHA256 signing and verification."""
    return json.dumps(
        payload_dict,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")


def sign_doot_webhook(payload_dict: dict[str, Any], secret: str) -> str:
    """Compute hex-encoded HMAC-SHA256 signature for a Doot webhook payload."""
    if not secret or not secret.strip():
        raise ValueError("Webhook signing secret must be non-empty.")
    if not isinstance(payload_dict, dict):
        raise TypeError("payload_dict must be a dictionary.")
    message = _canonical_payload_bytes(payload_dict)
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_and_resume_doot_webhook(
    db_path: str | Path,
    payload_dict: dict[str, Any],
    signature: str,
    secret: str,
) -> DootWebhookResumeResult:
    """Verify HMAC-SHA256 Doot webhook, transition bag to DOOT_VERIFIED, and credit ledger.

    Anti-Farming Guardrails:
      - Raises `DootInvalidStateError` (HTTP 409) unless `bag["status"] == "PAUSED_ANOMALY"`.
      - Enforces `(job_bag_id, event_type)` deduplication before crediting `doot_ledger`
        so repeated webhooks cannot farm Rs 279.65 commissions.

    Expected payload_dict keys:
      - job_bag_id (str)
      - case_token (str)
      - doot_id (str)
      - verified_xrf_touch_pct (optional Decimal/str/int)
      - event_type (optional str, default 'DOOT_VERIFIED_MONTHLY_SHOP_ACCRUAL')
    """
    if not secret or not secret.strip():
        raise ValueError("Webhook secret must be non-empty.")
    if not signature or not isinstance(signature, str):
        raise InvalidWebhookSignatureError("Missing or malformed webhook signature.")

    expected_sig = sign_doot_webhook(payload_dict, secret)
    if not hmac.compare_digest(expected_sig, signature.strip().lower()):
        raise InvalidWebhookSignatureError("HMAC-SHA256 webhook signature verification failed.")

    job_bag_id = payload_dict.get("job_bag_id")
    case_token = payload_dict.get("case_token")
    doot_id = payload_dict.get("doot_id")

    if not job_bag_id or not case_token or not doot_id:
        raise DootHandoffError(
            "Webhook payload must include 'job_bag_id', 'case_token', and 'doot_id'."
        )

    bag = get_job_bag(db_path, str(job_bag_id))
    if bag is None:
        raise KeyError(f"Job bag not found: {job_bag_id}")
    if bag["doot_case_token"] != str(case_token):
        raise InvalidCaseTokenError(
            f"Case token mismatch for job bag '{job_bag_id}'."
        )

    previous_status = bag["status"]
    if previous_status != "PAUSED_ANOMALY":
        raise DootInvalidStateError(
            f"Job bag '{job_bag_id}' is in status '{previous_status}'; "
            f"only 'PAUSED_ANOMALY' bags can be verified via Doot webhook."
        )

    updates: dict[str, Any] = {"status": "DOOT_VERIFIED"}
    verified_xrf: Decimal | None = None
    if payload_dict.get("verified_xrf_touch_pct") is not None:
        verified_xrf = to_decimal(payload_dict["verified_xrf_touch_pct"], "verified_xrf_touch_pct")
        updates["xrf_touch_pct"] = verified_xrf

    verified_at = utc_now_iso()
    event_type = str(payload_dict.get("event_type", "DOOT_VERIFIED_MONTHLY_SHOP_ACCRUAL"))

    update_job_bag(db_path, str(job_bag_id), **updates)

    if has_doot_ledger_entry(db_path, str(job_bag_id), event_type):
        ledger_entry_id = "DUPLICATE_CREDIT_BLOCKED"
        commission_credited = Decimal("0.00")
    else:
        candidate_entry_id = f"DOOTLED-{secrets.token_hex(8).upper()}"
        try:
            insert_doot_ledger_entry(
                db_path,
                entry_id=candidate_entry_id,
                doot_id=str(doot_id),
                shop_id=bag["shop_id"],
                job_bag_id=str(job_bag_id),
                event_type=event_type,
                commission_inr=DOOT_COMMISSION_PER_SHOP_INR,
                created_at_iso=verified_at,
            )
            ledger_entry_id = candidate_entry_id
            commission_credited = DOOT_COMMISSION_PER_SHOP_INR
        except sqlite3.IntegrityError:
            ledger_entry_id = "DUPLICATE_CREDIT_BLOCKED"
            commission_credited = Decimal("0.00")

    return DootWebhookResumeResult(
        job_bag_id=str(job_bag_id),
        previous_status=previous_status,
        new_status="DOOT_VERIFIED",
        doot_id=str(doot_id),
        verified_xrf_touch_pct=verified_xrf,
        ledger_entry_id=ledger_entry_id,
        commission_credited_inr=commission_credited,
        verified_at_iso=verified_at,
    )