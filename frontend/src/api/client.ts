export const API_BASE_URL: string = (
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
).replace(/\/+$/, '');

export const API_TIMEOUT_MS = 25_000;
const COLD_START_HINT_DELAY_MS = 2_500;

export const DEMO_SHOP_ID = 'SHOP_RAIPUR_01';
export const DEMO_KARIGAR_RAMESH_ID = 'KARIGAR_RAMESH_01';
export const DEMO_KARIGAR_SUBHASH_ID = 'KARIGAR_SUBHASH_02';
export const DEMO_BAG_BANGLE_ID = 'BAG_DEMO_BANGLE_01';
export const DEMO_BAG_AGED_ID = 'BAG_DEMO_AGED_02';

export const OFFLINE_QUEUE_STORAGE_KEY = 'tanchsetu_offline_issue_queue_v1';
export const OFFLINE_FAILED_QUEUE_STORAGE_KEY = 'tanchsetu_offline_failed_queue_v1';
export const OFFLINE_MODE_STORAGE_KEY = 'tanchsetu_simulated_offline_v1';
export const SNAPSHOT_CACHE_STORAGE_KEY = 'tanchsetu_offline_snapshot_v1';

// ---------------------------------------------------------------------------
// Backend Domain Types (Exact Decimal Strings — Zero Client-Side Math)
// ---------------------------------------------------------------------------

export interface HealthResponse {
  status: string;
  service: string;
  lyzr_mode: string;
  sarvam_mode: string;
  timestamp_iso: string;
}

export interface ShopProfile {
  shop_id: string;
  shop_name: string;
  entity_type: string;
  prev_fy_turnover_inr: string;
  gstin: string | null;
  private_vault_gold_g: string;
  settlement_purity_convention: '100.0' | '999.0' | string;
  ghat_method: 'METHOD_A_PCT_FINE' | 'METHOD_B_TOUCH_PTS' | 'METHOD_B_PLUS_TOUCH' | string;
  default_language: string;
  custom_ghat_bands_json?: string | Record<string, (string | number)[]> | null;
  bis_hallmarking_district_mandatory: boolean;
}

export interface ShopConfigPatchRequest {
  settlement_purity_convention?: string;
  ghat_method?: string;
  default_language?: string;
  custom_ghat_bands_json?: Record<string, (string | number)[]>;
  bis_hallmarking_district_mandatory?: boolean;
}

export interface DpdpNoticeResponse {
  language?: string;
  notice_version?: string;
  title?: string;
  notice_text?: string;
  body?: string;
  text?: string;
  purposes?:
    | Record<string, string>
    | Array<string | { purpose_id?: string; description?: string; label?: string }>;
  purpose_labels?: string[] | Record<string, string>;
  data_fiduciary?: string;
  withdrawal_rights?: string;
  [key: string]: unknown;
}

export interface DpdpConsentCreateRequest {
  subject_id: string;
  language: string;
  purpose_id: string;
  voice_transcript: string;
}

export interface DpdpConsentRecord {
  consent_id: string;
  subject_id: string;
  language: string;
  purpose_id: string;
  voice_consent_sha256?: string;
  voice_hash_sha256?: string;
  audio_or_transcript_sha256?: string;
  voice_sha256?: string;
  granted_at_iso?: string;
  revoked_at_iso?: string | null;
  status?: string;
  [key: string]: unknown;
}

export interface Karigar {
  karigar_id: string;
  name: string;
  phone: string;
  pan: string | null;
  entity_type: string;
  gst_registered: boolean;
  preferred_language: string;
  cumulative_fy_majuri_inr: string;
}

export interface JobBag {
  job_bag_id: string;
  shop_id: string;
  karigar_id: string;
  category: string;
  issued_gross_g: string;
  issued_touch_pct: string;
  issued_fine_g: string;
  returned_gross_g?: string | null;
  returned_touch_pct?: string | null;
  claimed_ghat_input?: string | null;
  status: 'OPEN' | 'PAUSED_ANOMALY' | 'DOOT_VERIFIED' | 'AWAITING_VOICE_OTP' | 'SETTLED' | string;
  issued_at_iso: string;
  due_at_iso: string;
  challan_number: string | null;
  idempotency_key: string | null;
  doot_case_token?: string | null;
  case_token?: string | null;
  voice_otp_pending?: boolean;
  voice_otp_masked?: string | null;
  [key: string]: unknown;
}

export interface SettlementState {
  job_bag_id: string;
  shop_id: string;
  karigar_id: string;
  voice_otp: string | null;
  voice_otp_pending?: boolean;
  voice_otp_masked?: string | null;
  voice_otp_verified: boolean;
  majuri_bill_inr: string;
  tds_base_inr: string;
  tds_amount_inr: string;
  tds_deducted_inr?: string;
  tds_rate_pct: string;
  tds_code: string | null;
  retroactive_crossing_trap: boolean;
  net_cash_payable_inr: string;
  upi_payout_inr?: string | null;
  paid_amount_inr?: string | null;
  shortfall_recoverable_inr?: string | null;
  upi_reference?: string | null;
  payout_json: string | null;
  settled_at_iso: string | null;
  updated_at_iso: string;
}

export interface IssueJobBagRequest {
  shop_id?: string;
  karigar_id?: string;
  category?: string | null;
  issued_gross_g?: string | null;
  issued_touch_pct?: string | null;
  voice_transcript?: string | null;
  scale_demo_preset?: string | null;
  due_days?: number;
  idempotency_key?: string;
  simulate_timeout?: boolean;
}

