import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Globe,
  IndianRupee,
  MessageSquare,
  Mic,
  ShieldCheck,
  Sparkles,
  Square,
  Volume2,
} from 'lucide-react';
import * as apiClient from '../api/client';
import {
  getBcp47ForLang,
  getJobBagStatusLabel,
  getKarigarStrings,
  KARIGAR_LANGUAGE_OPTIONS,
  KARIGAR_STRINGS,
  KarigarLang,
  normalizeKarigarLang,
} from '../i18n/karigarStrings';
import {
  formatCategoryLabel,
  formatEntityTypeLabel,
  formatJobBagStatusLabel,
  formatPaymentModeLabel,
  formatTdsCodeLabel,
} from '../utils/displayMappers';
import { KarigarCertificateModal } from './PrintableDocs';
import { SandboxBadge } from './SandboxBadge';

const { api, DEMO_KARIGAR_RAMESH_ID, speakVernacularText, stopVernacularAudio } = apiClient;
type Karigar = apiClient.Karigar;
type KarigarLedgerResponse = apiClient.KarigarLedgerResponse;
type VoiceOtpApproveResponse = apiClient.VoiceOtpApproveResponse;

interface TabKarigarViewProps {
  karigars: Karigar[];
  onRefreshAll: () => Promise<void>;
  onNotify: (msg: string, tone?: 'success' | 'warn' | 'error') => void;
}

interface VernacularTtsPayload {
  audio_base64?: string | null;
  audio_content?: string | null;
  audio_url?: string | null;
  mime_type?: string | null;
  audio_mime_type?: string | null;
  content_type?: string | null;
  mode?: string | null;
}

type SpeakVernacularTtsFn = (
  text: string,
  languageCode: string
) => Promise<VernacularTtsPayload | string | null | undefined>;

function resolveSpeakVernacularTts(): SpeakVernacularTtsFn | null {
  const clientMod = apiClient as unknown as Record<string, unknown>;
  if (typeof clientMod.speakVernacularTts === 'function') {
    return clientMod.speakVernacularTts as SpeakVernacularTtsFn;
  }
  const apiObj = api as unknown as Record<string, unknown>;
  if (typeof apiObj.speakVernacularTts === 'function') {
    return (text: string, languageCode: string) =>
      (apiObj.speakVernacularTts as SpeakVernacularTtsFn).call(api, text, languageCode);
  }
  return null;
}

function parseNumericInr(rawAmount?: unknown): number | null {
  if (rawAmount === undefined || rawAmount === null) return null;
  const cleaned = String(rawAmount).replace(/,/g, '').trim();
  if (!cleaned) return null;
  const num = Number(cleaned);
  return Number.isFinite(num) ? num : null;
}

function formatDateShort(iso?: string | null): string {
  if (!iso) return '—';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

function formatInrDisplay(rawAmount?: string | number | null): string {
  if (rawAmount === undefined || rawAmount === null) return '0.00';
  const cleaned = String(rawAmount).replace(/,/g, '').trim();
  if (!cleaned) return '0.00';
  const num = Number(cleaned);
  if (!Number.isFinite(num)) return cleaned;
  return num.toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function formatSettlementTimestamp(iso?: string | null): string {
  if (!iso) return '—';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  const datePart = parsed.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: 'Asia/Kolkata',
  });
  const timePart = parsed.toLocaleTimeString('en-IN', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
    timeZone: 'Asia/Kolkata',
  });
  return `${datePart}, ${timePart.toUpperCase()} IST`;
}

function parseStoredPayout(
  rawJson?: string | null
): (Partial<VoiceOtpApproveResponse['payout']> & Record<string, unknown>) | null {
  if (!rawJson) return null;
  try {
    return JSON.parse(rawJson) as Partial<VoiceOtpApproveResponse['payout']> &
      Record<string, unknown>;
  } catch {
    return null;
  }
}

