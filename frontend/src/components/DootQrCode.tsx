import React, { useMemo, useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';

export interface DootQrPayload {
  case_token: string;
  job_bag_id: string;
  scope: 'DOOT_SINGLE_BAG_ONLY';
}

export interface DootQrCodeProps {
  caseToken: string;
  jobBagId: string;
  karigarName?: string;
  shopName?: string;
  size?: number;
  className?: string;
  onSimulateScan?: (payload: DootQrPayload) => void;
}

function formatSpokenToken(token: string): string {
  const cleaned = token.trim();
  if (/^\d{6}$/.test(cleaned)) {
    return `${cleaned.slice(0, 3)} ${cleaned.slice(3)}`;
  }
  return cleaned;
}

export const DootQrCode: React.FC<DootQrCodeProps> = ({
  caseToken,
  jobBagId,
  karigarName,
  shopName,
  size = 168,
  className = '',
  onSimulateScan,
}) => {
  const [copied, setCopied] = useState(false);

  const payload = useMemo<DootQrPayload>(
    () => ({
      case_token: caseToken.trim(),
      job_bag_id: jobBagId.trim(),
      scope: 'DOOT_SINGLE_BAG_ONLY',
    }),
    [caseToken, jobBagId]
  );

  const qrValue = useMemo(() => JSON.stringify(payload), [payload]);
  const formattedToken = useMemo(() => formatSpokenToken(caseToken), [caseToken]);

  const handleCopyToken = async (): Promise<void> => {
    if (typeof navigator === 'undefined' || !navigator.clipboard) {
      return;
    }
    try {
      await navigator.clipboard.writeText(payload.case_token);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard access denied in restricted browser context
    }
  };

  return (
    <div
      className={`rounded-xl border border-amber-300 bg-amber-50/60 p-4 shadow-sm ${className}`}
      data-testid="doot-qr-card"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 pb-2.5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-amber-800">
            JanAI Café / Doot Physical Verification
          </p>
          <p className="text-xs text-slate-600">
            Bag <span className="font-mono font-semibold text-slate-900">{jobBagId}</span>
            {karigarName ? ` • ${karigarName}` : ''}
            {shopName ? ` • ${shopName}` : ''}
          </p>
        </div>
        <span className="inline-flex items-center rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-emerald-800">
          SCOPE: DOOT_SINGLE_BAG_ONLY
        </span>
      </div>

      <div className="mt-4 flex flex-col items-center gap-4 sm:flex-row sm:items-stretch">
        <div className="flex shrink-0 flex-col items-center justify-center rounded-lg border border-slate-200 bg-white p-3 shadow-inner">
          <QRCodeSVG
            value={qrValue}
            size={size}
            level="M"
            includeMargin
            bgColor="#FFFFFF"
            fgColor="#0F172A"
            title={`Doot Scoped QR for ${jobBagId}`}
          />
          <span className="mt-1.5 font-mono text-[10px] tracking-tight text-slate-500">
            Scan at JanAI Café Counter
          </span>
        </div>

        <div className="flex flex-1 flex-col justify-between gap-3">
          <div className="rounded-lg border border-amber-200 bg-white p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Spoken 6-Digit Case Token
              </span>
              <button
                type="button"
                onClick={() => void handleCopyToken()}
                className="rounded border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
              >
                {copied ? 'Copied' : 'Copy'}
              </button>
            </div>
            <div
              className="mt-1 font-mono text-3xl font-extrabold tracking-[0.22em] text-slate-900"
              aria-label={`Case Token ${caseToken}`}
            >
              {formattedToken}
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
              Share this spoken token or QR with the local Doot. Zero-trust RBAC restricts access
              strictly to this single job bag — vault holdings and other ledgers stay hidden.
            </p>
          </div>

          {onSimulateScan && (
            <button
              type="button"
              onClick={() => onSimulateScan(payload)}
              className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 active:scale-[0.99]"
            >
              Simulate Doot QR Scan -&gt; Open Console
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default DootQrCode;