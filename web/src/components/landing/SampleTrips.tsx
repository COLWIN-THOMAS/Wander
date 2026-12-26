'use client';

import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, MapPin } from 'lucide-react';
import Link from 'next/link';
import { FadeUp } from '../Reveal';
import { api, photoUrl } from '@/lib/api';
import { inr } from '@/lib/format';
import type { SampleTrip } from '@/lib/types';

/** Real plans the app made, open to anyone: the fastest way to see what you'd get. */
export function SampleTrips() {
  const q = useQuery({
    queryKey: ['samples'],
    queryFn: () => api<{ samples: SampleTrip[] }>('/public/samples', { auth: false, timeoutMs: 8000 }),
    staleTime: 600_000,
    retry: 0,
  });
  const samples = q.data?.samples ?? [];
  if (!samples.length) return null; // nothing to show (or the API is down): the page reads fine without it

  return (
    <section className="bg-bg px-4 pb-24 sm:px-6 md:pb-32" aria-labelledby="samples-title">
      <FadeUp className="mx-auto max-w-6xl px-2">
        <p className="eyebrow text-accent">See a real plan</p>
        <h2 id="samples-title" className="display mt-4 max-w-2xl text-[clamp(2.2rem,4.6vw,3.6rem)]">Don’t take our word for it. Open one.</h2>
        <p className="mt-4 max-w-xl text-[17px] text-ink-2">These are trips Wander actually planned, every day, every stop, every rupee. No sign-up needed to look around.</p>
      </FadeUp>
      <div className="mx-auto mt-12 grid max-w-6xl gap-5 md:grid-cols-2">
        {samples.map((s, i) => (
          <FadeUp key={s.token} delay={i * 0.08}>
            <Link href={`/t/${s.token}`} className="group block overflow-hidden rounded-[30px] bg-surface ring-1 ring-line transition-shadow hover:shadow-[0_30px_70px_-35px_rgba(0,0,0,0.45)]">
              <div className="relative h-60 overflow-hidden bg-surface-2 sm:h-72">
                {s.photo && (
                  // eslint-disable-next-line @next/next/no-img-element -- signed links from our own API
                  <img src={photoUrl(s.photo)} alt="" loading="lazy" className="size-full object-cover transition-transform duration-700 group-hover:scale-[1.04]" />
                )}
                <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/10 to-transparent" />
                <div className="absolute inset-x-0 bottom-0 p-6 text-white">
                  <p className="text-[13px] text-white/70">{s.days_count} days · {s.travellers === 1 ? 'one traveller' : `${s.travellers} travellers`}</p>
                  <p className="text-[32px] font-semibold leading-tight tracking-[-0.03em]">{s.destination}</p>
                </div>
                {s.photo_author && <span className="absolute right-3 top-3 rounded-full bg-black/40 px-2 py-0.5 text-[10px] text-white/80 backdrop-blur-sm">Photo: {s.photo_author}</span>}
              </div>
              <div className="flex items-end justify-between gap-4 p-6">
                <div className="min-w-0">
                  <p className="text-[15px] text-ink-2"><span className="font-semibold text-ink">{inr(s.estimated_total)}</span> all in · stays, food, sights, transport</p>
                  <p className="mt-2 flex items-start gap-1.5 text-[14px] text-ink-3"><MapPin className="mt-0.5 size-3.5 shrink-0" /><span className="line-clamp-2">{s.highlights.join(' · ')}</span></p>
                </div>
                <span className="grid size-11 shrink-0 place-items-center rounded-full bg-ink text-bg transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" aria-hidden><ArrowUpRight className="size-5" /></span>
              </div>
            </Link>
          </FadeUp>
        ))}
      </div>
    </section>
  );
}