export interface IssueJobBagResponse {
  idempotent_replay: boolean;
  job_bag: JobBag;
  rule55_challan?: Record<string, unknown>;
  challan?: Record<string, unknown>;
  traces?: PramgTrace[];
  [key: string]: unknown;
}

export interface CompareGhatRequest {
  net_g?: string;
  touch_pct?: string;
  ghat_value?: string;
  spot_rate_per_g?: string;
}

export interface CompareGhatResponse {
  job_bag_id: string;
  comparison: Record<string, unknown>;
}

export interface ReconcileReturnRequest {
  returned_gross_g: string;
  stone_carats?: string;
  laakh_wax_g?: string;
  returned_touch_pct?: string;
  claimed_ghat_value?: string;
  scrap_fine_g?: string;
  xrf_touch_ppt?: string | null;
  majuri_inr?: string;
  cash_payment_today_inr?: string;
  spot_rate_per_g?: string;
  simulate_timeout?: boolean;
}

export interface ReconcileReturnResponse {
  job_bag?: JobBag;
  status?: string;
  paused_for_anomaly?: boolean;
  doot_bundle?: Record<string, unknown> | null;
  case_token?: string | null;
  doot_case_token?: string | null;
  voice_otp?: string | null;
  voice_otp_pending?: boolean;
  voice_otp_masked?: string | null;
  shortfall_recoverable_inr?: string | null;
  tds?:
    | (Record<string, unknown> & {
        upi_payout_inr?: string;
        shortfall_recoverable_inr?: string | null;
      })
    | null;
  cash_limit?: Record<string, unknown> | null;
  sec36_4_cash_alert?: Record<string, unknown> | null;
  reconciliation?: Record<string, unknown> | null;
  anomaly?: Record<string, unknown> | null;
  [key: string]: unknown;
}

export interface FastForwardRequest {
  days_offset?: number;
  hours_to_deadline?: number | null;
  spot_rate_per_g?: string;
}

export interface FastForwardResponse {
  job_bag?: JobBag;
  gst_evaluation?: Record<string, unknown>;
  gst_sec_143?: Record<string, unknown>;
  deemed_supply?: Record<string, unknown>;
  wedding_alert?: Record<string, unknown>;
  wedding_72hr_checkin_triggered?: boolean;
  [key: string]: unknown;
}

export interface SandboxPanResponse {
  sandbox_badge: string;
  is_simulated: boolean;
  provider: string;
  valid: boolean;
  pan_masked?: string;
  pan_input_masked?: string;
  status?: string;
  fourth_character?: string | null;
  holder_category?: string;
  entity_type?: string | null;
  tds_code_hint: string;
  tds_rate_pct_hint: string;
  aadhaar_seeding_status?: string;
  message?: string;
  verified_at_iso: string;
}

export interface SandboxHuidRequest {
  huid_code: string;
  expected_touch_ppt?: string;
  measured_xrf_ppt?: string;
  article_weight_g?: string;
  article_count?: number;
  category?: string;
  shop_turnover_inr?: string;
}

export interface SandboxHuidResponse {
  sandbox_badge: string;
  is_simulated: boolean;
  provider: string;
  api_availability_note: string;
  huid_code: string;
  huid_format_valid: boolean;
  xrf_status: string;
  ahc_voucher: Record<string, unknown>;
  bis_evaluation: Record<string, unknown>;
}

export interface KarigarTtsPayload {
  text: string;
  vernacular_summary?: string;
  english_subtitle?: string | null;
  audio_base64?: string | null;
  language_code?: string;
  tts_language_code?: string;
  char_count?: number;
  tts_char_count?: number;
  within_250_char_cap?: boolean;
  sarvam_model?: string;
  execution_mode?: string;
  latency_ms?: number;
  provider?: string;
  [key: string]: unknown;
}

export interface TtsSpeakRequest {
  text: string;
  language_code: string;
}

export interface TtsSpeakResponse {
  text?: string;
  language_code?: string;
  tts_language_code?: string;
  audio_base64?: string | null;
  sarvam_model?: string;
  execution_mode?: string;
  tts_char_count?: number;
  char_count?: number;
  within_250_char_cap?: boolean;
  latency_ms?: number;
  cost_inr?: string;
  [key: string]: unknown;
}

export interface KarigarLedgerResponse {
  karigar: Karigar;
  karigar_subscription_fee_inr: string;
  fine_gold_open_balance_g: string;
  open_fine_gold_balance_g?: string;
  total_fine_gold_issued_g: string;
  total_verified_fine_gold_crafted_g?: string;
  settled_bags_count?: number;
  total_bags_count?: number;
  cumulative_fy_majuri_inr: string;
  language?: string;
  tts_language_code?: string;
  vernacular_summary?: string;
  english_subtitle?: string | null;
  job_bags: Array<
    JobBag & {
      settlement: SettlementState | null;
      payout_receipt?: Record<string, unknown> | null;
    }
  >;
  portable_work_history: {
    credential_type: string;
    karigar_name: string;
    subscription_fee_inr: string;
    total_bags_handled: number;
    settled_bags: number;
    total_bags_count?: number;
    settled_bags_count?: number;
    open_fine_gold_balance_g?: string;
    total_fine_gold_crafted_g: string;
    total_verified_fine_gold_crafted_g?: string;
    cumulative_fy_majuri_inr: string;
    summary_text: string;
    exported_at_iso: string;
  };
  tts?: KarigarTtsPayload | null;
  tts_playback?: KarigarTtsPayload | null;
}

