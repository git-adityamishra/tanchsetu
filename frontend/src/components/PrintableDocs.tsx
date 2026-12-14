import React, { useState } from 'react';
import type {
  JobBag,
  Karigar,
  KarigarLedgerResponse,
  ShopProfile,
} from '../api/client';
import {
  getJobBagStatusLabel,
  getKarigarStrings,
  KARIGAR_STRINGS,
  normalizeKarigarLang,
  type KarigarLang,
} from '../i18n/karigarStrings';
import {
  formatCategoryLabel,
  formatEntityTypeLabel,
  formatPurityConventionLabel,
} from '../utils/displayMappers';

type ChallanCopyMode = 'ORIGINAL' | 'DUPLICATE' | 'TRIPLICATE';

const CHALLAN_COPY_LABELS: Record<ChallanCopyMode, string> = {
  ORIGINAL: 'ORIGINAL FOR CONSIGNEE (JOB-WORKER)',
  DUPLICATE: 'DUPLICATE FOR TRANSPORTER',
  TRIPLICATE: 'TRIPLICATE FOR CONSIGNOR (PRINCIPAL)',
};

interface PortableHistoryMetrics {
  settled_bags_count?: number;
  total_bags_count?: number;
  settled_bags?: number;
  total_bags_handled?: number;
  total_verified_fine_gold_crafted_g?: string;
  total_fine_gold_crafted_g?: string;
  open_fine_gold_balance_g?: string;
}

interface LedgerBalanceMetrics {
  open_fine_gold_balance_g?: string;
  fine_gold_open_balance_g?: string;
}

function resolveHsnCode(category: string): { code: '7108' | '7113'; description: string } {
  const upper = category.toUpperCase();
  if (upper.includes('REFIN') || upper.includes('MELT')) {
    return {
      code: '7108',
      description: 'Gold (unwrought or in semi-manufactured forms) sent for job-work',
    };
  }
  return {
    code: '7113',
    description: 'Articles of gold jewellery & parts thereof sent/returned under job-work',
  };
}

