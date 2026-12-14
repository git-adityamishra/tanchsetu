import React, { useEffect, useRef, useState } from 'react';
import {
  AlertOctagon,
  Calculator,
  Camera,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Download,
  FileCheck2,
  FileJson,
  Loader2,
  Mic,
  MicOff,
  Printer,
  Scale,
  Settings2,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Square,
  WifiOff,
  X,
} from 'lucide-react';
import {
  api,
  ApiError,
  CompareGhatResponse,
  DEMO_KARIGAR_RAMESH_ID,
  DEMO_KARIGAR_SUBHASH_ID,
  DEMO_SHOP_ID,
  downloadJsonFile,
  DpdpConsentRecord,
  DpdpNoticeResponse,
  FastForwardResponse,
  IssueJobBagResponse,
  JobBag,
  Karigar,
  parseVisionDocument,
  ReconcileReturnResponse,
  ShopProfile,
  transcribeVoiceAudio,
  VisionParseResponse,
  VoiceTranscribeResponse,
} from '../api/client';
import {
  formatCategoryLabel,
  formatEntityTypeLabel,
  formatGhatMethodLabel,
  formatPurityConventionLabel,
} from '../utils/displayMappers';
import { DootQrCode } from './DootQrCode';
import { Rule55ChallanModal } from './PrintableDocs';
import { SandboxBadge } from './SandboxBadge';

interface TabJewellerCounterProps {
  shop: ShopProfile | null;
  karigars: Karigar[];
  jobBags: JobBag[];
  offlineMode: boolean;
  onRefreshAll: () => Promise<void>;
  onQueueChanged: () => void;
  onJumpToDoot: (caseToken: string) => void;
  onNotify: (msg: string, tone?: 'success' | 'warn' | 'error') => void;
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}

interface SpeechRecognitionInstanceLike {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionInstanceLike;

const VOICE_DEMO_CHIPS = [
  {
    label: '72g 22K Plain Bangle (3% Ghat) — Ramesh',
    transcript: '72 gram 22k plain bangle 3% ghat Ramesh ko diya',
    karigarId: 'KARIGAR_RAMESH_01',
    gross: '72.000',
    touch: '91.6',
    category: 'PLAIN_BANGLES_CAST_RINGS',
  },
  {
    label: '50g 91.6 Hollow 9% Ghat Anomaly — Subhash',
    transcript: '50g 91.6 touch handcrafted hollow 9% ghat anomaly',
    karigarId: 'KARIGAR_SUBHASH_02',
    gross: '50.000',
    touch: '91.6',
    category: 'HANDCRAFTED_HOLLOW',
  },
];

const CATEGORIES = [
  { value: 'PLAIN_BANGLES_CAST_RINGS', band: '2%–4%' },
  { value: 'HANDCRAFTED_HOLLOW', band: '4%–7%' },
  { value: 'KUNDAN_POLKI_STUDDED', band: '7%–12%' },
  { value: 'FINE_FILIGREE_TEMPLE', band: '5%–9%' },
];

const DPDP_PURPOSES = [
  { value: 'PURP_BULLION_LEDGER', label: 'Bullion Job-Work Ledger' },
  { value: 'PURP_VOICE_TRANSCRIPTION', label: 'Voice Transcription (STT)' },
  { value: 'PURP_TAX_COMPLIANCE', label: 'GST & Tax Compliance' },
];

const DPDP_PURPOSE_LOCALIZED_LABELS: Record<string, Record<string, string>> = {
  hi: {
    FINE_GOLD_LEDGER: 'शुद्ध सोना बही-खाता (जॉब-वर्क लेजर)',
    PURP_BULLION_LEDGER: 'शुद्ध सोना बही-खाता (जॉब-वर्क लेजर)',
    VOICE_TRANSCRIPTION: 'आवाज़ से लिखावट (वॉइस ट्रांसक्रिप्शन)',
    PURP_VOICE_TRANSCRIPTION: 'आवाज़ से लिखावट (वॉइस ट्रांसक्रिप्शन)',
    GST_TAX_COMPLIANCE: 'जीएसटी एवं आयकर अनुपालन',
    PURP_TAX_COMPLIANCE: 'जीएसटी एवं आयकर अनुपालन',
    KARIGAR_LEDGER_AND_COMPLIANCE: 'कारीगर खाता एवं वैधानिक अनुपालन',
    BIOMETRIC_VOICE_CONSENT: 'आवाज़ आधारित सहमति सत्यापन',
    UPI_MAJURI_PAYOUT: 'यूपीआई मजदूरी भुगतान',
    BIS_HUID_VERIFICATION: 'बीआईएस एचयूआईडी सत्यापन',
  },
  bn: {
    FINE_GOLD_LEDGER: 'খাঁটি সোনার জব-ওয়ার্ক খাতা',
    PURP_BULLION_LEDGER: 'খাঁটি সোনার জব-ওয়ার্ক খাতা',
    VOICE_TRANSCRIPTION: 'ভয়েস ট্রান্সক্রিপশন (কণ্ঠস্বর লিপিবদ্ধকরণ)',
    PURP_VOICE_TRANSCRIPTION: 'ভয়েস ট্রান্সক্রিপশন (কণ্ঠস্বর লিপিবদ্ধকরণ)',
    GST_TAX_COMPLIANCE: 'জিএসটি ও কর অনুপালন',
    PURP_TAX_COMPLIANCE: 'জিএসটি ও কর অনুপালন',
    KARIGAR_LEDGER_AND_COMPLIANCE: 'কারিগর খাতা ও বিধিবদ্ধ অনুপালন',
    BIOMETRIC_VOICE_CONSENT: 'কণ্ঠস্বর ভিত্তিক সম্মতি যাচাইকরণ',
    UPI_MAJURI_PAYOUT: 'ইউপিআই মজুরি পরিশোধ',
    BIS_HUID_VERIFICATION: 'বিআইএস এইচইউআইডি যাচাইকরণ',
  },
  kn: {
    FINE_GOLD_LEDGER: 'ಶುದ್ಧ ಚಿನ್ನದ ಜಾಬ್-ವರ್ಕ್ ಖಾತೆ',
    PURP_BULLION_LEDGER: 'ಶುದ್ಧ ಚಿನ್ನದ ಜಾಬ್-ವರ್ಕ್ ಖಾತೆ',
    VOICE_TRANSCRIPTION: 'ಧ್ವನಿ ಲಿಪ್ಯಂತರ (ವಾಯ್ಸ್ ಟ್ರಾನ್ಸ್‌ಕ್ರಿಪ್ಷನ್)',
    PURP_VOICE_TRANSCRIPTION: 'ಧ್ವನಿ ಲಿಪ್ಯಂತರ (ವಾಯ್ಸ್ ಟ್ರಾನ್ಸ್‌ಕ್ರಿಪ್ಷನ್)',
    GST_TAX_COMPLIANCE: 'ಜಿಎಸ್‌ಟಿ ಮತ್ತು ತೆರಿಗೆ ಅನುಪಾಲನೆ',
    PURP_TAX_COMPLIANCE: 'ಜಿಎಸ್‌ಟಿ ಮತ್ತು ತೆರಿಗೆ ಅನುಪಾಲನೆ',
    KARIGAR_LEDGER_AND_COMPLIANCE: 'ಕಾರಿಗಾರ್ ಖಾತೆ ಮತ್ತು ಶಾಸನಬದ್ಧ ಅನುಪಾಲನೆ',
    BIOMETRIC_VOICE_CONSENT: 'ಧ್ವನಿ ಆಧಾರಿತ ಸಮ್ಮತಿ ಪರಿಶೀಲನೆ',
    UPI_MAJURI_PAYOUT: 'ಯುಪಿಐ ಮಜೂರಿ ಪಾವತಿ',
    BIS_HUID_VERIFICATION: 'ಬಿಐಎಸ್ ಎಚ್‌ಯುಐಡಿ ಪರಿಶೀಲನೆ',
  },
  te: {
    FINE_GOLD_LEDGER: 'స్వచ్ఛమైన బంగారం జాబ్-వర్క్ ఖాతా',
    PURP_BULLION_LEDGER: 'స్వచ్ఛమైన బంగారం జాబ్-వర్క్ ఖాతా',
    VOICE_TRANSCRIPTION: 'వాయిస్ ట్రాన్స్‌క్రిప్షన్ (ధ్వని లిప్యంతరీకరణ)',
    PURP_VOICE_TRANSCRIPTION: 'వాయిస్ ట్రాన్స్‌క్రిప్షన్ (ధ్వని లిప్యంతరీకరణ)',
    GST_TAX_COMPLIANCE: 'జీఎస్టీ మరియు పన్ను అనుసరణ',
    PURP_TAX_COMPLIANCE: 'జీఎస్టీ మరియు పన్ను అనుసరణ',
    KARIGAR_LEDGER_AND_COMPLIANCE: 'కారిగర్ ఖాతా మరియు చట్టబద్ధ అనుసరణ',
    BIOMETRIC_VOICE_CONSENT: 'ధ్వని ఆధారిత సమ్మతి ధృవీకరణ',
    UPI_MAJURI_PAYOUT: 'యూపీఐ మజూరీ చెల్లింపు',
    BIS_HUID_VERIFICATION: 'బీఐఎస్ హెచ్‌యూఐడీ ధృవీకరణ',
  },
  en: {
    FINE_GOLD_LEDGER: 'Fine Gold Job-Work Ledger',
    PURP_BULLION_LEDGER: 'Bullion Job-Work Ledger',
    VOICE_TRANSCRIPTION: 'Voice Transcription (STT)',
    PURP_VOICE_TRANSCRIPTION: 'Voice Transcription (STT)',
    GST_TAX_COMPLIANCE: 'GST & Tax Compliance',
    PURP_TAX_COMPLIANCE: 'GST & Tax Compliance',
    KARIGAR_LEDGER_AND_COMPLIANCE: 'Karigar Ledger & Statutory Compliance',
    BIOMETRIC_VOICE_CONSENT: 'Voice-Based Consent Verification',
    UPI_MAJURI_PAYOUT: 'UPI Majuri Payout',
    BIS_HUID_VERIFICATION: 'BIS HUID Verification',
  },
};

const LANGUAGES = [
  { code: 'hi', bcp47: 'hi-IN', label: 'Hindi (हिन्दी)' },
  { code: 'bn', bcp47: 'bn-IN', label: 'Bengali (বাংলা)' },
  { code: 'kn', bcp47: 'kn-IN', label: 'Kannada (ಕನ್ನಡ)' },
  { code: 'te', bcp47: 'te-IN', label: 'Telugu (తెలుగు)' },
  { code: 'en', bcp47: 'en-IN', label: 'English' },
];

const STATUS_BADGE_STYLE: Record<string, string> = {
  OPEN: 'bg-sky-100 text-sky-900 border-sky-300',
  PAUSED_ANOMALY: 'bg-rose-100 text-rose-900 border-rose-300',
  DOOT_VERIFIED: 'bg-violet-100 text-violet-900 border-violet-300',
  AWAITING_VOICE_OTP: 'bg-amber-100 text-amber-900 border-amber-300',
  SETTLED: 'bg-emerald-100 text-emerald-900 border-emerald-300',
};

const STATUS_DISPLAY_LABEL: Record<string, string> = {
  OPEN: 'Open',
  PAUSED_ANOMALY: 'Paused • Anomaly',
  DOOT_VERIFIED: 'Doot Verified',
  AWAITING_VOICE_OTP: 'Awaiting Voice OTP',
  SETTLED: 'Settled',
};

function isDesktopViewport(): boolean {
  return typeof window !== 'undefined' ? window.innerWidth >= 640 : true;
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

function extractCaseToken(obj: Record<string, unknown> | undefined | null): string | null {
  if (!obj) return null;
  const direct = obj.case_token || obj.doot_case_token;
  if (typeof direct === 'string' && direct.trim()) return direct.trim();
  const bag = obj.job_bag as Record<string, unknown> | undefined;
  if (bag) {
    const nested = bag.doot_case_token || bag.case_token;
    if (typeof nested === 'string' && nested.trim()) return nested.trim();
  }
  const anomaly = obj.anomaly as Record<string, unknown> | undefined;
  if (anomaly) {
    const nested = anomaly.case_token || anomaly.doot_case_token;
    if (typeof nested === 'string' && nested.trim()) return nested.trim();
  }
  return null;
}

function isRawSnakeEnum(value: string): boolean {
  return /^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$/.test(value.trim());
}

function humanizeSnakeEnum(raw: string): string {
  return raw
    .trim()
    .replace(/^PURP_/, '')
    .split('_')
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1).toLowerCase())
    .join(' ');
}

