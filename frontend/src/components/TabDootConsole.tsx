import React, { useCallback, useEffect, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  KeyRound,
  Loader2,
  Lock,
  QrCode,
  Scale,
  ShieldCheck,
  TrendingUp,
  X,
} from 'lucide-react';
import {
  api,
  DootLedgerResponse,
  DootScopedCaseResponse,
  DootVerifyResponse,
  JobBag,
  parseVisionDocument,
  VisionParseResponse,
} from '../api/client';
import {
  formatCategoryLabel,
  formatDootEventTypeLabel,
  formatExecutionModeLabel,
  formatJobBagStatusLabel,
  formatRbacScopeLabel,
} from '../utils/displayMappers';
import { SandboxBadge } from './SandboxBadge';

interface TabDootConsoleProps {
  jobBags: JobBag[];
  initialCaseToken: string;
  onRefreshAll: () => Promise<void>;
  onNotify: (msg: string, tone?: 'success' | 'warn' | 'error') => void;
}

function readBlobAsDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        resolve(reader.result);
      } else {
        reject(new Error('Could not read file contents.'));
      }
    };
    reader.onerror = () => reject(new Error('File read failed.'));
    reader.readAsDataURL(blob);
  });
}

function stripDataUrlPrefix(dataUrl: string): string {
  const commaIdx = dataUrl.indexOf(',');
  return commaIdx >= 0 ? dataUrl.slice(commaIdx + 1) : dataUrl;
}

function pptStringToPctString(rawPpt: string): string {
  const cleaned = rawPpt.trim();
  const match = cleaned.match(/^(\d+)(?:\.(\d+))?$/);
  if (!match) return cleaned;
  const intPart = match[1];
  const fracPart = match[2] || '';
  // Values > 100 are parts-per-thousand (e.g. "915.0" -> "91.5"); shift decimal left by 1 without float math
  if (intPart.length >= 3) {
    const shiftedInt = intPart.slice(0, -1);
    const shiftedFrac = `${intPart.slice(-1)}${fracPart}`.replace(/0+$/, '');
    return shiftedFrac ? `${shiftedInt}.${shiftedFrac}` : shiftedInt;
  }
  return cleaned;
}

