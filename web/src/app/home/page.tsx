'use client';

import { useQuery } from '@tanstack/react-query';
import { motion } from 'motion/react';
import dynamic from 'next/dynamic';
import { useRouter } from 'next/navigation';
import { useEffect, useMemo } from 'react';
import { Button, ButtonLink } from '@/components/Button';
import { TripCard } from '@/components/home/TripCard';
import { WelcomeIntro } from '@/components/home/WelcomeIntro';
import { RevealWords } from '@/components/Reveal';
import { api } from '@/lib/api';
import { firstName, useAuth } from '@/lib/auth';
import { GUIDE } from '@/lib/brand';
import type { TripSummary, User } from '@/lib/types';
import { ErrorState } from '@/components/ErrorState';
import { AppBar } from '@/components/social/AppBar';

const Globe = dynamic(() => import('@/components/Globe'), { ssr: false });

function partOfDay(h: number) {
  if (h < 5) return 'Good night';
  if (h < 12) return 'Good morning';
  if (h < 17) return 'Good afternoon';
  return 'Good evening';
}

export default function HomePage() {
  const { status, user, bootError, retryBoot } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === 'signedOut') router.replace('/login');
  }, [status, router]);

  if (status === 'error') {
    return (
      <main id="main" tabIndex={-1} className="grid min-h-dvh place-items-center px-6 text-center">
        <div>
          <h1 className="display text-4xl">We can&apos;t reach Wander right now.</h1>
          <p className="mt-4 text-ink-2">{bootError}</p>
          <Button className="mt-8" onClick={retryBoot}>Try again</Button>
        </div>
      </main>
    );
  }
  if (status !== 'signedIn' || !user) return <div className="min-h-dvh bg-night" />;
  return <Dashboard user={user} />;
}

// Rendered only in the browser once signed in, so reading the clock here is safe.
function Dashboard({ user }: { user: User }) {
  const trips = useQuery({ queryKey: ['trips'], queryFn: () => api<TripSummary[]>('/trips') });
  const greeting = useMemo(() => partOfDay(new Date().getHours()), []);
  const today = useMemo(() => new Intl.DateTimeFormat('en-IN', { weekday: 'long', day: 'numeric', month: 'long' }).format(new Date()), []);
  const name = firstName(user);
  const list = trips.data ?? [];

  return (
    <>
      <WelcomeIntro name={name} />
      <AppBar />

      <main id="main" tabIndex={-1} className="mx-auto max-w-6xl px-6 pb-28 pt-16 sm:px-8 md:pt-24">
        <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.2 }} className="eyebrow text-ink-3">{today}</motion.p>
        <h1 className="display mt-5 text-[clamp(2.8rem,7vw,5.6rem)]">
          <RevealWords text={`${greeting}, ${name}.`} accent={[name]} stagger={0.07} delay={0.1} />
        </h1>
        <motion.p initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.6 }} className="mt-5 max-w-lg text-lg text-ink-2">
          Where shall we go next? {GUIDE} is ready when you are.
        </motion.p>

        <motion.section
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.5, duration: 1.1 }}
          className="grain relative isolate mt-14 overflow-hidden rounded-[32px] bg-night text-white"
        >
          <div className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(70%_90%_at_85%_50%,rgba(31,77,60,0.7),transparent_70%)]" />
          <div className="absolute inset-y-0 right-0 -z-10 hidden w-[55%] md:block"><Globe align="center" /></div>
          <div className="max-w-md px-8 py-12 sm:px-12 sm:py-16">
            <p className="eyebrow text-sand">New trip</p>
            <h2 className="mt-4 text-[clamp(2rem,4vw,3rem)] font-semibold leading-[1.02] tracking-[-0.04em]">
              Tell {GUIDE} where your heart is <span className="serif-accent">set.</span>
            </h2>
            <p className="mt-4 text-white/60">Budget, dates, veg or non-veg, the things you love — just chat like you would with a friend. {GUIDE} takes care of the rest.</p>
            <ButtonLink href="/plan" variant="light" size="lg" arrow className="mt-9">Start a conversation</ButtonLink>
          </div>
        </motion.section>

        <section className="mt-24">
          <div className="flex items-end justify-between">
            <h2 className="text-[28px] font-semibold tracking-[-0.035em]">Your trips</h2>
            {list.length > 0 && <span className="text-sm text-ink-3">{list.length} {list.length === 1 ? 'trip' : 'trips'}</span>}
          </div>
          {trips.isPending ? (
            <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {[0, 1, 2].map((i) => <div key={i} className="h-[300px] animate-pulse rounded-[26px] bg-surface-2" />)}
            </div>
          ) : trips.isError ? (
            <ErrorState className="mt-8" error={trips.error} onRetry={() => trips.refetch()} retrying={trips.isFetching} />
          ) : list.length === 0 ? (
            <div className="mt-8 rounded-[26px] border border-dashed border-line p-12 text-center">
              <p className="serif-accent text-3xl">Nothing planned yet.</p>
              <p className="mt-3 text-ink-2">Your first adventure is one conversation away.</p>
            </div>
          ) : (
            <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {list.map((t, i) => <TripCard key={t.id} trip={t} index={i} />)}
            </div>
          )}
        </section>
      </main>
    </>
  );
}