function localizeDpdpPurpose(
  rawCode: string,
  lang: string,
  backendLabels?: Record<string, string> | null
): string {
  const trimmed = rawCode.trim();
  if (!trimmed) return '';
  const fromBackend = backendLabels?.[trimmed];
  if (fromBackend && fromBackend.trim() && !isRawSnakeEnum(fromBackend)) {
    return fromBackend.trim();
  }
  const langMap = DPDP_PURPOSE_LOCALIZED_LABELS[lang] || DPDP_PURPOSE_LOCALIZED_LABELS.en;
  if (langMap[trimmed]) return langMap[trimmed];
  if (DPDP_PURPOSE_LOCALIZED_LABELS.en[trimmed]) {
    return DPDP_PURPOSE_LOCALIZED_LABELS.en[trimmed];
  }
  return isRawSnakeEnum(trimmed) ? humanizeSnakeEnum(trimmed) : trimmed;
}

function sanitizeDpdpNoticeText(
  rawText: string,
  lang: string,
  backendLabels?: Record<string, string> | null
): string {
  return rawText.replace(/\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b/g, (token) =>
    localizeDpdpPurpose(token, lang, backendLabels)
  );
}

function extractDpdpNoticePurposeLabels(
  notice: DpdpNoticeResponse,
  lang: string
): { labels: string[]; labelMap: Record<string, string> } {
  const labelMap: Record<string, string> = {};
  const labels: string[] = [];

  if (notice.purpose_labels && !Array.isArray(notice.purpose_labels)) {
    for (const [key, val] of Object.entries(notice.purpose_labels)) {
      if (typeof val === 'string' && val.trim()) {
        const cleanVal = isRawSnakeEnum(val) ? localizeDpdpPurpose(val, lang) : val.trim();
        labelMap[key] = cleanVal;
        labels.push(cleanVal);
      }
    }
  } else if (Array.isArray(notice.purpose_labels)) {
    for (const item of notice.purpose_labels) {
      if (typeof item === 'string' && item.trim()) {
        labels.push(localizeDpdpPurpose(item, lang));
      }
    }
  }

  if (labels.length === 0 && Array.isArray(notice.purposes)) {
    for (const entry of notice.purposes) {
      if (typeof entry === 'string' && entry.trim()) {
        labels.push(localizeDpdpPurpose(entry, lang, labelMap));
      } else if (entry && typeof entry === 'object') {
        const candidate = entry.label || entry.description || entry.purpose_id || '';
        if (candidate.trim()) {
          labels.push(localizeDpdpPurpose(candidate, lang, labelMap));
        }
      }
    }
  }

  return { labels: Array.from(new Set(labels)), labelMap };
}

function formatPurposeLabel(purposeId: string): string {
  return DPDP_PURPOSES.find((p) => p.value === purposeId)?.label || localizeDpdpPurpose(purposeId, 'en');
}

interface SmartAccordionProps {
  title: string;
  subtitle?: string;
  icon: React.ReactNode;
  summaryPill: string;
  summaryTone?: 'amber' | 'emerald' | 'rose' | 'slate';
  open: boolean;
  onToggle: () => void;
  className?: string;
  children: React.ReactNode;
}

const PILL_TONES: Record<NonNullable<SmartAccordionProps['summaryTone']>, string> = {
  amber: 'border-amber-300 bg-amber-50 text-amber-900',
  emerald: 'border-emerald-300 bg-emerald-50 text-emerald-900',
  rose: 'border-rose-300 bg-rose-50 text-rose-900',
  slate: 'border-stone-300 bg-stone-100 text-slate-700',
};

