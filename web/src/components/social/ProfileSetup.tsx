'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { AtSign, Check, Loader2, Lock, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { ProfileView } from '@/lib/social';

/** First visit to the community: pick a username (checked live), a name, and confirm 18+. */
export function ProfileSetup({ suggested, defaultName }: { suggested?: string | null; defaultName: string }) {
  const qc = useQueryClient();
  const [username, setUsername] = useState(suggested ?? '');
  const [debounced, setDebounced] = useState(username);
  const [name, setName] = useState(defaultName);
  const [adult, setAdult] = useState(false);
  const [priv, setPriv] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { const t = setTimeout(() => setDebounced(username.trim().toLowerCase().replace(/^@/, '')), 350); return () => clearTimeout(t); }, [username]);
  const check = useQuery({
    queryKey: ['username', debounced],
    queryFn: () => api<{ available: boolean; problem: string | null }>(`/social/usernames/${encodeURIComponent(debounced)}`),
    enabled: debounced.length >= 3,
    staleTime: 30_000,
  });
  const ok = check.data?.available && debounced === username.trim().toLowerCase().replace(/^@/, '');
  const ready = ok && name.trim().length > 0 && adult && !busy;

  async function create() {
    setBusy(true); setError(null);
    try {
      const r = await api<{ profile: ProfileView }>('/social/profile', { method: 'POST', body: { username: debounced, display_name: name.trim(), adult_confirmed: adult, is_private: priv } });
      qc.setQueryData(['social-me'], { profile: r.profile });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong.');
    } finally { setBusy(false); }
  }

  return (
    <motion.section initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7 }} className="mx-auto max-w-md py-16">
      <p className="eyebrow text-accent">The travel community</p>
      <h1 className="display mt-4 text-[clamp(2.4rem,6vw,3.4rem)]">Make your traveller profile.</h1>
      <p className="mt-4 text-[17px] text-ink-2">Share the places you love, follow people whose trips inspire you, and find company for the road.</p>
      <form className="mt-10 space-y-5" onSubmit={(e) => { e.preventDefault(); if (ready) void create(); }}>
        <div>
          <label htmlFor="ps-user" className="mb-2 block text-sm font-medium">Username</label>
          <div className="flex h-14 items-center gap-2 rounded-2xl bg-surface px-4 ring-1 ring-line focus-within:ring-2 focus-within:ring-accent">
            <AtSign className="size-4 text-ink-3" />
            <input id="ps-user" value={username} onChange={(e) => setUsername(e.target.value.replace(/\s/g, '').slice(0, 30))} autoComplete="off" autoCapitalize="none" spellCheck={false} className="min-w-0 flex-1 bg-transparent text-[17px] outline-none" />
            {debounced.length >= 3 && (check.isFetching ? <Loader2 className="size-4 animate-spin text-ink-3" /> : ok ? <Check className="size-5 text-accent" aria-label="Available" /> : <X className="size-5 text-danger" aria-label="Not available" />)}
          </div>
          <p className="mt-2 text-sm text-ink-3" aria-live="polite">
            {debounced.length < 3 ? 'At least 3 characters: letters, numbers, dots and underscores.' : check.data?.problem ?? (check.data && !check.data.available ? 'That one is taken. Try another.' : ok ? 'Nice, it’s yours.' : '')}
          </p>
        </div>
        <div>
          <label htmlFor="ps-name" className="mb-2 block text-sm font-medium">Name</label>
          <input id="ps-name" value={name} onChange={(e) => setName(e.target.value.slice(0, 50))} className="h-14 w-full rounded-2xl bg-surface px-4 text-[17px] ring-1 ring-line outline-none focus:ring-2 focus:ring-accent" />
        </div>
        <label className="flex cursor-pointer items-start gap-3 rounded-2xl bg-surface p-4 ring-1 ring-line">
          <input type="checkbox" checked={priv} onChange={(e) => setPriv(e.target.checked)} className="mt-1 size-4 accent-[var(--accent)]" />
          <span><span className="flex items-center gap-1.5 font-medium"><Lock className="size-3.5" />Private account</span><span className="text-sm text-ink-2">Only people you approve see your posts. You can change this any time.</span></span>
        </label>
        <label className="flex cursor-pointer items-start gap-3 rounded-2xl bg-surface p-4 ring-1 ring-line">
          <input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} className="mt-1 size-4 accent-[var(--accent)]" required />
          <span className="text-[15px]">I’m 18 or older and I’ll be kind to fellow travellers.</span>
        </label>
        {error && <p className="text-sm text-danger" role="alert">{error}</p>}
        <button type="submit" disabled={!ready} className="flex h-14 w-full items-center justify-center gap-2 rounded-full bg-ink text-[17px] font-semibold text-bg transition-opacity disabled:opacity-40">
          {busy ? <Loader2 className="size-5 animate-spin" /> : 'Create my profile'}
        </button>
      </form>
    </motion.section>
  );
}