export interface VoiceOtpApproveResponse {
  job_bag: JobBag;
  voice_otp_verified: boolean;
  upi_payout_inr?: string;
  shortfall_recoverable_inr?: string | null;
  payout: {
    sandbox_badge: string;
    is_simulated: boolean;
    provider: string;
    payout_id: string;
    utr: string;
    mode: string;
    currency: string;
    karigar_id: string;
    job_bag_id: string;
    net_payable_inr: string;
    upi_payout_inr?: string;
    shortfall_recoverable_inr?: string | null;
    voice_otp_verified: boolean;
    status: string;
    processed_at_iso: string;
  };
  whatsapp_receipt: SimulatedInboxMessage;
  tts: Record<string, unknown>;
  karigar_new_cumulative_fy_majuri_inr: string;
}

export interface DootScopedCaseResponse {
  rbac_scope: string;
  job_bag_id: string;
  case_token?: string;
  category?: string;
  status?: string;
  [key: string]: unknown;
}

export interface DootVerifyRequest {
  doot_id?: string;
  reweigh_gross_g?: string | null;
  verified_xrf_touch_pct?: string | null;
  notes?: string;
}

export interface DootVerifyResponse {
  verification: Record<string, unknown>;
  hmac_signature_prefix: string;
  voice_otp?: string | null;
  voice_otp_pending?: boolean;
  voice_otp_masked?: string | null;
  job_bag: JobBag;
}

export interface DootLedgerEntry {
  ledger_id?: string;
  doot_id: string;
  shop_id: string;
  job_bag_id?: string;
  event_type?: string;
  commission_inr: string;
  created_at_iso?: string;
  [key: string]: unknown;
}

export interface DootLedgerResponse {
  entry_count: number;
  total_commission_inr: string;
  entries: DootLedgerEntry[];
  unit_economics: Record<string, unknown>;
}

export interface PramgTrace {
  trace_id?: string;
  job_bag_id: string;
  step_name: string;
  payload_json?: string;
  payload: Record<string, unknown>;
  cost_inr: string;
  created_at_iso: string;
  execution_mode?: string;
  lyzr_mode?: string;
  lyzr_session_id?: string | null;
  lyzr_agent_id?: string | null;
  sarvam_model?: string | null;
  latency_ms?: number | string | null;
  char_count?: number | null;
  pii_redaction_proof?: Record<string, unknown> | Array<Record<string, unknown>> | null;
}

export interface CostBreakdownInr {
  sarvam_stt?: string;
  sarvam_tts?: string;
  sarvam_105b?: string;
  sarvam_doc_ai?: string;
  lyzr_vpc?: string;
  whatsapp?: string;
  ivr_buffer?: string;
  stt_inr?: string;
  tts_inr?: string;
  llm_inr?: string;
  lyzr_vpc_inr?: string;
  whatsapp_ivr_inr?: string;
  stt?: string;
  tts?: string;
  llm?: string;
  whatsapp_ivr?: string;
  total_inr?: string;
  [key: string]: string | number | undefined;
}

export interface TracesResponse {
  job_bag_id: string | null;
  trace_count: number;
  cumulative_cost_inr: string;
  total_logged_cost_inr?: string;
  benchmark_bag_cost_inr: string;
  target_bag_cost_inr?: string;
  western_gpt4o_benchmark_inr?: string;
  western_stack_benchmark_inr?: string;
  cost_savings_pct?: string | number;
  cost_breakdown_inr?: CostBreakdownInr | null;
  latency_ms?: number | string | null;
  lyzr_session_id?: string | null;
  pii_redaction_proof?: Array<Record<string, unknown>> | Record<string, unknown> | null;
  traces: PramgTrace[];
}

export interface SimulatedInboxMessage {
  sandbox_badge: string;
  is_simulated: boolean;
  message_id: string;
  channel: string;
  recipient_masked: string;
  language: string;
  text: string;
  char_count: number;
  ivr_cap_enforced: boolean;
  job_bag_id: string;
  dispatched_at_iso: string;
}

export interface EvalSuiteResponse {
  passed?: number;
  total?: number;
  pass_rate_pct?: number | string;
  all_passed?: boolean;
  checks?: Array<Record<string, unknown>>;
  results?: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

export interface OfflineQueuedIssue {
  queue_id: string;
  queued_at_iso: string;
  payload: IssueJobBagRequest & { idempotency_key: string };
  last_error?: string;
}

export interface OfflineFailedIssue extends OfflineQueuedIssue {
  http_status: number;
  error_detail: string;
  failed_at_iso: string;
}

export interface OfflineSnapshotCache {
  shop: ShopProfile | null;
  karigars: Karigar[];
  jobBags: JobBag[];
  cached_at_iso: string;
}

// ---------------------------------------------------------------------------
// Cold-Start State Notification & Timeout Error Helpers
// ---------------------------------------------------------------------------

export type ColdStartListener = (isWaking: boolean, detail?: string) => void;

const coldStartListeners = new Set<ColdStartListener>();
let backendHasRespondedOnce = false;
let currentColdStartWaking = false;

function setColdStartWaking(isWaking: boolean, detail?: string): void {
  if (currentColdStartWaking === isWaking && !detail) return;
  currentColdStartWaking = isWaking;
  coldStartListeners.forEach((listener) => {
    try {
      listener(isWaking, detail);
    } catch {
      // Ignore listener exceptions
    }
  });
}

export function isBackendWaking(): boolean {
  return currentColdStartWaking;
}

export function hasBackendResponded(): boolean {
  return backendHasRespondedOnce;
}

export function onColdStartStateChange(listener: ColdStartListener): () => void {
  coldStartListeners.add(listener);
  listener(currentColdStartWaking);
  return () => {
    coldStartListeners.delete(listener);
  };
}

export class BackendTimeoutError extends Error {
  readonly isTimeout = true;
  readonly timeoutMs: number;