const SmartAccordion: React.FC<SmartAccordionProps> = ({
  title,
  subtitle,
  icon,
  summaryPill,
  summaryTone = 'amber',
  open,
  onToggle,
  className = '',
  children,
}) => (
  <section
    className={`min-w-0 rounded-2xl border border-stone-200 bg-white shadow-xs no-print ${className}`}
  >
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={open}
      className="flex min-h-[52px] w-full items-center justify-between gap-2 rounded-2xl px-4 py-3 text-left transition hover:bg-stone-50/80"
    >
      <div className="flex min-w-0 flex-1 items-center gap-2.5">
        <span className="shrink-0">{icon}</span>
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-sm font-bold text-slate-900">{title}</h2>
          {subtitle && <p className="truncate text-[11px] text-slate-500">{subtitle}</p>}
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-1.5">
        <span
          className={`max-w-[132px] truncate rounded-full border px-2 py-0.5 text-[10px] font-bold sm:max-w-none sm:px-2.5 sm:text-[11px] ${PILL_TONES[summaryTone]}`}
        >
          {summaryPill}
        </span>
        <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-stone-200 bg-stone-50 text-slate-600">
          {open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </span>
      </div>
    </button>

    {open && (
      <div className="min-w-0 border-t border-stone-100 px-4 pb-4 pt-3.5">{children}</div>
    )}
  </section>
);

export const TabJewellerCounter: React.FC<TabJewellerCounterProps> = ({
  shop,
  karigars,
  jobBags,
  offlineMode,
  onRefreshAll,
  onQueueChanged,
  onJumpToDoot,
  onNotify,
}) => {
  // Smart Mobile Accordions (<640px collapsed, >=640px expanded)
  const [dpdpOpen, setDpdpOpen] = useState<boolean>(isDesktopViewport);
  const [controlsOpen, setControlsOpen] = useState<boolean>(isDesktopViewport);
  const [ghatOpen, setGhatOpen] = useState<boolean>(isDesktopViewport);
  const [exportsOpen, setExportsOpen] = useState<boolean>(isDesktopViewport);

  // Sync accordion defaults cleanly when crossing the 640px breakpoint (e.g. responsive testing)
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia('(min-width: 640px)');
    const onChange = (ev: MediaQueryListEvent) => {
      setDpdpOpen(ev.matches);
      setControlsOpen(ev.matches);
      setGhatOpen(ev.matches);
      setExportsOpen(ev.matches);
    };
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  // 1. DPDP Rule 3 Consent State
  const [dpdpLang, setDpdpLang] = useState('hi');
  const [dpdpSubjectId, setDpdpSubjectId] = useState(DEMO_KARIGAR_RAMESH_ID);
  const [dpdpPurposeId, setDpdpPurposeId] = useState('PURP_BULLION_LEDGER');
  const [dpdpNotice, setDpdpNotice] = useState<DpdpNoticeResponse | null>(null);
  const [dpdpConsents, setDpdpConsents] = useState<DpdpConsentRecord[]>([]);
  const [dpdpLatestReceipt, setDpdpLatestReceipt] = useState<DpdpConsentRecord | null>(null);
  const [dpdpBusy, setDpdpBusy] = useState(false);

  // 2. Regional Onboarding Controls State
  const [controlsBusy, setControlsBusy] = useState(false);

  // 3. Issue Job Bag State (Voice + MediaRecorder + Vision Scale Photo)
  const [issueKarigarId, setIssueKarigarId] = useState(DEMO_KARIGAR_RAMESH_ID);
  const [issueCategory, setIssueCategory] = useState('PLAIN_BANGLES_CAST_RINGS');
  const [issueGross, setIssueGross] = useState('72.000');
  const [issueTouch, setIssueTouch] = useState('91.6');
  const [voiceTranscript, setVoiceTranscript] = useState('');
  const [voiceResult, setVoiceResult] = useState<VoiceTranscribeResponse | null>(null);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [isRecordingAudio, setIsRecordingAudio] = useState(false);

  const [scalePreset, setScalePreset] = useState<string>('');
  const [scalePhotoName, setScalePhotoName] = useState<string>('');
  const [scalePreviewUrl, setScalePreviewUrl] = useState<string | null>(null);
  const [scaleParsing, setScaleParsing] = useState(false);
  const [scaleParseResult, setScaleParseResult] = useState<VisionParseResponse | null>(null);

  const [simulateTimeout, setSimulateTimeout] = useState(false);
  const [issueBusy, setIssueBusy] = useState(false);
  const [latestIssued, setLatestIssued] = useState<IssueJobBagResponse | null>(null);

  // Rule 55 Printable Challan Modal State
  const [challanModalBag, setChallanModalBag] = useState<JobBag | null>(null);

  // Refs for cleanup of Web Speech & MediaRecorder
  const speechRef = useRef<SpeechRecognitionInstanceLike | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaChunksRef = useRef<Blob[]>([]);
  const mediaStopTimerRef = useRef<number | null>(null);

  // 4. Ghat Method A vs B Calculator State
  const [compareBagId, setCompareBagId] = useState('');
  const [compareGhatValue, setCompareGhatValue] = useState('3.0');
  const [compareResult, setCompareResult] = useState<CompareGhatResponse | null>(null);
  const [compareBusy, setCompareBusy] = useState(false);

  // 5. Return & Reconcile + Fast-Forward State
  const [expandedBagId, setExpandedBagId] = useState<string | null>(null);
  const [retGross, setRetGross] = useState('71.500');
  const [retStones, setRetStones] = useState('0.000');
  const [retLaakh, setRetLaakh] = useState('0.000');
  const [retTouch, setRetTouch] = useState('91.6');
  const [retGhat, setRetGhat] = useState('3.0');
  const [retXrfPpt, setRetXrfPpt] = useState('');
  const [retMajuri, setRetMajuri] = useState('12000.00');
  const [retCashToday, setRetCashToday] = useState('0.00');
  const [reconcileBusy, setReconcileBusy] = useState(false);
  const [reconcileOutputByBag, setReconcileOutputByBag] = useState<
    Record<string, ReconcileReturnResponse>
  >({});
  const [fastForwardByBag, setFastForwardByBag] = useState<Record<string, FastForwardResponse>>({});
  const [ffBusyBag, setFfBusyBag] = useState<string | null>(null);

  // 6. Exports & Sandbox Verifiers State
  const [panInput, setPanInput] = useState('ABCDE1234F');
  const [huidInput, setHuidInput] = useState('A1B2C3');
  const [huidMeasuredXrf, setHuidMeasuredXrf] = useState('915.0');
  const [sandboxTitle, setSandboxTitle] = useState<string | null>(null);
  const [sandboxPayload, setSandboxPayload] = useState<Record<string, unknown> | null>(null);
  const [sandboxBusy, setSandboxBusy] = useState(false);

  const counterBcp47 =
    LANGUAGES.find((l) => l.code === (shop?.default_language || 'hi'))?.bcp47 || 'hi-IN';

  useEffect(() => {
    if (!compareBagId && jobBags.length > 0) {
      setCompareBagId(jobBags[0].job_bag_id);
    }
  }, [jobBags, compareBagId]);

  useEffect(() => {
    return () => {
      speechRef.current?.stop();
      if (mediaStopTimerRef.current !== null) {
        window.clearTimeout(mediaStopTimerRef.current);
      }
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop();
      }
    };
  }, []);

  // Load DPDP consent status so accordion header pill stays accurate even when collapsed on mobile
  useEffect(() => {
    if (offlineMode) return;
    let active = true;
    api
      .listDpdpConsents(dpdpSubjectId)
      .then((list) => {
        if (!active) return;
        setDpdpConsents(list.consents);
      })
      .catch(() => {
        // Handled silently when offline
      });
    return () => {
      active = false;
    };
  }, [dpdpSubjectId, offlineMode]);

  useEffect(() => {
    if (!dpdpOpen || offlineMode) return;
    let active = true;
    api
      .getDpdpNotice(dpdpLang)
      .then((notice) => {
        if (!active) return;
        setDpdpNotice(notice);
      })
      .catch(() => {
        // Handled silently when offline
      });
    return () => {
      active = false;
    };
  }, [dpdpOpen, dpdpLang, offlineMode]);

  const handleRecordConsent = async () => {
    setDpdpBusy(true);
    try {
      const receipt = await api.recordDpdpConsent({
        subject_id: dpdpSubjectId,
        language: dpdpLang,
        purpose_id: dpdpPurposeId,
        voice_transcript: `Haan, main ${dpdpPurposeId} ke liye apni sahmati deta hoon (${dpdpLang}).`,
      });
      setDpdpLatestReceipt(receipt);
      const list = await api.listDpdpConsents(dpdpSubjectId);
      setDpdpConsents(list.consents);
      onNotify(`DPDP Voice Consent recorded (${receipt.consent_id}).`, 'success');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Consent recording failed', 'error');
    } finally {
      setDpdpBusy(false);
    }
  };

  const handleRevokeConsent = async (consentId: string) => {
    setDpdpBusy(true);
    try {
      await api.revokeDpdpConsent(consentId);
      const list = await api.listDpdpConsents(dpdpSubjectId);
      setDpdpConsents(list.consents);
      if (dpdpLatestReceipt?.consent_id === consentId) {
        setDpdpLatestReceipt(null);
      }
      onNotify(
        `Consent ${consentId} REVOKED. Future processing for this purpose is blocked (HTTP 403).`,
        'warn'
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Revocation failed', 'error');
    } finally {
      setDpdpBusy(false);
    }
  };

  const handlePatchShop = async (patch: Record<string, unknown>) => {
    if (!shop) return;
    setControlsBusy(true);
    try {
      await api.patchShopConfig(shop.shop_id, patch);
      await onRefreshAll();
      onNotify('Regional shop onboarding control updated.', 'success');
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Shop update failed', 'error');
    } finally {
      setControlsBusy(false);
    }
  };

  const applyVoiceTranscription = (res: VoiceTranscribeResponse) => {
    setVoiceResult(res);
    if (res.transcript && res.transcript.trim()) {
      setVoiceTranscript(res.transcript.trim());
    }
    const fields = res.extracted_fields;
    if (fields) {
      if (fields.gross_g && Number(fields.gross_g) > 0) {
        setIssueGross(fields.gross_g);
      }
      if (fields.touch_pct && Number(fields.touch_pct) > 0) {
        setIssueTouch(fields.touch_pct);
      }
      if (fields.category && CATEGORIES.some((c) => c.value === fields.category)) {
        setIssueCategory(fields.category);
      }
    }
    const lowerTranscript = (res.transcript || '').toLowerCase();
    if (lowerTranscript.includes('subhash')) {
      setIssueKarigarId(DEMO_KARIGAR_SUBHASH_ID);
    } else if (lowerTranscript.includes('ramesh')) {
      setIssueKarigarId(DEMO_KARIGAR_RAMESH_ID);
    }
  };

  const stopMediaRecorder = () => {
    if (mediaStopTimerRef.current !== null) {
      window.clearTimeout(mediaStopTimerRef.current);
      mediaStopTimerRef.current = null;
    }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
  };

  const startMediaRecorderFallback = async () => {
    if (
      typeof navigator === 'undefined' ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === 'undefined'
    ) {
      onNotify(
        'Microphone recording unavailable in this browser. Tap a Hinglish demo chip below.',
        'warn'
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const preferredMime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
          ? 'audio/webm'
          : '';
      const recorder = preferredMime
        ? new MediaRecorder(stream, { mimeType: preferredMime })
        : new MediaRecorder(stream);

      mediaChunksRef.current = [];
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev: BlobEvent) => {
        if (ev.data && ev.data.size > 0) {
          mediaChunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        setIsRecordingAudio(false);
        const audioBlob = new Blob(mediaChunksRef.current, {
          type: recorder.mimeType || 'audio/webm',
        });
        mediaChunksRef.current = [];

        if (audioBlob.size === 0) {
          onNotify('No audio captured. Try speaking again or tap a Hinglish chip.', 'warn');
          return;
        }

        setVoiceBusy(true);
        void readBlobAsDataUrl(audioBlob)
          .then((dataUrl) =>
            transcribeVoiceAudio({
              audio_base64: stripDataUrlPrefix(dataUrl),
              language_code: counterBcp47,
              fallback_transcript: voiceTranscript.trim() || null,
            })
          )
          .then((res) => {
            applyVoiceTranscription(res);
            onNotify(`Sarvam STT (${res.execution_mode}): "${res.transcript}"`, 'success');
          })
          .catch((err) => {
            onNotify(
              err instanceof Error
                ? `Voice transcription failed: ${err.message}`
                : 'Voice transcription failed. Use a Hinglish demo chip.',
              'warn'
            );
          })
          .finally(() => setVoiceBusy(false));
      };

      recorder.start();
      setIsRecordingAudio(true);
      onNotify('Recording audio via MediaRecorder... Tap again to stop & transcribe.', 'success');

      mediaStopTimerRef.current = window.setTimeout(() => {
        stopMediaRecorder();
      }, 8000);
    } catch {
      setIsRecordingAudio(false);
      onNotify('Mic permission denied or unavailable. Use a Hinglish demo chip.', 'warn');
    }
  };

  const handlePushToTalk = () => {
    if (isRecordingAudio) {
      stopMediaRecorder();
      return;
    }
    if (isListening) {
      speechRef.current?.stop();
      setIsListening(false);
      return;
    }

    const win = window as unknown as {
      SpeechRecognition?: SpeechRecognitionCtor;
      webkitSpeechRecognition?: SpeechRecognitionCtor;
    };
    const Ctor = win.SpeechRecognition || win.webkitSpeechRecognition;

    if (!Ctor) {
      void startMediaRecorderFallback();
      return;
    }

    const recognition = new Ctor();
    speechRef.current = recognition;
    recognition.lang = counterBcp47;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    setIsListening(true);

    recognition.onresult = (ev) => {
      const text = ev.results?.[0]?.[0]?.transcript || '';
      if (!text) return;
      setVoiceTranscript(text);
      if (offlineMode) {
        onNotify(`Captured voice transcript: "${text}"`, 'success');
        return;
      }
      setVoiceBusy(true);
      void transcribeVoiceAudio({
        fallback_transcript: text,
        language_code: counterBcp47,
      })
        .then((res) => {
          applyVoiceTranscription(res);
          onNotify(`Voice extracted (${res.execution_mode}): "${res.transcript}"`, 'success');
        })
        .catch(() => {
          onNotify(`Captured voice transcript: "${text}"`, 'success');
        })
        .finally(() => setVoiceBusy(false));
    };

    recognition.onerror = (ev) => {
      setIsListening(false);
      if (
        ev.error === 'network' ||
        ev.error === 'service-not-allowed' ||
        ev.error === 'language-not-supported'
      ) {
        void startMediaRecorderFallback();
      } else {
        onNotify(
          'Web Speech unavailable — tap "Record Audio" for MediaRecorder or use a Hinglish chip.',
          'warn'
        );
      }
    };

    recognition.onend = () => setIsListening(false);
    recognition.start();
  };

  const handleScalePresetSelect = (preset: string, gross: string, photoLabel: string) => {
    setScalePreset(preset);
    setIssueGross(gross);
    setScalePhotoName(photoLabel);
    setScalePreviewUrl(null);
    if (offlineMode) {
      setScaleParseResult(null);
      return;
    }
    setScaleParsing(true);
    void parseVisionDocument({
      doc_type: 'DIGITAL_SCALE',
      demo_preset: preset,
    })
      .then((res) => {
        setScaleParseResult(res);
        if (res.gross_g) {
          setIssueGross(res.gross_g);
        }
      })
      .catch(() => {
        setScaleParseResult(null);
      })
      .finally(() => setScaleParsing(false));
  };

  const handleScalePhotoUpload = async (ev: React.ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    ev.target.value = '';
    if (!file) return;

    setScalePhotoName(file.name);
    setScalePreset('');
    setScaleParsing(true);

    try {
      const dataUrl = await readBlobAsDataUrl(file);
      setScalePreviewUrl(dataUrl);

      if (offlineMode) {
        onNotify(`Scale photo preview loaded offline (${file.name}).`, 'warn');
        return;
      }

      const res = await parseVisionDocument({
        image_base64: stripDataUrlPrefix(dataUrl),
        doc_type: 'DIGITAL_SCALE',
      });
      setScaleParseResult(res);
      if (res.gross_g) {
        setIssueGross(res.gross_g);
      }
      onNotify(
        `Scale Vision (${res.execution_mode}): ${res.gross_g || 'unparsed'} g (confidence ${res.confidence}).`,
        'success'
      );
    } catch (err) {
      onNotify(
        err instanceof Error ? `Scale vision parse failed: ${err.message}` : 'Scale photo failed',
        'warn'
      );
    } finally {
      setScaleParsing(false);
    }
  };

  const handleIssueBag = async (e: React.FormEvent) => {
    e.preventDefault();
    setIssueBusy(true);
    try {
      const result = await api.issueJobBagWithOfflineSupport({
        shop_id: shop?.shop_id || DEMO_SHOP_ID,
        karigar_id: issueKarigarId,
        category: issueCategory,
        issued_gross_g: issueGross || null,
        issued_touch_pct: issueTouch || null,
        voice_transcript: voiceTranscript.trim() || null,
        scale_demo_preset: scalePreset || null,
        due_days: 7,
        simulate_timeout: simulateTimeout,
      });

      if (result.queued) {
        onQueueChanged();
        onNotify(
          `Offline Mode: Job bag queued locally with UUID ${result.queueEntry.payload.idempotency_key}. It will auto-replay without duplicates when online.`,
          'warn'
        );
      } else {
        setLatestIssued(result.data);
        await onRefreshAll();
        onNotify(
          `Issued ${result.data.job_bag.job_bag_id} (${result.data.job_bag.challan_number}) — Fine Gold ${result.data.job_bag.issued_fine_g} g.`,
          'success'
        );
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        onNotify(`DPDP Consent Gate Blocked (403): ${err.detail}`, 'error');
      } else {
        onNotify(err instanceof Error ? err.message : 'Failed to issue job bag', 'error');
      }
    } finally {
      setIssueBusy(false);
    }
  };

  const handleCompareGhat = async () => {
    if (!compareBagId) return;
    setCompareBusy(true);
    try {
      const res = await api.compareGhat(compareBagId, { ghat_value: compareGhatValue });
      setCompareResult(res);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Ghat comparison failed', 'error');
    } finally {
      setCompareBusy(false);
    }
  };

  const handleFastForward = async (
    bagId: string,
    daysOffset: number,
    hoursToDeadline?: number
  ) => {
    setFfBusyBag(bagId);
    try {
      const res = await api.fastForward(bagId, {
        days_offset: daysOffset,
        hours_to_deadline: hoursToDeadline ?? null,
      });
      setFastForwardByBag((prev) => ({ ...prev, [bagId]: res }));
      await onRefreshAll();
      onNotify(
        hoursToDeadline
          ? `Simulated ${hoursToDeadline}-Hr Wedding Deadline check-in on ${bagId}.`
          : `Fast-forwarded ${bagId} by +${daysOffset} days (GST Sec 143 clock).`,
        'warn'
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Fast-forward failed', 'error');
    } finally {
      setFfBusyBag(null);
    }
  };

  const handleReconcile = async (bagId: string) => {
    setReconcileBusy(true);
    try {
      const res = await api.reconcileReturn(bagId, {
        returned_gross_g: retGross,
        stone_carats: retStones,
        laakh_wax_g: retLaakh,
        returned_touch_pct: retTouch,
        claimed_ghat_value: retGhat,
        xrf_touch_ppt: retXrfPpt.trim() ? retXrfPpt.trim() : null,
        majuri_inr: retMajuri,
        cash_payment_today_inr: retCashToday,
      });
      setReconcileOutputByBag((prev) => ({ ...prev, [bagId]: res }));
      await onRefreshAll();

      const token = extractCaseToken(res);
      if (token || res.job_bag?.status === 'PAUSED_ANOMALY') {
        onNotify(
          `ANOMALY PAUSED: ${bagId} halted for JanAI Doot verification (Token: ${token || 'Generated'}).`,
          'warn'
        );
      } else {
        onNotify(`Reconciled ${bagId}. Status: ${res.job_bag?.status || res.status}`, 'success');
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : 'Reconciliation failed', 'error');
    } finally {
      setReconcileBusy(false);
    }
  };

  const openBagForReconcile = (bag: JobBag) => {
    if (expandedBagId === bag.job_bag_id) {
      setExpandedBagId(null);
      return;
    }
    setExpandedBagId(bag.job_bag_id);
    setRetGross(bag.issued_gross_g);
    setRetTouch(bag.issued_touch_pct);
    setRetStones('0.000');
    setRetLaakh('0.000');
    setRetGhat('3.0');
    setRetXrfPpt('');
    setRetMajuri('12000.00');
    setRetCashToday('0.00');
  };

  const runExportOrVerifier = async (
    title: string,
    fn: () => Promise<Record<string, unknown>>
  ) => {
    setSandboxBusy(true);
    try {
      const data = await fn();
      setSandboxTitle(title);
      setSandboxPayload(data);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : `${title} failed`, 'error');
    } finally {
      setSandboxBusy(false);
    }
  };

  const karigarNameById = (id: string) =>
    karigars.find((k) => k.karigar_id === id)?.name || id;

  const challanKarigar = challanModalBag
    ? karigars.find((k) => k.karigar_id === challanModalBag.karigar_id) || {
        karigar_id: challanModalBag.karigar_id,
        name: challanModalBag.karigar_id,
        phone: '—',
        pan: null,
        gst_registered: false,
      }
    : null;

  const challanShop = shop || {
    shop_id: DEMO_SHOP_ID,
    shop_name: 'TanchSetu Demo Jewellers',
    gstin: null,
    settlement_purity_convention: '100.0',
    entity_type: 'PROPRIETORSHIP',
  };

  // Dynamic Summary Pills for the 4 Smart Accordions
  const activeConsentsCount = dpdpConsents.filter(
    (c) => !c.revoked_at_iso && c.status !== 'REVOKED'
  ).length;
  const dpdpSummaryPill =
    activeConsentsCount > 0
      ? 'Consent Active'
      : dpdpConsents.length > 0
        ? 'Consent Revoked'
        : 'Rule 3 Ready';
  const dpdpSummaryTone: SmartAccordionProps['summaryTone'] =
    activeConsentsCount > 0 ? 'emerald' : dpdpConsents.length > 0 ? 'rose' : 'amber';

  const shopMethodShort = shop
    ? shop.ghat_method === 'METHOD_B_TOUCH_PTS'
      ? 'Method B'
      : 'Method A'
    : 'Method A';
  const shopPurityShort = shop
    ? shop.settlement_purity_convention === '999.0'
      ? '999 Fine'
      : '100%'
    : '100%';
  const controlsSummaryPill = `${shopMethodShort} • ${shopPurityShort}`;

  const compareDeltaInrRaw =
    compareResult?.comparison.delta_inr ??
    compareResult?.comparison.dispute_delta_inr ??
    compareResult?.comparison.dispute_value_inr;
  const ghatSummaryPill =
    compareDeltaInrRaw !== undefined && compareDeltaInrRaw !== null
      ? `₹${String(compareDeltaInrRaw)} Delta`
      : 'A vs B Delta';
  const ghatSummaryTone: SmartAccordionProps['summaryTone'] =
    compareDeltaInrRaw !== undefined && compareDeltaInrRaw !== null ? 'rose' : 'amber';

  const voiceActive = isListening || isRecordingAudio;
  const scaleReady = Boolean(scalePreviewUrl || scalePhotoName);

  const dpdpNoticePurposes = dpdpNotice
    ? extractDpdpNoticePurposeLabels(dpdpNotice, dpdpLang)
    : { labels: [], labelMap: {} };
  const dpdpNoticeBodyRaw = dpdpNotice
    ? String(dpdpNotice.notice_text || dpdpNotice.body || dpdpNotice.text || '')
    : '';
  const dpdpNoticeBodySanitized = dpdpNotice
    ? sanitizeDpdpNoticeText(dpdpNoticeBodyRaw, dpdpLang, dpdpNoticePurposes.labelMap)
    : '';

  return (
    <div className="min-w-0 max-w-full space-y-4 sm:space-y-5">
      {/* 1. COUNTER-FIRST MOBILE HERO: 30-Second Counter Capture Bar */}
      <section className="rounded-2xl border-2 border-amber-300 bg-gradient-to-br from-amber-50 via-white to-stone-50 p-3.5 shadow-xs sm:p-4 no-print">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-amber-600 text-white">
              <Sparkles className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <h2 className="truncate text-sm font-extrabold text-slate-900 sm:text-base">
                30-Second Counter Capture
              </h2>
              <p className="truncate text-[11px] text-slate-600">
                1-tap voice + scale photo straight into the Issue Gold form below
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            {offlineMode ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-200 px-2.5 py-0.5 text-[11px] font-bold text-amber-950">
                <WifiOff className="h-3 w-3" /> Offline Queue
              </span>
            ) : (
              <span className="rounded-full border border-amber-300 bg-white px-2.5 py-0.5 text-[11px] font-bold text-amber-900">
                {(shop?.default_language || 'hi').toUpperCase()} • {shopPurityShort}
              </span>
            )}
          </div>
        </div>

        {/* Two Large Thumb-Friendly Primary Action Buttons */}
        <div className="mt-3 grid grid-cols-2 gap-2.5">
          <button
            type="button"
            disabled={voiceBusy}
            onClick={handlePushToTalk}
            className={`flex min-h-[52px] items-center justify-center gap-2 rounded-xl px-3 py-2.5 text-left transition active:scale-[0.99] disabled:opacity-50 ${
              voiceActive
                ? 'animate-pulse bg-rose-600 text-white ring-2 ring-rose-300 shadow-sm'
                : 'bg-amber-600 text-white shadow-xs hover:bg-amber-700'
            }`}
          >
            {voiceBusy ? (
              <Loader2 className="h-5 w-5 shrink-0 animate-spin" />
            ) : voiceActive ? (
              <MicOff className="h-5 w-5 shrink-0" />
            ) : (
              <Mic className="h-5 w-5 shrink-0" />
            )}
            <div className="min-w-0 leading-tight">
              <div className="truncate text-xs font-extrabold sm:text-sm">
                {voiceBusy
                  ? 'Transcribing…'
                  : isRecordingAudio
                    ? 'Stop Rec'
                    : isListening
                      ? 'Listening…'
                      : 'Voice Speak'}
              </div>
              <div className="truncate text-[10px] opacity-90">
                {voiceActive ? 'Tap to finish' : 'Push-to-Talk'}
              </div>
            </div>
          </button>

          <label
            className={`flex min-h-[52px] cursor-pointer items-center justify-center gap-2 rounded-xl border-2 px-3 py-2.5 text-left transition active:scale-[0.99] ${
              scaleParsing
                ? 'border-amber-500 bg-amber-100 text-amber-950'
                : scaleReady
                  ? 'border-emerald-500 bg-emerald-50 text-emerald-950 shadow-xs'
                  : 'border-amber-500 bg-white text-slate-900 shadow-xs hover:bg-amber-50'
            }`}
          >
            {scaleParsing ? (
              <Loader2 className="h-5 w-5 shrink-0 animate-spin text-amber-700" />
            ) : scalePreviewUrl ? (
              <img
                src={scalePreviewUrl}
                alt="Scale preview"
                className="h-8 w-8 shrink-0 rounded-md border border-emerald-400 object-cover"
              />
            ) : (
              <Camera
                className={`h-5 w-5 shrink-0 ${
                  scaleReady ? 'text-emerald-700' : 'text-amber-600'
                }`}
              />
            )}
            <div className="min-w-0 leading-tight">
              <div className="truncate text-xs font-extrabold sm:text-sm">
                {scaleParsing
                  ? 'Reading…'
                  : scaleReady
                    ? `${issueGross} g Ready`
                    : 'Scale Photo'}
              </div>
              <div className="truncate text-[10px] text-slate-600">
                {scaleReady ? 'Tap to retake' : 'Camera Vision'}
              </div>
            </div>
            <input
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={handleScalePhotoUpload}
            />
          </label>
        </div>

        {/* Compact Live Capture Feedback Strip */}
        {(voiceTranscript || scaleReady) && (
          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-white/90 px-3 py-2 text-[11px]">
            <div className="min-w-0 flex-1 space-y-0.5">
              {voiceTranscript && (
                <div className="truncate text-slate-800">
                  <span className="font-bold text-amber-800">Voice:</span> &ldquo;{voiceTranscript}
                  &rdquo;
                </div>
              )}
              {scaleReady && (
                <div className="truncate font-mono text-emerald-800">
                  <span className="font-sans font-bold">Scale:</span> {issueGross} g •{' '}
                  {scalePhotoName}
                </div>
              )}
            </div>
            <span className="shrink-0 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-900">
              Synced to Form ↓
            </span>
          </div>
        )}
      </section>

      {/* 2. PRIMARY COUNTER WORKFLOW: Issue Job Bag + Smart Accordion Ghat Calculator */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12 lg:items-start">
        {/* Issue Job Bag Form — Always Immediately Visible */}
        <section className="min-w-0 rounded-2xl border border-stone-200 bg-white p-4 shadow-xs sm:p-5 lg:col-span-7 no-print">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2">
              <Scale className="h-5 w-5 shrink-0 text-amber-600" />
              <h2 className="truncate text-sm font-bold text-slate-900 sm:text-base">
                Issue Gold Job Bag
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                disabled={voiceBusy || isListening}
                onClick={() =>
                  isRecordingAudio ? stopMediaRecorder() : void startMediaRecorderFallback()
                }
                className={`inline-flex min-h-[36px] items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-bold disabled:opacity-50 ${
                  isRecordingAudio
                    ? 'border-rose-600 bg-rose-100 text-rose-900'
                    : 'border-amber-300 bg-amber-50 text-amber-950 hover:bg-amber-100'
                }`}
                title="Record microphone audio directly and send to Sarvam STT (/api/voice/transcribe)"
              >
                {isRecordingAudio ? (
                  <Square className="h-3 w-3 text-rose-600" />
                ) : (
                  <Mic className="h-3 w-3 text-amber-600" />
                )}
                {isRecordingAudio ? 'Stop Audio' : 'Direct Audio'}
              </button>
              {offlineMode && (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-1 text-[11px] font-bold text-amber-900">
                  <WifiOff className="h-3.5 w-3.5" /> UUID Queue
                </span>
              )}
            </div>
          </div>

          {/* Hinglish Quick Demo Chips & Live Transcript Field */}
          <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50/60 p-3">
            <div className="flex flex-wrap gap-1.5">
              {VOICE_DEMO_CHIPS.map((chip) => (
                <button
                  key={chip.label}
                  type="button"
                  onClick={() => {
                    setVoiceTranscript(chip.transcript);
                    setIssueKarigarId(chip.karigarId);
                    setIssueGross(chip.gross);
                    setIssueTouch(chip.touch);
                    setIssueCategory(chip.category);
                    setVoiceResult(null);
                  }}
                  className="inline-flex max-w-full items-center gap-1 rounded-full border border-amber-300 bg-white px-2.5 py-1.5 text-left text-[11px] font-semibold text-amber-950 hover:bg-amber-100"
                >
                  <Sparkles className="h-3 w-3 shrink-0 text-amber-600" />
                  <span className="break-words">{chip.label}</span>
                </button>
              ))}
            </div>

            <textarea
              rows={2}
              value={voiceTranscript}
              onChange={(e) => setVoiceTranscript(e.target.value)}
              placeholder='Speak above or tap a chip, e.g. "72 gram 22k plain bangle 3% ghat Ramesh ko diya"'
              className="mt-2.5 w-full rounded-lg border border-amber-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-amber-500 focus:outline-none"
            />

            {voiceResult && (
              <div className="mt-2 flex flex-wrap items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50/80 px-2.5 py-1.5 text-[11px] text-emerald-950">
                <span className="font-bold">STT Mode: {voiceResult.execution_mode}</span>
                {voiceResult.sandbox_badge && (
                  <SandboxBadge label={voiceResult.sandbox_badge} compact />
                )}
                <span className="break-words font-mono">
                  Extracted: {voiceResult.extracted_fields.gross_g}g @{' '}
                  {voiceResult.extracted_fields.touch_pct}% •{' '}
                  {formatCategoryLabel(voiceResult.extracted_fields.category)}
                </span>
              </div>
            )}
          </div>

          <form onSubmit={handleIssueBag} className="mt-3.5 space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="min-w-0 text-xs font-semibold text-slate-700">
                Select Karigar
                <select
                  value={issueKarigarId}
                  onChange={(e) => setIssueKarigarId(e.target.value)}
                  className="mt-1 min-h-[44px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  {karigars.map((k) => (
                    <option key={k.karigar_id} value={k.karigar_id}>
                      {k.name} ({k.pan ? `PAN: ${k.pan}` : 'NO PAN — Sec 397'})
                    </option>
                  ))}
                </select>
              </label>

              <label className="min-w-0 text-xs font-semibold text-slate-700">
                Jewellery Category
                <select
                  value={issueCategory}
                  onChange={(e) => setIssueCategory(e.target.value)}
                  className="mt-1 min-h-[44px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  {CATEGORIES.map((c) => (
                    <option key={c.value} value={c.value}>
                      {formatCategoryLabel(c.value)} ({c.band})
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <label className="min-w-0 text-xs font-semibold text-slate-700">
                Issued Gross (g)
                <input
                  type="text"
                  inputMode="decimal"
                  value={issueGross}
                  onChange={(e) => setIssueGross(e.target.value)}
                  className="mt-1 min-h-[44px] w-full rounded-xl border border-stone-300 px-3 py-2 font-mono text-sm text-slate-900"
                  placeholder="72.000"
                />
              </label>

              <label className="min-w-0 text-xs font-semibold text-slate-700">
                Issued Touch (%)
                <input
                  type="text"
                  inputMode="decimal"
                  value={issueTouch}
                  onChange={(e) => setIssueTouch(e.target.value)}
                  className="mt-1 min-h-[44px] w-full rounded-xl border border-stone-300 px-3 py-2 font-mono text-sm text-slate-900"
                  placeholder="91.6"
                />
              </label>

              <div className="col-span-2 min-w-0 text-xs font-semibold text-slate-700 sm:col-span-1">
                Scale Presets / Camera
                <div className="mt-1 flex gap-1.5">
                  <button
                    type="button"
                    onClick={() =>
                      handleScalePresetSelect('72g_bangle', '72.000', 'scale_72.000g_demo.jpg')
                    }
                    className={`min-h-[44px] flex-1 rounded-lg border px-2 py-2 font-mono text-xs font-bold ${
                      scalePreset === '72g_bangle'
                        ? 'border-amber-600 bg-amber-100 text-amber-950'
                        : 'border-stone-300 bg-stone-50 text-slate-700 hover:bg-stone-100'
                    }`}
                  >
                    72.000 g
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      handleScalePresetSelect('50g_hollow', '50.000', 'scale_50.000g_demo.jpg')
                    }
                    className={`min-h-[44px] flex-1 rounded-lg border px-2 py-2 font-mono text-xs font-bold ${
                      scalePreset === '50g_hollow'
                        ? 'border-amber-600 bg-amber-100 text-amber-950'
                        : 'border-stone-300 bg-stone-50 text-slate-700 hover:bg-stone-100'
                    }`}
                  >
                    50.000 g
                  </button>
                  <label
                    className="inline-flex min-h-[44px] cursor-pointer items-center justify-center rounded-lg border border-amber-400 bg-amber-50 px-3 py-2 text-amber-900 hover:bg-amber-100"
                    title="Capture or Upload Digital Scale Photo"
                  >
                    {scaleParsing ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Camera className="h-4 w-4" />
                    )}
                    <input
                      type="file"
                      accept="image/*"
                      capture="environment"
                      className="hidden"
                      onChange={handleScalePhotoUpload}
                    />
                  </label>
                </div>
                {scalePhotoName && !scalePreviewUrl && (
                  <div className="mt-1 truncate text-[10px] font-normal text-emerald-700">
                    Attached: {scalePhotoName}
                  </div>
                )}
              </div>
            </div>

            {/* Real Scale Photo Preview & Vision Parse Telemetry */}
            {(scalePreviewUrl || scaleParseResult) && (
              <div className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-200 bg-stone-50 p-3 text-xs">
                {scalePreviewUrl && (
                  <img
                    src={scalePreviewUrl}
                    alt="Digital scale reading preview"
                    className="h-16 w-16 shrink-0 rounded-lg border border-stone-300 object-cover"
                  />
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5 font-bold text-slate-900">
                    <span>Scale Vision Reading</span>
                    {scaleParseResult?.sandbox_badge && (
                      <SandboxBadge label={scaleParseResult.sandbox_badge} compact />
                    )}
                  </div>
                  <div className="truncate text-[11px] text-slate-500">{scalePhotoName}</div>
                  {scaleParsing ? (
                    <div className="mt-1 inline-flex items-center gap-1 text-[11px] text-amber-700">
                      <Loader2 className="h-3 w-3 animate-spin" /> Parsing scale image...
                    </div>
                  ) : scaleParseResult ? (
                    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 font-mono text-[11px] text-emerald-800">
                      <span>Gross: {scaleParseResult.gross_g || '—'} g</span>
                      <span>
                        Tare Zero:{' '}
                        {scaleParseResult.tare_zero_verified === null
                          ? 'N/A'
                          : scaleParseResult.tare_zero_verified
                            ? 'VERIFIED'
                            : 'CHECK'}
                      </span>
                      <span>Conf: {scaleParseResult.confidence}</span>
                      <span>Mode: {scaleParseResult.execution_mode}</span>
                    </div>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setScalePreviewUrl(null);
                    setScaleParseResult(null);
                    setScalePhotoName('');
                    setScalePreset('');
                  }}
                  className="rounded-lg border border-stone-300 bg-white p-1.5 text-slate-500 hover:bg-stone-100"
                  title="Clear scale photo"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={simulateTimeout}
                  onChange={(e) => setSimulateTimeout(e.target.checked)}
                  className="h-4 w-4 shrink-0 rounded border-stone-300 text-amber-600 focus:ring-amber-500"
                />
                <span>Simulate Upstream API Timeout (Retry x3 &rarr; IVR)</span>
              </label>

              <button
                type="submit"
                disabled={issueBusy}
                className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-amber-600 px-5 py-3 text-sm font-bold text-white shadow-sm hover:bg-amber-700 disabled:opacity-50 sm:w-auto"
              >
                <FileCheck2 className="h-4 w-4 shrink-0" />
                <span>
                  {issueBusy
                    ? 'Issuing & Running PRAMG...'
                    : 'Issue Gold & Generate Rule 55 Challan'}
                </span>
              </button>
            </div>
          </form>
        </section>

        {/* Smart Accordion 3: Method A vs Method B Ghat Dispute Calculator */}
        <SmartAccordion
          title="Method A vs Method B Ghat Dispute Calculator"
          subtitle="Authoritative FastAPI Decimal comparison — zero float math"
          icon={<Calculator className="h-5 w-5 text-amber-600" />}
          summaryPill={ghatSummaryPill}
          summaryTone={ghatSummaryTone}
          open={ghatOpen}
          onToggle={() => setGhatOpen((v) => !v)}
          className="lg:col-span-5"
        >
          <div className="space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="min-w-0 text-xs font-semibold text-slate-700">
                Select Job Bag
                <select
                  value={compareBagId}
                  onChange={(e) => setCompareBagId(e.target.value)}
                  className="mt-1 min-h-[42px] w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-xs text-slate-900"
                >
                  {jobBags.map((b) => (
                    <option key={b.job_bag_id} value={b.job_bag_id}>
                      {b.job_bag_id} ({b.issued_gross_g}g @ {b.issued_touch_pct}%)
                    </option>
                  ))}
                </select>
              </label>

              <label className="min-w-0 text-xs font-semibold text-slate-700">
                Ghat Input (% or Touch Pts)
                <input
                  type="text"
                  inputMode="decimal"
                  value={compareGhatValue}
                  onChange={(e) => setCompareGhatValue(e.target.value)}
                  className="mt-1 min-h-[42px] w-full rounded-xl border border-stone-300 px-3 py-2 font-mono text-xs text-slate-900"
                />
              </label>
            </div>

            <button
              type="button"
              disabled={compareBusy || !compareBagId}
              onClick={handleCompareGhat}
              className="min-h-[44px] w-full rounded-xl border border-amber-600 bg-amber-50 px-4 py-2.5 text-xs font-bold text-amber-950 hover:bg-amber-100 disabled:opacity-50"
            >
              {compareBusy ? 'Calculating...' : 'Run Authoritative Method A vs Method B Comparison'}
            </button>

            {compareResult && (
              <div className="space-y-2.5 rounded-xl border border-amber-300 bg-amber-50/70 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-1">
                  <span className="font-bold text-amber-950">Dispute Delta Highlight</span>
                  <span className="truncate font-mono text-[11px] text-slate-600">
                    {compareResult.job_bag_id}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div className="min-w-0 rounded-lg border border-amber-200 bg-white p-2.5">
                    <div className="text-[10px] font-semibold uppercase text-slate-500">
                      Fine Gold Delta
                    </div>
                    <div className="mt-0.5 truncate font-mono text-base font-extrabold text-rose-700 sm:text-lg">
                      {String(
                        compareResult.comparison.diff_g ??
                          compareResult.comparison.diff_fine_g ??
                          compareResult.comparison.delta_fine_g ??
                          compareResult.comparison.dispute_delta_fine_g ??
                          compareResult.comparison.fine_gold_delta_g ??
                          '—'
                      )}{' '}
                      g
                    </div>
                  </div>
                  <div className="min-w-0 rounded-lg border border-amber-200 bg-white p-2.5">
                    <div className="text-[10px] font-semibold uppercase text-slate-500">
                      INR Value Delta
                    </div>
                    <div className="mt-0.5 truncate font-mono text-base font-extrabold text-rose-700 sm:text-lg">
                      ₹
                      {String(
                        compareResult.comparison.diff_inr ??
                          compareResult.comparison.delta_inr ??
                          compareResult.comparison.dispute_delta_inr ??
                          compareResult.comparison.dispute_value_inr ??
                          '—'
                      )}
                    </div>
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-2 font-mono text-[11px] sm:grid-cols-2">
                  <div className="min-w-0 rounded-lg bg-white/80 p-2">
                    <div className="font-sans font-bold text-slate-700">
                      {formatGhatMethodLabel('METHOD_A_PCT_FINE')}
                    </div>
                    <div>
                      Allowance:{' '}
                      {String(
                        compareResult.comparison.method_a_ghat_fine_g ??
                          compareResult.comparison.method_a_fine_g ??
                          '—'
                      )}{' '}
                      g
                    </div>
                  </div>
                  <div className="min-w-0 rounded-lg bg-white/80 p-2">
                    <div className="font-sans font-bold text-slate-700">
                      {formatGhatMethodLabel('METHOD_B_TOUCH_PTS')}
                    </div>
                    <div>
                      Allowance:{' '}
                      {String(
                        compareResult.comparison.method_b_ghat_fine_g ??
                          compareResult.comparison.method_b_fine_g ??
                          '—'
                      )}{' '}
                      g
                    </div>
                  </div>
                </div>
              </div>
            )}

            <div className="rounded-xl border border-stone-200 bg-stone-50 p-3 text-[11px] text-slate-600">
              Tip: Compare <code className="font-mono font-bold">BAG_DEMO_BANGLE_01</code> (72.000 g
              at 91.6% touch, 3.0 ghat) to demonstrate the exact Method A vs Method B dispute gap.
            </div>
          </div>
        </SmartAccordion>
      </div>

      {/* Generated Rule 55 Triplicate Delivery Challan Summary Card */}
      {latestIssued && (
        <section className="min-w-0 rounded-2xl border-2 border-amber-400 bg-white p-4 shadow-sm sm:p-5 no-print">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-amber-200 pb-3">
            <div className="min-w-0">
              <div className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-900">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                GST Section 143 / Rule 55 Triplicate Delivery Challan
              </div>
              <h3 className="mt-1 break-words text-base font-extrabold text-slate-900 sm:text-lg">
                Challan #{latestIssued.job_bag.challan_number} — {latestIssued.job_bag.job_bag_id}
              </h3>
              <p className="break-words text-xs text-slate-600">
                Principal: {shop?.shop_name} ({shop?.gstin}) • Job-Worker:{' '}
                {karigarNameById(latestIssued.job_bag.karigar_id)} •{' '}
                {formatCategoryLabel(latestIssued.job_bag.category)} • HSN 7108 / 7113 • Nil Tax Movement
              </p>
            </div>
            <button
              type="button"
              onClick={() => setChallanModalBag(latestIssued.job_bag)}
              className="inline-flex min-h-[42px] items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white hover:bg-slate-800"
            >
              <Printer className="h-4 w-4" /> Print Rule 55 Challan
            </button>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-4">
            <div className="min-w-0 rounded-lg bg-stone-50 p-2.5">
              <div className="text-slate-500">Issued Gross</div>
              <div className="font-mono text-sm font-bold text-slate-900">
                {latestIssued.job_bag.issued_gross_g} g
              </div>
            </div>
            <div className="min-w-0 rounded-lg bg-stone-50 p-2.5">
              <div className="text-slate-500">Touch / Purity</div>
              <div className="font-mono text-sm font-bold text-slate-900">
                {latestIssued.job_bag.issued_touch_pct}%
              </div>
            </div>
            <div className="min-w-0 rounded-lg bg-amber-50 p-2.5">
              <div className="text-amber-800">Authoritative Fine Gold</div>
              <div className="font-mono text-sm font-bold text-amber-950">
                {latestIssued.job_bag.issued_fine_g} g
              </div>
            </div>
            <div className="min-w-0 rounded-lg bg-stone-50 p-2.5">
              <div className="text-slate-500">Idempotency Key</div>
              <div className="truncate font-mono text-[11px] font-semibold text-slate-700">
                {latestIssued.job_bag.idempotency_key}
              </div>
            </div>
          </div>
        </section>
      )}

      {/* 3. ACTIVE JOB BAGS — Immediately Visible on Mobile & Desktop */}
      <section className="min-w-0 rounded-2xl border border-stone-200 bg-white p-4 shadow-xs sm:p-5 no-print">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-sm font-bold text-slate-900 sm:text-base">
              Active Job Bags, Return Reconciliation &amp; GST Sec 143 Clock ({jobBags.length})
            </h2>
            <p className="text-xs text-slate-500">
              Fast-forward Day 300/330/366 alerts or reconcile returns with XRF drop &amp; ITA 2025
              crossing-trap detection
            </p>
          </div>
        </div>

        <div className="mt-4 space-y-4">
          {jobBags.map((bag) => {
            const isExpanded = expandedBagId === bag.job_bag_id;
            const reconcileOut = reconcileOutputByBag[bag.job_bag_id];
            const ffOut = fastForwardByBag[bag.job_bag_id];
            const caseToken =
              extractCaseToken(reconcileOut) ||
              (typeof bag.doot_case_token === 'string' && bag.doot_case_token.trim()
                ? bag.doot_case_token.trim()
                : null) ||
              (typeof bag.case_token === 'string' && bag.case_token.trim()
                ? bag.case_token.trim()
                : null);
            const isPausedAnomaly =
              bag.status === 'PAUSED_ANOMALY' ||
              reconcileOut?.job_bag?.status === 'PAUSED_ANOMALY';
            const statusClass =
              STATUS_BADGE_STYLE[bag.status] || 'bg-stone-100 text-slate-800 border-stone-300';
            const statusLabel = STATUS_DISPLAY_LABEL[bag.status] || bag.status;

            return (
              <div
                key={bag.job_bag_id}
                className="min-w-0 rounded-xl border border-stone-200 bg-stone-50/60 p-3.5 sm:p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="break-all font-mono text-sm font-extrabold text-slate-900">
                        {bag.job_bag_id}
                      </span>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${statusClass}`}
                      >
                        {statusLabel}
                      </span>
                      {bag.challan_number && (
                        <span className="font-mono text-xs text-slate-500">
                          {bag.challan_number}
                        </span>
                      )}
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
                      <span>
                        Karigar:{' '}
                        <strong className="text-slate-900">
                          {karigarNameById(bag.karigar_id)}
                        </strong>
                      </span>
                      <span>
                        Issued:{' '}
                        <strong className="font-mono text-slate-900">
                          {bag.issued_gross_g} g @ {bag.issued_touch_pct}%
                        </strong>
                      </span>
                      <span>
                        Fine Gold:{' '}
                        <strong className="font-mono text-amber-800">
                          {bag.issued_fine_g} g
                        </strong>
                      </span>
                      <span>Category: {formatCategoryLabel(bag.category)}</span>
                    </div>
                  </div>

                  <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
                    <button
                      type="button"
                      onClick={() => setChallanModalBag(bag)}
                      className="inline-flex min-h-[40px] flex-1 items-center justify-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-bold text-slate-800 hover:bg-stone-100 sm:flex-none"
                    >
                      <Printer className="h-3.5 w-3.5 shrink-0 text-amber-700" />
                      <span>Rule 55 Challan</span>
                    </button>

                    {isPausedAnomaly && caseToken && (
                      <button
                        type="button"
                        onClick={() => onJumpToDoot(caseToken)}
                        className="inline-flex min-h-[40px] flex-1 items-center justify-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-rose-700 sm:flex-none"
                      >
                        <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                        <span>Doot ({caseToken})</span>
                      </button>
                    )}

                    {bag.status !== 'SETTLED' && (
                      <button
                        type="button"
                        onClick={() => openBagForReconcile(bag)}
                        className="min-h-[40px] flex-1 rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-slate-800 sm:flex-none"
                      >
                        {isExpanded ? 'Close Reconcile' : 'Return & Reconcile'}
                      </button>
                    )}
                  </div>
                </div>

                {/* Doot QR Code Card whenever bag enters PAUSED_ANOMALY */}
                {isPausedAnomaly && caseToken && (
                  <DootQrCode
                    caseToken={caseToken}
                    jobBagId={bag.job_bag_id}
                    karigarName={karigarNameById(bag.karigar_id)}
                    shopName={shop?.shop_name}
                    onSimulateScan={(payload) => onJumpToDoot(payload.case_token)}
                    className="mt-3"
                  />
                )}

                {isPausedAnomaly && !caseToken && (
                  <div className="mt-3 flex items-start gap-2.5 rounded-xl border-2 border-rose-400 bg-rose-50 p-3 text-xs">
                    <AlertOctagon className="mt-0.5 h-5 w-5 shrink-0 text-rose-700" />
                    <div className="min-w-0">
                      <div className="font-extrabold text-rose-950">
                        Paused Anomaly — Escalated to JanAI Café / Doot Neutral Verification
                      </div>
                      <div className="mt-0.5 text-rose-900">
                        Refresh or check the Doot Console for the assigned 6-digit case token.
                      </div>
                    </div>
                  </div>
                )}

                {/* Fast-Forward Clock Buttons (OPEN bags only) */}
                {bag.status === 'OPEN' && (
                  <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-stone-200/80 pt-3">
                    <span className="mr-1 inline-flex items-center gap-1 text-[11px] font-bold text-slate-600">
                      <Clock className="h-3.5 w-3.5 text-amber-600" />
                      Fast-Forward:
                    </span>
                    {[
                      { label: '+300d', days: 300 },
                      { label: '+330d', days: 330 },
                      { label: '+366d (Deemed Supply)', days: 366 },
                    ].map((btn) => (
                      <button
                        key={btn.label}
                        type="button"
                        disabled={ffBusyBag === bag.job_bag_id}
                        onClick={() => handleFastForward(bag.job_bag_id, btn.days)}
                        className="min-h-[34px] rounded-lg border border-amber-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-amber-950 hover:bg-amber-50 disabled:opacity-50"
                      >
                        {btn.label}
                      </button>
                    ))}
                    <button
                      type="button"
                      disabled={ffBusyBag === bag.job_bag_id}
                      onClick={() => handleFastForward(bag.job_bag_id, 5, 72)}
                      className="min-h-[34px] rounded-lg border border-violet-300 bg-violet-50 px-2.5 py-1 text-[11px] font-semibold text-violet-900 hover:bg-violet-100 disabled:opacity-50"
                    >
                      72-Hr Wedding
                    </button>
                  </div>
                )}

                {/* Fast-Forward Live Output */}
                {ffOut && (
                  <div className="mt-3 min-w-0 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs">
                    <div className="font-bold text-amber-950">
                      GST Section 143 / Wedding Check-In Simulation Result
                    </div>
                    <div className="mt-1.5 max-w-full overflow-x-auto rounded-lg bg-white">
                      <pre className="max-h-44 p-2 font-mono text-[11px] text-slate-800">
                        {JSON.stringify(ffOut, null, 2)}
                      </pre>
                    </div>
                  </div>
                )}

                {/* Return & Reconcile Form */}
                {isExpanded && (
                  <div className="mt-3 min-w-0 space-y-3 rounded-xl border border-stone-300 bg-white p-3.5 sm:p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                        Return &amp; Reconcile Bag {bag.job_bag_id}
                      </h4>
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            setRetGross('71.500');
                            setRetStones('0.000');
                            setRetLaakh('0.000');
                            setRetTouch('91.6');
                            setRetGhat('3.0');
                            setRetXrfPpt('909.0');
                            setRetMajuri('12000.00');
                            setRetCashToday('0.00');
                          }}
                          className="rounded-lg border border-rose-300 bg-rose-50 px-2.5 py-1.5 text-left text-[11px] font-bold text-rose-900 hover:bg-rose-100"
                        >
                          Preset: XRF Drop Anomaly (Pause &rarr; Doot)
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setRetGross('71.200');
                            setRetStones('0.000');
                            setRetLaakh('0.000');
                            setRetTouch('91.6');
                            setRetGhat('3.0');
                            setRetXrfPpt('915.0');
                            setRetMajuri('25000.00');
                            setRetCashToday('12000.00');
                          }}
                          className="rounded-lg border border-amber-400 bg-amber-100 px-2.5 py-1.5 text-left text-[11px] font-bold text-amber-950 hover:bg-amber-200"
                        >
                          Preset: ₹25k Bill on Ramesh (ITA 2025 Crossing Trap)
                        </button>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                      <label className="min-w-0 text-[11px] font-semibold text-slate-700">
                        Returned Gross (g)
                        <input
                          type="text"
                          inputMode="decimal"
                          value={retGross}
                          onChange={(e) => setRetGross(e.target.value)}
                          className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 px-2.5 py-1.5 font-mono text-xs"
                        />
                      </label>
                      <label className="min-w-0 text-[11px] font-semibold text-slate-700">
                        Stones (ct)
                        <input
                          type="text"
                          inputMode="decimal"
                          value={retStones}
                          onChange={(e) => setRetStones(e.target.value)}
                          className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 px-2.5 py-1.5 font-mono text-xs"
                        />
                      </label>
                      <label className="min-w-0 text-[11px] font-semibold text-slate-700">
                        Laakh / Wax (g)
                        <input
                          type="text"
                          inputMode="decimal"
                          value={retLaakh}
                          onChange={(e) => setRetLaakh(e.target.value)}
                          className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 px-2.5 py-1.5 font-mono text-xs"
                        />
                      </label>
                      <label className="min-w-0 text-[11px] font-semibold text-slate-700">
                        Returned Touch (%)
                        <input
                          type="text"
                          inputMode="decimal"
                          value={retTouch}
                          onChange={(e) => setRetTouch(e.target.value)}
                          className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 px-2.5 py-1.5 font-mono text-xs"
                        />
                      </label>
                      <label className="min-w-0 text-[11px] font-semibold text-slate-700">
                        Claimed Ghat (%)
                        <input
                          type="text"
                          inputMode="decimal"
                          value={retGhat}
                          onChange={(e) => setRetGhat(e.target.value)}
                          className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 px-2.5 py-1.5 font-mono text-xs"
                        />
                      </label>
                      <label className="min-w-0 text-[11px] font-semibold text-slate-700">
                        Optional XRF (ppt)
                        <input
                          type="text"
                          inputMode="decimal"
                          value={retXrfPpt}
                          onChange={(e) => setRetXrfPpt(e.target.value)}
                          placeholder="e.g. 909.0"
                          className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 px-2.5 py-1.5 font-mono text-xs"
                        />
                      </label>
                      <label className="min-w-0 text-[11px] font-semibold text-slate-700">
                        Majuri Bill (₹)
                        <input
                          type="text"
                          inputMode="decimal"
                          value={retMajuri}
                          onChange={(e) => setRetMajuri(e.target.value)}
                          className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 px-2.5 py-1.5 font-mono text-xs"
                        />
                      </label>
                      <label className="min-w-0 text-[11px] font-semibold text-slate-700">
                        Cash Today (₹)
                        <input
                          type="text"
                          inputMode="decimal"
                          value={retCashToday}
                          onChange={(e) => setRetCashToday(e.target.value)}
                          className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 px-2.5 py-1.5 font-mono text-xs"
                        />
                      </label>
                    </div>

                    <button
                      type="button"
                      disabled={reconcileBusy}
                      onClick={() => handleReconcile(bag.job_bag_id)}
                      className="min-h-[44px] w-full rounded-xl bg-amber-600 px-4 py-2.5 text-xs font-bold text-white hover:bg-amber-700 disabled:opacity-50 sm:w-auto"
                    >
                      {reconcileBusy
                        ? 'Reconciling via PRAMG Rules Engine...'
                        : 'Submit Return & Run Deterministic Reconciliation'}
                    </button>
                  </div>
                )}

                {/* Reconcile Outcome Banner (ITA 2025 Crossing Trap / Payload Inspector) */}
                {reconcileOut && (
                  <div className="mt-3 min-w-0 space-y-2.5">
                    {reconcileOut.tds && (
                      <div
                        className={`rounded-xl border p-3.5 text-xs ${
                          reconcileOut.tds.retroactive_crossing_trap
                            ? 'border-amber-500 bg-amber-50'
                            : 'border-emerald-200 bg-emerald-50/70'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-extrabold text-slate-900">
                            Income-tax Act, 2025 TDS Computation (Section 393(1) Table Sl. No. 6(i))
                          </span>
                          {Boolean(reconcileOut.tds.retroactive_crossing_trap) && (
                            <span className="rounded-full bg-rose-600 px-2.5 py-0.5 text-[11px] font-bold text-white">
                              RETROACTIVE CROSSING TRAP ALERT
                            </span>
                          )}
                        </div>
                        <div className="mt-2 grid grid-cols-2 gap-2 font-mono sm:grid-cols-4">
                          <div className="min-w-0 rounded bg-white p-2">
                            <div className="font-sans text-[10px] text-slate-500">
                              TDS Code / Rate
                            </div>
                            <div className="truncate font-bold text-slate-900">
                              {String(reconcileOut.tds.tds_code)} (
                              {String(reconcileOut.tds.tds_rate_pct)}%)
                            </div>
                          </div>
                          <div className="min-w-0 rounded bg-white p-2">
                            <div className="font-sans text-[10px] text-slate-500">TDS Base</div>
                            <div className="truncate font-bold text-slate-900">
                              ₹{String(reconcileOut.tds.tds_base_inr)}
                            </div>
                          </div>
                          <div className="min-w-0 rounded bg-white p-2">
                            <div className="font-sans text-[10px] text-slate-500">
                              TDS Deducted
                            </div>
                            <div className="truncate font-bold text-rose-700">
                              ₹{String(reconcileOut.tds.tds_amount_inr)}
                            </div>
                          </div>
                          <div className="min-w-0 rounded bg-white p-2">
                            <div className="font-sans text-[10px] text-slate-500">Net Payable</div>
                            <div className="truncate font-bold text-emerald-800">
                              ₹{String(reconcileOut.tds.net_cash_payable_inr)}
                            </div>
                          </div>
                        </div>
                        {reconcileOut.voice_otp && (
                          <div className="mt-2 text-[11px] font-semibold text-amber-950">
                            Dual-Party Voice-OTP Generated for Tab 2 Karigar Approval:{' '}
                            <code className="rounded bg-amber-200 px-1.5 py-0.5 font-mono font-bold">
                              {reconcileOut.voice_otp}
                            </code>
                          </div>
                        )}
                      </div>
                    )}

                    <details className="min-w-0 rounded-lg border border-stone-200 bg-white p-2.5 text-xs">
                      <summary className="cursor-pointer font-semibold text-slate-700">
                        Inspect Full Reconciliation Payload (Decimal Precision)
                      </summary>
                      <div className="mt-2 max-w-full overflow-x-auto">
                        <pre className="max-h-56 font-mono text-[11px] text-slate-700">
                          {JSON.stringify(reconcileOut, null, 2)}
                        </pre>
                      </div>
                    </details>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* 4. SMART ACCORDIONS 1 & 2: DPDP Rule 3 Consent + 5 Regional Shop Onboarding Controls */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 lg:items-start">
        {/* Smart Accordion 1: DPDP Rule 3 Vernacular Consent */}
        <SmartAccordion
          title="DPDP Rule 3 Vernacular Consent"
          subtitle="SHA-256 voice receipt & 1-tap revocation gate"
          icon={<ShieldCheck className="h-5 w-5 text-amber-600" />}
          summaryPill={dpdpSummaryPill}
          summaryTone={dpdpSummaryTone}
          open={dpdpOpen}
          onToggle={() => setDpdpOpen((v) => !v)}
        >
          <div className="space-y-3">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <label className="min-w-0 text-xs font-semibold text-slate-700">
                Karigar Subject
                <select
                  value={dpdpSubjectId}
                  onChange={(e) => setDpdpSubjectId(e.target.value)}
                  className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 bg-white px-2.5 py-2 text-xs text-slate-900"
                >
                  {karigars.map((k) => (
                    <option key={k.karigar_id} value={k.karigar_id}>
                      {k.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="min-w-0 text-xs font-semibold text-slate-700">
                Notice Language
                <select
                  value={dpdpLang}
                  onChange={(e) => setDpdpLang(e.target.value)}
                  className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 bg-white px-2.5 py-2 text-xs text-slate-900"
                >
                  {LANGUAGES.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="min-w-0 text-xs font-semibold text-slate-700">
                Purpose
                <select
                  value={dpdpPurposeId}
                  onChange={(e) => setDpdpPurposeId(e.target.value)}
                  className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 bg-white px-2.5 py-2 text-xs text-slate-900"
                >
                  {DPDP_PURPOSES.map((p) => (
                    <option key={p.value} value={p.value}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {dpdpNotice && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs leading-relaxed text-slate-800">
                <div className="font-bold text-amber-950">
                  {sanitizeDpdpNoticeText(
                    String(dpdpNotice.title || 'DPDP Rules 2025 — Rule 3 Notice'),
                    dpdpLang,
                    dpdpNoticePurposes.labelMap
                  )}
                </div>
                {dpdpNoticeBodySanitized && (
                  <p className="mt-1 break-words">{dpdpNoticeBodySanitized}</p>
                )}
                {dpdpNoticePurposes.labels.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {dpdpNoticePurposes.labels.map((label) => (
                      <span
                        key={label}
                        className="rounded-full border border-amber-300 bg-white px-2.5 py-0.5 text-[11px] font-semibold text-amber-950"
                      >
                        {label}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}

            <button
              type="button"
              disabled={dpdpBusy}
              onClick={handleRecordConsent}
              className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-amber-600 px-4 py-2.5 text-xs font-bold text-white shadow-xs hover:bg-amber-700 disabled:opacity-50"
            >
              <Mic className="h-4 w-4 shrink-0" />
              <span>{dpdpBusy ? 'Recording...' : 'Record Affirmative Voice Consent'}</span>
            </button>

            {dpdpLatestReceipt && (
              <div className="min-w-0 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="break-all font-bold text-emerald-900">
                    Voice Consent Receipt: {dpdpLatestReceipt.consent_id}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleRevokeConsent(dpdpLatestReceipt.consent_id)}
                    className="shrink-0 rounded-lg bg-rose-600 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-rose-700"
                  >
                    1-Tap Revoke
                  </button>
                </div>
                <div className="mt-1.5 space-y-0.5 font-mono text-[11px] text-emerald-950">
                  <div>Purpose: {formatPurposeLabel(dpdpLatestReceipt.purpose_id)}</div>
                  <div className="break-all">
                    SHA-256:{' '}
                    {String(
                      dpdpLatestReceipt.voice_hash_sha256 ||
                        dpdpLatestReceipt.audio_or_transcript_sha256 ||
                        dpdpLatestReceipt.voice_sha256 ||
                        'Recorded'
                    )}
                  </div>
                  <div>Timestamp: {dpdpLatestReceipt.granted_at_iso}</div>
                </div>
              </div>
            )}

            {dpdpConsents.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Consent Ledger ({dpdpConsents.length})
                </div>
                <div className="max-h-40 space-y-1.5 overflow-y-auto pr-1">
                  {dpdpConsents.map((c) => {
                    const isRevoked = Boolean(c.revoked_at_iso) || c.status === 'REVOKED';
                    return (
                      <div
                        key={c.consent_id}
                        className="flex items-center justify-between gap-2 rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1.5 text-xs"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-semibold text-slate-800">
                            {formatPurposeLabel(c.purpose_id)} ({c.language.toUpperCase()})
                          </div>
                          <div className="truncate font-mono text-[10px] text-slate-500">
                            {c.consent_id} • {isRevoked ? 'Revoked' : 'Active'}
                          </div>
                        </div>
                        {!isRevoked ? (
                          <button
                            type="button"
                            disabled={dpdpBusy}
                            onClick={() => handleRevokeConsent(c.consent_id)}
                            className="shrink-0 rounded-md bg-rose-600 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-rose-700"
                          >
                            1-Tap Revoke
                          </button>
                        ) : (
                          <span className="shrink-0 rounded bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-rose-800">
                            REVOKED
                          </span>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </SmartAccordion>

        {/* Smart Accordion 2: 5 Regional Shop Onboarding Controls */}
        <SmartAccordion
          title="5 Regional Shop Onboarding Controls"
          subtitle={
            shop
              ? `${shop.shop_name} • ${formatEntityTypeLabel(shop.entity_type)}`
              : 'Loading shop profile...'
          }
          icon={<Settings2 className="h-5 w-5 text-amber-600" />}
          summaryPill={controlsSummaryPill}
          summaryTone="amber"
          open={controlsOpen}
          onToggle={() => setControlsOpen((v) => !v)}
        >
          {shop ? (
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap gap-1.5 text-[11px]">
                <span className="rounded-full bg-amber-50 px-2.5 py-0.5 font-semibold text-amber-900">
                  Purity: {formatPurityConventionLabel(shop.settlement_purity_convention)}
                </span>
                <span className="rounded-full bg-amber-50 px-2.5 py-0.5 font-semibold text-amber-900">
                  Ghat: {formatGhatMethodLabel(shop.ghat_method)}
                </span>
                <span className="rounded-full bg-stone-100 px-2.5 py-0.5 font-semibold text-slate-700">
                  Entity: {formatEntityTypeLabel(shop.entity_type)}
                </span>
                <span className="rounded-full bg-stone-100 px-2.5 py-0.5 font-semibold text-slate-700">
                  Lang: {shop.default_language.toUpperCase()}
                </span>
                <span className="rounded-full bg-stone-100 px-2.5 py-0.5 font-semibold text-slate-700">
                  BIS Mandatory: {shop.bis_hallmarking_district_mandatory ? 'Yes' : 'No'}
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <div className="mb-1 font-semibold text-slate-700">1. Purity Convention</div>
                  <div className="grid grid-cols-2 gap-1.5">
                    {(['100.0', '999.0'] as const).map((conv) => (
                      <button
                        key={conv}
                        type="button"
                        disabled={controlsBusy}
                        onClick={() => handlePatchShop({ settlement_purity_convention: conv })}
                        className={`min-h-[40px] rounded-lg border px-2 py-2 text-[11px] font-bold ${
                          shop.settlement_purity_convention === conv
                            ? 'border-amber-600 bg-amber-600 text-white'
                            : 'border-stone-300 bg-white text-slate-700 hover:bg-stone-50'
                        }`}
                      >
                        {formatPurityConventionLabel(conv)}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="mb-1 font-semibold text-slate-700">2. Ghat Method</div>
                  <div className="grid grid-cols-2 gap-1.5">
                    {(['METHOD_A_PCT_FINE', 'METHOD_B_TOUCH_PTS'] as const).map((methodId) => (
                      <button
                        key={methodId}
                        type="button"
                        disabled={controlsBusy}
                        onClick={() => handlePatchShop({ ghat_method: methodId })}
                        className={`min-h-[40px] rounded-lg border px-2 py-2 text-[11px] font-bold ${
                          shop.ghat_method === methodId
                            ? 'border-amber-600 bg-amber-600 text-white'
                            : 'border-stone-300 bg-white text-slate-700 hover:bg-stone-50'
                        }`}
                      >
                        {formatGhatMethodLabel(methodId)}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="font-semibold text-slate-700">
                    3. Default Counter Language
                    <select
                      value={shop.default_language}
                      disabled={controlsBusy}
                      onChange={(e) => handlePatchShop({ default_language: e.target.value })}
                      className="mt-1 min-h-[40px] w-full rounded-lg border border-stone-300 bg-white px-2.5 py-2 text-xs text-slate-900"
                    >
                      {LANGUAGES.map((l) => (
                        <option key={l.code} value={l.code}>
                          {l.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>

                <div className="flex flex-col justify-between">
                  <span className="font-semibold text-slate-700">
                    4. BIS Mandatory District Toggle
                  </span>
                  <button
                    type="button"
                    disabled={controlsBusy}
                    onClick={() =>
                      handlePatchShop({
                        bis_hallmarking_district_mandatory:
                          !shop.bis_hallmarking_district_mandatory,
                      })
                    }
                    className={`mt-1 min-h-[40px] rounded-lg border px-3 py-2 font-bold ${
                      shop.bis_hallmarking_district_mandatory
                        ? 'border-emerald-600 bg-emerald-600 text-white'
                        : 'border-stone-300 bg-stone-100 text-slate-700'
                    }`}
                  >
                    {shop.bis_hallmarking_district_mandatory
                      ? 'Mandatory District: ON'
                      : 'Mandatory District: OFF'}
                  </button>
                </div>
              </div>

              <div className="min-w-0 rounded-lg border border-stone-200 bg-stone-50 p-2.5">
                <div className="font-semibold text-slate-700">
                  5. Custom Ghat Band Override (Active)
                </div>
                <div className="mt-1 max-w-full overflow-x-auto">
                  <pre className="font-mono text-[11px] text-slate-600">
                    {shop.custom_ghat_bands_json
                      ? typeof shop.custom_ghat_bands_json === 'string'
                        ? shop.custom_ghat_bands_json
                        : JSON.stringify(shop.custom_ghat_bands_json)
                      : 'Default statutory/regional bands active (Plain Bangles 2–4%, Hollow 4–7%, Kundan 7–12%)'}
                  </pre>
                </div>
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-500">Loading regional shop configuration...</p>
          )}
        </SmartAccordion>
      </div>

      {/* 5. SMART ACCORDION 4: Compliance Exports & Disclosed DPI Sandbox Verifiers */}
      <SmartAccordion
        title="Compliance Exports & Disclosed DPI Sandbox Verifiers"
        subtitle="TRACES Form 140 • GST ITC-04 • API Setu PAN • BIS HUID"
        icon={<FileJson className="h-5 w-5 text-amber-600" />}
        summaryPill="4 Sandbox Tools"
        summaryTone="slate"
        open={exportsOpen}
        onToggle={() => setExportsOpen((v) => !v)}
      >
        <div className="mb-3 flex justify-end">
          <SandboxBadge label="[SANDBOX MOCK]" />
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
          <button
            type="button"
            disabled={sandboxBusy}
            onClick={() =>
              runExportOrVerifier('TRACES Form No. 140 & Form 131 (ITA 2025)', () =>
                api.exportForm140(shop?.shop_id || DEMO_SHOP_ID)
              )
            }
            className="flex min-h-[64px] flex-col items-start justify-between rounded-xl border border-amber-300 bg-amber-50/70 p-3.5 text-left hover:bg-amber-100"
          >
            <span className="text-xs font-extrabold text-amber-950">Export Form No. 140</span>
            <span className="mt-1 text-[11px] text-slate-600">
              ITA 2025 Sec 393(1) quarterly TDS + Form 131
            </span>
          </button>

          <button
            type="button"
            disabled={sandboxBusy}
            onClick={() =>
              runExportOrVerifier('Form GST ITC-04 (Table 4 & Table 5A)', () =>
                api.exportItc04(shop?.shop_id || DEMO_SHOP_ID)
              )
            }
            className="flex min-h-[64px] flex-col items-start justify-between rounded-xl border border-amber-300 bg-amber-50/70 p-3.5 text-left hover:bg-amber-100"
          >
            <span className="text-xs font-extrabold text-amber-950">Export Form GST ITC-04</span>
            <span className="mt-1 text-[11px] text-slate-600">
              CGST Sec 143 &amp; Rule 55 challan ledger JSON
            </span>
          </button>

          <div className="min-w-0 rounded-xl border border-stone-200 bg-stone-50 p-3">
            <div className="text-xs font-bold text-slate-900">Verify PAN (API Setu)</div>
            <div className="mt-1.5 flex gap-1.5">
              <input
                type="text"
                value={panInput}
                onChange={(e) => setPanInput(e.target.value.toUpperCase())}
                maxLength={10}
                className="min-h-[38px] min-w-0 flex-1 rounded-lg border border-stone-300 bg-white px-2 py-1.5 font-mono text-xs"
                placeholder="ABCDE1234F"
              />
              <button
                type="button"
                disabled={sandboxBusy}
                onClick={() =>
                  runExportOrVerifier('API Setu PAN Verification', async () =>
                    (await api.verifyPanSandbox(panInput)) as unknown as Record<string, unknown>
                  )
                }
                className="min-h-[38px] shrink-0 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800"
              >
                Verify
              </button>
            </div>
          </div>

          <div className="min-w-0 rounded-xl border border-stone-200 bg-stone-50 p-3">
            <div className="text-xs font-bold text-slate-900">Verify BIS HUID (Manakonline)</div>
            <div className="mt-1.5 flex gap-1.5">
              <input
                type="text"
                value={huidInput}
                onChange={(e) => setHuidInput(e.target.value.toUpperCase())}
                maxLength={6}
                className="min-h-[38px] min-w-0 flex-1 rounded-lg border border-stone-300 bg-white px-2 py-1.5 font-mono text-xs"
                placeholder="HUID"
              />
              <input
                type="text"
                inputMode="decimal"
                value={huidMeasuredXrf}
                onChange={(e) => setHuidMeasuredXrf(e.target.value)}
                className="min-h-[38px] min-w-0 flex-1 rounded-lg border border-stone-300 bg-white px-2 py-1.5 font-mono text-xs"
                placeholder="915.0"
                title="Measured XRF (ppt)"
              />
              <button
                type="button"
                disabled={sandboxBusy}
                onClick={() =>
                  runExportOrVerifier('BIS HUID Manakonline & AHC XRF Check', async () =>
                    (await api.verifyHuidSandbox({
                      huid_code: huidInput,
                      expected_touch_ppt: '916.0',
                      measured_xrf_ppt: huidMeasuredXrf,
                      article_weight_g: '72.000',
                      article_count: 1,
                      category: 'PLAIN_BANGLES_CAST_RINGS',
                      shop_turnover_inr: shop?.prev_fy_turnover_inr || '21000000.00',
                    })) as unknown as Record<string, unknown>
                  )
                }
                className="min-h-[38px] shrink-0 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs font-bold text-white hover:bg-slate-800"
              >
                Check
              </button>
            </div>
          </div>
        </div>

        {sandboxPayload && (
          <div className="mt-4 min-w-0 rounded-xl border border-amber-300 bg-amber-50/50 p-3.5 sm:p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex min-w-0 flex-wrap items-center gap-2">
                <span className="break-words text-sm font-bold text-slate-900">{sandboxTitle}</span>
                <SandboxBadge
                  label={String(sandboxPayload.sandbox_badge || '[SANDBOX MOCK]')}
                  compact
                />
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() =>
                    downloadJsonFile(
                      `${(sandboxTitle || 'export').toLowerCase().replace(/[^a-z0-9]+/g, '_')}.json`,
                      sandboxPayload
                    )
                  }
                  className="inline-flex min-h-[36px] items-center gap-1 rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-amber-700"
                >
                  <Download className="h-3.5 w-3.5" /> Download JSON
                </button>
                <button
                  type="button"
                  onClick={() => setSandboxPayload(null)}
                  className="min-h-[36px] rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700"
                >
                  Close
                </button>
              </div>
            </div>
            <div className="mt-3 max-w-full overflow-x-auto rounded-lg border border-stone-200 bg-white">
              <pre className="max-h-72 p-3 font-mono text-[11px] text-slate-800">
                {JSON.stringify(sandboxPayload, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </SmartAccordion>

      {/* Rule 55 Triplicate Delivery Challan Printable Modal */}
      {challanModalBag && challanKarigar && (
        <Rule55ChallanModal
          isOpen={Boolean(challanModalBag)}
          onClose={() => setChallanModalBag(null)}
          shop={challanShop}
          karigar={challanKarigar}
          jobBag={challanModalBag}
        />
      )}
    </div>
  );
};