export const TabDootConsole: React.FC<TabDootConsoleProps> = ({
  jobBags,
  initialCaseToken,
  onRefreshAll,
  onNotify,
}) => {
  const [tokenInput, setTokenInput] = useState(initialCaseToken);
  const [scopedCase, setScopedCase] = useState<DootScopedCaseResponse | null>(null);
  const [lookupBusy, setLookupBusy] = useState(false);

  const [reweighGross, setReweighGross] = useState('71.500');
  const [verifiedXrfPct, setVerifiedXrfPct] = useState('91.5');

  // Neutral Scale Re-Weigh Photo Vision State
  const [reweighPhotoName, setReweighPhotoName] = useState('');
  const [reweighPreviewUrl, setReweighPreviewUrl] = useState<string | null>(null);
  const [reweighParsing, setReweighParsing] = useState(false);
  const [reweighParseResult, setReweighParseResult] = useState<VisionParseResponse | null>(null);

  // BIS AHC XRF Voucher Photo Vision State
  const [voucherPhotoName, setVoucherPhotoName] = useState('');
  const [voucherPreviewUrl, setVoucherPreviewUrl] = useState<string | null>(null);
  const [voucherParsing, setVoucherParsing] = useState(false);
  const [voucherParseResult, setVoucherParseResult] = useState<VisionParseResponse | null>(null);

  const [notes, setNotes] = useState(
    'Neutral scale re-weigh and BIS AHC XRF voucher verified at JanAI Café.'
  );
  const [verifyBusy, setVerifyBusy] = useState(false);
  const [verifyResult, setVerifyResult] = useState<DootVerifyResponse | null>(null);

  const [ledger, setLedger] = useState<DootLedgerResponse | null>(null);

  const loadLedger = useCallback(async () => {
    try {
      const data = await api.getDootLedger();
      setLedger(data);
    } catch {
      // Offline or unreachable handled globally
    }
  }, []);

  useEffect(() => {
    void loadLedger();
  }, [loadLedger]);

  const handleLookup = useCallback(
    async (tokenToLookup: string) => {
      const clean = tokenToLookup.trim();
      if (!clean) return;
      setLookupBusy(true);
      setVerifyResult(null);
      try {
        const data = await api.getDootCase(clean);
        setScopedCase(data);
        if (typeof data.returned_gross_g === 'string' && data.returned_gross_g) {
          setReweighGross(data.returned_gross_g);
        } else if (typeof data.issued_gross_g === 'string' && data.issued_gross_g) {
          setReweighGross(data.issued_gross_g);
        }
        onNotify(`Loaded RBAC-scoped Doot case for token ${clean}.`, 'success');
      } catch (err) {
        setScopedCase(null);
        onNotify(err instanceof Error ? err.message : 'Case token lookup failed', 'error');
      } finally {
        setLookupBusy(false);
      }
    },
    [onNotify]
  );

  useEffect(() => {
    if (initialCaseToken && initialCaseToken.trim()) {
      setTokenInput(initialCaseToken.trim());
      void handleLookup(initialCaseToken.trim());
    }
  }, [initialCaseToken, handleLookup]);

  const handleReweighPreset = () => {
    setReweighGross('71.500');
    setReweighPhotoName('neutral_scale_71.500g_demo.jpg');
    setReweighPreviewUrl(null);
    setReweighParsing(true);
    void parseVisionDocument({
      doc_type: 'DIGITAL_SCALE',
      demo_preset: '72g_bangle',
    })
      .then((res) => {
        setReweighParseResult(res);
      })
      .catch(() => {
        setReweighParseResult(null);
      })
      .finally(() => setReweighParsing(false));
  };

  const handleReweighPhotoUpload = async (ev: React.ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = '';
    if (!file) return;

    setReweighPhotoName(file.name);
    setReweighParsing(true);
    try {
      const dataUrl = await readBlobAsDataUrl(file);
      setReweighPreviewUrl(dataUrl);

      const res = await parseVisionDocument({
        image_base64: stripDataUrlPrefix(dataUrl),
        doc_type: 'DIGITAL_SCALE',
      });
      setReweighParseResult(res);
      if (res.gross_g) {
        setReweighGross(res.gross_g);
      }
      onNotify(
        `Neutral Scale Vision (${formatExecutionModeLabel(res.execution_mode)}): ${
          res.gross_g || 'unparsed'
        } g (confidence ${res.confidence}).`,
        'success'
      );
    } catch (err) {
      onNotify(
        err instanceof Error
          ? `Scale re-weigh parse failed: ${err.message}`
          : 'Scale photo parse failed',
        'warn'
      );
    } finally {
      setReweighParsing(false);
    }
  };

  const handleVoucherPreset = () => {
    setVerifiedXrfPct('91.5');
    setVoucherPhotoName('bis_ahc_xrf_voucher_915ppt.jpg');
    setVoucherPreviewUrl(null);
    setVoucherParsing(true);
    void parseVisionDocument({
      doc_type: 'BIS_AHC_VOUCHER',
      demo_preset: 'ahc_voucher_915',
    })
      .then((res) => {
        setVoucherParseResult(res);
        if (res.xrf_touch_ppt) {
          setVerifiedXrfPct(pptStringToPctString(res.xrf_touch_ppt));
        }
      })
      .catch(() => {
        setVoucherParseResult(null);
      })
      .finally(() => setVoucherParsing(false));
  };

  const handleVoucherPhotoUpload = async (ev: React.ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = '';
    if (!file) return;

    setVoucherPhotoName(file.name);
    setVoucherParsing(true);
    try {
      const dataUrl = await readBlobAsDataUrl(file);
      setVoucherPreviewUrl(dataUrl);

      const res = await parseVisionDocument({
        image_base64: stripDataUrlPrefix(dataUrl),
        doc_type: 'BIS_AHC_VOUCHER',
      });
      setVoucherParseResult(res);
      if (res.xrf_touch_ppt) {
        setVerifiedXrfPct(pptStringToPctString(res.xrf_touch_ppt));
      }
      onNotify(
        `BIS AHC Voucher Vision (${formatExecutionModeLabel(res.execution_mode)}): XRF ${
          res.xrf_touch_ppt || '—'
        } ppt${res.huid_code ? ` • HUID ${res.huid_code}` : ''}.`,
        'success'
      );
    } catch (err) {
      onNotify(
        err instanceof Error
          ? `AHC voucher parse failed: ${err.message}`
          : 'AHC voucher photo parse failed',
        'warn'
      );
    } finally {
      setVoucherParsing(false);
    }
  };

  const handleVerifyAndResume = async (e: React.FormEvent) => {
    e.preventDefault();
    const clean = tokenInput.trim();
    if (!clean) return;
    setVerifyBusy(true);
    try {
      const res = await api.verifyDootCase(clean, {
        doot_id: 'DOOT_RAIPUR_01',
        reweigh_gross_g: reweighGross || null,
        verified_xrf_touch_pct: verifiedXrfPct || null,
        notes,
      });
      setVerifyResult(res);
      await loadLedger();
      await onRefreshAll();
      onNotify(
        `HMAC-SHA256 verified! Bag resumed to ${formatJobBagStatusLabel(
          res.job_bag.status
        )} & Voice-OTP ${res.voice_otp} issued.`,
        'success'
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Doot verification failed', 'error');
    } finally {
      setVerifyBusy(false);
    }
  };

  // Extract paused bags that carry a 6-digit case token
  const pausedBagsWithTokens = jobBags
    .map((b) => ({
      bag: b,
      token:
        (typeof b.doot_case_token === 'string' && b.doot_case_token) ||
        (typeof b.case_token === 'string' && b.case_token) ||
        '',
    }))
    .filter((x) => x.bag.status === 'PAUSED_ANOMALY' && x.token);

  const monthlySubInr = String(
    ledger?.unit_economics?.monthly_subscription_inr ??
      ledger?.unit_economics?.subscription_inr ??
      '799.00'
  );
  const monthlyDootShareInr = String(
    ledger?.unit_economics?.doot_commission_inr ??
      ledger?.unit_economics?.doot_monthly_commission_inr ??
      '279.65'
  );

  return (
    <div className="space-y-5">
      {/* Token Lookup Card */}
      <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <QrCode className="h-5 w-5 text-amber-600" />
            <div>
              <h2 className="text-base font-bold text-slate-900">
                JanAI Café / Doot 6-Digit Spoken Case Token Lookup
              </h2>
              <p className="text-xs text-slate-500">
                Strict RBAC single-bag isolation — Doot verifies physical weight &amp; AHC XRF
                voucher without ever seeing vault gold or PAN
              </p>
            </div>
          </div>
        </div>

        <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center">
          <input
            type="text"
            value={tokenInput}
            onChange={(e) => setTokenInput(e.target.value)}
            placeholder="Enter 6-digit spoken token (e.g. 482910)"
            className="w-full min-w-[260px] rounded-xl border border-stone-300 px-3.5 py-2.5 font-mono text-sm font-bold tracking-wider text-slate-900 placeholder:font-sans placeholder:font-normal placeholder:tracking-normal sm:flex-1 sm:max-w-md"
          />
          <button
            type="button"
            disabled={lookupBusy || !tokenInput.trim()}
            onClick={() => handleLookup(tokenInput)}
            className="shrink-0 rounded-xl bg-amber-600 px-5 py-2.5 text-xs font-bold text-white hover:bg-amber-700 disabled:opacity-50"
          >
            {lookupBusy ? 'Looking Up...' : 'Lookup Scoped Case'}
          </button>
        </div>

        {pausedBagsWithTokens.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-slate-600">Active Paused Cases:</span>
            {pausedBagsWithTokens.map(({ bag, token }) => (
              <button
                key={bag.job_bag_id}
                type="button"
                onClick={() => {
                  setTokenInput(token);
                  void handleLookup(token);
                }}
                className="inline-flex items-center gap-1.5 rounded-full border border-rose-300 bg-rose-50 px-3 py-1 font-mono text-xs font-bold text-rose-900 hover:bg-rose-100"
              >
                <KeyRound className="h-3.5 w-3.5" />
                {token} ({bag.job_bag_id} • {formatCategoryLabel(bag.category)})
              </button>
            ))}
          </div>
        )}
      </section>

      {/* Strict RBAC Isolation Proof + Neutral Verification Form */}
      {scopedCase && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* RBAC Proof Panel */}
          <section className="rounded-2xl border-2 border-slate-800 bg-slate-900 p-5 text-white shadow-sm lg:col-span-5">
            <div className="flex items-center gap-2">
              <Lock className="h-5 w-5 text-amber-400" />
              <h3 className="text-sm font-extrabold">Strict RBAC Isolation Proof</h3>
            </div>
            <div className="mt-1 text-xs font-semibold text-amber-300">
              Scope: {formatRbacScopeLabel(scopedCase.rbac_scope)}
            </div>

            {(scopedCase.category || scopedCase.status) && (
              <div className="mt-3 flex flex-wrap gap-2 text-[11px]">
                {typeof scopedCase.category === 'string' && scopedCase.category && (
                  <span className="rounded-full bg-slate-800 px-2.5 py-0.5 font-semibold text-slate-200">
                    Category: {formatCategoryLabel(scopedCase.category)}
                  </span>
                )}
                {typeof scopedCase.status === 'string' && scopedCase.status && (
                  <span className="rounded-full bg-amber-500/20 px-2.5 py-0.5 font-semibold text-amber-200">
                    Status: {formatJobBagStatusLabel(scopedCase.status)}
                  </span>
                )}
              </div>
            )}

            <div className="mt-4 space-y-2 text-xs">
              {[
                {
                  label: 'Private Shop Vault Stock',
                  present: 'private_vault_gold_g' in scopedCase,
                },
                { label: 'Full Karigar PAN', present: 'pan' in scopedCase },
                {
                  label: 'Shop Turnover & Other Job Bags',
                  present: 'prev_fy_turnover_inr' in scopedCase || 'job_bags' in scopedCase,
                },
              ].map((item) => (
                <div
                  key={item.label}
                  className="flex items-center justify-between rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-2"
                >
                  <span className="text-slate-200">{item.label}</span>
                  <span className="rounded bg-emerald-500/20 px-2 py-0.5 font-mono text-[10px] font-bold text-emerald-300">
                    {item.present ? 'EXPOSED' : 'REDACTED / HIDDEN'}
                  </span>
                </div>
              ))}
            </div>

            <div className="mt-4">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                Only Fields Visible to Doot
              </div>
              <pre className="mt-1.5 max-h-60 overflow-auto rounded-xl bg-slate-950 p-3 font-mono text-[11px] text-amber-100">
                {JSON.stringify(scopedCase, null, 2)}
              </pre>
            </div>
          </section>

          {/* Neutral Verification & Signed Webhook Resume Form */}
          <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-xs lg:col-span-7">
            <div className="flex items-center gap-2">
              <Scale className="h-5 w-5 text-amber-600" />
              <h3 className="text-base font-bold text-slate-900">
                Neutral Re-Weigh &amp; Signed HMAC-SHA256 Webhook Resume
              </h3>
            </div>

            <form onSubmit={handleVerifyAndResume} className="mt-4 space-y-3.5">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="text-xs font-semibold text-slate-700">
                  Neutral Re-Weighing Gross (g)
                  <input
                    type="text"
                    value={reweighGross}
                    onChange={(e) => setReweighGross(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-stone-300 px-3 py-2.5 font-mono text-sm"
                  />
                </label>

                <label className="text-xs font-semibold text-slate-700">
                  AHC Voucher XRF Touch (%)
                  <input
                    type="text"
                    value={verifiedXrfPct}
                    onChange={(e) => setVerifiedXrfPct(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-stone-300 px-3 py-2.5 font-mono text-sm"
                  />
                </label>
              </div>

              {/* Neutral Scale Re-Weigh Photo Capture / Vision Parse */}
              <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-3">
                <div className="text-xs font-semibold text-slate-700">
                  Neutral Scale Re-Weigh Photo (Vision Parse) / Demo Preset
                </div>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={handleReweighPreset}
                    className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-bold text-amber-950 hover:bg-amber-100"
                  >
                    Demo Preset: Scale 71.500 g
                  </button>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-stone-50">
                    {reweighParsing ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-amber-600" />
                    ) : (
                      <Camera className="h-3.5 w-3.5 text-amber-600" />
                    )}
                    Capture / Upload Scale Photo
                    <input
                      type="file"
                      accept="image/*"
                      capture="environment"
                      className="hidden"
                      onChange={handleReweighPhotoUpload}
                    />
                  </label>
                </div>

                {(reweighPreviewUrl || reweighParseResult || reweighPhotoName) && (
                  <div className="mt-2.5 flex flex-wrap items-center gap-3 rounded-lg border border-stone-200 bg-white p-2.5 text-xs">
                    {reweighPreviewUrl && (
                      <img
                        src={reweighPreviewUrl}
                        alt="Neutral re-weigh scale preview"
                        className="h-14 w-14 shrink-0 rounded-md border border-stone-300 object-cover"
                      />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="truncate font-semibold text-emerald-800">
                          {reweighPhotoName || 'Scale Reading'}
                        </span>
                        {reweighParseResult?.sandbox_badge && (
                          <SandboxBadge label={reweighParseResult.sandbox_badge} compact />
                        )}
                      </div>
                      {reweighParsing ? (
                        <div className="mt-0.5 text-[11px] text-amber-700">
                          Parsing neutral scale photo...
                        </div>
                      ) : reweighParseResult ? (
                        <div className="mt-0.5 flex flex-wrap gap-x-3 font-mono text-[11px] text-slate-700">
                          <span>Gross: {reweighParseResult.gross_g || '—'} g</span>
                          <span>
                            Tare Zero:{' '}
                            {reweighParseResult.tare_zero_verified === null
                              ? 'N/A'
                              : reweighParseResult.tare_zero_verified
                                ? 'OK'
                                : 'Check'}
                          </span>
                          <span>Conf: {reweighParseResult.confidence}</span>
                          <span className="font-sans">
                            Mode: {formatExecutionModeLabel(reweighParseResult.execution_mode)}
                          </span>
                        </div>
                      ) : null}
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setReweighPreviewUrl(null);
                        setReweighParseResult(null);
                        setReweighPhotoName('');
                      }}
                      className="rounded border border-stone-200 p-1 text-slate-500 hover:bg-stone-100"
                      title="Clear scale photo"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>

              {/* BIS AHC XRF Voucher Photo Capture / Vision Parse */}
              <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-3">
                <div className="text-xs font-semibold text-slate-700">
                  BIS AHC XRF Voucher Photo (Vision Parse) / Demo Preset
                </div>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={handleVoucherPreset}
                    className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-bold text-amber-950 hover:bg-amber-100"
                  >
                    Demo Preset: AHC Voucher 91.5% (Pass)
                  </button>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-stone-50">
                    {voucherParsing ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-amber-600" />
                    ) : (
                      <Camera className="h-3.5 w-3.5 text-amber-600" />
                    )}
                    Capture / Upload AHC Voucher
                    <input
                      type="file"
                      accept="image/*"
                      capture="environment"
                      className="hidden"
                      onChange={handleVoucherPhotoUpload}
                    />
                  </label>
                </div>

                {(voucherPreviewUrl || voucherParseResult || voucherPhotoName) && (
                  <div className="mt-2.5 flex flex-wrap items-center gap-3 rounded-lg border border-stone-200 bg-white p-2.5 text-xs">
                    {voucherPreviewUrl && (
                      <img
                        src={voucherPreviewUrl}
                        alt="BIS AHC XRF voucher preview"
                        className="h-14 w-14 shrink-0 rounded-md border border-stone-300 object-cover"
                      />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="truncate font-semibold text-emerald-800">
                          {voucherPhotoName || 'BIS AHC Voucher'}
                        </span>
                        {voucherParseResult?.sandbox_badge && (
                          <SandboxBadge label={voucherParseResult.sandbox_badge} compact />
                        )}
                      </div>
                      {voucherParsing ? (
                        <div className="mt-0.5 text-[11px] text-amber-700">
                          Parsing BIS AHC XRF voucher...
                        </div>
                      ) : voucherParseResult ? (
                        <div className="mt-0.5 flex flex-wrap gap-x-3 font-mono text-[11px] text-slate-700">
                          <span>XRF: {voucherParseResult.xrf_touch_ppt || '—'} ppt</span>
                          {voucherParseResult.huid_code && (
                            <span>HUID: {voucherParseResult.huid_code}</span>
                          )}
                          {voucherParseResult.ahc_center && (
                            <span className="font-sans">AHC: {voucherParseResult.ahc_center}</span>
                          )}
                          <span>Conf: {voucherParseResult.confidence}</span>
                          <span className="font-sans">
                            Mode: {formatExecutionModeLabel(voucherParseResult.execution_mode)}
                          </span>
                        </div>
                      ) : null}
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setVoucherPreviewUrl(null);
                        setVoucherParseResult(null);
                        setVoucherPhotoName('');
                      }}
                      className="rounded border border-stone-200 p-1 text-slate-500 hover:bg-stone-100"
                      title="Clear voucher photo"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>

              <label className="block text-xs font-semibold text-slate-700">
                Neutral Verifier Notes
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-stone-300 px-3 py-2 text-xs text-slate-900"
                />
              </label>

              <button
                type="submit"
                disabled={verifyBusy}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-5 py-3 text-xs font-bold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-50"
              >
                <ShieldCheck className="h-4 w-4" />
                {verifyBusy
                  ? 'Signing HMAC-SHA256 & Resuming Agent...'
                  : 'Sign HMAC-SHA256 Webhook & Resume Agent'}
              </button>
            </form>

            {verifyResult && (
              <div className="mt-4 rounded-xl border-2 border-emerald-400 bg-emerald-50 p-4 text-xs">
                <div className="flex items-center gap-2 font-extrabold text-emerald-950">
                  <CheckCircle2 className="h-5 w-5 text-emerald-700" />
                  HMAC-SHA256 Verified — Agent Resumed to{' '}
                  {formatJobBagStatusLabel(verifyResult.job_bag.status)}
                </div>
                <div className="mt-2.5 grid grid-cols-1 gap-2 font-mono sm:grid-cols-3">
                  <div className="rounded-lg bg-white p-2.5">
                    <div className="font-sans text-[10px] text-slate-500">HMAC Sig Prefix</div>
                    <div className="font-bold text-slate-900">
                      {verifyResult.hmac_signature_prefix}...
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5">
                    <div className="font-sans text-[10px] text-slate-500">
                      Monthly 35% Shop Share Unlocked
                    </div>
                    <div className="font-bold text-emerald-800">
                      ₹{String(verifyResult.verification.commission_credited_inr ?? '279.65')}
                    </div>
                    <div className="font-sans text-[10px] text-slate-500">
                      of ₹{monthlySubInr}/mo shop plan
                    </div>
                  </div>
                  <div className="rounded-lg bg-amber-100 p-2.5">
                    <div className="font-sans text-[10px] text-amber-900">
                      Unlocked Karigar Voice-OTP
                    </div>
                    <div className="text-base font-black text-amber-950">
                      {verifyResult.voice_otp}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      {/* Live JanAI Café / Doot Outcome Ledger & Unit Economics */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-xs lg:col-span-7">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Live JanAI Café / Doot Outcome Ledger
              </h3>
              <p className="mt-0.5 text-xs text-slate-500">
                Verifying an onboarding, dispute, or BIS AHC milestone unlocks/credits the Café’s{' '}
                <strong className="text-slate-700">
                  monthly 35% shop subscription share (₹279.65 of ₹799/mo)
                </strong>{' '}
                — recurring monthly shop share, not paid per dispute.
              </p>
            </div>
            <span className="shrink-0 rounded-full bg-emerald-100 px-3 py-1 font-mono text-xs font-extrabold text-emerald-900">
              Total Monthly Shares Credited: ₹{ledger?.total_commission_inr || '0.00'}
            </span>
          </div>

          {!ledger || ledger.entries.length === 0 ? (
            <div className="mt-4 rounded-xl border border-dashed border-stone-300 bg-stone-50 p-6 text-center text-xs leading-relaxed text-slate-600">
              No verified Café / Doot milestones yet. Trigger an XRF Drop Anomaly on Tab 1 and
              verify it here — completing an onboarding, dispute, or AHC verification milestone
              unlocks and credits the Café’s{' '}
              <strong className="text-slate-800">
                monthly 35% shop subscription share (₹279.65 of ₹799/mo)
              </strong>
              .
            </div>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-stone-200 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="py-2 pr-3">Doot ID</th>
                    <th className="py-2 pr-3">Shop / Bag</th>
                    <th className="py-2 pr-3">Milestone Outcome</th>
                    <th className="py-2 text-right">Monthly Share (35%)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100 font-mono">
                  {ledger.entries.map((e, idx) => (
                    <tr key={e.ledger_id || idx}>
                      <td className="py-2 pr-3 font-semibold text-slate-900">{e.doot_id}</td>
                      <td className="py-2 pr-3 text-slate-600">
                        {e.shop_id} {e.job_bag_id ? `• ${e.job_bag_id}` : ''}
                      </td>
                      <td className="py-2 pr-3 font-sans text-slate-700">
                        {formatDootEventTypeLabel(e.event_type)}
                      </td>
                      <td className="py-2 text-right font-bold text-emerald-700">
                        ₹{e.commission_inr}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-amber-200 bg-amber-50/70 p-5 shadow-xs lg:col-span-5">
          <div className="flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-amber-700" />
            <h3 className="text-base font-bold text-slate-900">Reconciled Unit Economics</h3>
          </div>
          <p className="mt-1 text-[11px] text-amber-950/80">
            Café earns a monthly 35% share of each active shop’s ₹799/mo plan once an onboarding,
            dispute, or AHC milestone is verified.
          </p>
          <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs">
            <div className="rounded-xl border border-amber-200 bg-white p-3">
              <div className="text-slate-500">Shop SaaS Plan</div>
              <div className="mt-0.5 font-mono text-lg font-extrabold text-slate-900">
                ₹{monthlySubInr}/mo
              </div>
            </div>
            <div className="rounded-xl border border-amber-200 bg-white p-3">
              <div className="text-slate-500">Café Monthly Share (35%)</div>
              <div className="mt-0.5 font-mono text-lg font-extrabold text-emerald-700">
                ₹{monthlyDootShareInr}/mo
              </div>
              <div className="text-[10px] text-slate-500">35% of ₹799/mo shop plan</div>
            </div>
            <div className="rounded-xl border border-amber-200 bg-white p-3">
              <div className="text-slate-500">Target Bag Cost</div>
              <div className="mt-0.5 font-mono text-lg font-extrabold text-amber-700">
                ₹
                {String(
                  ledger?.unit_economics?.standard_bag_cost_inr ??
                    ledger?.unit_economics?.bag_cost_inr ??
                    '9.50'
                )}
                /bag
              </div>
            </div>
            <div className="rounded-xl border border-amber-200 bg-white p-3">
              <div className="text-slate-500">Gross Margin</div>
              <div className="mt-0.5 font-mono text-lg font-extrabold text-slate-900">
                {String(ledger?.unit_economics?.gross_margin_pct ?? '53.1')}% GM
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};