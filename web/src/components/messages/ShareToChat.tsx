'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { Check, Loader2, Search, Users, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { ConversationDetail, ConversationSummary } from '@/lib/dm';
import type { ProfileView } from '@/lib/social';
import { Avatar } from '../social/Avatar';
import { PeoplePicker } from './PeoplePicker';

/** Send a post into one of your chats (or to someone new). */
export function ShareToChat({ postId, me, onClose }: { postId: string; me: ProfileView; onClose: () => void }) {
  const qc = useQueryClient();
  const chats = useQuery({ queryKey: ['dm-inbox', 'active'], queryFn: () => api<{ conversations: ConversationSummary[] }>('/dm/conversations?box=active') });
  const [sent, setSent] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k); }, [onClose]);

  async function sendTo(cid: string) {
    setBusy(cid); setError(null);
    try {
      await api(`/dm/conversations/${cid}/messages`, { method: 'POST', body: { post_id: postId } });
      setSent((s) => new Set(s).add(cid));
      void qc.invalidateQueries({ queryKey: ['dm-inbox'] });
    } catch (e) { setError(e instanceof Error ? e.message : 'Couldn’t send.'); } finally { setBusy(null); }
  }

  if (searching) {
    return <PeoplePicker title="Send to" me={me} confirm="Send" onClose={() => setSearching(false)} onPick={async (names) => {
      const r = await api<{ conversation: ConversationDetail }>('/dm/conversations/direct', { method: 'POST', body: { username: names[0] } });
      await sendTo(r.conversation.id); setSearching(false);
    }} />;
  }
  return (
    <motion.div className="fixed inset-0 z-[95] grid place-items-end bg-black/50 backdrop-blur-sm sm:place-items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} onClick={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-label="Share post" onClick={(e) => e.stopPropagation()} initial={{ y: 40 }} animate={{ y: 0 }} className="flex max-h-[80dvh] w-full max-w-md flex-col rounded-t-[28px] bg-bg sm:rounded-[28px]">
        <header className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="font-semibold">Send to</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-9 place-items-center rounded-full hover:bg-ink/5"><X className="size-5" /></button>
        </header>
        <button type="button" onClick={() => setSearching(true)} className="mx-4 mt-3 flex h-11 items-center gap-2 rounded-2xl bg-surface px-4 text-left text-[15px] text-ink-3 ring-1 ring-line"><Search className="size-4" />Search people</button>
        {error && <p className="px-5 pt-2 text-sm text-danger">{error}</p>}
        <ul className="flex-1 overflow-y-auto p-2">
          {chats.isPending ? <Loader2 className="mx-auto my-6 size-5 animate-spin text-ink-3" /> : (chats.data?.conversations ?? []).map((c) => (
            <li key={c.id} className="flex items-center gap-3 rounded-2xl px-3 py-2.5">
              {c.kind === 'group' ? <span className="grid size-11 place-items-center rounded-full bg-surface-2"><Users className="size-5 text-ink-2" /></span> : <Avatar who={c.members[0]} size={44} />}
              <span className="min-w-0 flex-1 truncate font-medium">{c.title}</span>
              <button type="button" disabled={busy === c.id || sent.has(c.id)} onClick={() => void sendTo(c.id)}
                className={`inline-flex h-9 items-center gap-1.5 rounded-full px-4 text-sm font-semibold ${sent.has(c.id) ? 'text-ink-3 ring-1 ring-line' : 'bg-ink text-bg'}`}>
                {busy === c.id ? <Loader2 className="size-4 animate-spin" /> : sent.has(c.id) ? <><Check className="size-4" />Sent</> : 'Send'}
              </button>
            </li>
          ))}
          {chats.data && chats.data.conversations.length === 0 && <li className="px-4 py-6 text-center text-sm text-ink-3">No chats yet. Search for someone to send it to.</li>}
        </ul>
      </motion.div>
    </motion.div>
  );
}