  constructor(
    timeoutMs: number = API_TIMEOUT_MS,
    message: string = `Backend request timed out after ${Math.round(timeoutMs / 1000)}s (server may still be waking up).`
  ) {
    super(message);
    this.name = 'BackendTimeoutError';
    this.timeoutMs = timeoutMs;
  }
}

export function isColdStartTimeoutError(err: unknown): err is BackendTimeoutError {
  return (
    err instanceof BackendTimeoutError ||
    (typeof err === 'object' &&
      err !== null &&
      'isTimeout' in err &&
      (err as { isTimeout?: unknown }).isTimeout === true)
  );
}

// ---------------------------------------------------------------------------
// Offline Read-Through Snapshot Cache (shop, karigars, jobBags)
// ---------------------------------------------------------------------------

export function readOfflineSnapshot(): OfflineSnapshotCache | null {
  try {
    const raw = localStorage.getItem(SNAPSHOT_CACHE_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<OfflineSnapshotCache>;
    return {
      shop: parsed.shop ?? null,
      karigars: Array.isArray(parsed.karigars) ? parsed.karigars : [],
      jobBags: Array.isArray(parsed.jobBags) ? parsed.jobBags : [],
      cached_at_iso: typeof parsed.cached_at_iso === 'string' ? parsed.cached_at_iso : '',
    };
  } catch {
    return null;
  }
}

export function writeOfflineSnapshot(partial: {
  shop?: ShopProfile | null;
  karigars?: Karigar[];
  jobBags?: JobBag[];
}): void {
  try {
    const existing = readOfflineSnapshot();
    const next: OfflineSnapshotCache = {
      shop: partial.shop !== undefined ? partial.shop : existing?.shop ?? null,
      karigars: partial.karigars !== undefined ? partial.karigars : existing?.karigars ?? [],
      jobBags: partial.jobBags !== undefined ? partial.jobBags : existing?.jobBags ?? [],
      cached_at_iso: new Date().toISOString(),
    };
    localStorage.setItem(SNAPSHOT_CACHE_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Ignore storage quota exceptions
  }
}

// ---------------------------------------------------------------------------
// Deterministic UUID Helper & Offline Queue Persistence
// ---------------------------------------------------------------------------

export function generateIdempotencyUuid(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `IDEM-${crypto.randomUUID().toUpperCase()}`;
  }
  const bytes = new Uint8Array(16);
  for (let i = 0; i < 16; i += 1) {
    bytes[i] = Math.floor(Math.random() * 256);
  }
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  return `IDEM-${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`.toUpperCase();
}

export function getSimulatedOfflineMode(): boolean {
  try {
    return localStorage.getItem(OFFLINE_MODE_STORAGE_KEY) === 'true';
  } catch {
    return false;
  }
}

export function setSimulatedOfflineMode(enabled: boolean): void {
  try {
    localStorage.setItem(OFFLINE_MODE_STORAGE_KEY, enabled ? 'true' : 'false');
  } catch {
    // Ignore storage quota exceptions
  }
}

export function readOfflineQueue(): OfflineQueuedIssue[] {
  try {
    const raw = localStorage.getItem(OFFLINE_QUEUE_STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as OfflineQueuedIssue[]) : [];
  } catch {
    return [];
  }
}

function writeOfflineQueue(items: OfflineQueuedIssue[]): void {
  try {
    localStorage.setItem(OFFLINE_QUEUE_STORAGE_KEY, JSON.stringify(items));
  } catch {
    // Ignore storage quota exceptions
  }
}

export function clearOfflineQueue(): void {
  try {
    localStorage.removeItem(OFFLINE_QUEUE_STORAGE_KEY);
  } catch {
    // Ignore storage quota exceptions
  }
}

export function readFailedOfflineQueue(): OfflineFailedIssue[] {
  try {
    const raw = localStorage.getItem(OFFLINE_FAILED_QUEUE_STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as OfflineFailedIssue[]) : [];
  } catch {
    return [];
  }
}

function writeFailedOfflineQueue(items: OfflineFailedIssue[]): void {
  try {
    localStorage.setItem(OFFLINE_FAILED_QUEUE_STORAGE_KEY, JSON.stringify(items));
  } catch {
    // Ignore storage quota exceptions
  }
}

function recordFailedOfflineIssue(
  item: OfflineQueuedIssue,
  httpStatus: number,
  errorDetail: string
): void {
  const current = readFailedOfflineQueue().filter(
    (f) => f.payload.idempotency_key !== item.payload.idempotency_key
  );
  const failedEntry: OfflineFailedIssue = {
    ...item,
    last_error: errorDetail,
    http_status: httpStatus,
    error_detail: errorDetail,
    failed_at_iso: new Date().toISOString(),
  };
  writeFailedOfflineQueue([...current, failedEntry]);
}

export function removeFailedOfflineIssue(idempotencyKey: string): void {
  const next = readFailedOfflineQueue().filter(
    (f) => f.payload.idempotency_key !== idempotencyKey
  );
  writeFailedOfflineQueue(next);
}

export function clearFailedOfflineQueue(): void {
  try {
    localStorage.removeItem(OFFLINE_FAILED_QUEUE_STORAGE_KEY);
  } catch {
    // Ignore storage quota exceptions
  }
}

export function enqueueOfflineIssue(
  payload: IssueJobBagRequest,
  lastError?: string
): OfflineQueuedIssue {
  const idempotency_key = payload.idempotency_key || generateIdempotencyUuid();
  const current = readOfflineQueue();
  const existing = current.find((q) => q.payload.idempotency_key === idempotency_key);
  if (existing) {
    return existing;
  }
  const entry: OfflineQueuedIssue = {
    queue_id: idempotency_key,
    queued_at_iso: new Date().toISOString(),
    payload: { ...payload, idempotency_key },
    last_error: lastError,
  };
  writeOfflineQueue([...current, entry]);
  return entry;
}

export function removeOfflineIssue(idempotencyKey: string): void {
  const next = readOfflineQueue().filter((q) => q.payload.idempotency_key !== idempotencyKey);
  writeOfflineQueue(next);
}

export interface ReplaySummary {
  attempted: number;
  succeeded: number;
  replayed_idempotent: number;
  remaining: number;
  rejected_4xx: number;
  skipped_in_flight: boolean;
  errors: string[];
}

let isReplayingOfflineQueue = false;

function isNavigatorOffline(): boolean {
  return typeof navigator !== 'undefined' && !navigator.onLine;
}

export async function replayOfflineQueue(): Promise<ReplaySummary> {
  if (isReplayingOfflineQueue) {
    return {
      attempted: 0,
      succeeded: 0,
      replayed_idempotent: 0,
      remaining: readOfflineQueue().length,
      rejected_4xx: readFailedOfflineQueue().length,
      skipped_in_flight: true,
      errors: [],
    };
  }

  const queue = readOfflineQueue();
  const summary: ReplaySummary = {
    attempted: queue.length,
    succeeded: 0,
    replayed_idempotent: 0,
    remaining: queue.length,
    rejected_4xx: readFailedOfflineQueue().length,
    skipped_in_flight: false,
    errors: [],
  };

  if (queue.length === 0 || getSimulatedOfflineMode() || isNavigatorOffline()) {
    return summary;
  }

  isReplayingOfflineQueue = true;
  try {
    for (const item of queue) {
      try {
        const res = await apiFetch<IssueJobBagResponse>('/api/job-bags/issue', {
          method: 'POST',
          body: JSON.stringify(item.payload),
        });
        removeOfflineIssue(item.payload.idempotency_key);
        removeFailedOfflineIssue(item.payload.idempotency_key);
        summary.succeeded += 1;
        if (res.idempotent_replay) {
          summary.replayed_idempotent += 1;
        }
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Replay failed';
        summary.errors.push(`${item.payload.idempotency_key}: ${msg}`);
        // Retain 4xx rejected items in a visible retryable list instead of silently deleting them
        if (err instanceof ApiError && err.status >= 400 && err.status < 500) {
          removeOfflineIssue(item.payload.idempotency_key);
          recordFailedOfflineIssue(item, err.status, err.detail);
        }
      }
    }
  } finally {
    isReplayingOfflineQueue = false;
  }

  summary.remaining = readOfflineQueue().length;
  summary.rejected_4xx = readFailedOfflineQueue().length;
  return summary;
}

export async function retryFailedOfflineIssue(
  idempotencyKey: string
): Promise<IssueJobBagResponse | null> {
  if (isReplayingOfflineQueue) return null;

  const item = readFailedOfflineQueue().find(
    (f) => f.payload.idempotency_key === idempotencyKey
  );
  if (!item) return null;

  isReplayingOfflineQueue = true;
  try {
    const res = await apiFetch<IssueJobBagResponse>('/api/job-bags/issue', {
      method: 'POST',
      body: JSON.stringify(item.payload),
    });
    removeFailedOfflineIssue(idempotencyKey);
    return res;
  } catch (err) {
    if (err instanceof ApiError && err.status >= 400 && err.status < 500) {
      recordFailedOfflineIssue(item, err.status, err.detail);
    }
    throw err;
  } finally {
    isReplayingOfflineQueue = false;
  }
}

export async function retryAllFailedOfflineIssues(): Promise<ReplaySummary> {
  if (isReplayingOfflineQueue) {
    return {
      attempted: 0,
      succeeded: 0,
      replayed_idempotent: 0,
      remaining: readOfflineQueue().length,
      rejected_4xx: readFailedOfflineQueue().length,
      skipped_in_flight: true,
      errors: [],
    };
  }

  const failedItems = readFailedOfflineQueue();
  const summary: ReplaySummary = {
    attempted: failedItems.length,
    succeeded: 0,
    replayed_idempotent: 0,
    remaining: readOfflineQueue().length,
    rejected_4xx: failedItems.length,
    skipped_in_flight: false,
    errors: [],
  };

  if (failedItems.length === 0 || getSimulatedOfflineMode() || isNavigatorOffline()) {
    return summary;
  }

  isReplayingOfflineQueue = true;
  try {
    for (const item of failedItems) {
      try {
        const res = await apiFetch<IssueJobBagResponse>('/api/job-bags/issue', {
          method: 'POST',
          body: JSON.stringify(item.payload),
        });
        removeFailedOfflineIssue(item.payload.idempotency_key);
        summary.succeeded += 1;
        if (res.idempotent_replay) {
          summary.replayed_idempotent += 1;
        }
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Retry failed';
        summary.errors.push(`${item.payload.idempotency_key}: ${msg}`);
        if (err instanceof ApiError && err.status >= 400 && err.status < 500) {
          recordFailedOfflineIssue(item, err.status, err.detail);
        }
      }
    }
  } finally {
    isReplayingOfflineQueue = false;
  }

  summary.rejected_4xx = readFailedOfflineQueue().length;
  return summary;
}

// ---------------------------------------------------------------------------
// Core Fetch Wrapper (25s AbortController Timeout + Render Cold-Start Signal)
// ---------------------------------------------------------------------------

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  if (getSimulatedOfflineMode()) {
    throw new TypeError('Simulated Offline Mode is active.');
  }

  const controller = new AbortController();
  let timedOut = false;

  const externalSignal = init?.signal;
  const onExternalAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }

