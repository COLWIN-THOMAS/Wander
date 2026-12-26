'use client';

import { motion } from 'motion/react';
import { Check, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { REPORT_REASONS } from '@/lib/social';

type Target = { type: 'user'; username: string } | { type: 'post' | 'comment'; id: string };

/** Report a person, post or comment. Short, calm, and the reporter is never revealed to the other person. */
export function ReportDialog({ target, onClose }: { target: Target; onClose: () => void }) {
  const [reason, setReason] = useState<string | null>(null);
  const [details, setDetails] = useState('');
  const [state, setState] = useState<'idle' | 'sending' | 'sent' | 'error'>('idle');
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k); }, [onClose]);
  async function send() {
    if (!reason) return;
    setState('sending');
    try {
      await api('/social/reports', { method: 'POST', body: target.type === 'user'
        ? { target_type: 'user', username: target.username, reason, details: details || undefined }
        : { target_type: target.type, target_id: target.id, reason, details: details || undefined } });
      setState('sent');
    } catch { setState('error'); }
  }
  return (
    <motion.div className="fixed inset-0 z-[95] grid place-items-end bg-black/50 backdrop-blur-sm sm:place-items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} onClick={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-label="Report" onClick={(e) => e.stopPropagation()} initial={{ y: 40 }} animate={{ y: 0 }}
        className="w-full max-w-md rounded-t-[28px] bg-bg p-6 sm:rounded-[28px]">
        <div className="flex items-start justify-between">
          <h2 className="text-xl font-semibold tracking-tight">{state === 'sent' ? 'Thanks for telling us' : 'Why are you reporting this?'}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-9 place-items-center rounded-full hover:bg-ink/5"><X className="size-5" /></button>
        </div>
        {state === 'sent' ? (
          <div className="mt-4 space-y-3 text-ink-2">
            <p className="flex items-center gap-2"><Check className="size-5 text-accent" />We’ll review it. They won’t know who reported them.</p>
            <p className="text-sm">If you don’t want to see them at all, you can also block them from their profile.</p>
            <button type="button" onClick={onClose} className="mt-2 h-11 w-full rounded-full bg-ink font-medium text-bg">Done</button>
          </div>
        ) : (
          <>
            <div className="mt-4 grid gap-1.5" role="radiogroup" aria-label="Reason">
              {REPORT_REASONS.map((r) => (
                <button key={r.id} type="button" role="radio" aria-checked={reason === r.id} onClick={() => setReason(r.id)}
                  className={`flex h-11 items-center justify-between rounded-xl px-4 text-left text-[15px] transition-colors ${reason === r.id ? 'bg-ink text-bg' : 'bg-surface ring-1 ring-line hover:bg-surface-2'}`}>
                  {r.label}{reason === r.id && <Check className="size-4" />}
                </button>
              ))}
            </div>
            <textarea value={details} onChange={(e) => setDetails(e.target.value.slice(0, 1000))} placeholder="Anything else we should know? (optional)" rows={2}
              className="mt-3 w-full resize-none rounded-xl bg-surface p-3 text-[15px] ring-1 ring-line outline-none focus:ring-2 focus:ring-accent" />
            {state === 'error' && <p className="mt-2 text-sm text-danger">Couldn’t send that. Please try again.</p>}
            <button type="button" disabled={!reason || state === 'sending'} onClick={send} className="mt-4 h-12 w-full rounded-full bg-danger font-semibold text-white disabled:opacity-40">
              {state === 'sending' ? 'Sending…' : 'Report'}
            </button>
          </>
        )}
      </motion.div>
    </motion.div>
  );
}
