'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarDays, Loader2, MessageCircle, Users } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { Avatar } from './Avatar';
import { api } from '@/lib/api';
import type { ConversationDetail } from '@/lib/dm';
import { shortDate } from '@/lib/format';
import type { ProfileCard } from '@/lib/social';
import type { TripDetail } from '@/lib/types';

export type Buddy = {
  person: ProfileCard;
  trip: { destination: string; start_date: string | null; end_date: string | null; days_count: number; travellers: number };
  follows_you: boolean;
};

function when(t: Buddy['trip']) {
  return t.start_date ? `${shortDate(t.start_date)}${t.end_date ? ` – ${shortDate(t.end_date)}` : ''}` : 'Dates not set';
}

export function BuddyList({ people, empty }: { people: Buddy[]; empty: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function message(username: string) {
    setBusy(username); setError(null);
    try {
      const r = await api<{ conversation: ConversationDetail }>('/dm/conversations/direct', { method: 'POST', body: { username } });
      router.push(`/messages?c=${r.conversation.id}`);
    } catch (e) { setError(e instanceof Error ? e.message : 'Couldn’t open a chat.'); setBusy(null); }
  }
  if (!people.length) return <p className="rounded-2xl bg-surface-2 px-5 py-6 text-center text-[15px] text-ink-2">{empty}</p>;
  return (
    <>
      {error && <p role="alert" className="mb-2 text-sm text-danger">{error}</p>}
      <ul className="grid gap-3 sm:grid-cols-2">
        {people.map((b) => (
          <li key={b.person.username} className="flex items-center gap-3 rounded-2xl bg-surface p-3.5 ring-1 ring-line">
            <Link href={`/u/${b.person.username}`} className="flex min-w-0 flex-1 items-center gap-3">
              <Avatar who={b.person} size={46} />
              <span className="min-w-0">
                <span className="block truncate font-semibold">{b.person.display_name}</span>
                <span className="flex items-center gap-1 truncate text-[13px] text-ink-3"><CalendarDays className="size-3.5" />{b.trip.destination} · {when(b.trip)}</span>
                <span className="flex items-center gap-1 text-[13px] text-ink-3"><Users className="size-3.5" />{b.trip.travellers === 1 ? 'Travelling solo' : `Group of ${b.trip.travellers}`}{b.follows_you ? ' · follows you' : ''}</span>
              </span>
            </Link>
            <button type="button" onClick={() => message(b.person.username)} disabled={busy === b.person.username} aria-label={`Message ${b.person.display_name}`}
              className="grid size-10 shrink-0 place-items-center rounded-full bg-ink text-bg disabled:opacity-40">
              {busy === b.person.username ? <Loader2 className="size-4 animate-spin" /> : <MessageCircle className="size-4" />}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

/** The trip page's "Travel buddies" tab: opt in, and see who's going to the same place around the same time. */
export function TripBuddies({ trip }: { trip: TripDetail }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ['buddies', trip.id], queryFn: () => api<{ open_to_buddies: boolean; people: Buddy[]; needs_profile?: boolean }>(`/trips/${trip.id}/buddies`) });
  const [saving, setSaving] = useState(false);
  const [override, setOverride] = useState<boolean | null>(null); // the switch's new value until the server agrees
  const open = override ?? q.data?.open_to_buddies ?? false;
  async function toggle() {
    const next = !open;
    setSaving(true);
    try { await api(`/trips/${trip.id}/buddies`, { method: 'PUT', body: { open: next } }); setOverride(next); void qc.invalidateQueries({ queryKey: ['trip', trip.id] }); }
    finally { setSaving(false); }
  }
  if (q.isPending) return <div className="h-40 animate-pulse rounded-[26px] bg-surface-2" />;
  if (q.data?.needs_profile) {
    return (
      <div className="rounded-[26px] bg-surface p-6 ring-1 ring-line">
        <p className="text-lg font-semibold">Find people going to {trip.destination}</p>
        <p className="mt-1 text-ink-2">Pick a traveller name first - it takes ten seconds.</p>
        <Link href="/feed" className="mt-4 inline-flex h-10 items-center rounded-full bg-ink px-5 text-sm font-semibold text-bg">Set up my profile</Link>
      </div>
    );
  }
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-4 rounded-[26px] bg-surface p-6 ring-1 ring-line">
        <div className="min-w-0 flex-1">
          <p className="text-lg font-semibold">Open to travel buddies</p>
          <p className="mt-1 text-[15px] text-ink-2">Let others going to {trip.destination} around your dates find you and say hi. They see your profile, destination and dates - never your budget or plan.</p>
        </div>
        <button type="button" role="switch" aria-checked={!!open} onClick={toggle} disabled={saving || !q.data}
          className={`relative h-8 w-14 shrink-0 rounded-full transition-colors ${open ? 'bg-accent' : 'bg-ink/20'} disabled:opacity-60`}>
          <span className={`absolute top-1 size-6 rounded-full bg-white shadow transition-[left] ${open ? 'left-7' : 'left-1'}`} />
          <span className="sr-only">Open to travel buddies</span>
        </button>
      </div>
      <div>
        <h3 className="mb-3 text-lg font-semibold">Going to {trip.destination} {trip.start_date ? 'around your dates' : 'soon'}</h3>
        <BuddyList people={q.data?.people ?? []} empty="Nobody else has shared a trip there for these dates yet. Turn this on so they can find you." />
      </div>
    </div>
  );
}

/** Explore's search: anyone going to a place, optionally in a given month. */
export function FindBuddies() {
  const [place, setPlace] = useState('');
  const [month, setMonth] = useState('');
  const [query, setQuery] = useState<{ place: string; month: string } | null>(null);
  const q = useQuery({
    queryKey: ['discover', query],
    queryFn: () => api<{ people: Buddy[] }>(`/social/discover?place=${encodeURIComponent(query!.place)}${query!.month ? `&month=${query!.month}` : ''}`),
    enabled: !!query,
  });
  return (
    <section className="mt-10 rounded-[28px] bg-surface p-6 ring-1 ring-line">
      <h2 className="text-[22px] font-semibold tracking-tight">Find travel buddies</h2>
      <p className="mt-1 text-ink-2">See who’s going where you are - people choose to be found, trip by trip.</p>
      <form onSubmit={(e) => { e.preventDefault(); if (place.trim().length >= 2) setQuery({ place: place.trim(), month }); }} className="mt-4 flex flex-wrap gap-2">
        <input value={place} onChange={(e) => setPlace(e.target.value.slice(0, 100))} placeholder="Where to? e.g. Goa" aria-label="Destination"
          className="h-12 min-w-0 basis-full rounded-full bg-bg px-5 text-[16px] ring-1 ring-line outline-none focus:ring-2 focus:ring-accent sm:flex-1 sm:basis-auto" />
        <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} aria-label="Month (optional)"
          className="h-12 min-w-0 flex-1 rounded-full bg-bg px-4 text-[15px] ring-1 ring-line outline-none focus:ring-2 focus:ring-accent sm:flex-none" />
        <button type="submit" disabled={place.trim().length < 2} className="h-12 rounded-full bg-ink px-6 font-medium text-bg disabled:opacity-40">Search</button>
      </form>
      {query && (
        <div className="mt-5">
          {q.isPending ? <Loader2 className="mx-auto size-5 animate-spin text-ink-3" />
            : q.isError ? <p className="text-sm text-danger">{q.error.message}</p>
            : <BuddyList people={q.data.people} empty={`No one has shared a trip to ${query.place}${query.month ? ' that month' : ''} yet. Share yours from its trip page so others can find you.`} />}
        </div>
      )}
    </section>
  );
}
