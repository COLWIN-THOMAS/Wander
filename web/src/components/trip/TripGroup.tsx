'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { MessageCircle, UserPlus, X } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Button } from '../Button';
import { PeoplePicker } from '../messages/PeoplePicker';
import { Avatar } from '../social/Avatar';
import { useMe } from '../social/hooks';
import { api } from '@/lib/api';
import type { ConversationDetail } from '@/lib/dm';
import type { ProfileCard } from '@/lib/social';
import type { TripDetail } from '@/lib/types';

type Group = { id: string; in_chat: boolean; members: (ProfileCard & { status: string })[] } | null;

/** The trip's group chat: the people travelling together. Everyone in it can open the plan from the
 * chat (read-only) and talk it through; only the planner edits it and decides who's in. */
export function TripGroupDialog({ trip, onClose }: { trip: TripDetail; onClose: () => void }) {
  const router = useRouter();
  const qc = useQueryClient();
  const me = useMe();
  const group = useQuery({ queryKey: ['trip-group', trip.id], queryFn: () => api<{ group: Group }>(`/trips/${trip.id}/group`) });
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape' && !picking) onClose(); };
    document.addEventListener('keydown', k);
    return () => document.removeEventListener('keydown', k);
  }, [onClose, picking]);

  const g = group.data?.group ?? null;
  const profile = me.data?.profile ?? null;

  async function invite(usernames: string[]) {
    const r = await api<{ conversation: ConversationDetail }>(`/trips/${trip.id}/group`, { method: 'POST', body: { usernames } });
    void qc.invalidateQueries({ queryKey: ['trip-group', trip.id] });
    void qc.invalidateQueries({ queryKey: ['dm-inbox'] });
    return r.conversation.id;
  }
  async function openChat() {
    if (!g) return;
    setBusy(true); setError(null);
    try { router.push(`/messages?c=${g.in_chat ? g.id : await invite([])}`); }
    catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong.'); setBusy(false); }
  }

  return (
    <motion.div className="fixed inset-0 z-[90] grid place-items-end bg-black/40 backdrop-blur-sm sm:place-items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-label="Trip group" initial={{ y: 40, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 30, opacity: 0 }} transition={{ type: 'spring', stiffness: 280, damping: 30 }} onClick={(e) => e.stopPropagation()} className="w-full max-w-md rounded-t-[30px] bg-bg p-7 sm:rounded-[30px]">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-2xl font-semibold tracking-[-0.03em]">Plan it together</h2>
            <p className="mt-1 text-ink-2">A group chat for this trip. Everyone you add can open the plan from the chat and talk it through. Only you can change it, and your spending log stays private.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-9 shrink-0 place-items-center rounded-full hover:bg-ink/5"><X className="size-5" /></button>
        </div>

        {group.isPending || me.isPending ? (
          <div className="mt-6 h-24 animate-pulse rounded-2xl bg-surface-2" />
        ) : !profile ? (
          <div className="mt-6 rounded-2xl bg-surface p-5 ring-1 ring-line">
            <p className="font-medium">First, pick a traveller name</p>
            <p className="mt-1 text-sm text-ink-2">People add each other by @username. It takes ten seconds.</p>
            <Link href="/feed" className="mt-4 inline-flex h-10 items-center rounded-full bg-ink px-5 text-sm font-semibold text-bg">Set up my profile</Link>
          </div>
        ) : group.isError ? (
          <p className="mt-6 text-sm text-danger">{group.error.message}</p>
        ) : g ? (
          <>
            <ul className="mt-6 max-h-64 space-y-1 overflow-y-auto">
              {g.members.length === 0 && <li className="text-sm text-ink-2">Nobody else is in the group right now.</li>}
              {g.members.map((m) => (
                <li key={m.username} className="flex items-center gap-3 py-1.5">
                  <Avatar who={m} size={36} />
                  <span className="min-w-0 flex-1"><span className="block truncate text-[15px] font-medium">{m.display_name}</span>
                    <span className="block truncate text-[13px] text-ink-3">@{m.username}{m.status === 'request' ? ' · hasn’t accepted yet' : ''}</span></span>
                </li>
              ))}
            </ul>
            <div className="mt-6 flex flex-wrap gap-2">
              <Button onClick={openChat} loading={busy}><MessageCircle className="size-4" /> Open group chat</Button>
              <Button variant="ghost" onClick={() => setPicking(true)}><UserPlus className="size-4" /> Add people</Button>
            </div>
          </>
        ) : (
          <div className="mt-6">
            <Button onClick={() => setPicking(true)}><UserPlus className="size-4" /> Choose travel buddies</Button>
          </div>
        )}
        {error && <p className="mt-3 text-sm text-danger">{error}</p>}
      </motion.div>
      {picking && profile && (
        <div onClick={(e) => e.stopPropagation()}>
          <PeoplePicker title={g ? 'Add to the trip' : 'Who’s coming?'} me={profile} exclude={g?.members.map((m) => m.username) ?? []} confirm={g ? 'Add' : 'Create group'}
            onClose={() => setPicking(false)}
            onPick={async (names) => { const id = await invite(names); setPicking(false); router.push(`/messages?c=${id}`); }} />
        </div>
      )}
    </motion.div>
  );
}
