# TanchSetu — Vernacular AI Bullion, Tax & Governance Copilot for India's Sarafa Karigars

**Tech4Bharat: GAVS Hackathon 2026** | **Theme 2: Jeweltech** | **Problem Statement 2.2: Gold Issued to Karigars**  
**Team:** `subparman` (Solo Builder: Aditya Mishra) | **Automated Gates:** `38/38 pytest` · `8/8 /eval (100%)` · `tsc + vite build`

TanchSetu is a voice-first, offline-resilient Progressive Web App (PWA) and FastAPI agentic orchestration platform built for India's traditional jewellery workshops (*Sarafa* jewellers and *karigars*). It automates zero-float bullion accounting, Income-tax Act, 2025 TDS guardrails, CGST Section 143 job-work compliance, DPDP Act 2023 voice consent, and human-in-the-loop **JanAI Doot** physical dispute verification—while remaining **₹0 free for karigars**.

---

## Live Deployment

- **Frontend PWA (Vercel):** `https://<your-vercel-app>.vercel.app` *(update after Vercel deploy)*
- **Backend API (Render):** `https://<your-render-service>.onrender.com` *(update after Render deploy)*
- **Demo Video (YouTube):** `https://youtu.be/<your-video-id>` *(update after upload)*
- **Health Check:** `GET /health`
- **Automated Compliance Eval:** `GET /eval` (**8/8 checks — 100.0%**)

---

## Key Capabilities & Architecture

### System Architecture (PRAMG + Deterministic Core + JanAI Doot)

```mermaid
flowchart LR
    subgraph EDGE["1. Dual-Party Edge (Budget Android PWA / Voice)"]
        J["Jeweller Counter<br/>Voice + Scale Preset + Offline Queue"]
        K["Karigar Free View (Rs 0)<br/>hi / bn / kn / te On-Demand TTS"]
    end

    subgraph GOV["2. DPDP Act 2023 & Pre-LLM PII Shield"]
        DPDP{"Rule 3 Consent Gate<br/>(SHA-256 + 1-Tap Revoke)"}
        PII["Perception Redaction<br/>Masks Name, PAN, Phone & Vault"]
    end

    subgraph CORE["3. Deterministic Pre-Check + Lyzr PRAMG"]
        RULES["Pure-Python Decimal Engine<br/>0.001g Math · ITA 2025 · GST 143 · BIS"]
        LYZR["Lyzr Agent Studio (Live)<br/>Retry x3 -> 8kHz IVR Fallback"]
        HITL{"Dual-Party Voice-OTP<br/>(Stripped from GET APIs)"}
    end

    subgraph DOOT["4. JanAI Cafe / Doot RBAC Console"]
        TOK["6-Digit Case Token<br/>Single-Bag Isolation Only"]
        HMAC["HMAC-SHA256 Resume +<br/>Re-Assay & Rs 279.65 Ledger"]
    end

    subgraph EXT["5. Disclosed Sandboxes & Exports"]
        PAY["[TEST MODE] RazorpayX UPI"]
        EXP["[SANDBOX MOCK] Form 140,<br/>ITC-04, BIS HUID & Inbox"]
    end

    J & K --> DPDP
    DPDP -- "Revoked (HTTP 403)" --> K
    DPDP -- "Active" --> PII --> RULES --> LYZR
    LYZR -- "Anomaly (>5 ppt XRF / Ghat) or Timeout" --> TOK --> HMAC --> HITL
    LYZR -- "Clean" --> HITL
    HITL -- "Verified (Blocks Replay 409)" --> PAY & EXP
```

### 1. PRAMG Agentic Orchestrator (`backend/lyzr_client.py`)
- Executes a 5-stage **Perception → Reasoning → Action → Memory → Governance** pipeline powered by the **Lyzr Agent API** with deterministic pre-evaluation before LLM reasoning so anomaly states (`PAUSED_ANOMALY`) and Voice-OTP gates remain strictly aligned.
- Built-in fault tolerance: **Retry ×3** on upstream timeout, automatic **8kHz IVR fallback**, and escalation to a **JanAI Doot** verification token.
- Honest per-step telemetry (`LIVE_LYZR`, `LIVE_SARVAM`, `DETERMINISTIC_LOCAL`, `FAULT_INJECTED`, `LOCAL_FALLBACK`) with itemized INR cost reconciliation per job bag.

