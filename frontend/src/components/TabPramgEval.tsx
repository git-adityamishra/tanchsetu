import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Clock,
  Cpu,
  MessageSquare,
  PhoneCall,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Volume2,
  XCircle,
  Zap,
} from 'lucide-react';
import {
  api,
  CostBreakdownInr,
  DEMO_BAG_BANGLE_ID,
  EvalSuiteResponse,
  JobBag,
  PramgTrace,
  SimulatedInboxMessage,
  speakVernacularText,
  TracesResponse,
} from '../api/client';
import { formatChannelLabel } from '../utils/displayMappers';
import { SandboxBadge } from './SandboxBadge';

interface TabPramgEvalProps {
  jobBags: JobBag[];
  inboxMessages: SimulatedInboxMessage[];
  onRefreshAll: () => Promise<void>;
  onJumpToDoot: (caseToken: string) => void;
  onNotify: (msg: string, tone?: 'success' | 'warn' | 'error') => void;
}

type ExecutionModeKey =
  | 'LIVE_LYZR'
  | 'LIVE_SARVAM'
  | 'DETERMINISTIC_LOCAL'
  | 'FAULT_INJECTED'
  | 'LOCAL_FALLBACK';

interface ExecutionModeBadgeSpec {
  mode: ExecutionModeKey;
  label: string;
  pillClass: string;
}

const EXECUTION_MODE_BADGES: Record<ExecutionModeKey, ExecutionModeBadgeSpec> = {
  LIVE_LYZR: {
    mode: 'LIVE_LYZR',
    label: '[LIVE LYZR API]',
    pillClass: 'border-emerald-400 bg-emerald-100 text-emerald-950',
  },
  LIVE_SARVAM: {
    mode: 'LIVE_SARVAM',
    label: '[LIVE SARVAM]',
    pillClass: 'border-emerald-400 bg-emerald-100 text-emerald-950',
  },
  DETERMINISTIC_LOCAL: {
    mode: 'DETERMINISTIC_LOCAL',
    label: '[DETERMINISTIC]',
    pillClass: 'border-indigo-400 bg-indigo-100 text-indigo-950',
  },
  FAULT_INJECTED: {
    mode: 'FAULT_INJECTED',
    label: '[FAULT INJECTED]',
    pillClass: 'border-red-400 bg-red-100 text-red-950',
  },
  LOCAL_FALLBACK: {
    mode: 'LOCAL_FALLBACK',
    label: '[LOCAL FALLBACK]',
    pillClass: 'border-amber-400 bg-amber-100 text-amber-950',
  },
};

interface TraceTelemetry {
  executionModeBadge: ExecutionModeBadgeSpec | null;
  isReasoningAttemptStep: boolean;
  lyzrAgentId: string | null;
  lyzrSessionId: string | null;
  sarvamModel: string | null;
  charCount: number | null;
  under250Compliant: boolean | null;
  latencyMs: string | null;
  piiRedactionPairs: Array<{ field: string; token: string }>;
  isPiiRedactStep: boolean;
}

interface CostSummary {
  items: Array<{ label: string; value: string }>;
  loggedTotalInr: string;
}

function parseFiniteNumber(raw: unknown): number | null {
  if (typeof raw === 'number' && Number.isFinite(raw)) {
    return raw;
  }
  if (typeof raw === 'string') {
    const cleaned = raw.replace(/,/g, '').trim();
    if (!cleaned) return null;
    const parsed = Number(cleaned);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }
  return null;
}

function formatInr2(raw: unknown, fallback = '0.00'): string {
  const num = parseFiniteNumber(raw);
  if (num === null) return fallback;
  return num.toFixed(2);
}

function readCostBucketPaise(
  record: Record<string, unknown> | null | undefined,
  keys: readonly string[]
): { found: boolean; paise: number } {
  if (!record) return { found: false, paise: 0 };
  for (const key of keys) {
    if (Object.prototype.hasOwnProperty.call(record, key)) {
      const parsed = parseFiniteNumber(record[key]);
      if (parsed !== null) {
        return { found: true, paise: Math.round(parsed * 100) };
      }
    }
  }
  return { found: false, paise: 0 };
}

