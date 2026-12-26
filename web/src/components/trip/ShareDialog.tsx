'use client';

import { useMutation, useQueryClient } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { Check, Copy, Link2Off, Share2, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Button } from '../Button';
import { api } from '@/lib/api';
import type { TripDetail } from '@/lib/types';
import { track } from '@/lib/track';

export function ShareDialog({ trip, onClose }: { trip: TripDetail; onClose: () => void }) {
  const qc = useQueryClient();
  const [copied, setCopied] = useState(false);
  const create = useMutation({
    mutationFn: () => api<{ token: string }>(`/trips/${trip.id}/share`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['trip', trip.id] }),
  });
  const revoke = useMutation({
    mutationFn: () => api(`/trips/${trip.id}/share`, { method: 'DELETE' }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['trip', trip.id] }); onClose(); },
  });
  const token = create.data?.token ?? trip.share_token;
  const link = token ? `${window.location.origin}/t/${token}` : null;

  useEffect(() => {
    if (!trip.share_token && create.isIdle) create.mutate();
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', k);
    return () => document.removeEventListener('keydown', k);
  }, [trip.share_token, create, onClose]);

  async function copy() {
    if (!link) return;
    try { await navigator.clipboard.writeText(link); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { /* clipboard blocked */ }
  }
  async function nativeShare() {
    if (link && navigator.share) {
      try { await navigator.share({ title: `${trip.destination} trip`, text: `My ${trip.destination} trip plan`, url: link }); } catch { /* cancelled */ }
    }
  }

  return (
    <motion.div className="fixed inset-0 z-[90] grid place-items-end bg-black/40 backdrop-blur-sm sm:place-items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-label="Share trip" initial={{ y: 40, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 30, opacity: 0 }} transition={{ type: 'spring', stiffness: 280, damping: 30 }} onClick={(e) => e.stopPropagation()} className="w-full max-w-md rounded-t-[30px] bg-bg p-7 sm:rounded-[30px]">
        <div className="flex items-start justify-between">
          <div>
            <h2 className="text-2xl font-semibold tracking-[-0.03em]">Share your plan</h2>
            <p className="mt-1 text-ink-2">Anyone with the link can see your days and stays. Your budget and spending stay private.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-9 shrink-0 place-items-center rounded-full hover:bg-ink/5"><X className="size-5" /></button>
        </div>
        <div className="mt-6 flex items-center gap-2 rounded-2xl bg-surface p-2 pl-4 ring-1 ring-line">
          <p className="min-w-0 flex-1 truncate text-[15px] text-ink-2">{link ?? 'Creating link…'}</p>
          <Button onClick={copy} disabled={!link}>{copied ? <><Check className="size-4" /> Copied</> : <><Copy className="size-4" /> Copy</>}</Button>
        </div>
        {link && (
          <a
            onClick={() => track('whatsapp_shared', { destination: trip.destination })}
            href={`https://wa.me/?text=${encodeURIComponent(`Here’s our ${trip.days_count}-day ${trip.destination} plan, every day sorted 👇\n${link}`)}`}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-4 flex h-12 w-full items-center justify-center gap-2 rounded-full bg-[#25D366] text-[16px] font-semibold text-[#06301a] transition-transform active:scale-[0.98]"
          >
            <svg viewBox="0 0 24 24" aria-hidden className="size-5 fill-current"><path d="M17.5 14.4c-.3-.1-1.7-.8-2-.9-.3-.1-.5-.1-.7.1-.2.3-.8.9-.9 1.1-.2.2-.3.2-.6.1-.3-.1-1.2-.5-2.3-1.4-.9-.8-1.4-1.7-1.6-2-.2-.3 0-.4.1-.6l.4-.5c.1-.2.2-.3.3-.5.1-.2 0-.4 0-.5l-.9-2.2c-.2-.6-.5-.5-.7-.5h-.6c-.2 0-.5.1-.8.4-.3.3-1 1-1 2.4s1 2.8 1.2 3c.1.2 2 3.1 4.9 4.3.7.3 1.2.5 1.6.6.7.2 1.3.2 1.8.1.6-.1 1.7-.7 1.9-1.4.2-.7.2-1.2.2-1.4-.1-.1-.3-.2-.6-.3M12 21.8a9.8 9.8 0 0 1-5-1.4l-.4-.2-3.7 1 1-3.6-.2-.4A9.8 9.8 0 1 1 12 21.8M12 0a12 12 0 0 0-10.3 18L0 24l6.2-1.6A12 12 0 1 0 12 0" /></svg>
            Send on WhatsApp
          </a>
        )}
        <div className="mt-4 flex flex-wrap gap-2">
          {typeof navigator !== 'undefined' && 'share' in navigator && <Button variant="accent" onClick={nativeShare} disabled={!link}><Share2 className="size-4" /> Share…</Button>}
          {link && <Button variant="ghost" loading={revoke.isPending} onClick={() => revoke.mutate()}><Link2Off className="size-4" /> Turn off link</Button>}
        </div>
        {(create.isError || revoke.isError) && <p className="mt-3 text-sm text-danger">{(create.error ?? revoke.error)?.message}</p>}
      </motion.div>
    </motion.div>
  );
}