  const wakeHintTimer: ReturnType<typeof setTimeout> | null = !backendHasRespondedOnce
    ? globalThis.setTimeout(() => {
        if (!backendHasRespondedOnce) {
          setColdStartWaking(true, 'Waking backend server (~30s)…');
        }
      }, COLD_START_HINT_DELAY_MS)
    : null;

  const timeoutTimer: ReturnType<typeof setTimeout> = globalThis.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, API_TIMEOUT_MS);

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers || {}),
      },
    });
    if (res.status !== 502 && res.status !== 503 && res.status !== 504) {
      backendHasRespondedOnce = true;
      setColdStartWaking(false);
    } else if (!backendHasRespondedOnce) {
      setColdStartWaking(true, 'Waking backend server (~30s)…');
    }
  } catch (err) {
    if (timedOut) {
      if (!backendHasRespondedOnce) {
        setColdStartWaking(true, 'Waking backend server (~30s)…');
      }
      throw new BackendTimeoutError(API_TIMEOUT_MS);
    }
    throw err;
  } finally {
    if (wakeHintTimer !== null) {
      globalThis.clearTimeout(wakeHintTimer);
    }
    globalThis.clearTimeout(timeoutTimer);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', onExternalAbort);
    }
  }

  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!res.ok) {
    const detail =
      data && typeof data === 'object' && 'detail' in data
        ? String((data as { detail: unknown }).detail)
        : `HTTP ${res.status}`;
    throw new ApiError(res.status, detail);
  }

  return data as T;
}