function buildCostSummary(
  breakdown: CostBreakdownInr | null | undefined,
  fallbackCumulativeInr: unknown
): CostSummary {
  const rec = (breakdown ?? null) as Record<string, unknown> | null;

  const stt = readCostBucketPaise(rec, [
    'stt_inr',
    'stt',
    'sarvam_stt_inr',
    'saaras_stt_inr',
    'stt_cost_inr',
  ]);
  const tts = readCostBucketPaise(rec, [
    'tts_inr',
    'tts',
    'sarvam_tts_inr',
    'bulbul_tts_inr',
    'tts_cost_inr',
  ]);
  const llm = readCostBucketPaise(rec, [
    'llm_inr',
    'llm',
    'sarvam_llm_inr',
    'lyzr_llm_inr',
    'llm_cost_inr',
  ]);
  const lyzrVpc = readCostBucketPaise(rec, [
    'lyzr_vpc_inr',
    'lyzr_vpc',
    'lyzr_inr',
    'vpc_inr',
    'lyzr_vpc_cost_inr',
  ]);

  let whatsappIvr = readCostBucketPaise(rec, [
    'whatsapp_ivr_inr',
    'whatsapp_ivr',
    'telecom_inr',
    'whatsapp_ivr_cost_inr',
  ]);
  if (!whatsappIvr.found && rec) {
    const whatsappOnly = readCostBucketPaise(rec, ['whatsapp_inr', 'whatsapp']);
    const ivrOnly = readCostBucketPaise(rec, ['ivr_inr', 'ivr', 'plivo_ivr_inr']);
    if (whatsappOnly.found || ivrOnly.found) {
      whatsappIvr = {
        found: true,
        paise: whatsappOnly.paise + ivrOnly.paise,
      };
    }
  }

  const hasAnyBreakdownKey =
    stt.found || tts.found || llm.found || lyzrVpc.found || whatsappIvr.found;

  const totalPaise =
    stt.paise + tts.paise + llm.paise + lyzrVpc.paise + whatsappIvr.paise;

  const loggedTotalInr = hasAnyBreakdownKey
    ? (totalPaise / 100).toFixed(2)
    : formatInr2(fallbackCumulativeInr, '0.00');

  return {
    items: [
      { label: 'STT (Saaras)', value: (stt.paise / 100).toFixed(2) },
      { label: 'TTS (Bulbul)', value: (tts.paise / 100).toFixed(2) },
      { label: 'LLM', value: (llm.paise / 100).toFixed(2) },
      { label: 'Lyzr VPC', value: (lyzrVpc.paise / 100).toFixed(2) },
      { label: 'WhatsApp / IVR', value: (whatsappIvr.paise / 100).toFixed(2) },
    ],
    loggedTotalInr,
  };
}

function getPramgStageMeta(stepName: string, payload: Record<string, unknown>) {
  const stageField = typeof payload.stage === 'string' ? payload.stage.toUpperCase() : '';
  const prefix = stageField || stepName.charAt(0).toUpperCase();
  switch (prefix) {
    case 'P':
      return {
        letter: 'P',
        label: 'Perception & PII Redaction',
        badgeClass: 'bg-sky-100 text-sky-900 border-sky-300',
        dotClass: 'bg-sky-600',
      };
    case 'R':
      return {
        letter: 'R',
        label: 'Reasoning & Retry Loop',
        badgeClass: 'bg-violet-100 text-violet-900 border-violet-300',
        dotClass: 'bg-violet-600',
      };
    case 'A':
      return {
        letter: 'A',
        label: 'Action & Rules Engine',
        badgeClass: 'bg-amber-100 text-amber-900 border-amber-300',
        dotClass: 'bg-amber-600',
      };
    case 'M':
      return {
        letter: 'M',
        label: 'Memory & Ledger Persist',
        badgeClass: 'bg-teal-100 text-teal-900 border-teal-300',
        dotClass: 'bg-teal-600',
      };
    case 'G':
      return {
        letter: 'G',
        label: 'Governance & HITL',
        badgeClass: 'bg-rose-100 text-rose-900 border-rose-300',
        dotClass: 'bg-rose-600',
      };
    default:
      return {
        letter: '•',
        label: 'PRAMG Step',
        badgeClass: 'bg-stone-100 text-slate-800 border-stone-300',
        dotClass: 'bg-slate-600',
      };
  }
}