export const TabKarigarView: React.FC<TabKarigarViewProps> = ({
  karigars,
  onRefreshAll,
  onNotify,
}) => {
  const [selectedKarigarId, setSelectedKarigarId] = useState(DEMO_KARIGAR_RAMESH_ID);
  const [selectedLang, setSelectedLang] = useState<KarigarLang>('hi');
  const [showEnglishSubtitle, setShowEnglishSubtitle] = useState(true);
  const [ledger, setLedger] = useState<KarigarLedgerResponse | null>(null);
  const [dpdpConsentHash, setDpdpConsentHash] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [audioLoading, setAudioLoading] = useState(false);
  const [certModalOpen, setCertModalOpen] = useState(false);
  const [otpInputs, setOtpInputs] = useState<Record<string, string>>({});
  const [otpErrors, setOtpErrors] = useState<Record<string, string>>({});
  const [approvingBagId, setApprovingBagId] = useState<string | null>(null);
  const [payoutReceiptByBag, setPayoutReceiptByBag] = useState<
    Record<string, VoiceOtpApproveResponse>
  >({});

  const activeAudioRef = useRef<HTMLAudioElement | null>(null);

  const t = getKarigarStrings(selectedLang);
  const en = KARIGAR_STRINGS.en;
  const showSub = showEnglishSubtitle && selectedLang !== 'en';

  const loadLedger = useCallback(
    async (karigarId: string, language: KarigarLang) => {
      setLoading(true);
      try {
        const [data, consentList] = await Promise.all([
          api.getKarigarLedger(karigarId, language),
          api.listDpdpConsents(karigarId).catch(() => null),
        ]);
        setLedger(data);
        const activeConsent = consentList?.consents.find(
          (c) => !c.revoked_at_iso && c.status !== 'REVOKED'
        );
        const hash =
          activeConsent?.voice_hash_sha256 ||
          activeConsent?.audio_or_transcript_sha256 ||
          activeConsent?.voice_sha256 ||
          null;
        setDpdpConsentHash(hash);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : 'Could not load karigar ledger', 'error');
      } finally {
        setLoading(false);
      }
    },
    [onNotify]
  );

  useEffect(() => {
    void loadLedger(selectedKarigarId, selectedLang);
  }, [selectedKarigarId, selectedLang, loadLedger]);

  const handleStopAudio = useCallback(() => {
    if (activeAudioRef.current) {
      try {
        activeAudioRef.current.pause();
        activeAudioRef.current.currentTime = 0;
      } catch {
        // Ignore media reset errors
      }
      activeAudioRef.current = null;
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore speechSynthesis cancellation errors
      }
    }
    stopVernacularAudio();
    setIsSpeaking(false);
  }, []);

  useEffect(() => {
    return () => {
      handleStopAudio();
    };
  }, [handleStopAudio]);

  const handleSelectKarigar = (karigar: Karigar) => {
    handleStopAudio();
    setSelectedKarigarId(karigar.karigar_id);
    setSelectedLang(normalizeKarigarLang(karigar.preferred_language));
  };

  const handleSelectLanguage = (langCode: KarigarLang) => {
    handleStopAudio();
    setSelectedLang(langCode);
  };

  // Strict backend-sourced canonical ledger figures (zero client-side math)
  const openFineGoldBalance =
    ledger?.open_fine_gold_balance_g ??
    ledger?.portable_work_history.open_fine_gold_balance_g ??
    ledger?.fine_gold_open_balance_g ??
    '0.000';

  const totalVerifiedFineGoldCrafted =
    ledger?.total_verified_fine_gold_crafted_g ??
    ledger?.portable_work_history.total_verified_fine_gold_crafted_g ??
    ledger?.portable_work_history.total_fine_gold_crafted_g ??
    '0.000';

  const settledBagsCount =
    ledger?.settled_bags_count ??
    ledger?.portable_work_history.settled_bags_count ??
    ledger?.portable_work_history.settled_bags ??
    0;

  const totalBagsCount =
    ledger?.total_bags_count ??
    ledger?.portable_work_history.total_bags_count ??
    ledger?.portable_work_history.total_bags_handled ??
    0;

  // Canonical vernacular voice text, BCP-47 language code, Bulbul audio, and optional English judge subtitle
  const vernacularText =
    ledger?.vernacular_summary ||
    ledger?.tts?.text ||
    ledger?.tts_playback?.vernacular_summary ||
    ledger?.tts_playback?.text ||
    '';

  const englishSubtitleText =
    ledger?.english_subtitle ||
    ledger?.tts?.english_subtitle ||
    ledger?.tts_playback?.english_subtitle ||
    '';

  const resolvedTtsLangCode =
    ledger?.tts_language_code ||
    ledger?.tts?.tts_language_code ||
    ledger?.tts?.language_code ||
    ledger?.tts_playback?.tts_language_code ||
    ledger?.tts_playback?.language_code ||
    getBcp47ForLang(selectedLang);

  const resolvedAudioBase64 =
    ledger?.tts?.audio_base64 ?? ledger?.tts_playback?.audio_base64 ?? null;

  const ttsCharCount =
    ledger?.tts?.char_count ?? ledger?.tts_playback?.char_count ?? vernacularText.length;

  const shouldShowVoiceEnglishSubtitle =
    showEnglishSubtitle &&
    Boolean(englishSubtitleText.trim()) &&
    englishSubtitleText.trim() !== vernacularText.trim();

  // Pass normalized canonical fields into KarigarCertificateModal without altering its prop contract
  const normalizedLedgerForModal = useMemo<KarigarLedgerResponse | null>(() => {
    if (!ledger) return null;
    return {
      ...ledger,
      fine_gold_open_balance_g: openFineGoldBalance,
      open_fine_gold_balance_g: openFineGoldBalance,
      total_verified_fine_gold_crafted_g: totalVerifiedFineGoldCrafted,
      settled_bags_count: settledBagsCount,
      total_bags_count: totalBagsCount,
      portable_work_history: {
        ...ledger.portable_work_history,
        settled_bags: settledBagsCount,
        total_bags_handled: totalBagsCount,
        settled_bags_count: settledBagsCount,
        total_bags_count: totalBagsCount,
        open_fine_gold_balance_g: openFineGoldBalance,
        total_fine_gold_crafted_g: totalVerifiedFineGoldCrafted,
        total_verified_fine_gold_crafted_g: totalVerifiedFineGoldCrafted,
      },
    };
  }, [
    ledger,
    openFineGoldBalance,
    totalVerifiedFineGoldCrafted,
    settledBagsCount,
    totalBagsCount,
  ]);

  const playSpeechSynthesisFallback = useCallback(
    (text: string, ttsLanguageCode: string): boolean => {
      if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
        return false;
      }
      try {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = ttsLanguageCode;
        utterance.onend = () => setIsSpeaking(false);
        utterance.onerror = () => setIsSpeaking(false);
        window.speechSynthesis.speak(utterance);
        setIsSpeaking(true);
        return true;
      } catch {
        return false;
      }
    },
    []
  );

  const handlePlaySummary = async () => {
    if (!vernacularText || audioLoading) return;
    if (isSpeaking) {
      handleStopAudio();
      return;
    }

    handleStopAudio();
    setAudioLoading(true);

    try {
      const ttsLanguageCode = resolvedTtsLangCode;
      const speakVernacularTts = resolveSpeakVernacularTts();

      let audioBase64: string | null = resolvedAudioBase64;
      let audioUrl: string | null = null;
      let mimeType = 'audio/wav';
      let ttsResultMode: string | null = null;

      if (speakVernacularTts) {
        try {
          const ttsRes = await speakVernacularTts(vernacularText, ttsLanguageCode);
          if (typeof ttsRes === 'string' && ttsRes.trim()) {
            const trimmed = ttsRes.trim();
            if (
              trimmed.startsWith('data:') ||
              trimmed.startsWith('http://') ||
              trimmed.startsWith('https://') ||
              trimmed.startsWith('blob:')
            ) {
              audioUrl = trimmed;
            } else {
              audioBase64 = trimmed;
            }
          } else if (ttsRes && typeof ttsRes === 'object') {
            const candidateB64 = ttsRes.audio_base64 ?? ttsRes.audio_content ?? null;
            if (typeof candidateB64 === 'string' && candidateB64.trim()) {
              audioBase64 = candidateB64.trim();
            }
            if (typeof ttsRes.audio_url === 'string' && ttsRes.audio_url.trim()) {
              audioUrl = ttsRes.audio_url.trim();
            }
            const candidateMime =
              ttsRes.mime_type ?? ttsRes.audio_mime_type ?? ttsRes.content_type ?? null;
            if (typeof candidateMime === 'string' && candidateMime.trim()) {
              mimeType = candidateMime.trim();
            }
            if (typeof ttsRes.mode === 'string' && ttsRes.mode.trim()) {
              ttsResultMode = ttsRes.mode.trim().toUpperCase();
            }
          }
        } catch {
          // Fall through to cached audio or browser speechSynthesis fallback
        }
      }

      const audioSrc =
        audioUrl ||
        (audioBase64
          ? audioBase64.startsWith('data:')
            ? audioBase64
            : `data:${mimeType};base64,${audioBase64}`
          : null);

      if (audioSrc) {
        const audio = new Audio(audioSrc);
        activeAudioRef.current = audio;
        audio.onended = () => {
          if (activeAudioRef.current === audio) {
            activeAudioRef.current = null;
          }
          setIsSpeaking(false);
        };
        audio.onerror = () => {
          if (activeAudioRef.current === audio) {
            activeAudioRef.current = null;
          }
          const fellBack = playSpeechSynthesisFallback(vernacularText, ttsLanguageCode);
          if (fellBack) {
            onNotify(t.audio.playingBrowserFallback, 'success');
          } else {
            setIsSpeaking(false);
            onNotify(t.audio.ttsUnsupported, 'warn');
          }
        };

        try {
          await audio.play();
          setIsSpeaking(true);
          onNotify(t.audio.playingSarvam, 'success');
          return;
        } catch {
          // Prevents Android Chrome autoplay rejection from failing silently
          if (activeAudioRef.current === audio) {
            activeAudioRef.current = null;
          }
          const fellBack = playSpeechSynthesisFallback(vernacularText, ttsLanguageCode);
          if (fellBack) {
            onNotify(t.audio.playingBrowserFallback, 'success');
          } else {
            setIsSpeaking(false);
            onNotify(t.audio.ttsUnsupported, 'warn');
          }
          return;
        }
      }

      if (
        ttsResultMode === 'SARVAM_AUDIO' ||
        ttsResultMode === 'BROWSER_TTS' ||
        ttsResultMode === 'PLAYING'
      ) {
        setIsSpeaking(true);
        onNotify(
          ttsResultMode === 'SARVAM_AUDIO'
            ? t.audio.playingSarvam
            : t.audio.playingBrowserFallback,
          'success'
        );
        return;
      }

      const fellBack = playSpeechSynthesisFallback(vernacularText, ttsLanguageCode);
      if (fellBack) {
        onNotify(t.audio.playingBrowserFallback, 'success');
        return;
      }

      const legacyRes = speakVernacularText(vernacularText, ttsLanguageCode, null, () =>
        setIsSpeaking(false)
      );
      if (legacyRes.mode === 'UNSUPPORTED') {
        setIsSpeaking(false);
        onNotify(t.audio.ttsUnsupported, 'warn');
      } else {
        setIsSpeaking(true);
        onNotify(t.audio.playingBrowserFallback, 'success');
      }
    } finally {
      setAudioLoading(false);
    }
  };

  const handleApproveVoiceOtp = async (bagId: string) => {
    const code = (otpInputs[bagId] || '').trim();
    if (!code) {
      setOtpErrors((prev) => ({ ...prev, [bagId]: t.voiceOtp.invalidOtpError }));
      onNotify(t.voiceOtp.invalidOtpError, 'warn');
      return;
    }
    setOtpErrors((prev) => {
      const next = { ...prev };
      delete next[bagId];
      return next;
    });
    setApprovingBagId(bagId);
    try {
      const res = await api.approveVoiceOtp(bagId, code, selectedKarigarId);
      setPayoutReceiptByBag((prev) => ({ ...prev, [bagId]: res }));
      await loadLedger(selectedKarigarId, selectedLang);
      await onRefreshAll();

      const payoutRec = res.payout as unknown as Record<string, unknown>;
      const resRec = res as unknown as Record<string, unknown>;
      const shortfallAmt = parseNumericInr(
        payoutRec.shortfall_recoverable_inr ?? resRec.shortfall_recoverable_inr
      );
      const shortfallNote =
        shortfallAmt !== null && shortfallAmt > 0
          ? ` • Recoverable TDS Shortfall: ₹${formatInrDisplay(shortfallAmt)}`
          : '';

      onNotify(
        `${t.voiceOtp.verifiedBadge} — ₹${formatInrDisplay(res.payout.net_payable_inr)} (${t.upiReceipt.utrNumber}: ${res.payout.utr})${shortfallNote}`,
        'success'
      );
    } catch {
      setOtpErrors((prev) => ({ ...prev, [bagId]: t.voiceOtp.invalidOtpError }));
      onNotify(t.voiceOtp.invalidOtpError, 'error');
    } finally {
      setApprovingBagId(null);
    }
  };

  const activeLangOption =
    KARIGAR_LANGUAGE_OPTIONS.find((opt) => opt.code === selectedLang) ||
    KARIGAR_LANGUAGE_OPTIONS[0];

  return (
    <div className="space-y-5">
      {/* Prominent Green Rs 0 Forever Banner + Language & Karigar Switchers */}
      <div className="space-y-3 rounded-2xl border-2 border-emerald-400 bg-emerald-50 p-4 shadow-xs no-print">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-emerald-600 text-white">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-1.5 text-sm font-extrabold text-emerald-950">
                <span>{t.banner.title}</span>
                <span className="rounded-full bg-emerald-600 px-2.5 py-0.5 text-[10px] font-bold text-white">
                  {t.banner.zeroFeeBadge}
                </span>
              </div>
              {showSub && (
                <p className="text-[11px] font-medium text-emerald-800/75">{en.banner.title}</p>
              )}
              <p className="mt-0.5 text-xs text-emerald-900">{t.banner.subtitle}</p>
              {showSub && (
                <p className="text-[11px] text-emerald-800/70">{en.banner.subtitle}</p>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {karigars.map((k) => (
              <button
                key={k.karigar_id}
                type="button"
                onClick={() => handleSelectKarigar(k)}
                className={`min-h-[42px] rounded-xl border px-3.5 py-2 text-xs font-bold transition ${
                  selectedKarigarId === k.karigar_id
                    ? 'border-emerald-700 bg-emerald-700 text-white shadow-xs'
                    : 'border-emerald-300 bg-white text-emerald-950 hover:bg-emerald-100'
                }`}
              >
                {k.name}
              </button>
            ))}
          </div>
        </div>

        {/* Language Pills + Subtle English Judge Subtitle Toggle */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-emerald-200 pt-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 inline-flex items-center gap-1 text-xs font-bold text-emerald-950">
              <Globe className="h-3.5 w-3.5 text-emerald-700" />
              {t.banner.languageLabel}
              {showSub && (
                <span className="font-normal text-emerald-800/70">({en.banner.languageLabel})</span>
              )}
            </span>
            {KARIGAR_LANGUAGE_OPTIONS.map((opt) => (
              <button
                key={opt.code}
                type="button"
                onClick={() => handleSelectLanguage(opt.code)}
                className={`min-h-[36px] rounded-full border px-3 py-1 text-xs font-bold transition ${
                  selectedLang === opt.code
                    ? 'border-emerald-800 bg-emerald-800 text-white shadow-xs'
                    : 'border-emerald-300 bg-white text-emerald-950 hover:bg-emerald-100'
                }`}
              >
                {opt.nativeLabel}
              </button>
            ))}
          </div>

          <label className="inline-flex cursor-pointer select-none items-center gap-2 rounded-full border border-emerald-300/80 bg-white/80 px-3 py-1 text-[11px] font-medium text-slate-600 hover:bg-white">
            <input
              type="checkbox"
              checked={showEnglishSubtitle}
              onChange={(e) => setShowEnglishSubtitle(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-stone-300 text-emerald-600 focus:ring-emerald-500"
            />
            <span>English Judge Subtitle</span>
          </label>
        </div>
      </div>

      {loading && !ledger ? (
        <div className="rounded-2xl border border-stone-200 bg-white p-8 text-center text-sm text-slate-500">
          {t.jobBag.sectionTitle}...
        </div>
      ) : ledger ? (
        <>
          {/* Summary Balance & Compliance Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-amber-200 bg-white p-4 shadow-xs">
              <div className="text-xs font-bold text-slate-700">
                {t.balances.fineGoldOpenBalance}
              </div>
              {showSub && (
                <div className="text-[10px] text-slate-400">{en.balances.fineGoldOpenBalance}</div>
              )}
              <div className="mt-1 font-mono text-2xl font-extrabold text-amber-700">
                {openFineGoldBalance} {t.balances.gramsUnit}
              </div>
              <div className="mt-1.5 text-[11px] text-slate-600">
                {t.balances.totalFineGoldIssued}:{' '}
                <strong className="font-mono">
                  {ledger.total_fine_gold_issued_g} {t.balances.gramsUnit}
                </strong>
                {showSub && (
                  <span className="block text-[10px] text-slate-400">
                    {en.balances.totalFineGoldIssued}
                  </span>
                )}
              </div>
            </div>

            <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-xs">
              <div className="text-xs font-bold text-slate-700">
                {t.balances.cumulativeFyMajuri}
              </div>
              {showSub && (
                <div className="text-[10px] text-slate-400">{en.balances.cumulativeFyMajuri}</div>
              )}
              <div className="mt-1 font-mono text-2xl font-extrabold text-slate-900">
                ₹{ledger.cumulative_fy_majuri_inr}
              </div>
              <div className="mt-1.5 text-[11px] text-slate-600">
                {t.balances.totalFineGoldCrafted}:{' '}
                <strong className="font-mono">
                  {totalVerifiedFineGoldCrafted} {t.balances.gramsUnit}
                </strong>
                {showSub && (
                  <span className="block text-[10px] text-slate-400">
                    {en.balances.totalFineGoldCrafted}
                  </span>
                )}
              </div>
            </div>

            <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-xs">
              <div className="flex flex-wrap items-center gap-1.5">
                <span
                  className={`rounded-full px-2.5 py-1 text-xs font-bold ${
                    ledger.karigar.pan
                      ? 'bg-emerald-100 text-emerald-900'
                      : 'bg-rose-100 text-rose-900'
                  }`}
                >
                  {ledger.karigar.pan
                    ? `${t.complianceBadges.panVerified} (${ledger.karigar.pan})`
                    : t.complianceBadges.panMissing}
                </span>
                <span className="rounded-full bg-stone-100 px-2.5 py-0.5 text-[10px] font-bold text-slate-700">
                  {formatEntityTypeLabel(ledger.karigar.entity_type)}
                </span>
              </div>
              {showSub && (
                <div className="mt-0.5 text-[10px] text-slate-400">
                  {ledger.karigar.pan
                    ? en.complianceBadges.panVerified
                    : en.complianceBadges.panMissing}
                </div>
              )}

              <div className="mt-2.5 rounded-lg bg-emerald-50 px-2.5 py-2 text-xs font-bold text-emerald-900">
                <div>
                  {ledger.karigar.gst_registered
                    ? t.complianceBadges.gstRegistered
                    : `${t.complianceBadges.gstUnregistered} — ${t.complianceBadges.noRcmBadge}`}
                </div>
                {showSub && (
                  <div className="text-[10px] font-medium text-emerald-800/70">
                    {ledger.karigar.gst_registered
                      ? en.complianceBadges.gstRegistered
                      : `${en.complianceBadges.gstUnregistered} — ${en.complianceBadges.noRcmBadge}`}
                  </div>
                )}
                {!ledger.karigar.gst_registered && (
                  <p className="mt-1 text-[11px] font-normal text-emerald-900/90">
                    {t.complianceBadges.noRcmHint}
                    {showSub && (
                      <span className="block text-[10px] text-emerald-800/65">
                        {en.complianceBadges.noRcmHint}
                      </span>
                    )}
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* Large Mobile-Friendly True Vernacular Voice Playback Card */}
          <section className="rounded-2xl border-2 border-amber-300 bg-amber-50/75 p-5 shadow-xs no-print">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Volume2 className="h-5 w-5 text-amber-700" />
                  <h3 className="text-sm font-extrabold text-slate-900">
                    {t.audio.listenButton} ({activeLangOption.nativeLabel})
                  </h3>
                  <span className="rounded-full bg-amber-200/80 px-2 py-0.5 font-mono text-[10px] font-bold text-amber-950">
                    {resolvedTtsLangCode}
                  </span>
                  <span
                    className={`rounded-full px-2 py-0.5 font-mono text-[11px] font-bold ${
                      ttsCharCount < 250
                        ? 'bg-emerald-100 text-emerald-900'
                        : 'bg-rose-100 text-rose-900'
                    }`}
                  >
                    {ttsCharCount} / 249
                  </span>
                </div>
                {showSub && (
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    {en.audio.listenButton} ({activeLangOption.englishLabel})
                  </p>
                )}

                <div className="mt-2.5 rounded-xl border border-amber-200 bg-white p-3.5">
                  <p className="text-base font-medium leading-relaxed text-slate-900">
                    “{vernacularText}”
                  </p>
                  {shouldShowVoiceEnglishSubtitle && (
                    <p className="mt-2 border-t border-stone-100 pt-2 text-xs leading-relaxed text-slate-500">
                      {englishSubtitleText}
                    </p>
                  )}
                </div>
              </div>

              <button
                type="button"
                disabled={!vernacularText || audioLoading}
                onClick={() => void handlePlaySummary()}
                className={`inline-flex min-h-[60px] w-full shrink-0 items-center justify-center gap-3 rounded-2xl px-6 py-4 text-base font-extrabold text-white shadow-md transition active:scale-[0.98] disabled:opacity-50 sm:w-auto ${
                  isSpeaking
                    ? 'bg-rose-600 hover:bg-rose-700'
                    : 'bg-amber-600 hover:bg-amber-700'
                }`}
              >
                {isSpeaking ? <Square className="h-6 w-6" /> : <Volume2 className="h-6 w-6" />}
                <span className="text-left leading-tight">
                  <span className="block">
                    {audioLoading
                      ? '...'
                      : isSpeaking
                        ? t.audio.stopButton
                        : t.audio.listenButton}
                  </span>
                  {showSub && (
                    <span className="block text-[11px] font-medium text-amber-100">
                      {isSpeaking ? en.audio.stopButton : en.audio.listenButton}
                    </span>
                  )}
                </span>
              </button>
            </div>
          </section>

          {/* Job Bags, Dual-Party Voice-OTP Approval & UPI Payout Panel */}
          <section className="rounded-2xl border border-stone-200 bg-white p-5 shadow-xs no-print">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Mic className="h-5 w-5 text-amber-600" />
                <div>
                  <h3 className="text-base font-bold text-slate-900">{t.jobBag.sectionTitle}</h3>
                  {showSub && (
                    <p className="text-[11px] text-slate-400">
                      {en.jobBag.sectionTitle} • {en.voiceOtp.sectionTitle}
                    </p>
                  )}
                </div>
              </div>
              <SandboxBadge label={t.upiReceipt.testModeBadge} compact />
            </div>

            {ledger.job_bags.length === 0 ? (
              <div className="mt-4 rounded-xl border border-dashed border-stone-300 bg-stone-50 p-6 text-center text-sm text-slate-600">
                <div>{t.jobBag.emptyState}</div>
                {showSub && (
                  <div className="mt-0.5 text-xs text-slate-400">{en.jobBag.emptyState}</div>
                )}
              </div>
            ) : (
              <div className="mt-4 space-y-4">
                {ledger.job_bags.map((bag) => {
                  const bagRecord = bag as unknown as Record<string, unknown>;
                  const settlementRecord = bag.settlement as
                    | (NonNullable<typeof bag.settlement> & Record<string, unknown>)
                    | null
                    | undefined;

                  const storedPayout =
                    payoutReceiptByBag[bag.job_bag_id]?.payout ||
                    parseStoredPayout(bag.settlement?.payout_json);
                  const payoutRecord = storedPayout as Record<string, unknown> | null;
                  const receiptRecord = payoutReceiptByBag[bag.job_bag_id] as
                    | (VoiceOtpApproveResponse & Record<string, unknown>)
                    | undefined;

                  const rawVoiceOtp =
                    typeof settlementRecord?.voice_otp === 'string' &&
                    settlementRecord.voice_otp.trim()
                      ? settlementRecord.voice_otp.trim()
                      : null;
                  const isRawOtpMasked = rawVoiceOtp ? /[*•xX]/.test(rawVoiceOtp) : false;

                  const voiceOtpMasked =
                    (typeof settlementRecord?.voice_otp_masked === 'string' &&
                      settlementRecord.voice_otp_masked.trim()) ||
                    (typeof bagRecord.voice_otp_masked === 'string' &&
                      bagRecord.voice_otp_masked.trim()) ||
                    (isRawOtpMasked ? rawVoiceOtp : null);

                  const voiceOtpPendingFlag = Boolean(
                    settlementRecord?.voice_otp_pending ?? bagRecord.voice_otp_pending
                  );

                  const isReadyForOtp =
                    bag.status === 'AWAITING_VOICE_OTP' ||
                    bag.status === 'DOOT_VERIFIED' ||
                    (voiceOtpPendingFlag && !bag.settlement?.voice_otp_verified);

                  const isVoiceOtpPending =
                    (voiceOtpPendingFlag || Boolean(voiceOtpMasked) || isReadyForOtp) &&
                    !bag.settlement?.voice_otp_verified;

                  const activePlainOtp = rawVoiceOtp && !isRawOtpMasked ? rawVoiceOtp : null;

                  const resolvedPayoutId = payoutRecord
                    ? String(
                        payoutRecord.payout_id ||
                          payoutRecord.reference_id ||
                          payoutRecord.id ||
                          `PAY-${bag.job_bag_id}`
                      )
                    : '';
                  const resolvedUtr = payoutRecord
                    ? String(
                        payoutRecord.utr ||
                          payoutRecord.utr_number ||
                          payoutRecord.upi_ref ||
                          payoutRecord.upi_reference ||
                          payoutRecord.bank_ref ||
                          `UPI${bag.job_bag_id.replace(/[^A-Z0-9]/gi, '').slice(-8).toUpperCase()}`
                      )
                    : '';
                  const resolvedNetAmount = payoutRecord
                    ? (payoutRecord.net_payable_inr as string | number | undefined) ??
                      (payoutRecord.net_cash_payable_inr as string | number | undefined) ??
                      (payoutRecord.amount_inr as string | number | undefined) ??
                      (payoutRecord.net_amount_inr as string | number | undefined) ??
                      bag.settlement?.net_cash_payable_inr ??
                      bag.settlement?.majuri_bill_inr ??
                      '0.00'
                    : '0.00';
                  const resolvedMode = payoutRecord
                    ? String(payoutRecord.mode || payoutRecord.payment_mode || 'UPI')
                    : 'UPI';
                  const resolvedTimestampIso = payoutRecord
                    ? String(
                        payoutRecord.processed_at_iso ||
                          payoutRecord.settled_at_iso ||
                          payoutRecord.timestamp_iso ||
                          payoutRecord.created_at_iso ||
                          bag.settlement?.settled_at_iso ||
                          bag.settlement?.updated_at_iso ||
                          bag.issued_at_iso
                      )
                    : null;

                  const shortfallRecoverableNum = parseNumericInr(
                    settlementRecord?.shortfall_recoverable_inr ??
                      payoutRecord?.shortfall_recoverable_inr ??
                      receiptRecord?.shortfall_recoverable_inr
                  );
                  const hasShortfallRecoverable =
                    shortfallRecoverableNum !== null && shortfallRecoverableNum > 0;

                  const settlementNetNum = parseNumericInr(
                    bag.settlement?.net_cash_payable_inr ?? resolvedNetAmount
                  );
                  const isZeroClampedPayout =
                    settlementNetNum !== null && settlementNetNum <= 0;

                  const bagCaseToken =
                    (typeof bag.doot_case_token === 'string' && bag.doot_case_token) ||
                    (typeof bag.case_token === 'string' && bag.case_token) ||
                    null;
                  const rawLocalizedStatus = getJobBagStatusLabel(bag.status, selectedLang);
                  const localizedStatus =
                    rawLocalizedStatus === bag.status
                      ? formatJobBagStatusLabel(bag.status)
                      : rawLocalizedStatus;
                  const englishStatus = formatJobBagStatusLabel(bag.status);

                  return (
                    <div
                      key={bag.job_bag_id}
                      className="rounded-xl border border-stone-200 bg-stone-50/70 p-4"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-[11px] font-semibold text-slate-500">
                              {t.jobBag.bagId}:
                            </span>
                            <span className="font-mono text-sm font-extrabold text-slate-900">
                              {bag.job_bag_id}
                            </span>
                            <span className="rounded-full bg-white px-2.5 py-0.5 text-xs font-bold text-slate-800 ring-1 ring-stone-300">
                              {localizedStatus}
                              {showSub && (
                                <span className="ml-1 font-normal text-slate-400">
                                  ({englishStatus})
                                </span>
                              )}
                            </span>
                          </div>
                          <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
                            {bag.challan_number && (
                              <span>
                                {t.jobBag.challanNo}:{' '}
                                <strong className="font-mono text-slate-800">
                                  {bag.challan_number}
                                </strong>
                              </span>
                            )}
                            <span>
                              {t.jobBag.category}:{' '}
                              <strong className="text-slate-800">
                                {formatCategoryLabel(bag.category)}
                              </strong>
                            </span>
                            <span>
                              {t.jobBag.dueDate}:{' '}
                              <strong className="text-slate-800">
                                {formatDateShort(bag.due_at_iso)}
                              </strong>
                            </span>
                            {bagCaseToken && (
                              <span>
                                {t.jobBag.dootCaseToken}:{' '}
                                <strong className="font-mono text-rose-700">{bagCaseToken}</strong>
                              </span>
                            )}
                          </div>
                        </div>

                        <div className="grid grid-cols-3 gap-2 text-right font-mono text-xs">
                          <div className="rounded-lg bg-white px-2.5 py-1.5">
                            <div className="font-sans text-[10px] text-slate-500">
                              {t.jobBag.issuedGross}
                            </div>
                            <div className="font-bold text-slate-900">
                              {bag.issued_gross_g} {t.balances.gramsUnit}
                            </div>
                          </div>
                          <div className="rounded-lg bg-white px-2.5 py-1.5">
                            <div className="font-sans text-[10px] text-slate-500">
                              {t.jobBag.issuedTouch}
                            </div>
                            <div className="font-bold text-slate-900">{bag.issued_touch_pct}%</div>
                          </div>
                          <div className="rounded-lg bg-amber-50 px-2.5 py-1.5">
                            <div className="font-sans text-[10px] text-amber-800">
                              {t.jobBag.issuedFine}
                            </div>
                            <div className="font-bold text-amber-950">
                              {bag.issued_fine_g} {t.balances.gramsUnit}
                            </div>
                          </div>
                        </div>
                      </div>

                      {(bag.returned_gross_g || bag.returned_touch_pct) && (
                        <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-600">
                          {bag.returned_gross_g && (
                            <span>
                              {t.jobBag.returnedGross}:{' '}
                              <strong className="font-mono text-slate-900">
                                {bag.returned_gross_g} {t.balances.gramsUnit}
                              </strong>
                            </span>
                          )}
                          {bag.returned_touch_pct && (
                            <span>
                              {t.jobBag.returnedTouch}:{' '}
                              <strong className="font-mono text-slate-900">
                                {bag.returned_touch_pct}%
                              </strong>
                            </span>
                          )}
                        </div>
                      )}

                      {bag.settlement && (
                        <>
                          <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                            <div className="rounded-lg bg-white p-2.5">
                              <div className="text-[10px] text-slate-500">
                                {t.jobBag.majuriBill}
                              </div>
                              {showSub && (
                                <div className="text-[9px] text-slate-400">
                                  {en.jobBag.majuriBill}
                                </div>
                              )}
                              <div className="font-mono font-bold text-slate-900">
                                ₹{formatInrDisplay(bag.settlement.majuri_bill_inr)}
                              </div>
                            </div>
                            <div className="rounded-lg bg-white p-2.5">
                              <div className="text-[10px] text-slate-500">
                                {t.jobBag.tdsDeducted} ({formatTdsCodeLabel(bag.settlement.tds_code)}
                                )
                              </div>
                              {showSub && (
                                <div className="text-[9px] text-slate-400">
                                  {en.jobBag.tdsDeducted}
                                </div>
                              )}
                              <div className="font-mono font-bold text-rose-700">
                                ₹{formatInrDisplay(bag.settlement.tds_amount_inr)}
                              </div>
                            </div>
                            <div
                              className={`rounded-lg p-2.5 ${
                                hasShortfallRecoverable && isZeroClampedPayout
                                  ? 'border border-amber-300 bg-amber-50'
                                  : 'bg-emerald-50'
                              }`}
                            >
                              <div
                                className={`text-[10px] ${
                                  hasShortfallRecoverable && isZeroClampedPayout
                                    ? 'text-amber-900'
                                    : 'text-emerald-800'
                                }`}
                              >
                                {t.jobBag.netCashPayable}
                              </div>
                              {showSub && (
                                <div className="text-[9px] text-emerald-700/70">
                                  {en.jobBag.netCashPayable}
                                </div>
                              )}
                              <div className="font-mono font-extrabold text-emerald-950">
                                ₹{formatInrDisplay(bag.settlement.net_cash_payable_inr)}
                                {hasShortfallRecoverable && isZeroClampedPayout && (
                                  <span className="ml-1.5 rounded bg-amber-200 px-1.5 py-0.5 font-sans text-[9px] font-bold text-amber-950">
                                    CLAMPED
                                  </span>
                                )}
                              </div>
                            </div>
                            <div className="rounded-lg bg-white p-2.5">
                              <div className="text-[10px] text-slate-500">
                                {t.voiceOtp.sectionTitle}
                              </div>
                              <div className="mt-0.5 font-bold text-slate-800">
                                {bag.settlement.voice_otp_verified ? (
                                  t.voiceOtp.verifiedBadge
                                ) : isVoiceOtpPending ? (
                                  <span className="inline-flex flex-wrap items-center gap-1">
                                    <span>{localizedStatus}</span>
                                    {voiceOtpMasked && (
                                      <span className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-[10px] text-amber-900">
                                        {voiceOtpMasked}
                                      </span>
                                    )}
                                  </span>
                                ) : (
                                  localizedStatus
                                )}
                              </div>
                            </div>
                          </div>

                          {hasShortfallRecoverable && shortfallRecoverableNum !== null && (
                            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-400 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-950">
                              <div className="flex items-start gap-2">
                                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                                <div>
                                  <div className="font-extrabold">
                                    {isZeroClampedPayout
                                      ? 'Retroactive TDS Clamped UPI Payout to ₹0.00'
                                      : 'Retroactive TDS Shortfall Recoverable'}
                                  </div>
                                  <p className="mt-0.5 text-[11px] text-amber-900">
                                    Retroactive Section 194C TDS exceeded this bag&apos;s majuri
                                    bill, clamping UPI cash payout to{' '}
                                    <strong className="font-mono">
                                      ₹{formatInrDisplay(bag.settlement.net_cash_payable_inr)}
                                    </strong>
                                    . Unrecovered TDS shortfall is recorded on the ledger for
                                    future adjustment.
                                  </p>
                                </div>
                              </div>
                              <div className="rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-right">
                                <div className="text-[10px] font-bold uppercase tracking-wide text-amber-800">
                                  Shortfall Recoverable
                                </div>
                                <div className="font-mono text-sm font-black text-rose-700">
                                  ₹{formatInrDisplay(shortfallRecoverableNum)}
                                </div>
                              </div>
                            </div>
                          )}
                        </>
                      )}

                      {isReadyForOtp && (
                        <div className="mt-3 rounded-xl border-2 border-amber-300 bg-amber-50 p-4">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div>
                              <div className="text-sm font-extrabold text-amber-950">
                                {t.voiceOtp.sectionTitle}
                              </div>
                              {showSub && (
                                <div className="text-[11px] text-amber-900/70">
                                  {en.voiceOtp.sectionTitle}
                                </div>
                              )}
                              <p className="mt-1 text-xs text-amber-950">
                                {t.voiceOtp.promptInstruction}
                              </p>
                              {showSub && (
                                <p className="text-[10px] text-amber-900/70">
                                  {en.voiceOtp.promptInstruction}
                                </p>
                              )}
                            </div>

                            {activePlainOtp ? (
                              <button
                                type="button"
                                onClick={() =>
                                  setOtpInputs((prev) => ({
                                    ...prev,
                                    [bag.job_bag_id]: activePlainOtp,
                                  }))
                                }
                                className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full border border-amber-400 bg-white px-3 py-1 text-xs font-bold text-amber-950 hover:bg-amber-100"
                              >
                                <Sparkles className="h-3.5 w-3.5 text-amber-600" />
                                {t.voiceOtp.otpInputLabel}:{' '}
                                <span className="font-mono">{activePlainOtp}</span>
                              </button>
                            ) : (
                              isVoiceOtpPending && (
                                <span className="inline-flex min-h-[34px] items-center gap-1.5 rounded-full border border-amber-400 bg-white px-3 py-1 text-xs font-bold text-amber-950">
                                  <MessageSquare className="h-3.5 w-3.5 text-amber-700" />
                                  OTP Pending:{' '}
                                  <span className="font-mono">{voiceOtpMasked ?? '****'}</span>
                                </span>
                              )
                            )}
                          </div>

                          {!activePlainOtp && isVoiceOtpPending && (
                            <div className="mt-2.5 flex items-start gap-2 rounded-lg border border-amber-300 bg-white/90 px-3 py-2 text-xs text-amber-950">
                              <MessageSquare className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                              <div>
                                <span className="font-bold">
                                  4-digit Voice-OTP dispatched ({voiceOtpMasked ?? '****'}):
                                </span>{' '}
                                Open the{' '}
                                <strong>Simulated WhatsApp / IVR Inbox</strong> drawer to view
                                the 4-digit OTP for{' '}
                                <span className="font-mono font-bold">{bag.job_bag_id}</span> and
                                enter it below.
                              </div>
                            </div>
                          )}

                          <div className="mt-3 flex flex-col gap-2.5 sm:flex-row sm:items-end">
                            <label className="block flex-1 text-xs font-bold text-amber-950 sm:max-w-[220px]">
                              {t.voiceOtp.otpInputLabel}
                              {showSub && (
                                <span className="ml-1 font-normal text-amber-900/70">
                                  ({en.voiceOtp.otpInputLabel})
                                </span>
                              )}
                              <input
                                type="text"
                                inputMode="numeric"
                                maxLength={6}
                                value={otpInputs[bag.job_bag_id] || ''}
                                onChange={(e) =>
                                  setOtpInputs((prev) => ({
                                    ...prev,
                                    [bag.job_bag_id]: e.target.value,
                                  }))
                                }
                                placeholder={t.voiceOtp.otpPlaceholder}
                                className="mt-1 min-h-[52px] w-full rounded-xl border-2 border-amber-400 bg-white px-3.5 py-2.5 font-mono text-base font-extrabold tracking-widest text-slate-900"
                              />
                            </label>

                            <button
                              type="button"
                              disabled={approvingBagId === bag.job_bag_id}
                              onClick={() => handleApproveVoiceOtp(bag.job_bag_id)}
                              className="inline-flex min-h-[52px] flex-1 items-center justify-center gap-2.5 rounded-xl bg-emerald-600 px-5 py-3 text-sm font-extrabold text-white shadow-sm hover:bg-emerald-700 disabled:opacity-50 sm:flex-none"
                            >
                              <IndianRupee className="h-5 w-5 shrink-0" />
                              <span className="text-left leading-tight">
                                <span className="block">
                                  {approvingBagId === bag.job_bag_id
                                    ? t.voiceOtp.approvingButton
                                    : t.voiceOtp.approveButton}
                                </span>
                                {showSub && (
                                  <span className="block text-[10px] font-medium text-emerald-100">
                                    {approvingBagId === bag.job_bag_id
                                      ? en.voiceOtp.approvingButton
                                      : en.voiceOtp.approveButton}
                                  </span>
                                )}
                              </span>
                            </button>
                          </div>

                          {otpErrors[bag.job_bag_id] && (
                            <p className="mt-2 text-xs font-bold text-rose-700">
                              {otpErrors[bag.job_bag_id]}
                            </p>
                          )}

                          <p className="mt-2.5 text-[11px] font-medium text-amber-900">
                            {t.voiceOtp.dualPartyGuarantee}
                            {showSub && (
                              <span className="block text-[10px] text-amber-900/70">
                                {en.voiceOtp.dualPartyGuarantee}
                              </span>
                            )}
                          </p>
                        </div>
                      )}

                      {storedPayout && (
                        <div className="mt-3 rounded-xl border-2 border-emerald-400 bg-emerald-50 p-3.5 text-xs">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <div className="flex items-center gap-1.5 font-extrabold text-emerald-950">
                                <CheckCircle2 className="h-4 w-4 text-emerald-700" />
                                {t.upiReceipt.header}
                              </div>
                              {showSub && (
                                <div className="text-[10px] text-emerald-800/75">
                                  {en.upiReceipt.header}
                                </div>
                              )}
                            </div>
                            <div className="flex items-center gap-1.5">
                              <span className="rounded-full bg-emerald-700 px-2.5 py-0.5 text-[10px] font-bold text-white">
                                {t.upiReceipt.statusProcessed}
                              </span>
                              <SandboxBadge label={t.upiReceipt.testModeBadge} compact />
                            </div>
                          </div>
                          <div className="mt-2.5 grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-4">
                            <div className="rounded bg-white p-2">
                              <span className="block font-sans text-[10px] text-slate-500">
                                {t.upiReceipt.payoutId}
                              </span>
                              <strong>{resolvedPayoutId}</strong>
                            </div>
                            <div className="rounded bg-white p-2">
                              <span className="block font-sans text-[10px] text-slate-500">
                                {t.upiReceipt.utrNumber}
                              </span>
                              <strong>{resolvedUtr}</strong>
                            </div>
                            <div className="rounded bg-white p-2">
                              <span className="block font-sans text-[10px] text-slate-500">
                                {t.upiReceipt.netCredited}
                              </span>
                              <strong className="text-emerald-900">
                                ₹{formatInrDisplay(resolvedNetAmount)}
                              </strong>
                              {hasShortfallRecoverable && isZeroClampedPayout && (
                                <span className="mt-0.5 block font-sans text-[9px] font-bold text-amber-800">
                                  Clamped by retroactive TDS
                                </span>
                              )}
                            </div>
                            <div className="rounded bg-white p-2">
                              <span className="block font-sans text-[10px] text-slate-500">
                                {t.upiReceipt.paymentMode} / {t.upiReceipt.processedAt}
                              </span>
                              <strong>
                                {formatPaymentModeLabel(resolvedMode)} •{' '}
                                {formatSettlementTimestamp(resolvedTimestampIso)}
                              </strong>
                            </div>
                          </div>

                          {hasShortfallRecoverable && shortfallRecoverableNum !== null && (
                            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-[11px] text-amber-950">
                              <span className="font-semibold">
                                Retroactive TDS clamped UPI payout to ₹
                                {formatInrDisplay(resolvedNetAmount)} — remaining recoverable
                                shortfall:
                              </span>
                              <strong className="font-mono text-xs font-black text-rose-700">
                                ₹{formatInrDisplay(shortfallRecoverableNum)}
                              </strong>
                            </div>
                          )}

                          <div className="mt-2 text-[11px] font-semibold text-emerald-900">
                            {t.upiReceipt.whatsappDispatched}
                            {showSub && (
                              <span className="ml-1.5 font-normal text-emerald-800/70">
                                ({en.upiReceipt.whatsappDispatched})
                              </span>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Portable Work-History Certificate Card + Modal Launcher */}
          <section className="rounded-2xl border-2 border-amber-300 bg-white p-5 shadow-xs no-print">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-stone-200 pb-3">
              <div className="flex items-center gap-2.5">
                <Award className="h-6 w-6 shrink-0 text-amber-600" />
                <div>
                  <h3 className="text-base font-extrabold text-slate-900">
                    {t.certificate.headerTitle}
                  </h3>
                  {showSub && (
                    <p className="text-[11px] font-medium text-slate-400">
                      {en.certificate.headerTitle}
                    </p>
                  )}
                  <p className="text-xs text-slate-500">{t.certificate.headerSubtitle}</p>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setCertModalOpen(true)}
                className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-bold text-white shadow-xs hover:bg-slate-800 sm:w-auto"
              >
                <Award className="h-4 w-4 text-amber-400" />
                <span className="text-left leading-tight">
                  <span className="block">{t.certificate.openCertificateButton}</span>
                  {showSub && (
                    <span className="block text-[10px] font-normal text-slate-300">
                      {en.certificate.openCertificateButton}
                    </span>
                  )}
                </span>
              </button>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-5">
              <div className="rounded-lg bg-stone-50 p-3">
                <div className="text-slate-500">{t.certificate.artisanName}</div>
                {showSub && (
                  <div className="text-[10px] text-slate-400">{en.certificate.artisanName}</div>
                )}
                <div className="mt-0.5 font-bold text-slate-900">
                  {ledger.portable_work_history.karigar_name}
                </div>
              </div>
              <div className="rounded-lg bg-stone-50 p-3">
                <div className="text-slate-500">{t.certificate.verifiedCompletedBags}</div>
                {showSub && (
                  <div className="text-[10px] text-slate-400">
                    {en.certificate.verifiedCompletedBags}
                  </div>
                )}
                <div className="mt-0.5 font-mono font-bold text-slate-900">
                  {settledBagsCount} / {totalBagsCount}
                </div>
              </div>
              <div className="rounded-lg bg-stone-50 p-3">
                <div className="text-slate-500">{t.certificate.fineGoldOpenBalance}</div>
                {showSub && (
                  <div className="text-[10px] text-slate-400">
                    {en.certificate.fineGoldOpenBalance}
                  </div>
                )}
                <div className="mt-0.5 font-mono font-bold text-amber-800">
                  {openFineGoldBalance} {t.balances.gramsUnit}
                </div>
              </div>
              <div className="rounded-lg bg-amber-50 p-3">
                <div className="text-amber-800">{t.certificate.totalFineGoldCrafted}</div>
                {showSub && (
                  <div className="text-[10px] text-amber-700/70">
                    {en.certificate.totalFineGoldCrafted}
                  </div>
                )}
                <div className="mt-0.5 font-mono font-bold text-amber-950">
                  {totalVerifiedFineGoldCrafted} {t.balances.gramsUnit}
                </div>
              </div>
              <div className="rounded-lg bg-emerald-50 p-3">
                <div className="text-emerald-800">{t.certificate.cumulativeFyMajuri}</div>
                {showSub && (
                  <div className="text-[10px] text-emerald-700/70">
                    {en.certificate.cumulativeFyMajuri}
                  </div>
                )}
                <div className="mt-0.5 font-mono font-bold text-emerald-950">
                  ₹{ledger.portable_work_history.cumulative_fy_majuri_inr}
                </div>
              </div>
            </div>

            <div className="mt-3 rounded-lg border border-stone-200 bg-stone-50 p-3 text-xs text-slate-700">
              <div className="font-mono">{ledger.portable_work_history.summary_text}</div>
              <div className="mt-1.5 text-[11px] text-slate-500">{t.certificate.dpdpAuditNote}</div>
            </div>
          </section>

          {normalizedLedgerForModal && (
            <KarigarCertificateModal
              isOpen={certModalOpen}
              onClose={() => setCertModalOpen(false)}
              ledger={normalizedLedgerForModal}
              language={selectedLang}
              showEnglishSubtitle={showEnglishSubtitle}
              dpdpConsentHash={dpdpConsentHash}
            />
          )}
        </>
      ) : null}
    </div>
  );
};