// ---------------------------------------------------------------------------
// Typed Endpoint Methods (1:1 with backend/main.py)
// ---------------------------------------------------------------------------

export function speakVernacularTts(
  text: string,
  languageCode: string
): Promise<TtsSpeakResponse> {
  return apiFetch<TtsSpeakResponse>('/api/tts/speak', {
    method: 'POST',
    body: JSON.stringify({
      text,
      language_code: languageCode,
    }),
  });
}

export const api = {
  // Health, Reset, Eval
  health: () => apiFetch<HealthResponse>('/health'),
  resetDemo: () => apiFetch<Record<string, unknown>>('/api/demo/reset', { method: 'POST' }),
  runEval: () => apiFetch<EvalSuiteResponse>('/eval'),

  // Shop & Regional Controls
  getShop: async (shopId: string = DEMO_SHOP_ID) => {
    const data = await apiFetch<ShopProfile>(`/api/shops/${encodeURIComponent(shopId)}`);
    writeOfflineSnapshot({ shop: data });
    return data;
  },
  patchShopConfig: async (shopId: string, body: ShopConfigPatchRequest) => {
    const data = await apiFetch<ShopProfile>(
      `/api/shops/${encodeURIComponent(shopId)}/config`,
      {
        method: 'PATCH',
        body: JSON.stringify(body),
      }
    );
    writeOfflineSnapshot({ shop: data });
    return data;
  },

  // DPDP Consent
  getDpdpNotice: (language: string = 'hi') =>
    apiFetch<DpdpNoticeResponse>(`/api/dpdp/notice?language=${encodeURIComponent(language)}`),
  recordDpdpConsent: (body: DpdpConsentCreateRequest) =>
    apiFetch<DpdpConsentRecord>('/api/dpdp/consent', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  revokeDpdpConsent: (consentId: string) =>
    apiFetch<DpdpConsentRecord>(`/api/dpdp/consent/${encodeURIComponent(consentId)}/revoke`, {
      method: 'POST',
    }),
  listDpdpConsents: (subjectId: string) =>
    apiFetch<{ subject_id: string; count: number; consents: DpdpConsentRecord[] }>(
      `/api/dpdp/consents/${encodeURIComponent(subjectId)}`
    ),

  // Karigars & Job Bags
  listKarigars: async () => {
    const data = await apiFetch<{ count: number; karigars: Karigar[] }>('/api/karigars');
    writeOfflineSnapshot({ karigars: data.karigars });
    return data;
  },
  listJobBags: async (shopId: string = DEMO_SHOP_ID) => {
    const data = await apiFetch<{ shop_id: string; count: number; job_bags: JobBag[] }>(
      `/api/job-bags?shop_id=${encodeURIComponent(shopId)}`
    );
    writeOfflineSnapshot({ jobBags: data.job_bags });
    return data;
  },
  getJobBag: (jobBagId: string) =>
    apiFetch<{ job_bag: JobBag; settlement: SettlementState | null; traces: PramgTrace[] }>(
      `/api/job-bags/${encodeURIComponent(jobBagId)}`
    ),

  issueJobBagWithOfflineSupport: async (
    body: IssueJobBagRequest
  ): Promise<
    { queued: true; queueEntry: OfflineQueuedIssue } | { queued: false; data: IssueJobBagResponse }
  > => {
    const payload: IssueJobBagRequest & { idempotency_key: string } = {
      ...body,
      idempotency_key: body.idempotency_key || generateIdempotencyUuid(),
    };

    if (getSimulatedOfflineMode() || isNavigatorOffline()) {
      const queueEntry = enqueueOfflineIssue(payload, 'Offline mode active');
      return { queued: true, queueEntry };
    }

    try {
      const data = await apiFetch<IssueJobBagResponse>('/api/job-bags/issue', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      return { queued: false, data };
    } catch (err) {
      // Queue only on network/offline failure, NOT on explicit 4xx business rule rejections (e.g. DPDP 403)
      if (!(err instanceof ApiError)) {
        const msg = err instanceof Error ? err.message : 'Network unreachable';
        const queueEntry = enqueueOfflineIssue(payload, msg);
        return { queued: true, queueEntry };
      }
      throw err;
    }
  },

  compareGhat: (jobBagId: string, body: CompareGhatRequest) =>
    apiFetch<CompareGhatResponse>(`/api/job-bags/${encodeURIComponent(jobBagId)}/compare-ghat`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  reconcileReturn: (jobBagId: string, body: ReconcileReturnRequest) =>
    apiFetch<ReconcileReturnResponse>(
      `/api/job-bags/${encodeURIComponent(jobBagId)}/reconcile-return`,
      {
        method: 'POST',
        body: JSON.stringify(body),
      }
    ),

  fastForward: (jobBagId: string, body: FastForwardRequest) =>
    apiFetch<FastForwardResponse>(`/api/job-bags/${encodeURIComponent(jobBagId)}/fast-forward`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  // Compliance Exports & Sandbox Verifiers
  exportForm140: (shopId: string = DEMO_SHOP_ID) =>
    apiFetch<Record<string, unknown>>(`/api/exports/form140/${encodeURIComponent(shopId)}`),
  exportItc04: (shopId: string = DEMO_SHOP_ID) =>
    apiFetch<Record<string, unknown>>(`/api/exports/itc04/${encodeURIComponent(shopId)}`),
  verifyPanSandbox: (pan: string) =>
    apiFetch<SandboxPanResponse>('/api/sandbox/verify-pan', {
      method: 'POST',
      body: JSON.stringify({ pan }),
    }),
  verifyHuidSandbox: (body: SandboxHuidRequest) =>
    apiFetch<SandboxHuidResponse>('/api/sandbox/verify-huid', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  // Tab 2: Karigar Free View & Dual-Party Voice-OTP
  getKarigarLedger: (karigarId: string, language?: string, includeTts: boolean = false) => {
    const params = new URLSearchParams();
    if (language) params.set('language', language);
    params.set('include_tts', includeTts ? 'true' : 'false');
    return apiFetch<KarigarLedgerResponse>(
      `/api/karigars/${encodeURIComponent(karigarId)}/ledger?${params.toString()}`
    );
  },
  speakVernacularTts,
  approveVoiceOtp: (jobBagId: string, voiceOtp: string, karigarId?: string) =>
    apiFetch<VoiceOtpApproveResponse>(
      `/api/job-bags/${encodeURIComponent(jobBagId)}/voice-otp-approve`,
      {
        method: 'POST',
        body: JSON.stringify({ voice_otp: voiceOtp, karigar_id: karigarId ?? null }),
      }
    ),

  // Tab 3: JanAI Café / Doot RBAC Console
  getDootCase: (caseToken: string) =>
    apiFetch<DootScopedCaseResponse>(`/api/doot/case/${encodeURIComponent(caseToken.trim())}`),
  verifyDootCase: (caseToken: string, body: DootVerifyRequest) =>
    apiFetch<DootVerifyResponse>(`/api/doot/case/${encodeURIComponent(caseToken.trim())}/verify`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  getDootLedger: (dootId?: string) =>
    apiFetch<DootLedgerResponse>(
      dootId ? `/api/doot/ledger?doot_id=${encodeURIComponent(dootId)}` : '/api/doot/ledger'
    ),

  // Tab 4: PRAMG Traces, Simulated Inbox & Fault-Injection
  getTraces: (jobBagId?: string) =>
    apiFetch<TracesResponse>(
      jobBagId ? `/api/traces?job_bag_id=${encodeURIComponent(jobBagId)}` : '/api/traces'
    ),
  getSimulatedInbox: (jobBagId?: string, channel?: string) => {
    const params = new URLSearchParams();
    if (jobBagId) params.set('job_bag_id', jobBagId);
    if (channel) params.set('channel', channel);
    const qs = params.toString();
    return apiFetch<{ count: number; messages: SimulatedInboxMessage[] }>(
      qs ? `/api/simulated-inbox?${qs}` : '/api/simulated-inbox'
    );
  },
  simulateTimeout: (jobBagId: string) =>
    apiFetch<Record<string, unknown>>('/api/fault-injection/simulate-timeout', {
      method: 'POST',
      body: JSON.stringify({ job_bag_id: jobBagId }),
    }),
};

// ---------------------------------------------------------------------------
// Voice Synthesis Helper (Sarvam Audio Base64 -> Browser speechSynthesis Fallback)
// ---------------------------------------------------------------------------

let activeAudioElement: HTMLAudioElement | null = null;

export function stopVernacularAudio(): void {
  if (activeAudioElement) {
    try {
      activeAudioElement.pause();
      activeAudioElement.currentTime = 0;
    } catch {
      // Ignore playback stop errors
    }
    activeAudioElement = null;
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    window.speechSynthesis.cancel();
  }
}

export function speakVernacularText(
  text: string,
  languageCode: string = 'hi-IN',
  audioBase64?: string | null,
  onEnded?: () => void
): { mode: 'SARVAM_AUDIO' | 'WEB_SPEECH' | 'UNSUPPORTED' } {
  stopVernacularAudio();

  const playWithSpeechSynthesis = () => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = languageCode;
      utterance.rate = 0.95;
      utterance.onend = () => onEnded?.();
      utterance.onerror = () => onEnded?.();
      window.speechSynthesis.speak(utterance);
      return true;
    }
    onEnded?.();
    return false;
  };

  if (audioBase64 && audioBase64.trim().length > 20) {
    try {
      const src = audioBase64.startsWith('data:')
        ? audioBase64
        : `data:audio/wav;base64,${audioBase64}`;
      const audio = new Audio(src);
      activeAudioElement = audio;
      audio.onended = () => {
        if (activeAudioElement === audio) activeAudioElement = null;
        onEnded?.();
      };
      audio.onerror = () => {
        if (activeAudioElement === audio) activeAudioElement = null;
        playWithSpeechSynthesis();
      };
      const playPromise = audio.play();
      if (playPromise && typeof playPromise.catch === 'function') {
        playPromise.catch(() => {
          if (activeAudioElement === audio) activeAudioElement = null;
          playWithSpeechSynthesis();
        });
      }
      return { mode: 'SARVAM_AUDIO' };
    } catch {
      activeAudioElement = null;
      // Fall through cleanly to browser SpeechSynthesis
    }
  }

  if (playWithSpeechSynthesis()) {
    return { mode: 'WEB_SPEECH' };
  }

  return { mode: 'UNSUPPORTED' };
}

export function downloadJsonFile(filename: string, payload: unknown): void {
  const blob = new Blob([JSON.stringify(payload, null, 2)], {
    type: 'application/json;charset=utf-8',
  });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------------------
// Media Upgrade Endpoints: Sarvam Voice (STT + 105B) & Vision Parsing
// ---------------------------------------------------------------------------

export interface VoiceTranscribeRequest {
  audio_base64?: string | null;
  language_code?: string;
  fallback_transcript?: string | null;
}

export interface VoiceExtractedFields {
  action: 'ISSUE_JOB_BAG' | 'RECONCILE_RETURN' | string;
  gross_g: string;
  touch_pct: string;
  stone_carats: string;
  laakh_wax_g: string;
  claimed_ghat_value: string;
  category: string;
  majuri_inr: string;
}

export interface VoiceTranscribeResponse {
  transcript: string;
  language_code: string;
  extracted_fields: VoiceExtractedFields;
  execution_mode: 'LIVE_SARVAM' | 'HYBRID_LIVE_FALLBACK' | 'LOCAL_FALLBACK' | string;
  stt_execution_mode: string;
  intent_execution_mode: string;
  is_simulated: boolean;
  sandbox_badge: string | null;
  ws_config: Record<string, unknown>;
  audio_bytes_received: number;
  stt_cost_inr: string;
  intent_cost_inr: string;
  transcribed_at_iso: string;
  extracted_at_iso: string;
  zero_llm_math_enforced: boolean;
}

export type VisionDocType = 'DIGITAL_SCALE' | 'BIS_AHC_VOUCHER';

export interface VisionParseRequest {
  image_base64?: string | null;
  doc_type?: VisionDocType;
  demo_preset?: string | null;
}

export interface VisionParseResponse {
  doc_type: VisionDocType;
  bridge_doc_type: string;
  gross_g: string | null;
  unit: string | null;
  tare_zero_verified: boolean | null;
  xrf_touch_ppt: string | null;
  huid_code: string | null;
  ahc_center: string | null;
  confidence: string;
  image_bytes_received: number;
  execution_mode: string;
  is_simulated: boolean;
  sandbox_badge: string | null;
  cost_inr: string;
  parsed_at_iso: string;
}

export function transcribeVoiceAudio(
  body: VoiceTranscribeRequest
): Promise<VoiceTranscribeResponse> {
  return apiFetch<VoiceTranscribeResponse>('/api/voice/transcribe', {
    method: 'POST',
    body: JSON.stringify({
      audio_base64: body.audio_base64 ?? null,
      language_code: body.language_code ?? 'hi-IN',
      fallback_transcript: body.fallback_transcript ?? null,
    }),
  });
}

export function parseVisionDocument(
  body: VisionParseRequest
): Promise<VisionParseResponse> {
  return apiFetch<VisionParseResponse>('/api/vision/parse', {
    method: 'POST',
    body: JSON.stringify({
      image_base64: body.image_base64 ?? null,
      doc_type: body.doc_type ?? 'DIGITAL_SCALE',
      demo_preset: body.demo_preset ?? null,
    }),
  });
}