### 2. Zero-Float Deterministic Bullion & Statutory Rules Engine (`backend/rules_engine.py`)
- **Pure `Decimal` Precision:** Rejects IEEE-754 floats across all weight, purity, wastage, and INR computations.
- **Dual *Ghat* & Purity Conventions:** Supports both `METHOD_A_PCT_FINE` and `METHOD_B_TOUCH_PTS` wastage calculations and `100.0` vs. `999.0` fine-gold settlement conventions, plus shop-configurable *ghat* tolerance bands.
- **Income-tax Act, 2025 Compliance:**
  - Enforces **Section 393(1) Table Sl. No. 6(i)** (Code `1023` at `1.00%` for Individuals/HUFs, Code `1024` at `2.00%` for Firms/Companies) and **Section 397** (`20.00%` no-PAN rate).
  - Catches the **retroactive ₹1,00,000 FY crossing trap** (e.g., `₹80,000` prior settled FY *majuri* + `₹25,000` current bill without PAN → `₹21,000.00` TDS) and safely clamps negative net cash payouts to `₹0.00` while tracking `shortfall_recoverable_inr`.
  - Excludes genuine physical *ghat* wastage from the TDS base per the *P.R. Gold and Silver Craft* precedent.
  - Generates **Form No. 140** (quarterly TDS return, strictly filtered to `SETTLED` bags with valid Indian FY quarters and deductor TAN) and **Form No. 131** certificates.
- **CGST Act, 2017 & BIS HUID Guardrails:**
  - Tracks the **Section 143** 365-day deemed-supply clock (`Day 300 / 330 / 366` alerts + Section 50 interest), **Rule 55** monotonic delivery challans (`DC-2026-0001`...), **SAC `998892`** labour GST rules (no RCM for unregistered karigars), and **Form GST ITC-04** (`Table 4` & `Table 5A`).
  - Enforces **BIS HUID** exemptions (`<2g`, Kundan/Polki/Jadau, WIP) and pauses settlement automatically on **`>5 ppt` XRF purity drops**.

### 3. Vernacular Voice & Vision Bridge (`backend/sarvam_bridge.py`, `backend/media_routes.py`)
- Integrates **Sarvam AI** speech-to-text and **`bulbul:v3`** vernacular text-to-speech across **Hindi (`hi`), Bengali (`bn`), Kannada (`kn`), Telugu (`te`), and English (`en`)**.
- Strictly enforces a **`<250`-character cap** on spoken summaries and uses **on-demand click-gated playback** (`POST /api/tts/speak`) with `window.speechSynthesis` fallback for budget Android WebViews.

### 4. DPDP Act 2023 Governance & PII Redaction (`backend/dpdp_consent.py`)
- Serves multilingual **Rule 3 consent notices**, records **SHA-256 voice-consent receipts**, and enforces **one-tap consent revocation** blocking all 5 state-changing endpoints (`issue`, `reconcile-return`, `fast-forward`, `voice-otp-approve`, `simulate-timeout`) with `HTTP 403`.
- Redacts karigar names, phone numbers, PANs (including `[NO_PAN_REDACTED]`), and private shop vault gold balances before any external LLM call.

### 5. Human-in-the-Loop JanAI Doot Console & Dual-Party Voice-OTP (`backend/doot_handoff.py`)
- Generates a single-bag **6-digit case token** with strict RBAC isolation—Doot operators never see shop vault totals, full PANs, or phone numbers.
- Re-runs deterministic bullion, XRF, and TDS checks upon neutral BIS AHC re-assay (keeping `>5 ppt` failures paused), verifies **HMAC-SHA256** signed resume webhooks, blocks commission-farming replays (`HTTP 409`), and credits the **₹279.65** Doot outcome ledger.
- Strips plaintext `voice_otp` from ledger, bag, reconciliation, and Doot HTTP responses; requires valid dual-party Voice-OTP before unlocking payout and blocks double-settlement replays with `HTTP 409`.

