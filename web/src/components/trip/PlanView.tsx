'use client';

import { motion } from 'motion/react';
import { ArrowLeft, Check } from 'lucide-react';
import Link from 'next/link';
import { useMemo } from 'react';
import { Logo } from '@/components/Logo';
import { RevealWords } from '@/components/Reveal';
import { DestinationBackdrop } from '@/components/media/KenBurns';
import { Avatar } from '@/components/social/Avatar';
import { DAYPARTS } from '@/lib/dayparts';
import { inr, shortDate } from '@/lib/format';
import type { ProfileCard } from '@/lib/social';
import type { PublicTrip, TimeSlot } from '@/lib/types';
import { DayMap, type Pin } from './DayMap';
import { PlacePhoto } from './PlacePhoto';
import { PlanButton } from '@/components/PlanButton';

function slotFor(i: PublicTrip['days'][number]['items'][number], all: PublicTrip['days'][number]['items']): TimeSlot {
  if (i.category === 'hotel') return 'morning'; // the stay is the day's base, shown first thing
  if (i.time_slot) return i.time_slot;
  const others = all.filter((x) => x.category !== 'hotel');
  const f = others.indexOf(i) / Math.max(others.length, 1);
  return f < 0.3 ? 'morning' : f < 0.6 ? 'afternoon' : f < 0.8 ? 'evening' : 'night';
}

const ORDER = { morning: 0, afternoon: 1, evening: 2, night: 3 } as const;
type PDay = PublicTrip['days'][number];

/** A read-only plan: the public share page, or a trip group's members (`group` set: back to the chat,
 * what it costs each person, and no sign-up pitch). */
