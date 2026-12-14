import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Coins,
  Inbox,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Store,
  UserCheck,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react';
import {
  api,
  clearFailedOfflineQueue,
  clearOfflineQueue,
  DEMO_SHOP_ID,
  getSimulatedOfflineMode,
  hasBackendResponded,
  HealthResponse,
  isBackendWaking,
  isColdStartTimeoutError,
  JobBag,
  Karigar,
  OfflineFailedIssue,
  onColdStartStateChange,
  readFailedOfflineQueue,
  readOfflineQueue,
  readOfflineSnapshot,
  removeFailedOfflineIssue,
  replayOfflineQueue,
  retryAllFailedOfflineIssues,
  retryFailedOfflineIssue,
  setSimulatedOfflineMode,
  ShopProfile,
  SimulatedInboxMessage,
} from './api/client';
import { SimulatedInboxDrawer } from './components/SandboxBadge';
import { TabDootConsole } from './components/TabDootConsole';
import { TabJewellerCounter } from './components/TabJewellerCounter';
import { TabKarigarView } from './components/TabKarigarView';
import { TabPramgEval } from './components/TabPramgEval';

type TabKey = 'counter' | 'karigar' | 'doot' | 'pramg';

interface ToastState {
  message: string;
  tone: 'success' | 'warn' | 'error';
}