---

## 90-Second Judge Walkthrough (Live App)

1. **ITA 2025 Retroactive Crossing Trap (Tab 1 → Tab 2):** On `BAG_DEMO_BANGLE_01` (Ramesh Swarnakar — `₹80,000` prior settled FY *majuri*, no PAN), click **Return & Reconcile** with `₹25,000` *majuri*. Watch the engine trigger the retroactive `₹1,05,000` crossing cliff (`₹21,000` at 20% Section 397), open the **WhatsApp / IVR Inbox** for the 4-digit Voice-OTP, and settle on **Tab 2** (then test on-demand Hindi/Bengali **`खाता सुनें`** Bulbul TTS).
2. **XRF Purity Anomaly → JanAI Doot RBAC Resume (Tab 1 → Tab 3):** Reconcile `BAG_DEMO_AGED_02` with `910.0 ppt` XRF (`6.0 ppt` drop > BIS `5 ppt` tolerance) → copy the 6-digit Case Token → open **Tab 3 (JanAI Doot Console)** → verify with `915.0 ppt` to resume via HMAC-SHA256 and credit the Café's **₹279.65/mo** ledger share (notice zero shop vault or PAN exposure).
3. **Fault Recovery & Live Cost Telemetry (Tab 4):** Click **`Simulate API Timeout (Retry x3 → IVR → Doot)`** and **`Run Automated /eval Suite`** to inspect live `[LIVE LYZR API]` / `[LIVE SARVAM]` / `[FAULT INJECTED]` traces, PII masking tokens, `8/8` evals, and itemized INR cost parity vs. a `~₹54/bag` Western GPT-4o stack.
4. **DPDP Gate & Offline Resilience (Tab 1):** Click **`1-Tap Revoke`** under DPDP Consent to verify `HTTP 403` processing blocks, or toggle **`Simulate Offline`** to test local caching and idempotent queue sync.

---

## Reconciled Unit Economics & Venture Model

| Metric | Value | Notes |
| :--- | :--- | :--- |
| **Karigar Fee** | **₹0 permanently** | Free vernacular ledger + portable work-history certificate drives artisan pull |
| **Jeweller Subscription** | **₹799 / month** | Breaks even at **63 mg/month** gold saved (~15.8× ROI at 1 g/month @ ₹12,600/g) |
| **JanAI Café / Doot Share (35%)** | **₹279.65 / shop / mo** | ~₹7,000/month recurring Café income per 25-shop Sarafa cluster |
| **Variable AI & Messaging Cost** | **₹9.50 / bag** (`₹95/mo` @ 10 bags) | Sovereign Sarvam + Lyzr VPC (>82% cheaper than ~₹54/bag Western GPT-4o stack) |
| **Platform Gross Margin** | **₹424.35 / shop (53.1%)** | Break-even vs. ₹3.50L/mo seed burn at **825 shops (33 active JanAI Cafés)** |

---

## Repository Structure