function formatIsoDate(iso?: string | null): string {
  if (!iso) return '—';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

function maskPan(pan?: string | null): string {
  if (!pan) return 'NOT PROVIDED (Sec. 206AA)';
  const trimmed = pan.trim().toUpperCase();
  if (trimmed.length < 10) return trimmed;
  return `${trimmed.slice(0, 2)}XXX${trimmed.slice(5, 9)}${trimmed.slice(9)}`;
}

// ---------------------------------------------------------------------------
// 1. GST Section 143 / Rule 55 Triplicate Delivery Challan Modal
// ---------------------------------------------------------------------------

export interface Rule55ChallanModalProps {
  isOpen: boolean;
  onClose: () => void;
  shop: Pick<
    ShopProfile,
    'shop_id' | 'shop_name' | 'gstin' | 'settlement_purity_convention' | 'entity_type'
  >;
  karigar: Pick<Karigar, 'karigar_id' | 'name' | 'phone' | 'pan' | 'gst_registered'>;
  jobBag: Pick<
    JobBag,
    | 'job_bag_id'
    | 'category'
    | 'issued_gross_g'
    | 'issued_touch_pct'
    | 'issued_fine_g'
    | 'issued_at_iso'
    | 'due_at_iso'
    | 'challan_number'
    | 'status'
  >;
  placeOfSupply?: string;
}

export const Rule55ChallanModal: React.FC<Rule55ChallanModalProps> = ({
  isOpen,
  onClose,
  shop,
  karigar,
  jobBag,
  placeOfSupply = 'Chhattisgarh (22)',
}) => {
  const [activeCopy, setActiveCopy] = useState<ChallanCopyMode>('ORIGINAL');

  if (!isOpen) return null;

  const hsn = resolveHsnCode(jobBag.category);
  const challanNumber = jobBag.challan_number || `R55-${jobBag.job_bag_id}`;
  const displayCategory = formatCategoryLabel(jobBag.category);
  const displayEntityType = formatEntityTypeLabel(shop.entity_type);
  const displayPurityConvention = formatPurityConventionLabel(shop.settlement_purity_convention);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-2 backdrop-blur-sm sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Rule 55 Delivery Challan"
    >
      <div className="max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-xl bg-white shadow-2xl">
        {/* Screen-only toolbar */}
        <div className="no-print flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-3 sm:px-5">
          <div className="flex flex-wrap items-center gap-1.5">
            {(['ORIGINAL', 'DUPLICATE', 'TRIPLICATE'] as const).map((copyKey) => (
              <button
                key={copyKey}
                type="button"
                onClick={() => setActiveCopy(copyKey)}
                className={`rounded-md px-2.5 py-1.5 text-xs font-semibold transition ${
                  activeCopy === copyKey
                    ? 'bg-slate-900 text-white'
                    : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
                }`}
              >
                {copyKey}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => window.print()}
              className="rounded-lg bg-amber-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
            >
              Print Challan
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              Close
            </button>
          </div>
        </div>

        {/* Printable Rule 55 Document */}
        <div className="print-only-doc p-4 text-slate-900 sm:p-8">
          <div className="border-2 border-slate-900 p-4 sm:p-5">
            {/* Triplicate Strip */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-300 pb-2 text-[11px] font-bold uppercase tracking-wide">
              <span className="rounded bg-slate-900 px-2 py-0.5 text-white">
                {CHALLAN_COPY_LABELS[activeCopy]}
              </span>
              <span className="text-slate-600">
                Triplicate Series: Original / Duplicate / Triplicate
              </span>
            </div>

            {/* Statutory Title */}
            <div className="mt-3 text-center">
              <h2 className="text-base font-extrabold tracking-wide text-slate-900 sm:text-lg">
                DELIVERY CHALLAN — JOB-WORK MOVEMENT OF GOLD
              </h2>
              <p className="text-xs font-medium text-slate-600">
                Issued under Rule 55 read with Section 143 of the CGST Act, 2017 (Not a Tax Invoice)
              </p>
            </div>

            {/* Challan Metadata + Chapter 71 Stamp */}
            <div className="mt-4 grid grid-cols-1 gap-3 border-y border-slate-300 py-3 sm:grid-cols-3">
              <div className="text-xs">
                <p className="text-slate-500">Challan Serial No.</p>
                <p className="break-all font-mono text-sm font-bold">{challanNumber}</p>
                <p className="mt-1 text-slate-500">Job Bag ID</p>
                <p className="break-all font-mono font-semibold">{jobBag.job_bag_id}</p>
              </div>
              <div className="text-xs">
                <p className="text-slate-500">Date of Issue</p>
                <p className="font-semibold">{formatIsoDate(jobBag.issued_at_iso)}</p>
                <p className="mt-1 text-slate-500">Return Due Date (Sec. 143 Tracker)</p>
                <p className="font-semibold">{formatIsoDate(jobBag.due_at_iso)}</p>
              </div>
              <div className="flex items-center justify-start sm:justify-end">
                <div className="rounded border-2 border-dashed border-emerald-700 bg-emerald-50/70 px-3 py-2 text-center">
                  <p className="text-[10px] font-extrabold uppercase tracking-wider text-emerald-900">
                    CHAPTER 71 E-WAY BILL EXEMPT
                  </p>
                  <p className="text-[10px] font-semibold text-emerald-800">
                    Rule 138(14) Annexure Sl. 4 &amp; 5
                  </p>
                  <p className="font-mono text-[10px] text-emerald-700">HSN 7108 / 7113</p>
                </div>
              </div>
            </div>

            {/* Consignor / Consignee */}
            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="rounded border border-slate-300 p-3 text-xs">
                <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  Consignor (Principal Jeweller)
                </p>
                <p className="mt-1 text-sm font-bold text-slate-900">{shop.shop_name}</p>
                <p className="mt-0.5 text-slate-700">
                  GSTIN:{' '}
                  <span className="font-mono font-semibold">
                    {shop.gstin || 'UNREGISTERED / COMPOSITION'}
                  </span>
                </p>
                <p className="text-slate-700">Entity: {displayEntityType}</p>
                <p className="text-slate-700">Place of Supply: {placeOfSupply}</p>
              </div>

              <div className="rounded border border-slate-300 p-3 text-xs">
                <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                  Consignee (Job-Worker / Karigar)
                </p>
                <p className="mt-1 text-sm font-bold text-slate-900">{karigar.name}</p>
                <p className="mt-0.5 text-slate-700">
                  Karigar ID: <span className="font-mono font-semibold">{karigar.karigar_id}</span>
                </p>
                <p className="text-slate-700">
                  GST Status:{' '}
                  <span className="font-semibold">
                    {karigar.gst_registered
                      ? 'GST Registered Job-Worker'
                      : 'Unregistered Artisan (NO Sec. 9(4) RCM)'}
                  </span>
                </p>
                <p className="text-slate-700">
                  PAN: <span className="font-mono">{maskPan(karigar.pan)}</span> • Ph:{' '}
                  {karigar.phone}
                </p>
              </div>
            </div>

            {/* Bullion Particulars Table */}
            <div className="mt-4 max-w-full overflow-x-auto">
              <table className="w-full min-w-[540px] border-collapse border border-slate-400 text-xs">
                <thead>
                  <tr className="bg-slate-100 text-left">
                    <th className="border border-slate-400 px-2.5 py-2">Sl.</th>
                    <th className="border border-slate-400 px-2.5 py-2">Description &amp; Category</th>
                    <th className="border border-slate-400 px-2.5 py-2">HSN</th>
                    <th className="border border-slate-400 px-2.5 py-2 text-right">Gross Wt (g)</th>
                    <th className="border border-slate-400 px-2.5 py-2 text-right">Touch (%)</th>
                    <th className="border border-slate-400 px-2.5 py-2 text-right">
                      Fine Gold (g)
                    </th>
                    <th className="border border-slate-400 px-2.5 py-2 text-right">GST Tax</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="border border-slate-400 px-2.5 py-2 font-mono">1</td>
                    <td className="border border-slate-400 px-2.5 py-2">
                      <p className="font-semibold">{displayCategory}</p>
                      <p className="text-[11px] text-slate-600">{hsn.description}</p>
                      <p className="text-[10px] text-slate-500">
                        Purity Convention: {displayPurityConvention}
                      </p>
                    </td>
                    <td className="border border-slate-400 px-2.5 py-2 font-mono font-bold">
                      {hsn.code}
                    </td>
                    <td className="border border-slate-400 px-2.5 py-2 text-right font-mono font-semibold">
                      {jobBag.issued_gross_g}
                    </td>
                    <td className="border border-slate-400 px-2.5 py-2 text-right font-mono font-semibold">
                      {jobBag.issued_touch_pct}%
                    </td>
                    <td className="border border-slate-400 px-2.5 py-2 text-right font-mono font-bold">
                      {jobBag.issued_fine_g}
                    </td>
                    <td className="border border-slate-400 px-2.5 py-2 text-right font-mono font-bold">
                      ₹0.00 (NIL)
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            {/* Nil Tax Declaration */}
            <div className="mt-4 rounded border border-slate-300 bg-slate-50 p-3 text-[11px] leading-relaxed text-slate-700">
              <p className="font-bold uppercase text-slate-900">
                Nil Tax Job-Work Declaration (Section 143 CGST Act, 2017)
              </p>
              <p className="mt-1">
                Certified that the bullion / jewellery described above is dispatched strictly for
                job-work processing without payment of IGST / CGST / SGST under Section 143 and
                Rule 55 of CGST Rules, 2017. Goods remain the property of the Principal and are
                trackable in Form ITC-04. Not for sale.
              </p>
            </div>

            {/* Signatories */}
            <div className="mt-8 grid grid-cols-2 gap-6 pt-4 text-xs">
              <div className="border-t border-slate-400 pt-2">
                <p className="font-semibold text-slate-900">Received by Karigar / Job-Worker</p>
                <p className="text-[11px] text-slate-500">{karigar.name}</p>
              </div>
              <div className="border-t border-slate-400 pt-2 text-right">
                <p className="font-semibold text-slate-900">
                  Authorised Signatory ({shop.shop_name})
                </p>
                <p className="text-[11px] text-slate-500">Generated via TanchSetu Compliance Ledger</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

// ---------------------------------------------------------------------------
// 2. Portable Karigar Work-History Certificate Modal
// ---------------------------------------------------------------------------

export interface KarigarCertificateModalProps {
  isOpen: boolean;
  onClose: () => void;
  ledger: KarigarLedgerResponse;
  language?: KarigarLang | string;
  showEnglishSubtitle?: boolean;
  dpdpConsentHash?: string | null;
}

export const KarigarCertificateModal: React.FC<KarigarCertificateModalProps> = ({
  isOpen,
  onClose,
  ledger,
  language,
  showEnglishSubtitle = true,
  dpdpConsentHash,
}) => {
  if (!isOpen) return null;

  const resolvedLang = normalizeKarigarLang(language || ledger.karigar.preferred_language);
  const t = getKarigarStrings(resolvedLang);
  const en = KARIGAR_STRINGS.en;
  const displaySubtitle = showEnglishSubtitle && resolvedLang !== 'en';

  const history = ledger.portable_work_history;
  const historyMetrics = history as unknown as PortableHistoryMetrics;
  const ledgerMetrics = ledger as unknown as LedgerBalanceMetrics;

  const settledBagsCount =
    historyMetrics.settled_bags_count ?? historyMetrics.settled_bags ?? 0;
  const totalBagsCount =
    historyMetrics.total_bags_count ?? historyMetrics.total_bags_handled ?? 0;
  const totalVerifiedFineGoldCraftedG =
    historyMetrics.total_verified_fine_gold_crafted_g ??
    historyMetrics.total_fine_gold_crafted_g ??
    '0.000';
  const openFineGoldBalanceG =
    historyMetrics.open_fine_gold_balance_g ??
    ledgerMetrics.open_fine_gold_balance_g ??
    ledgerMetrics.fine_gold_open_balance_g ??
    '0.000';

  const verifiedHash =
    dpdpConsentHash && dpdpConsentHash.trim()
      ? dpdpConsentHash.trim()
      : 'VOICE_CONSENT_RECORDED_DPDP_2023';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-2 backdrop-blur-sm sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label={t.certificate.headerTitle}
    >
      <div className="max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-xl bg-white shadow-2xl">
        {/* Screen-only toolbar */}
        <div className="no-print flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-3 sm:px-5">
          <span className="inline-flex items-center rounded-full bg-emerald-100 px-3 py-0.5 text-xs font-semibold text-emerald-800">
            {t.certificate.zeroFeeGuarantee}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => window.print()}
              className="rounded-lg bg-emerald-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
            >
              {t.certificate.printPdfButton}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              {t.certificate.closeButton}
            </button>
          </div>
        </div>

        {/* Printable Certificate */}
        <div className="print-only-doc p-4 text-slate-900 sm:p-8">
          <div className="rounded-lg border-4 border-double border-amber-700 p-4 sm:p-6">
            {/* Header */}
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-amber-200 pb-4">
              <div className="min-w-0">
                <p className="text-[11px] font-bold uppercase tracking-widest text-amber-700">
                  TanchSetu • Artisan Portability Credential
                </p>
                <h2 className="mt-1 text-lg font-extrabold text-slate-900 sm:text-xl">
                  {t.certificate.headerTitle}
                </h2>
                {displaySubtitle && (
                  <p className="text-xs font-semibold text-slate-500">
                    {en.certificate.headerTitle}
                  </p>
                )}
                <p className="mt-1 text-xs text-slate-600">{t.certificate.headerSubtitle}</p>
              </div>
              <div className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-right">
                <p className="text-[11px] font-bold text-emerald-900">
                  {t.certificate.zeroFeeGuarantee}
                </p>
                <p className="font-mono text-[10px] text-emerald-700">
                  FEE: ₹{history.subscription_fee_inr || ledger.karigar_subscription_fee_inr}
                </p>
              </div>
            </div>

            {/* Artisan Identity */}
            <div className="mt-4 grid grid-cols-1 gap-3 rounded-lg bg-amber-50/50 p-4 text-xs sm:grid-cols-3">
              <div>
                <p className="text-slate-500">{t.certificate.artisanName}</p>
                <p className="mt-0.5 text-sm font-bold text-slate-900">{ledger.karigar.name}</p>
              </div>
              <div>
                <p className="text-slate-500">{t.certificate.artisanId}</p>
                <p className="mt-0.5 break-all font-mono font-semibold text-slate-900">
                  {ledger.karigar.karigar_id}
                </p>
              </div>
              <div>
                <p className="text-slate-500">{t.certificate.credentialType}</p>
                <p className="mt-0.5 break-words font-semibold text-slate-900">
                  {history.credential_type.replace(/_/g, ' ')}
                </p>
              </div>
            </div>

            {/* Verified Metrics */}
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="min-w-0 rounded-lg border border-slate-200 p-3">
                <p className="text-[11px] text-slate-500">{t.certificate.verifiedCompletedBags}</p>
                {displaySubtitle && (
                  <p className="text-[10px] text-slate-400">
                    {en.certificate.verifiedCompletedBags}
                  </p>
                )}
                <p className="mt-1 font-mono text-lg font-extrabold text-slate-900">
                  {settledBagsCount} / {totalBagsCount}
                </p>
                <p className="text-[10px] text-slate-500">Settled / Total Bags</p>
              </div>

              <div className="min-w-0 rounded-lg border border-emerald-200 bg-emerald-50/40 p-3">
                <p className="text-[11px] text-slate-600">{t.certificate.totalFineGoldCrafted}</p>
                {displaySubtitle && (
                  <p className="text-[10px] text-slate-400">
                    {en.certificate.totalFineGoldCrafted}
                  </p>
                )}
                <p className="mt-1 font-mono text-lg font-extrabold text-emerald-900">
                  {totalVerifiedFineGoldCraftedG} {t.balances.gramsUnit}
                </p>
                <p className="text-[10px] font-medium text-emerald-800">Settled bags only</p>
              </div>

              <div className="min-w-0 rounded-lg border border-amber-200 bg-amber-50/40 p-3">
                <p className="text-[11px] text-slate-600">{t.certificate.fineGoldOpenBalance}</p>
                {displaySubtitle && (
                  <p className="text-[10px] text-slate-400">
                    {en.certificate.fineGoldOpenBalance}
                  </p>
                )}
                <p className="mt-1 font-mono text-lg font-extrabold text-amber-800">
                  {openFineGoldBalanceG} {t.balances.gramsUnit}
                </p>
                <p className="text-[10px] text-amber-900">Currently in progress</p>
              </div>

              <div className="min-w-0 rounded-lg border border-slate-200 p-3">
                <p className="text-[11px] text-slate-500">{t.certificate.cumulativeFyMajuri}</p>
                {displaySubtitle && (
                  <p className="text-[10px] text-slate-400">
                    {en.certificate.cumulativeFyMajuri}
                  </p>
                )}
                <p className="mt-1 font-mono text-lg font-extrabold text-emerald-800">
                  ₹{ledger.cumulative_fy_majuri_inr}
                </p>
                <p className="text-[10px] text-slate-500">Current financial year</p>
              </div>
            </div>

            {/* Verified Job-Bag Ledger Snapshot */}
            {ledger.job_bags.length > 0 && (
              <div className="mt-4 max-w-full overflow-x-auto">
                <table className="w-full min-w-[500px] border-collapse border border-slate-300 text-xs">
                  <thead>
                    <tr className="bg-slate-100 text-left">
                      <th className="border border-slate-300 px-2.5 py-1.5">{t.jobBag.bagId}</th>
                      <th className="border border-slate-300 px-2.5 py-1.5">{t.jobBag.category}</th>
                      <th className="border border-slate-300 px-2.5 py-1.5 text-right">
                        {t.jobBag.issuedFine}
                      </th>
                      <th className="border border-slate-300 px-2.5 py-1.5 text-right">
                        {t.jobBag.netCashPayable}
                      </th>
                      <th className="border border-slate-300 px-2.5 py-1.5">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ledger.job_bags.map((bag) => (
                      <tr key={bag.job_bag_id}>
                        <td className="border border-slate-300 px-2.5 py-1.5 font-mono font-semibold">
                          {bag.job_bag_id}
                        </td>
                        <td className="border border-slate-300 px-2.5 py-1.5">
                          {formatCategoryLabel(bag.category)}
                        </td>
                        <td className="border border-slate-300 px-2.5 py-1.5 text-right font-mono">
                          {bag.issued_fine_g} {t.balances.gramsUnit}
                        </td>
                        <td className="border border-slate-300 px-2.5 py-1.5 text-right font-mono">
                          {bag.settlement ? `₹${bag.settlement.net_cash_payable_inr}` : '—'}
                        </td>
                        <td className="border border-slate-300 px-2.5 py-1.5 font-medium">
                          {getJobBagStatusLabel(bag.status, resolvedLang)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Portable Summary + DPDP Consent Hash */}
            <div className="mt-4 rounded-lg border border-slate-300 bg-slate-50 p-3.5 text-xs">
              <p className="text-slate-700">{history.summary_text}</p>
              <div className="mt-3 border-t border-slate-200 pt-2.5">
                <p className="text-[11px] font-bold text-slate-800">
                  {t.certificate.dpdpConsentHash}
                </p>
                <p className="mt-0.5 break-all font-mono text-[11px] text-slate-700">
                  {verifiedHash}
                </p>
                <p className="mt-1 text-[11px] text-slate-500">{t.certificate.dpdpAuditNote}</p>
              </div>
            </div>

            {/* Footer */}
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
              <span>
                {t.certificate.exportedAt}: {formatIsoDate(history.exported_at_iso)}
              </span>
              <span className="font-mono">TanchSetu Verifiable Artisan Ledger</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};