export default function App() {
  const [activeTab, setActiveTab] = useState<TabKey>('counter');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [shop, setShop] = useState<ShopProfile | null>(() => readOfflineSnapshot()?.shop ?? null);
  const [karigars, setKarigars] = useState<Karigar[]>(() => readOfflineSnapshot()?.karigars ?? []);
  const [jobBags, setJobBags] = useState<JobBag[]>(() => readOfflineSnapshot()?.jobBags ?? []);
  const [inboxMessages, setInboxMessages] = useState<SimulatedInboxMessage[]>([]);

  const [offlineMode, setOfflineMode] = useState<boolean>(() => getSimulatedOfflineMode());
  const [queuedCount, setQueuedCount] = useState<number>(() => readOfflineQueue().length);
  const [failedQueueItems, setFailedQueueItems] = useState<OfflineFailedIssue[]>(() =>
    readFailedOfflineQueue()
  );
  const [retryingFailedKey, setRetryingFailedKey] = useState<string | null>(null);

  const [coldStartWaking, setColdStartWaking] = useState<boolean>(() => isBackendWaking());
  const [coldStartDetail, setColdStartDetail] = useState<string>('Waking backend server (~30s)…');
  const [initialProbeDone, setInitialProbeDone] = useState<boolean>(() =>
    getSimulatedOfflineMode()
  );

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [dootCaseTokenJump, setDootCaseTokenJump] = useState('');
  const [resetBusy, setResetBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [toast, setToast] = useState<ToastState | null>(null);

  const notify = useCallback((message: string, tone: 'success' | 'warn' | 'error' = 'success') => {
    setToast({ message, tone });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 5500);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    return onColdStartStateChange((waking, detail) => {
      setColdStartWaking(waking);
      if (detail) {
        setColdStartDetail(detail);
      }
    });
  }, []);

  const syncQueueCount = useCallback(() => {
    setQueuedCount(readOfflineQueue().length);
    setFailedQueueItems(readFailedOfflineQueue());
  }, []);

  const refreshAll = useCallback(async () => {
    if (getSimulatedOfflineMode()) {
      syncQueueCount();
      setInitialProbeDone(true);
      return;
    }
    setRefreshing(true);
    try {
      const [h, s, k, b, inbox] = await Promise.all([
        api.health(),
        api.getShop(DEMO_SHOP_ID),
        api.listKarigars(),
        api.listJobBags(DEMO_SHOP_ID),
        api.getSimulatedInbox(),
      ]);
      setHealth(h);
      setShop(s);
      setKarigars(k.karigars);
      setJobBags(b.job_bags);
      setInboxMessages(inbox.messages);
      setColdStartWaking(false);
    } catch (err) {
      setHealth(null);
      if (isColdStartTimeoutError(err) && !hasBackendResponded()) {
        setColdStartWaking(true);
        setColdStartDetail('Waking backend server (~30s)…');
      }
    } finally {
      setInitialProbeDone(true);
      syncQueueCount();
      setRefreshing(false);
    }
  }, [syncQueueCount]);

  // Initial load + auto-replay whenever browser returns online
  useEffect(() => {
    void refreshAll();
    const onOnline = async () => {
      if (getSimulatedOfflineMode()) return;
      const summary = await replayOfflineQueue();
      syncQueueCount();
      if (summary.skipped_in_flight) return;
      if (summary.succeeded > 0) {
        notify(
          `Back online: Replayed ${summary.succeeded} queued job bag(s) cleanly with UUID idempotency.`,
          summary.errors.length > 0 ? 'warn' : 'success'
        );
        await refreshAll();
      } else if (summary.errors.length > 0) {
        notify(
          `Back online: ${summary.errors.length} queued item(s) could not be synced and are retained below.`,
          'warn'
        );
      }
    };
    window.addEventListener('online', onOnline);
    return () => window.removeEventListener('online', onOnline);
  }, [refreshAll, syncQueueCount, notify]);

  const handleToggleOffline = async () => {
    const next = !offlineMode;
    setSimulatedOfflineMode(next);
    setOfflineMode(next);

    if (next) {
      notify(
        'Simulate Offline Mode ENABLED. Job bag issues will queue in localStorage with deterministic UUID keys.',
        'warn'
      );
      return;
    }

    // Returning online -> auto-replay persisted queue
    const pendingBefore = readOfflineQueue().length;
    if (pendingBefore > 0) {
      const summary = await replayOfflineQueue();
      syncQueueCount();
      if (!summary.skipped_in_flight) {
        notify(
          `Back Online: Auto-replayed ${summary.succeeded}/${summary.attempted} queued job bag(s) without duplicates.`,
          summary.errors.length > 0 ? 'warn' : 'success'
        );
      }
    } else {
      notify('Online Mode restored.', 'success');
    }
    await refreshAll();
  };

  const handleRetryFailedItem = async (idempotencyKey: string) => {
    if (offlineMode) return;
    setRetryingFailedKey(idempotencyKey);
    try {
      const res = await retryFailedOfflineIssue(idempotencyKey);
      syncQueueCount();
      if (res) {
        notify(`Retried ${idempotencyKey} successfully.`, 'success');
        await refreshAll();
      }
    } catch (err) {
      syncQueueCount();
      notify(err instanceof Error ? err.message : 'Retry failed', 'error');
    } finally {
      setRetryingFailedKey(null);
    }
  };

  const handleRetryAllFailed = async () => {
    if (offlineMode) return;
    setRetryingFailedKey('__ALL__');
    try {
      const summary = await retryAllFailedOfflineIssues();
      syncQueueCount();
      if (summary.skipped_in_flight) return;
      if (summary.succeeded > 0) {
        notify(
          `Retried ${summary.succeeded}/${summary.attempted} failed offline item(s).`,
          summary.errors.length > 0 ? 'warn' : 'success'
        );
        await refreshAll();
      } else if (summary.errors.length > 0) {
        notify(summary.errors[0], 'error');
      }
    } catch (err) {
      syncQueueCount();
      notify(err instanceof Error ? err.message : 'Retry failed', 'error');
    } finally {
      setRetryingFailedKey(null);
    }
  };

  const handleDismissFailedItem = (idempotencyKey: string) => {
    removeFailedOfflineIssue(idempotencyKey);
    syncQueueCount();
  };

  const handleClearAllFailed = () => {
    clearFailedOfflineQueue();
    syncQueueCount();
  };

  const handleResetDemo = async () => {
    setResetBusy(true);
    try {
      clearOfflineQueue();
      clearFailedOfflineQueue();
      setQueuedCount(0);
      setFailedQueueItems([]);
      setSimulatedOfflineMode(false);
      setOfflineMode(false);
      await api.resetDemo();
      setDootCaseTokenJump('');
      await refreshAll();
      notify('Demo reset — 5 Bags (3 Settled, 2 Open)', 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Demo reset failed', 'error');
    } finally {
      setResetBusy(false);
    }
  };

  const handleJumpToDoot = (token: string) => {
    setDootCaseTokenJump(token);
    setActiveTab('doot');
  };

  const showWakingPill = !offlineMode && !health && (coldStartWaking || !initialProbeDone);

  const tabs: Array<{
    id: TabKey;
    label: string;
    mobileLabel: string;
    icon: React.ReactNode;
    mobileIcon: React.ReactNode;
  }> = [
    {
      id: 'counter',
      label: '1. Jeweller Counter',
      mobileLabel: 'Counter',
      icon: <Store className="h-4 w-4" />,
      mobileIcon: <Store className="h-5 w-5" />,
    },
    {
      id: 'karigar',
      label: '2. Karigar Free View',
      mobileLabel: 'Karigar',
      icon: <UserCheck className="h-4 w-4" />,
      mobileIcon: <UserCheck className="h-5 w-5" />,
    },
    {
      id: 'doot',
      label: '3. JanAI Doot Console',
      mobileLabel: 'Doot',
      icon: <ShieldCheck className="h-4 w-4" />,
      mobileIcon: <ShieldCheck className="h-5 w-5" />,
    },
    {
      id: 'pramg',
      label: '4. PRAMG Trace & /eval',
      mobileLabel: 'PRAMG',
      icon: <Activity className="h-4 w-4" />,
      mobileIcon: <Activity className="h-5 w-5" />,
    },
  ];

  return (
    <div className="min-h-screen w-full overflow-x-hidden bg-stone-50 pb-20 text-slate-900 md:pb-0">
      {/* Top Sticky Header */}
      <header className="sticky top-0 z-30 border-b border-amber-200 bg-white/95 backdrop-blur-xs no-print">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-3 py-2.5 sm:gap-3 sm:px-4 sm:py-3">
          {/* Brand + Health Pill */}
          <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-amber-600 text-white shadow-xs sm:h-10 sm:w-10">
              <Coins className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
                <h1 className="text-base font-extrabold tracking-tight text-slate-900 sm:text-lg">
                  TanchSetu
                </h1>
                <span className="hidden rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-bold text-amber-900 sm:inline">
                  Bullion Ledger &amp; Compliance Co-Pilot
                </span>
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold sm:text-[11px] ${
                    health && !offlineMode
                      ? 'bg-emerald-100 text-emerald-900'
                      : showWakingPill
                        ? 'bg-amber-100 text-amber-900'
                        : 'bg-rose-100 text-rose-900'
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full sm:h-2 sm:w-2 ${
                      health && !offlineMode
                        ? 'bg-emerald-600'
                        : showWakingPill
                          ? 'animate-pulse bg-amber-500'
                          : 'bg-rose-600'
                    }`}
                  />
                  {offlineMode
                    ? 'Offline'
                    : health
                      ? `API OK (${health.lyzr_mode === 'LIVE_LYZR' ? 'Live' : 'Fallback'})`
                      : showWakingPill
                        ? 'Waking…'
                        : 'Offline'}
                </span>
              </div>
              <p className="hidden text-[11px] text-slate-500 sm:block">
                GST Sec 143 • Income-tax Act 2025 • BIS HUID • DPDP Rule 3 • PRAMG Agentic Core
              </p>
            </div>
          </div>

          {/* Action Controls */}
          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            {/* Offline Mode Toggle + Pending Queue Badge */}
            <button
              type="button"
              onClick={handleToggleOffline}
              className={`inline-flex min-h-[36px] items-center gap-1 rounded-xl border px-2.5 py-1.5 text-[11px] font-bold transition sm:px-3 sm:py-2 sm:text-xs ${
                offlineMode
                  ? 'border-amber-500 bg-amber-500 text-white shadow-xs'
                  : 'border-stone-300 bg-white text-slate-800 hover:bg-stone-100'
              }`}
            >
              {offlineMode ? (
                <WifiOff className="h-3.5 w-3.5 shrink-0" />
              ) : (
                <Wifi className="h-3.5 w-3.5 shrink-0" />
              )}
              <span className="sm:hidden">{offlineMode ? 'Offline: ON' : 'Offline'}</span>
              <span className="hidden sm:inline">
                {offlineMode ? 'Offline Mode: ON' : 'Simulate Offline'}
              </span>
              {queuedCount > 0 && (
                <span className="rounded-full bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] font-black text-amber-300">
                  {queuedCount}
                </span>
              )}
            </button>

            {/* Simulated Inbox Drawer Trigger */}
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-xl border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-[11px] font-bold text-amber-950 hover:bg-amber-100 sm:px-3 sm:py-2 sm:text-xs"
              aria-label="Open WhatsApp and IVR Inbox"
            >
              <Inbox className="h-3.5 w-3.5 shrink-0 text-amber-700" />
              <span className="hidden sm:inline">WhatsApp / IVR Inbox</span>
              <span className="rounded-full bg-amber-600 px-1.5 py-0.5 font-mono text-[10px] font-bold text-white">
                {inboxMessages.length}
              </span>
            </button>

            {/* Refresh */}
            <button
              type="button"
              onClick={() => void refreshAll()}
              disabled={refreshing || offlineMode}
              className="inline-flex min-h-[36px] min-w-[36px] items-center justify-center rounded-xl border border-stone-300 bg-white p-2 text-slate-700 hover:bg-stone-100 disabled:opacity-40"
              title="Refresh Live Data"
            >
              <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />
            </button>

            {/* Reset Demo */}
            <button
              type="button"
              onClick={handleResetDemo}
              disabled={resetBusy}
              className="inline-flex min-h-[36px] items-center gap-1 rounded-xl border border-rose-300 bg-rose-50 px-2.5 py-1.5 text-[11px] font-bold text-rose-900 hover:bg-rose-100 disabled:opacity-40 sm:gap-1.5 sm:px-3 sm:py-2 sm:text-xs"
            >
              <RotateCcw className={`h-3.5 w-3.5 shrink-0 ${resetBusy ? 'animate-spin' : ''}`} />
              <span className="sm:hidden">Reset</span>
              <span className="hidden sm:inline">Reset Demo</span>
            </button>
          </div>
        </div>

        {/* Desktop 4-Tab Navigation Bar (mobile uses sticky bottom tab bar) */}
        <nav className="mx-auto hidden max-w-7xl px-4 pb-2.5 md:block" aria-label="Primary Tabs">
          <div className="grid grid-cols-4 gap-1.5">
            {tabs.map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center justify-center gap-2 rounded-xl px-3 py-2.5 text-xs font-bold transition ${
                    active
                      ? 'bg-slate-900 text-amber-300 shadow-xs'
                      : 'bg-stone-100 text-slate-700 hover:bg-amber-50 hover:text-amber-950'
                  }`}
                >
                  {tab.icon}
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>
        </nav>
      </header>

      {/* Initial Cold-Start Waking Banner */}
      {!offlineMode && !health && coldStartWaking && (
        <div className="mx-auto mt-3 max-w-7xl px-3 sm:px-4 no-print">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-xs font-semibold text-amber-950 shadow-xs sm:px-4">
            <div className="flex min-w-0 items-center gap-2">
              <Clock className="h-4 w-4 shrink-0 animate-pulse text-amber-700" />
              <span className="min-w-0 break-words">
                {coldStartDetail || 'Waking backend server (~30s)…'}
              </span>
            </div>
            <button
              type="button"
              onClick={() => void refreshAll()}
              disabled={refreshing}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-amber-400 bg-white px-2.5 py-1 text-[11px] font-bold text-amber-900 hover:bg-amber-100 disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${refreshing ? 'animate-spin' : ''}`} />
              <span>{refreshing ? 'Connecting…' : 'Retry'}</span>
            </button>
          </div>
        </div>
      )}

      {/* 4xx-Rejected Offline Queue Items Banner */}
      {failedQueueItems.length > 0 && (
        <div className="mx-auto mt-3 max-w-7xl px-3 sm:px-4 no-print">
          <div className="rounded-xl border border-amber-400 bg-amber-50/90 px-3.5 py-2.5 text-xs text-amber-950 shadow-xs sm:px-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2 font-bold">
                <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" />
                <span>
                  {failedQueueItems.length} offline queue item
                  {failedQueueItems.length === 1 ? '' : 's'} rejected (4xx) — retained for retry
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => void handleRetryAllFailed()}
                  disabled={offlineMode || retryingFailedKey !== null}
                  className="inline-flex items-center gap-1 rounded-lg border border-amber-500 bg-white px-2.5 py-1 text-[11px] font-bold text-amber-950 hover:bg-amber-100 disabled:opacity-40"
                >
                  <RefreshCw
                    className={`h-3 w-3 ${retryingFailedKey === '__ALL__' ? 'animate-spin' : ''}`}
                  />
                  <span>Retry All</span>
                </button>
                <button
                  type="button"
                  onClick={handleClearAllFailed}
                  disabled={retryingFailedKey !== null}
                  className="rounded-lg px-2 py-1 text-[11px] font-bold text-amber-900 underline hover:text-amber-950 disabled:opacity-40"
                >
                  Clear All
                </button>
              </div>
            </div>

            <ul className="mt-2 space-y-1.5 border-t border-amber-200 pt-2">
              {failedQueueItems.map((item) => {
                const key = item.payload.idempotency_key;
                const summaryLabel = [
                  item.payload.category || 'Job Bag',
                  item.payload.issued_gross_g ? `${item.payload.issued_gross_g}g` : null,
                  item.payload.karigar_id || null,
                ]
                  .filter(Boolean)
                  .join(' • ');
                const isBusy = retryingFailedKey === key || retryingFailedKey === '__ALL__';

                return (
                  <li
                    key={key}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-white/80 px-2.5 py-1.5"
                  >
                    <div className="min-w-0 flex-1">
                      <span className="font-bold text-slate-900">{summaryLabel}</span>
                      <span className="mx-1.5 font-mono text-[10px] text-slate-500">{key}</span>
                      <span className="block break-words text-[11px] font-semibold text-rose-800 sm:inline">
                        HTTP {item.http_status}: {item.error_detail}
                      </span>
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        onClick={() => void handleRetryFailedItem(key)}
                        disabled={offlineMode || retryingFailedKey !== null}
                        className="inline-flex items-center gap-1 rounded-md border border-amber-400 bg-amber-50 px-2 py-1 text-[11px] font-bold text-amber-950 hover:bg-amber-100 disabled:opacity-40"
                      >
                        <RefreshCw className={`h-3 w-3 ${isBusy ? 'animate-spin' : ''}`} />
                        <span>Retry</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDismissFailedItem(key)}
                        disabled={retryingFailedKey !== null}
                        className="inline-flex items-center justify-center rounded-md p-1 text-slate-500 hover:bg-stone-100 hover:text-slate-800 disabled:opacity-40"
                        title="Dismiss failed item"
                        aria-label={`Dismiss ${key}`}
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>
      )}

      {/* Live Toast Notification */}
      {toast && (
        <div className="mx-auto mt-3 max-w-7xl px-3 sm:px-4 no-print">
          <div
            className={`flex items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 text-xs font-semibold shadow-xs sm:px-4 sm:py-3 ${
              toast.tone === 'success'
                ? 'border-emerald-300 bg-emerald-50 text-emerald-950'
                : toast.tone === 'warn'
                  ? 'border-amber-400 bg-amber-50 text-amber-950'
                  : 'border-rose-300 bg-rose-50 text-rose-950'
            }`}
          >
            <div className="flex min-w-0 items-center gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span className="min-w-0 break-words">{toast.message}</span>
            </div>
            <button
              type="button"
              onClick={() => setToast(null)}
              className="shrink-0 text-xs font-bold underline"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Main Tab Body */}
      <main className="mx-auto min-w-0 max-w-7xl px-3 py-4 sm:px-4 sm:py-5">
        {activeTab === 'counter' && (
          <TabJewellerCounter
            shop={shop}
            karigars={karigars}
            jobBags={jobBags}
            offlineMode={offlineMode}
            onRefreshAll={refreshAll}
            onQueueChanged={syncQueueCount}
            onJumpToDoot={handleJumpToDoot}
            onNotify={notify}
          />
        )}

        {activeTab === 'karigar' && (
          <TabKarigarView
            karigars={karigars}
            onRefreshAll={refreshAll}
            onNotify={notify}
          />
        )}

        {activeTab === 'doot' && (
          <TabDootConsole
            jobBags={jobBags}
            initialCaseToken={dootCaseTokenJump}
            onRefreshAll={refreshAll}
            onNotify={notify}
          />
        )}

        {activeTab === 'pramg' && (
          <TabPramgEval
            jobBags={jobBags}
            inboxMessages={inboxMessages}
            onRefreshAll={refreshAll}
            onJumpToDoot={handleJumpToDoot}
            onNotify={notify}
          />
        )}
      </main>

      {/* Sticky Bottom 4-Tab Mobile Navigation Bar */}
      <nav
        aria-label="Mobile Bottom Navigation"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-amber-200 bg-white/95 pb-[env(safe-area-inset-bottom)] shadow-[0_-4px_16px_rgba(15,23,42,0.08)] backdrop-blur-xs md:hidden no-print"
      >
        <div className="grid grid-cols-4">
          {tabs.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`relative flex min-h-[58px] flex-col items-center justify-center gap-0.5 px-1 py-1.5 text-[11px] font-bold transition ${
                  active
                    ? 'bg-amber-50/70 text-amber-800'
                    : 'text-slate-600 hover:bg-stone-50 hover:text-slate-900'
                }`}
              >
                {active && (
                  <span className="absolute top-0 h-0.5 w-10 rounded-full bg-amber-600" />
                )}
                {tab.mobileIcon}
                <span className="max-w-full truncate">{tab.mobileLabel}</span>
              </button>
            );
          })}
        </div>
      </nav>

      {/* Slide-Over Simulated WhatsApp & 8kHz Plivo IVR Inbox Drawer */}
      <SimulatedInboxDrawer
        isOpen={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        messages={inboxMessages}
        onRefresh={() => void refreshAll()}
        loading={refreshing}
      />
    </div>
  );
}