```text
tanchsetu/
├── backend/
│   ├── __init__.py
│   ├── database.py           # SQLite schema, WAL PRAGMAs, monotonic challans & FY totals
│   ├── doot_handoff.py       # 6-digit token RBAC, HMAC-SHA256 resume & anti-farming guard
│   ├── dpdp_consent.py       # DPDP Rule 3 notices, SHA-256 consent & pre-LLM PII redaction
│   ├── lyzr_client.py        # PRAMG orchestrator, retry x3 IVR fallback & cost telemetry
│   ├── main.py               # FastAPI endpoints, CORS, demo seeding & state-machine guards
│   ├── media_routes.py       # Voice transcription & scale/voucher vision endpoints
│   ├── mock_dpi.py           # Disclosed sandbox DPI, Form 140/ITC-04 & simulated inbox
│   ├── requirements.txt      # Python backend dependencies
│   ├── rules_engine.py       # Deterministic Decimal bullion, ITA 2025, GST & BIS engine
│   ├── sarvam_bridge.py      # Sarvam AI STT/TTS/Vision adapter with local fallback
│   └── tests/
│       ├── test_api_and_pramg.py
│       └── test_rules_engine.py
├── eval/
│   └── run_eval.py           # 8-check automated compliance & precision eval suite
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── public/
│   │   ├── manifest.json     # Installable PWA manifest
│   │   └── sw.js             # Offline service worker
│   └── src/
│       ├── App.tsx
│       ├── api/client.ts     # Typed API client, 25s timeout, offline cache & replay mutex
│       ├── components/       # 4 tabs (Jeweller Counter, Karigar View, Doot Console, PRAMG Eval)
│       ├── i18n/karigarStrings.ts
│       └── utils/displayMappers.ts
├── .env.example
├── pytest.ini
└── README.md
```

---

## Local Setup & Verification

### 1. Backend (FastAPI)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env   # Add LYZR_API_KEY, LYZR_AGENT_ID, and SARVAM_API_KEY for live mode
uvicorn backend.main:app --reload --port 8000
```

### 2. Frontend (React + Vite PWA)
```bash
cd frontend
npm install
npm run dev
```

### 3. Automated Test, Eval & Build Gates
```bash
python -m pytest -vv          # 38/38 unit & API integration tests passing
python -m eval.run_eval       # 8/8 automated compliance checks (100.0%)
cd frontend && npm run build  # Strict TypeScript check + Vite production bundle
```

---

## Deployment Guide

### Backend on Render (Python Web Service)
- **Build Command:** `pip install -r backend/requirements.txt`
- **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/health`
- **Environment Variables:**
  - `PYTHON_VERSION` = `3.12.8`
  - `DATABASE_URL` = `/tmp/tanchsetu.db`
  - `LYZR_API_KEY` = *(your Lyzr API key)*
  - `LYZR_AGENT_ID` = *(your Lyzr Agent ID)*
  - `SARVAM_API_KEY` = *(your Sarvam API key)*
  - `DOOT_WEBHOOK_SECRET` = *(32-character random secret)*
  - `FRONTEND_ORIGIN` = `https://<your-vercel-app>.vercel.app`

### Frontend PWA on Vercel
- **Root Directory:** `frontend`
- **Framework Preset:** `Vite` (`npm run build` → `dist`)
- **Environment Variable:** `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com`

---

## Transparent Sandbox & MVP Disclosures

All simulated external integrations are explicitly badged across API payloads and UI screens:

- **Simulated DPI & Payment Adapters:** RazorpayX UPI Payout (`[TEST MODE]`), BIS HUID Manakonline (`[SANDBOX MOCK]` — no public verification API), API Setu PAN verification (`[SANDBOX MOCK]`), TRACES Form No. 140 / Form No. 131 & GSTN Form ITC-04 JSON exports (`[SANDBOX MOCK]`), Digital Scale / BIS AHC OCR presets (`[SANDBOX MOCK]`), and Meta WhatsApp Business / Plivo 8kHz IVR delivery (routed to the in-app **Simulated Inbox** drawer).
- **Voice-OTP Verification:** The MVP verifies the 4-digit dual-party Voice-OTP delivered via the Simulated Inbox (stripped from ledger, bag, reconciliation, and Doot HTTP responses). Production V2 adds speaker-embedding voiceprint biometrics.
- **Persistence & Authentication:** Render's free tier uses ephemeral SQLite (`/tmp/tanchsetu.db`) with WAL mode enabled and may sleep after 15 minutes of inactivity (~25–30s wake handled by the PWA cold-start banner). Production V2 migrates to managed PostgreSQL with per-shop OTP/JWT authentication.