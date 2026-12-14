import React from 'react';
import {
  AlertTriangle,
  MessageSquare,
  PhoneCall,
  RefreshCw,
  Volume2,
  X,
} from 'lucide-react';
import { SimulatedInboxMessage, speakVernacularText } from '../api/client';

interface SandboxBadgeProps {
  label?: string;
  compact?: boolean;
}

export const SandboxBadge: React.FC<SandboxBadgeProps> = ({
  label = '[SANDBOX MOCK]',
  compact = false,
}) => {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border border-amber-400 bg-amber-100 font-semibold tracking-wide text-amber-900 ${
        compact ? 'px-2 py-0.5 text-[10px]' : 'px-2.5 py-0.5 text-xs'
      }`}
    >
      <AlertTriangle className={compact ? 'h-3 w-3 text-amber-700' : 'h-3.5 w-3.5 text-amber-700'} />
      <span>{label}</span>
    </span>
  );
};

interface SimulatedInboxDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  messages: SimulatedInboxMessage[];
  onRefresh: () => void;
  loading?: boolean;
}

export const SimulatedInboxDrawer: React.FC<SimulatedInboxDrawerProps> = ({
  isOpen,
  onClose,
  messages,
  onRefresh,
  loading = false,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/50 backdrop-blur-xs no-print">
      <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-stone-200 bg-amber-50 px-4 py-3.5">
          <div>
            <div className="flex items-center gap-2">
              <MessageSquare className="h-4 w-4 text-amber-700" />
              <h2 className="text-sm font-bold text-slate-900">
                Simulated WhatsApp &amp; 8kHz Plivo IVR Inbox
              </h2>
            </div>
            <div className="mt-1">
              <SandboxBadge label="[SIMULATED WHATSAPP / 8kHz PLIVO IVR]" compact />
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className="rounded-lg border border-amber-300 bg-white p-2 text-slate-700 hover:bg-amber-100"
              title="Refresh Inbox"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-stone-300 bg-white p-2 text-slate-700 hover:bg-stone-100"
              title="Close Drawer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {messages.length === 0 ? (
            <div className="rounded-xl border border-dashed border-stone-300 bg-stone-50 p-6 text-center text-sm text-slate-500">
              No simulated WhatsApp or 8kHz IVR dispatches yet. Issue a bag, reconcile a return,
              trigger a fast-forward alert, or run fault-injection to inspect live messages.
            </div>
          ) : (
            messages.map((msg) => {
              const isIvr = msg.channel.toUpperCase().includes('IVR');
              return (
                <div
                  key={msg.message_id}
                  className={`rounded-xl border p-3.5 shadow-xs ${
                    isIvr
                      ? 'border-amber-300 bg-amber-50/60'
                      : 'border-emerald-200 bg-emerald-50/40'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-bold ${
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
                      {msg.channel}
                    </span>
                    <SandboxBadge label={msg.sandbox_badge} compact />
                  </div>

                  <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
                    <span>
                      To: <strong className="text-slate-900">{msg.recipient_masked}</strong>
                    </span>
                    <span>
                      Bag: <code className="font-mono text-amber-800">{msg.job_bag_id}</code>
                    </span>
                    <span className="uppercase">{msg.language}</span>
                  </div>

                  <p className="mt-2 rounded-lg border border-stone-200 bg-white p-2.5 text-sm leading-relaxed text-slate-800">
                    {msg.text}
                  </p>

                  <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded px-1.5 py-0.5 font-mono font-semibold ${
                          msg.char_count < 250
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-rose-100 text-rose-800'
                        }`}
                      >
                        {msg.char_count} / 249 chars
                      </span>
                      <span>{new Date(msg.dispatched_at_iso).toLocaleTimeString()}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => speakVernacularText(msg.text, `${msg.language}-IN`)}
                      className="inline-flex items-center gap-1 rounded-md border border-amber-300 bg-amber-100 px-2 py-1 font-semibold text-amber-900 hover:bg-amber-200"
                    >
                      <Volume2 className="h-3 w-3" />
                      Play
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};