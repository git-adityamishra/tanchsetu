const UPPERCASE_ACRONYMS = new Set([
  'AHC',
  'API',
  'BIS',
  'DPDP',
  'FY',
  'GST',
  'HUF',
  'HUID',
  'ID',
  'IMPS',
  'ITA',
  'IVR',
  'LLM',
  'LLP',
  'NEFT',
  'OTP',
  'PAN',
  'PII',
  'RBAC',
  'RCM',
  'STT',
  'TDS',
  'TTS',
  'UPI',
  'UTR',
  'VPC',
  'XRF',
]);

export function formatEnumFallback(raw?: string | number | null): string {
  if (raw === null || raw === undefined) return '—';
  const trimmed = String(raw).trim();
  if (!trimmed) return '—';

  return trimmed
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .split(' ')
    .map((word) => {
      const upper = word.toUpperCase();
      if (UPPERCASE_ACRONYMS.has(upper)) return upper;
      if (/^\d/.test(word)) return word;
      return upper.charAt(0) + word.slice(1).toLowerCase();
    })
    .join(' ');
}

const CATEGORY_LABELS: Record<string, string> = {
  REFINING_MELTING: 'Refining / Melting',
  MACHINE_CHAINS: 'Machine Chains',
  PLAIN_BANGLES_CAST_RINGS: 'Plain Bangles / Cast Rings',
  HANDCRAFTED_HOLLOW: 'Handcrafted / Hollow',
  ANTIQUE_FILIGREE_NAKSHI: 'Antique / Filigree / Nakshi',
  KUNDAN_POLKI_STUDDED: 'Kundan / Polki / Studded',
};

export function formatCategoryLabel(category?: string | null): string {
  if (!category) return '—';
  const key = category.trim().toUpperCase();
  return CATEGORY_LABELS[key] ?? formatEnumFallback(category);
}

const GHAT_METHOD_LABELS: Record<string, string> = {
  METHOD_A_PCT_FINE: 'Method A (% of Fine Gold)',
  METHOD_B_TOUCH_PTS: 'Method B (+Touch Points)',
  METHOD_B_PLUS_TOUCH: 'Method B (+Touch Points)',
};

export function formatGhatMethodLabel(method?: string | null): string {
  if (!method) return '—';
  const key = method.trim().toUpperCase();
  return GHAT_METHOD_LABELS[key] ?? formatEnumFallback(method);
}

const PURITY_CONVENTION_LABELS: Record<string, string> = {
  '100': '100% Pure Fine Gold',
  '100.0': '100% Pure Fine Gold',
  '100.00': '100% Pure Fine Gold',
  '999': '999.0 Bullion Standard',
  '999.0': '999.0 Bullion Standard',
  '999.00': '999.0 Bullion Standard',
};

export function formatPurityConventionLabel(
  convention?: string | number | null
): string {
  if (convention === null || convention === undefined) return '—';
  const key = String(convention).trim();
  return PURITY_CONVENTION_LABELS[key] ?? formatEnumFallback(key);
}

const ENTITY_TYPE_LABELS: Record<string, string> = {
  INDIVIDUAL_HUF: 'Individual / HUF',
  FIRM_LLP_COMPANY: 'Firm / LLP / Company',
};

export function formatEntityTypeLabel(entityType?: string | null): string {
  if (!entityType) return '—';
  const key = entityType.trim().toUpperCase();
  return ENTITY_TYPE_LABELS[key] ?? formatEnumFallback(entityType);
}

const JOB_BAG_STATUS_LABELS: Record<string, string> = {
  OPEN: 'Open (In Progress)',
  PAUSED_ANOMALY: 'Paused — Anomaly Review',
  DOOT_VERIFIED: 'Doot Verified',
  AWAITING_VOICE_OTP: 'Awaiting Voice-OTP',
  SETTLED: 'Settled & Paid',
};

export function formatJobBagStatusLabel(status?: string | null): string {
  if (!status) return '—';
  const key = status.trim().toUpperCase();
  return JOB_BAG_STATUS_LABELS[key] ?? formatEnumFallback(status);
}