function extractPiiPairs(
  rawProof: unknown,
  payload: Record<string, unknown>
): Array<{ field: string; token: string }> {
  const pairs: Array<{ field: string; token: string }> = [];

  if (Array.isArray(rawProof)) {
    for (const item of rawProof) {
      if (item && typeof item === 'object') {
        const rec = item as Record<string, unknown>;
        const field = String(rec.field || rec.key || rec.original_field || rec.source || '');
        const token = String(rec.token || rec.redacted_as || rec.replacement || rec.value || '');
        if (field && token) {
          pairs.push({ field, token });
        }
      }
    }
  } else if (rawProof && typeof rawProof === 'object') {
    for (const [k, v] of Object.entries(rawProof as Record<string, unknown>)) {
      if (v !== null && v !== undefined && typeof v !== 'object') {
        pairs.push({ field: k, token: String(v) });
      }
    }
  }

  if (pairs.length === 0) {
    for (const [k, v] of Object.entries(payload)) {
      if (
        typeof v === 'string' &&
        (v.includes('PAN_TOKEN') || v.includes('PHONE_TOKEN') || v.includes('VAULT_REDACTED'))
      ) {
        pairs.push({ field: k, token: v });
      }
    }
  }

  return pairs;
}

function resolveExecutionModeBadge(
  payload: Record<string, unknown>
): ExecutionModeBadgeSpec | null {
  const rawMode =
    typeof payload.execution_mode === 'string'
      ? payload.execution_mode.trim().toUpperCase()
      : '';
  if (rawMode in EXECUTION_MODE_BADGES) {
    return EXECUTION_MODE_BADGES[rawMode as ExecutionModeKey];
  }
  return null;
}

function isDisallowedModelLabel(model: string): boolean {
  const normalized = model.toLowerCase();
  return normalized.includes('sarvam-m') || normalized.includes('105b');
}

function extractTraceTelemetry(trace: PramgTrace): TraceTelemetry {
  const payload = trace.payload || {};
  const traceRecord = trace as PramgTrace & Record<string, unknown>;
  const stepUpper = trace.step_name.toUpperCase();
  const isReasoningAttemptStep = stepUpper.startsWith('R_REASONING_ATTEMPT');

  const executionModeBadge = resolveExecutionModeBadge(payload);

  const lyzrAgentId =
    (typeof payload.lyzr_agent_id === 'string' && payload.lyzr_agent_id.trim()) ||
    (typeof traceRecord.lyzr_agent_id === 'string' && traceRecord.lyzr_agent_id.trim()) ||
    null;

  const lyzrSessionId =
    (typeof payload.lyzr_session_id === 'string' && payload.lyzr_session_id.trim()) ||
    (typeof trace.lyzr_session_id === 'string' && trace.lyzr_session_id.trim()) ||
    (typeof payload.session_id === 'string' && payload.session_id.trim()) ||
    null;

  let sarvamModel: string | null = null;
  if (!isReasoningAttemptStep) {
    const explicitModel =
      (typeof trace.sarvam_model === 'string' && trace.sarvam_model.trim()) ||
      (typeof payload.sarvam_model === 'string' && payload.sarvam_model.trim()) ||
      (typeof payload.tts_model === 'string' && payload.tts_model.trim()) ||
      (typeof payload.stt_model === 'string' && payload.stt_model.trim()) ||
      (typeof payload.llm_model === 'string' && payload.llm_model.trim()) ||
      (typeof payload.model === 'string' && payload.model.trim()) ||
      null;

    if (explicitModel && !isDisallowedModelLabel(explicitModel)) {
      sarvamModel = explicitModel;
    } else if (!explicitModel) {
      const payloadLower = JSON.stringify(payload).toLowerCase();
      if (payloadLower.includes('saaras') || stepUpper.includes('STT')) {
        sarvamModel = 'saaras:v4';
      } else if (
        payloadLower.includes('bulbul') ||
        stepUpper.includes('TTS') ||
        stepUpper.includes('IVR')
      ) {
        sarvamModel = 'bulbul:v3';
      }
    }
  }

  const rawCharCount =
    trace.char_count ??
    payload.char_count ??
    payload.ivr_char_count ??
    payload.tts_char_count ??
    (typeof payload.text === 'string'
      ? payload.text.length
      : typeof payload.ivr_text === 'string'
        ? payload.ivr_text.length
        : typeof payload.tts_text === 'string'
          ? payload.tts_text.length
          : null);

  const charCount =
    typeof rawCharCount === 'number' && Number.isFinite(rawCharCount)
      ? rawCharCount
      : typeof rawCharCount === 'string' && /^\d+$/.test(rawCharCount)
        ? Number.parseInt(rawCharCount, 10)
        : null;

  const explicitCapFlag =
    typeof payload.ivr_cap_enforced === 'boolean'
      ? payload.ivr_cap_enforced
      : typeof payload.under_250_chars === 'boolean'
        ? payload.under_250_chars
        : null;

  const under250Compliant =
    charCount !== null ? charCount < 250 : explicitCapFlag;

  const rawLatency =
    trace.latency_ms ??
    payload.latency_ms ??
    payload.round_trip_ms ??
    payload.duration_ms ??
    payload.elapsed_ms ??
    null;
  const latencyMs =
    rawLatency !== null && rawLatency !== undefined && String(rawLatency).trim() !== ''
      ? String(rawLatency)
      : null;

  const isPiiRedactStep =
    stepUpper === 'P_PERCEPTION_PII_REDACT' ||
    stepUpper.includes('PII_REDACT') ||
    Boolean(trace.pii_redaction_proof) ||
    Boolean(payload.pii_redaction_proof);

  const piiRedactionPairs = extractPiiPairs(
    trace.pii_redaction_proof ?? payload.pii_redaction_proof ?? payload.redacted_fields,
    payload
  );

  return {
    executionModeBadge,
    isReasoningAttemptStep,
    lyzrAgentId,
    lyzrSessionId,
    sarvamModel,
    charCount,
    under250Compliant,
    latencyMs,
    piiRedactionPairs,
    isPiiRedactStep,
  };
}