export function PlanView({ t, d, day, setDay, group }: {
  t: PublicTrip; d: PDay | undefined; day: number; setDay: (i: number) => void;
  group?: { chatHref: string; members: ProfileCard[] };
}) {
  // number the stops in visiting order so the photos match the pins on the map
  const { pins, numbers } = useMemo(() => {
    const items = (d?.items ?? []).map((it, k) => ({ it, id: `s${day}-${k}`, slot: slotFor(it, d!.items) }));
    const ordered = [...items].sort((a, b) => ORDER[a.slot] - ORDER[b.slot]);
    let n = 0;
    const pins: Pin[] = [];
    const numbers = new Map<string, number | null>();
    for (const { it, id } of ordered) {
      if (it.category === 'transport' || it.lat == null || it.lon == null) continue;
      const num = it.category === 'hotel' ? null : ++n;
      numbers.set(id, num);
      pins.push({ id, n: num, name: it.place_name, lat: it.lat, lon: it.lon, hotel: it.category === 'hotel' });
    }
    return { pins, numbers };
  }, [d, day]);
  const focus = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  return (
    <>
      <header className="grain relative isolate h-[60svh] min-h-[420px] overflow-hidden bg-night text-white">
        <DestinationBackdrop destination={t.destination} />
        <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/10 to-black/30" />
        {/* keeps the title readable over bright photos */}
        <div className="absolute inset-0 bg-[linear-gradient(90deg,rgba(7,9,10,0.55)_0%,rgba(7,9,10,0.2)_50%,transparent_75%)]" />
        <nav className="relative z-10 mx-auto flex max-w-5xl items-center justify-between px-6 pt-6">
          {group ? (
            <Link href={group.chatHref} className="flex h-10 items-center gap-2 rounded-full bg-white/15 px-3.5 text-sm font-medium ring-1 ring-white/20 backdrop-blur-md transition-colors hover:bg-white/25">
              <ArrowLeft className="size-4" />Group chat
            </Link>
          ) : <Logo tone="light" />}
          {!group && <PlanButton variant="light" prefill={{ destination: t.destination, days: t.days_count, travellers: t.travellers }}>Plan your own</PlanButton>}
        </nav>
        <div className="absolute inset-x-0 bottom-0 z-10 mx-auto max-w-5xl px-6 pb-12">
          <p className="eyebrow text-white/70">{t.sample ? `Sample trip${t.estimated_total ? ` · ${inr(t.estimated_total)} all in` : ''} · ` : t.traveller ? `${t.traveller}'s trip · ` : ''}{t.start_date ? `${shortDate(t.start_date)} · ` : ''}{t.days_count} days</p>
          <h1 className="display mt-3 text-[clamp(3rem,10vw,7rem)]"><RevealWords text={t.destination} /></h1>
          {group && (
            <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-3 text-white/85">
              <span className="flex -space-x-2">{group.members.slice(0, 6).map((m) => <span key={m.username} className="rounded-full ring-2 ring-black/40"><Avatar who={m} size={30} /></span>)}</span>
              {t.estimated_total != null && <span className="text-[15px]">Plan costs about <b className="text-white">{inr(t.estimated_total)}</b>{t.per_person != null && (t.travellers ?? 1) > 1 ? <> · <b className="text-white">{inr(t.per_person)}</b> each</> : null}</span>}
            </div>
          )}
        </div>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto max-w-5xl px-6 pb-24 pt-10">
        <div className="-mx-6 overflow-x-auto px-6">
          <div className="flex w-max gap-2" role="tablist" aria-label="Days">
            {t.days.map((x, i) => (
              <button key={x.day_number} type="button" role="tab" aria-selected={i === day} onClick={() => setDay(i)} className={`h-12 rounded-2xl px-5 text-left text-[15px] font-semibold ${i === day ? 'bg-ink text-bg' : 'ring-1 ring-line'}`}>
                Day {x.day_number}<span className={`ml-2 text-xs font-normal ${i === day ? 'text-bg/60' : 'text-ink-3'}`}>{x.city ?? (x.date ? shortDate(x.date) : '')}</span>
              </button>
            ))}
          </div>
        </div>
        {pins.length > 0 && <DayMap pins={pins} onPick={focus} locating={false} />}
        {d && (
          <motion.div key={day} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="mt-8 grid gap-5 md:grid-cols-2">
            {d.items.some((i) => i.category === 'transport') && (
              <p className="rounded-2xl bg-surface px-5 py-3.5 text-[15px] ring-1 ring-line md:col-span-2">
                <span className="mr-2 text-xs font-semibold uppercase tracking-[0.14em] text-ink-3">Getting around</span>
                {d.items.filter((i) => i.category === 'transport').map((i) => i.place_name).join(' · ')}
              </p>
            )}
            {DAYPARTS.map((p) => {
              const items = d.items.filter((i) => i.category !== 'transport' && slotFor(i, d.items) === p.slot).sort((a, b) => Number(b.category === 'hotel') - Number(a.category === 'hotel'));
              if (!items.length) return null;
              return (
                <section key={p.slot} className="overflow-hidden rounded-[26px] bg-surface ring-1 ring-line">
                  <header className={`px-5 py-4 ${p.dark ? 'text-white' : 'text-[#14130f]'}`} style={{ background: p.gradient }}>
                    <h3 className="text-lg font-semibold tracking-tight">{p.label}</h3>
                  </header>
                  <ul className="divide-y divide-line">
                    {items.map((i) => {
                      const id = `s${day}-${d.items.indexOf(i)}`;
                      return (
                      <li key={id} id={id} className="flex scroll-mt-24 gap-3.5 px-5 py-3.5">
                        <PlacePhoto photo={i.photo} author={i.photo_author} n={numbers.get(id)} />
                        {i.visited && <Check className="mt-1 size-4 shrink-0 text-accent" aria-label="Visited" />}
                        <div>
                          <p className="font-medium">{i.category === 'hotel' ? `Staying at ${i.place_name}` : i.place_name}</p>
                          {i.notes && <p className="text-sm text-ink-2">{i.notes}</p>}
                        </div>
                      </li>
                      );
                    })}
                  </ul>
                </section>
              );
            })}
          </motion.div>
        )}
        {!group && <section className="mt-16 rounded-[30px] bg-night px-7 py-10 text-center text-white sm:px-12">
          <p className="serif-accent text-[clamp(2rem,4vw,3rem)] leading-tight">Want a trip like this?</p>
          <p className="mx-auto mt-3 max-w-md text-white/65">Tell Wander where, when and your budget. Your days, stays and a map are ready in about 20 seconds, and every stop is yours to change.</p>
          <PlanButton variant="light" arrow className="mt-7" prefill={{ destination: t.destination, days: t.days_count, travellers: t.travellers }}>Plan a trip like this</PlanButton>
        </section>}
      </main>
    </>
  );
}