const TDS_CODE_LABELS: Record<string, string> = {
  NO_TDS: '0% (Below Threshold)',
  BELOW_THRESHOLD: '0% (Below Threshold)',
  '194C_INDIVIDUAL_HUF': 'Sec 393 / 194C (1% Individual / HUF)',
  '194C_FIRM_LLP_COMPANY': 'Sec 393 / 194C (2% Firm / LLP / Company)',
  '194C_1PCT': 'Sec 393 / 194C (1%)',
  '194C_2PCT': 'Sec 393 / 194C (2%)',
  '206AA_NO_PAN': 'Sec 397 / legacy 206AA (20% No PAN)',
  SEC_397_NO_PAN: 'Sec 397 / legacy 206AA (20% No PAN)',
  SEC_397_206AA_20PCT: 'Sec 397 / legacy 206AA (20% No PAN)',
};

export function formatTdsCodeLabel(tdsCode?: string | null): string {
  if (!tdsCode) return '0%';
  const key = tdsCode.trim().toUpperCase();
  return TDS_CODE_LABELS[key] ?? formatEnumFallback(tdsCode);
}

const EXECUTION_MODE_LABELS: Record<string, string> = {
  LIVE_LYZR: 'Live Lyzr API',
  LIVE_LYZR_API: 'Live Lyzr API',
  LIVE_SARVAM: 'Live Sarvam AI',
  LIVE_VISION: 'Live Vision AI',
  HYBRID_LIVE_FALLBACK: 'Hybrid Live + Fallback',
  LOCAL_FALLBACK: 'Local Fallback',
  LOCAL_DETERMINISTIC: 'Local Deterministic',
  SIMULATED: 'Simulated Sandbox',
};

export function formatExecutionModeLabel(mode?: string | null): string {
  if (!mode) return '—';
  const key = mode.trim().toUpperCase();
  return EXECUTION_MODE_LABELS[key] ?? formatEnumFallback(mode);
}

const RBAC_SCOPE_LABELS: Record<string, string> = {
  DOOT_SINGLE_BAG_ONLY: 'Single-Bag Doot Isolation (Vault & PAN Redacted)',
  SINGLE_BAG_ONLY: 'Single-Bag Doot Isolation (Vault & PAN Redacted)',
  DOOT_SCOPED_DISPUTE: 'Single-Bag Dispute Scope (Vault & PAN Redacted)',
};

export function formatRbacScopeLabel(scope?: string | null): string {
  if (!scope) return 'Single-Bag Doot Isolation';
  const key = scope.trim().toUpperCase();
  return RBAC_SCOPE_LABELS[key] ?? formatEnumFallback(scope);
}

const DOOT_EVENT_TYPE_LABELS: Record<string, string> = {
  DOOT_VERIFIED_MONTHLY_SHOP_ACCRUAL: 'Monthly 35% Shop Subscription Share Unlocked',
  MONTHLY_SHOP_SUBSCRIPTION_SHARE: 'Monthly 35% Shop Subscription Share Unlocked',
  ONBOARDING_MILESTONE_VERIFIED: 'Onboarding Milestone — Monthly 35% Share Unlocked',
  DISPUTE_MILESTONE_VERIFIED: 'Dispute Milestone — Monthly 35% Share Unlocked',
  AHC_MILESTONE_VERIFIED: 'BIS AHC Milestone — Monthly 35% Share Unlocked',
};

export function formatDootEventTypeLabel(eventType?: string | null): string {
  if (!eventType) return 'Monthly 35% Shop Subscription Share Unlocked';
  const key = eventType.trim().toUpperCase();
  return DOOT_EVENT_TYPE_LABELS[key] ?? formatEnumFallback(eventType);
}

const PAYMENT_MODE_LABELS: Record<string, string> = {
  UPI: 'UPI',
  IMPS: 'IMPS',
  NEFT: 'NEFT',
  CASH: 'Cash',
};

export function formatPaymentModeLabel(mode?: string | null): string {
  if (!mode) return '—';
  const key = mode.trim().toUpperCase();
  return PAYMENT_MODE_LABELS[key] ?? formatEnumFallback(mode);
}

const CHANNEL_LABELS: Record<string, string> = {
  WHATSAPP: 'WhatsApp',
  WHATSAPP_SIMULATED: 'WhatsApp (Simulated)',
  IVR: '8kHz Plivo IVR',
  IVR_8KHZ: '8kHz Plivo IVR',
  PLIVO_IVR_8KHZ: '8kHz Plivo IVR',
  IVR_FALLBACK: '8kHz Plivo IVR Fallback',
};

export function formatChannelLabel(channel?: string | null): string {
  if (!channel) return '—';
  const key = channel.trim().toUpperCase();
  return CHANNEL_LABELS[key] ?? formatEnumFallback(channel);
}