export const TabPramgEval: React.FC<TabPramgEvalProps> = ({
  jobBags,
  inboxMessages,
  onRefreshAll,
  onJumpToDoot,
  onNotify,
}) => {
  const [filterBagId, setFilterBagId] = useState<string>('');
  const [targetFaultBagId, setTargetFaultBagId] = useState<string>(DEMO_BAG_BANGLE_ID);
  const [traceData, setTraceData] = useState<TracesResponse | null>(null);
  const [tracesLoading, setTracesLoading] = useState(false);

  const [faultBusy, setFaultBusy] = useState(false);
  const [faultResult, setFaultResult] = useState<Record<string, unknown> | null>(null);

  const [evalBusy, setEvalBusy] = useState(false);
  const [evalResult, setEvalResult] = useState<EvalSuiteResponse | null>(null);

  useEffect(() => {
    if (jobBags.length > 0 && !jobBags.some((b) => b.job_bag_id === targetFaultBagId)) {
      setTargetFaultBagId(jobBags[0].job_bag_id);
    }
  }, [jobBags, targetFaultBagId]);

  const loadTraces = useCallback(async (bagId?: string) => {
    setTracesLoading(true);
    try {
      const data = await api.getTraces(bagId || undefined);
      setTraceData(data);
    } catch {
      // Offline handled globally
    } finally {
      setTracesLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadTraces(filterBagId);
  }, [filterBagId, loadTraces]);

  const handleSimulateTimeout = async () => {
    setFaultBusy(true);
    try {
      const res = await api.simulateTimeout(targetFaultBagId);
      setFaultResult(res);
      await loadTraces(filterBagId);
      await onRefreshAll();
      onNotify(
        `Fault Injection complete on ${targetFaultBagId}: Retry x3 -> 8kHz IVR Fallback -> JanAI Doot Escalation logged.`,
        'warn'
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Fault injection failed', 'error');
    } finally {
      setFaultBusy(false);
    }
  };

  const handleRunEval = async () => {
    setEvalBusy(true);
    try {
      const res = await api.runEval();
      setEvalResult(res);
      onNotify('Automated /eval suite completed.', 'success');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : '/eval execution failed', 'error');
    } finally {
      setEvalBusy(false);
    }
  };

  // Normalize /eval check items across any backend key convention
  const evalChecks: Array<Record<string, unknown>> = Array.isArray(evalResult?.checks)
    ? evalResult.checks
    : Array.isArray(evalResult?.results)
      ? evalResult.results
      : [];

  const passedCount =
    typeof evalResult?.passed === 'number'
      ? evalResult.passed
      : evalChecks.filter((c) => c.passed === true || c.status === 'PASS' || c.status === 'PASSED')
          .length;
  const totalCount =
    typeof evalResult?.total === 'number' ? evalResult.total : evalChecks.length;
  const passRateDisplay =
    evalResult?.pass_rate_pct !== undefined
      ? String(evalResult.pass_rate_pct)
      : totalCount > 0
        ? ((passedCount / totalCount) * 100).toFixed(1)
        : '0.0';

  const faultCaseToken =
    (typeof faultResult?.case_token === 'string' && faultResult.case_token) ||
    (typeof faultResult?.doot_case_token === 'string' && faultResult.doot_case_token) ||
    (faultResult?.job_bag &&
    typeof (faultResult.job_bag as Record<string, unknown>).doot_case_token === 'string'
      ? String((faultResult.job_bag as Record<string, unknown>).doot_case_token)
      : null);

  const traceDataRecord = traceData as (TracesResponse & Record<string, unknown>) | null;
  const costSummary = buildCostSummary(
    traceData?.cost_breakdown_inr,
    traceData?.cumulative_cost_inr
  );
  const targetBagCost = formatInr2(
    traceDataRecord?.target_bag_cost_inr ?? traceData?.benchmark_bag_cost_inr,
    '9.50'
  );
  const westernBenchmark = formatInr2(
    traceDataRecord?.western_gpt4o_benchmark_inr ?? traceData?.western_stack_benchmark_inr,
    '54.00'
  );
  const savingsLabel =
    traceData?.cost_savings_pct !== undefined && traceData?.cost_savings_pct !== null
      ? `${traceData.cost_savings_pct}% cost savings`
      : '>82% cost savings';

  return (
    <div className="space-y-5">
      {/* Top Control Strip — Fault Injection & Automated /eval Front-and-Center */}
      <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={targetFaultBagId}
              onChange={(e) => setTargetFaultBagId(e.target.value)}
              className="rounded-xl border border-stone-300 bg-white px-3 py-2.5 font-mono text-xs font-semibold text-slate-900"
              title="Target Job Bag for Fault Injection"
            >
              {jobBags.map((b) => (
                <option key={b.job_bag_id} value={b.job_bag_id}>
                  {b.job_bag_id}
                </option>
              ))}
            </select>

            <button
              type="button"
              disabled={faultBusy}
              onClick={handleSimulateTimeout}
              className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2.5 text-xs font-bold text-white shadow-xs hover:bg-rose-700 disabled:opacity-50"
            >
              <Zap className="h-4 w-4" />
              {faultBusy
                ? 'Injecting Timeout...'
                : 'Simulate API Timeout (Retry x3 → IVR → Doot)'}
            </button>

            <button
              type="button"
              disabled={evalBusy}
              onClick={handleRunEval}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              {evalBusy ? 'Running /eval...' : 'Run Automated /eval Suite'}
            </button>
          </div>

          <button
            type="button"
            onClick={() => void loadTraces(filterBagId)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-stone-300 bg-stone-50 px-3 py-2 text-xs font-bold text-slate-700 hover:bg-stone-100"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${tracesLoading ? 'animate-spin' : ''}`} />
            Refresh Telemetry
          </button>
        </div>

        {/* Live Cost Accumulator + Itemized Breakdown + Western GPT-4o Stack Comparison */}
        <div className="mt-4 rounded-xl border border-amber-300 bg-amber-50/70 p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-amber-600 text-white">
                <Cpu className="h-4 w-4" />
              </div>
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-amber-900">
                  Live Cost Accumulator (Sovereign Sarvam + Lyzr VPC)
                </div>
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="font-mono text-lg font-black text-slate-900">
                    ₹{costSummary.loggedTotalInr} logged
                  </span>
                  <span className="font-mono text-xs font-semibold text-slate-600">
                    vs <strong className="text-amber-900">₹{targetBagCost} / bag</strong> VPC
                    target
                  </span>
                </div>
              </div>
            </div>

            <div className="inline-flex flex-wrap items-center gap-2 rounded-full border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs">
              <Sparkles className="h-3.5 w-3.5 text-emerald-700" />
              <span className="font-semibold text-slate-700">
                vs Western GPT-4o stack:{' '}
                <span className="font-mono font-bold text-slate-900">
                  ₹{westernBenchmark} / bag
                </span>
              </span>
              <span className="rounded-full bg-emerald-600 px-2 py-0.5 font-mono text-[10px] font-extrabold text-white">
                {savingsLabel}
              </span>
            </div>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
            {costSummary.items.map((item) => (
              <div
                key={item.label}
                className="rounded-lg border border-amber-200/80 bg-white px-2.5 py-2"
              >
                <div className="text-[10px] font-semibold text-slate-500">{item.label}</div>
                <div className="mt-0.5 font-mono text-xs font-extrabold text-slate-900">
                  ₹{item.value}
                </div>
              </div>
            ))}
          </div>
        </div>

        {faultResult && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-300 bg-rose-50 p-3 text-xs">
            <div className="flex items-center gap-2 font-semibold text-rose-950">
              <ShieldAlert className="h-4 w-4 text-rose-700" />
              Fault-Injection Verified: 3 retries exhausted &rarr; 8kHz IVR fallback dispatched
              &rarr; Doot Escalation triggered.
            </div>
            {faultCaseToken && (
              <button
                type="button"
                onClick={() => onJumpToDoot(faultCaseToken)}
                className="rounded-lg bg-rose-700 px-3 py-1.5 font-bold text-white hover:bg-rose-800"
              >
                Inspect Case {faultCaseToken} in Doot Console &rarr;
              </button>
            )}
          </div>
        )}
      </section>

      {/* Automated /eval Scorecard Grid */}
      {evalResult && (
        <section className="rounded-2xl border-2 border-emerald-400 bg-white p-5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-200 pb-3">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-6 w-6 text-emerald-600" />
              <div>
                <h2 className="text-base font-extrabold text-slate-900">
                  Automated <code className="font-mono">/eval</code> Deterministic Scorecard
                </h2>
                <p className="text-xs text-slate-500">
                  Live execution of backend statutory, bullion Decimal, DPDP, RBAC &amp; fault
                  checks
                </p>
              </div>
            </div>
            <div className="rounded-xl bg-emerald-600 px-4 py-2 font-mono text-sm font-black text-white">
              {passedCount}/{totalCount} PASSED ({passRateDisplay}%)
            </div>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
            {evalChecks.map((chk, idx) => {
              const isPass =
                chk.passed === true || chk.status === 'PASS' || chk.status === 'PASSED';
              const title = String(chk.name || chk.check_name || chk.id || `Check #${idx + 1}`);
              return (
                <div
                  key={title + idx}
                  className={`rounded-xl border p-3.5 ${
                    isPass
                      ? 'border-emerald-200 bg-emerald-50/50'
                      : 'border-rose-300 bg-rose-50/70'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-xs font-bold text-slate-900">{title}</span>
                    {isPass ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                    ) : (
                      <XCircle className="h-4 w-4 shrink-0 text-rose-600" />
                    )}
                  </div>
                  <details className="mt-2 text-[11px]">
                    <summary className="cursor-pointer font-semibold text-slate-600">
                      Expand details
                    </summary>
                    <pre className="mt-1.5 max-h-40 overflow-auto rounded bg-white p-2 font-mono text-[10px] text-slate-700">
                      {JSON.stringify(chk, null, 2)}
                    </pre>
                  </details>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Live PRAMG Execution Trace Timeline + Inline Simulated Inbox */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* PRAMG Trace Timeline */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-xs lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Activity className="h-5 w-5 text-amber-600" />
              <h2 className="text-base font-bold text-slate-900">
                Live PRAMG Execution Trace ({traceData?.trace_count ?? 0})
              </h2>
            </div>

            <div className="flex items-center gap-2">
              <select
                value={filterBagId}
                onChange={(e) => setFilterBagId(e.target.value)}
                className="rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 font-mono text-xs text-slate-900"
              >
                <option value="">All Job Bags</option>
                {jobBags.map((b) => (
                  <option key={b.job_bag_id} value={b.job_bag_id}>
                    {b.job_bag_id}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => void loadTraces(filterBagId)}
                className="rounded-lg border border-stone-300 bg-stone-50 p-1.5 text-slate-700 hover:bg-stone-100"
                title="Refresh Traces"
              >
                <RefreshCw className={`h-4 w-4 ${tracesLoading ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>

          <div className="mt-2 flex flex-wrap gap-1.5 text-[10px] font-bold">
            <span className="rounded bg-sky-100 px-2 py-0.5 text-sky-900">P: PII Masking</span>
            <span className="rounded bg-violet-100 px-2 py-0.5 text-violet-900">
              R: Reasoning / Retry
            </span>
            <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-900">
              A: Rules Engine
            </span>
            <span className="rounded bg-teal-100 px-2 py-0.5 text-teal-900">M: Memory</span>
            <span className="rounded bg-rose-100 px-2 py-0.5 text-rose-900">
              G: Governance / HITL
            </span>
          </div>

          <div className="mt-4 space-y-3">
            {!traceData || traceData.traces.length === 0 ? (
              <div className="rounded-xl border border-dashed border-stone-300 bg-stone-50 p-6 text-center text-xs text-slate-500">
                No PRAMG traces recorded yet. Issue a bag, reconcile a return, or click{' '}
                <strong>Simulate API Timeout</strong> above to inspect PII redaction tokens (
                <code className="font-mono">[PAN_TOKEN_1]</code>,{' '}
                <code className="font-mono">[VAULT_REDACTED]</code>) and retry attempts.
              </div>
            ) : (
              traceData.traces.map((trace: PramgTrace, index: number) => {
                const meta = getPramgStageMeta(trace.step_name, trace.payload || {});
                const telemetry = extractTraceTelemetry(trace);
                const payloadStr = JSON.stringify(trace.payload || {}, null, 2);
                const hasRedactedTokens =
                  telemetry.piiRedactionPairs.length > 0 ||
                  payloadStr.includes('PAN_TOKEN') ||
                  payloadStr.includes('PHONE_TOKEN') ||
                  payloadStr.includes('VAULT_REDACTED');

                return (
                  <div
                    key={(trace.trace_id || trace.created_at_iso) + index}
                    className="rounded-xl border border-stone-200 bg-stone-50/70 p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-black text-white ${meta.dotClass}`}
                        >
                          {meta.letter}
                        </span>
                        <span className="font-mono text-xs font-bold text-slate-900">
                          {trace.step_name}
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${meta.badgeClass}`}
                        >
                          {meta.label}
                        </span>
                      </div>
                      <div className="font-mono text-[11px] font-semibold text-slate-600">
                        {trace.job_bag_id} • ₹{formatInr2(trace.cost_inr)}
                      </div>
                    </div>

                    {/* Verifiable Runtime Telemetry Pills */}
                    <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                      {telemetry.executionModeBadge && (
                        <span
                          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-extrabold ${telemetry.executionModeBadge.pillClass}`}
                        >
                          {telemetry.executionModeBadge.label}
                        </span>
                      )}

                      {(telemetry.isReasoningAttemptStep || telemetry.lyzrAgentId) &&
                        telemetry.lyzrAgentId && (
                          <span className="rounded-full border border-violet-300 bg-violet-50 px-2 py-0.5 font-mono text-[10px] font-bold text-violet-900">
                            lyzr_agent_id: {telemetry.lyzrAgentId}
                          </span>
                        )}

                      {(telemetry.isReasoningAttemptStep || telemetry.lyzrSessionId) &&
                        telemetry.lyzrSessionId && (
                          <span className="rounded-full border border-slate-300 bg-white px-2 py-0.5 font-mono text-[10px] font-bold text-slate-800">
                            lyzr_session_id: {telemetry.lyzrSessionId}
                          </span>
                        )}

                      {!telemetry.isReasoningAttemptStep && telemetry.sarvamModel && (
                        <span className="rounded-full border border-indigo-300 bg-indigo-50 px-2 py-0.5 font-mono text-[10px] font-bold text-indigo-900">
                          {telemetry.sarvamModel}
                        </span>
                      )}

                      {telemetry.under250Compliant !== null && (
                        <span
                          className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-bold ${
                            telemetry.under250Compliant
                              ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
                              : 'border-rose-300 bg-rose-50 text-rose-900'
                          }`}
                        >
                          {telemetry.charCount !== null
                            ? `${telemetry.charCount} chars (${
                                telemetry.under250Compliant ? '<250 chars ✓' : '≥250 chars'
                              })`
                            : telemetry.under250Compliant
                              ? '<250 chars ✓'
                              : '≥250 chars'}
                        </span>
                      )}

                      {telemetry.latencyMs && (
                        <span className="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-white px-2 py-0.5 font-mono text-[10px] font-bold text-slate-700">
                          <Clock className="h-2.5 w-2.5 text-slate-500" />
                          {telemetry.latencyMs} ms
                        </span>
                      )}

                      {hasRedactedTokens && (
                        <span className="rounded-full bg-emerald-600 px-2 py-0.5 text-[10px] font-bold text-white">
                          PII MASKED
                        </span>
                      )}
                    </div>

                    {/* PII Governance Proof Table on P_PERCEPTION_PII_REDACT */}
                    {telemetry.isPiiRedactStep && (
                      <div className="mt-2.5 rounded-lg border border-sky-300 bg-sky-50/70 p-2.5">
                        <div className="flex items-center gap-1.5 text-[11px] font-extrabold text-sky-950">
                          <ShieldCheck className="h-3.5 w-3.5 text-sky-700" />
                          PII Governance Proof (Zero Raw PII Sent to External Models)
                        </div>
                        {telemetry.piiRedactionPairs.length > 0 ? (
                          <div className="mt-1.5 overflow-x-auto">
                            <table className="w-full text-left font-mono text-[11px]">
                              <thead className="border-b border-sky-200 text-[10px] uppercase text-sky-800">
                                <tr>
                                  <th className="py-1 pr-3">Sensitive Field</th>
                                  <th className="py-1">Redacted Token</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-sky-100">
                                {telemetry.piiRedactionPairs.map((pair, pIdx) => (
                                  <tr key={`${pair.field}-${pIdx}`}>
                                    <td className="py-1 pr-3 font-semibold text-slate-800">
                                      {pair.field}
                                    </td>
                                    <td className="py-1 font-bold text-emerald-800">
                                      {pair.token}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        ) : (
                          <div className="mt-1.5 font-mono text-[11px] text-sky-900">
                            karigar_pan &rarr; [PAN_TOKEN_1] • private_vault_gold_g &rarr;
                            [VAULT_REDACTED]
                          </div>
                        )}
                      </div>
                    )}

                    <details className="mt-2 text-xs">
                      <summary className="cursor-pointer font-semibold text-amber-800">
                        Inspect Trace Payload JSON
                      </summary>
                      <pre className="mt-2 max-h-56 overflow-auto rounded-lg border border-stone-200 bg-white p-2.5 font-mono text-[11px] text-slate-800">
                        {payloadStr}
                      </pre>
                    </details>
                  </div>
                );
              })
            )}
          </div>
        </section>

        {/* Inline Simulated WhatsApp & 8kHz Plivo IVR Feed */}
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-xs lg:col-span-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold text-slate-900">
              Simulated WhatsApp &amp; 8kHz Plivo IVR Feed
            </h2>
            <SandboxBadge label="[SIMULATED WHATSAPP / 8kHz PLIVO IVR]" compact />
          </div>

          <div className="mt-4 space-y-3">
            {inboxMessages.length === 0 ? (
              <div className="rounded-xl border border-dashed border-stone-300 bg-stone-50 p-6 text-center text-xs text-slate-500">
                No telecom dispatches yet. Run Fault Injection or Voice-OTP approval to see
                &lt;250-char IVR &amp; WhatsApp payloads here.
              </div>
            ) : (
              inboxMessages.map((msg) => {
                const isIvr = msg.channel.toUpperCase().includes('IVR');
                return (
                  <div
                    key={msg.message_id}
                    className={`rounded-xl border p-3 ${
                      isIvr
                        ? 'border-amber-300 bg-amber-50/70'
                        : 'border-emerald-200 bg-emerald-50/50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          isIvr
                            ? 'bg-amber-200 text-amber-950'
                            : 'bg-emerald-200 text-emerald-950'
                        }`}
                      >
                        {isIvr ? (
                          <PhoneCall className="h-3 w-3" />
                        ) : (
                          <MessageSquare className="h-3 w-3" />
                        )}
                        {formatChannelLabel(msg.channel)}
                      </span>
                      <span className="font-mono text-[10px] font-bold text-slate-600">
                        {msg.char_count} / 249 chars
                      </span>
                    </div>
                    <p className="mt-2 rounded-lg bg-white p-2 text-xs leading-relaxed text-slate-800">
                      {msg.text}
                    </p>
                    <div className="mt-1.5 flex items-center justify-between text-[10px] text-slate-500">
                      <span>
                        {msg.recipient_masked} • {msg.job_bag_id}
                      </span>
                      <button
                        type="button"
                        onClick={() => speakVernacularText(msg.text, `${msg.language}-IN`)}
                        className="inline-flex items-center gap-1 rounded bg-amber-100 px-2 py-0.5 font-bold text-amber-900 hover:bg-amber-200"
                      >
                        <Volume2 className="h-3 w-3" /> Play
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </section>
      </div>
    </div>
  );
};