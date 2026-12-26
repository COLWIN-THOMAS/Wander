'use client';

import { useQuery } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { Check, Loader2, Search, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { ProfileCard, ProfileView } from '@/lib/social';
import { Avatar } from '../social/Avatar';

/** Search travellers and pick one or more. Used for new chats, groups and adding people. */
export function PeoplePicker({ title, me, exclude = [], confirm, allowGroupName = false, onPick, onClose }: {
  title: string;
  me: ProfileView;
  exclude?: string[];
  confirm: string;
  allowGroupName?: boolean;
  onPick: (usernames: string[], groupName?: string) => Promise<void> | void;
  onClose: () => void;
}) {
  const [q, setQ] = useState('');
  const [term, setTerm] = useState('');
  const [picked, setPicked] = useState<ProfileCard[]>([]);
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { const t = setTimeout(() => setTerm(q.trim()), 200); return () => clearTimeout(t); }, [q]);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k); }, [onClose]);
  const results = useQuery({ queryKey: ['people', term], queryFn: () => api<{ people: ProfileCard[] }>(`/social/search?q=${encodeURIComponent(term)}`), enabled: term.length > 0 });
  const people = (results.data?.people ?? []).filter((p) => p.username !== me.username && !exclude.includes(p.username));
  const toggle = (p: ProfileCard) => setPicked((cur) => (cur.some((x) => x.username === p.username) ? cur.filter((x) => x.username !== p.username) : [...cur, p]));

  async function go() {
    if (!picked.length) return;
    setBusy(true); setError(null);
    try { await onPick(picked.map((p) => p.username), picked.length > 1 && name.trim() ? name.trim() : undefined); }
    catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong.'); setBusy(false); }
  }

  return (
    <motion.div className="fixed inset-0 z-[95] grid place-items-end bg-black/50 backdrop-blur-sm sm:place-items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} onClick={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()} initial={{ y: 40 }} animate={{ y: 0 }}
        className="flex max-h-[85dvh] w-full max-w-md flex-col rounded-t-[28px] bg-bg sm:rounded-[28px]">
        <header className="flex items-center justify-between border-b border-line px-5 py-4">
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-9 place-items-center rounded-full hover:bg-ink/5"><X className="size-5" /></button>
          <h2 className="font-semibold">{title}</h2>
          <button type="button" onClick={go} disabled={!picked.length || busy} className="h-9 rounded-full bg-ink px-4 text-sm font-semibold text-bg disabled:opacity-30">
            {busy ? <Loader2 className="size-4 animate-spin" /> : picked.length > 1 && allowGroupName ? 'Create group' : confirm}
          </button>
        </header>
        <div className="space-y-3 p-4">
          {picked.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {picked.map((p) => <button key={p.username} type="button" onClick={() => toggle(p)} className="inline-flex h-8 items-center gap-1.5 rounded-full bg-accent-soft pl-1 pr-2.5 text-[13px] font-medium text-accent"><Avatar who={p} size={24} />{p.username}<X className="size-3.5" /></button>)}
            </div>
          )}
          {allowGroupName && picked.length > 1 && (
            <input value={name} onChange={(e) => setName(e.target.value.slice(0, 60))} placeholder="Group name (optional), e.g. Goa crew" className="h-11 w-full rounded-2xl bg-surface px-4 text-[15px] ring-1 ring-line outline-none focus:ring-2 focus:ring-accent" />
          )}
          <label className="flex h-11 items-center gap-2 rounded-2xl bg-surface px-4 ring-1 ring-line focus-within:ring-2 focus-within:ring-accent">
            <Search className="size-4 text-ink-3" />
            <input autoFocus value={q} onChange={(e) => setQ(e.target.value.slice(0, 40))} placeholder="Search by name or @username" className="min-w-0 flex-1 bg-transparent text-[15px] outline-none" />
            {results.isFetching && <Loader2 className="size-4 animate-spin text-ink-3" />}
          </label>
          {error && <p className="text-sm text-danger" role="alert">{error}</p>}
        </div>
        <ul className="flex-1 overflow-y-auto px-2 pb-3">
          {people.map((p) => {
            const on = picked.some((x) => x.username === p.username);
            return (
              <li key={p.username}>
                <button type="button" onClick={() => toggle(p)} aria-pressed={on} className="flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left hover:bg-surface">
                  <Avatar who={p} size={42} />
                  <span className="min-w-0 flex-1"><span className="block truncate font-semibold">{p.username}</span><span className="block truncate text-sm text-ink-3">{p.display_name}</span></span>
                  <span className={`grid size-6 place-items-center rounded-full ring-1 ${on ? 'bg-accent text-accent-ink ring-accent' : 'ring-line'}`}>{on && <Check className="size-4" />}</span>
                </button>
              </li>
            );
          })}
          {term && !results.isFetching && people.length === 0 && <li className="px-4 py-6 text-center text-sm text-ink-3">No travellers found.</li>}
          {!term && <li className="px-4 py-6 text-center text-sm text-ink-3">Search for someone to message.</li>}
        </ul>
      </motion.div>
    </motion.div>
  );
}
