'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowLeft, BookOpen, Download, Drumstick, Leaf, MessagesSquare, Share2, Users } from 'lucide-react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { Suspense, useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/Button';
import { AccountMenu } from '@/components/home/AccountMenu';
import { Logo } from '@/components/Logo';
import { RevealWords } from '@/components/Reveal';
import { DestinationBackdrop } from '@/components/media/KenBurns';
import { AvaDrawer } from '@/components/trip/AvaDrawer';
import { BudgetHeader } from '@/components/trip/BudgetHeader';
import { DayPlan } from '@/components/trip/DayPlan';
import { FoodNearby, type Coords } from '@/components/trip/FoodNearby';
import { GettingThere } from '@/components/trip/GettingThere';
import { ShareDialog } from '@/components/trip/ShareDialog';
import { TripGroupDialog } from '@/components/trip/TripGroup';
import { Split } from '@/components/trip/Split';
import { TripBuddies } from '@/components/social/Buddies';
import { Stays } from '@/components/trip/Stays';
import { TipsPanel } from '@/components/trip/TipsPanel';
import { Today } from '@/components/trip/Today';
import { downloadTripPass } from '@/lib/tripPass';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { shortDate } from '@/lib/format';
import type { NoticeAction } from '@/lib/notice';
import type { Tips, TripDetail } from '@/lib/types';
import { useChatEvents, type ChatEvent } from '@/lib/dm';

type Tab = 'plan' | 'stays' | 'travel' | 'food' | 'split' | 'buddies' | 'tips';
const TABS: { id: Tab; label: string }[] = [
  { id: 'plan', label: 'Day by day' },
  { id: 'stays', label: 'Stays' },
  { id: 'travel', label: 'Getting there' },
  { id: 'food', label: 'Food near me' },
  { id: 'split', label: 'Split costs' },
  { id: 'buddies', label: 'Travel buddies' },
  { id: 'tips', label: 'Local tips' },
];

// The trip id is only known per request, so the part that reads it sits inside Suspense
// and the rest of the route can still prerender as a static shell.
export default function TripPage() {
  return (
    <Suspense fallback={<div className="min-h-dvh bg-night" />}>
      <TripRoute />
    </Suspense>
  );
}

function TripRoute() {
  const { status } = useAuth();
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  useEffect(() => { if (status === 'signedOut') router.replace('/login'); }, [status, router]);
  if (status !== 'signedIn') return <div className="min-h-dvh bg-night" />;
  return <Trip id={id} />;
}

function Trip({ id }: { id: string }) {
  const trip = useQuery({
    queryKey: ['trip', id], queryFn: () => api<TripDetail>(`/trips/${id}`),
    // a long trip's later bases are still being planned: check every few seconds until they're in
    refetchInterval: (q) => (q.state.data?.build?.status === 'building' ? 4000 : false),
  });
  const onTripEvent = useCallback((e: ChatEvent) => { if (e.type === 'trip_updated' && e.trip_id === id) void trip.refetch(); }, [id, trip]);
  useChatEvents(onTripEvent);
  const [tab, setTab] = useState<Tab>('plan');
  const [coords, setCoords] = useState<Coords | null>(null);
  const [notice, setNotice] = useState<{ text: string; action?: NoticeAction; at: number } | null>(null);
  const [sharing, setSharing] = useState(false);
  const [grouping, setGrouping] = useState(false);
  const qc = useQueryClient();
  const notify = useCallback((text: string, action?: NoticeAction) => setNotice({ text, action, at: Date.now() }), []);
  useEffect(() => {
    if (!notice) return;
    const t = setTimeout(() => setNotice(null), notice.action ? 8000 : 6000);
    return () => clearTimeout(t);
  }, [notice]);

  if (trip.isPending) return <div className="min-h-dvh bg-night" />;
  if (trip.isError) {
    return (
      <main id="main" tabIndex={-1} className="grid min-h-dvh place-items-center px-6 text-center">
        <div>
          <h1 className="display text-4xl">We couldn&apos;t open this trip.</h1>
          <p className="mt-4 text-ink-2">{trip.error.message}</p>
          <div className="mt-8 flex justify-center gap-3">
            <Button onClick={() => trip.refetch()}>Try again</Button>
            <Link href="/home" className="inline-flex h-11 items-center rounded-full px-5 text-[15px] font-medium ring-1 ring-line">Back home</Link>
          </div>
        </div>
      </main>
    );
  }

  const t = trip.data;
  const when = t.start_date ? `${shortDate(t.start_date)} – ${t.end_date ? shortDate(t.end_date) : ''}` : 'Dates not set';

  return (
    <>
      <header className="grain relative isolate h-[58svh] min-h-[420px] overflow-hidden bg-night text-white">
        <DestinationBackdrop destination={t.destination} />
        <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/10 to-black/30" />
        {/* keeps the title readable over bright photos */}
        <div className="absolute inset-0 bg-[linear-gradient(90deg,rgba(7,9,10,0.55)_0%,rgba(7,9,10,0.2)_50%,transparent_75%)]" />
        <nav className="relative z-10 mx-auto flex max-w-6xl items-center justify-between px-5 pt-5 sm:px-8">
          <div className="flex items-center gap-3">
            <Link href="/home" aria-label="Back to home" className="grid size-10 place-items-center rounded-full bg-white/15 ring-1 ring-white/20 backdrop-blur-md transition-colors hover:bg-white/25">
              <ArrowLeft className="size-[18px]" />
            </Link>
            <span className="hidden sm:block"><Logo href="/home" tone="light" /></span>
          </div>
          <div className="flex items-center gap-2">
            {[
              { label: 'Group', icon: MessagesSquare, onClick: () => setGrouping(true) },
              { label: 'Share', icon: Share2, onClick: () => setSharing(true) },
              { label: 'Trip pass', icon: Download, onClick: () => { downloadTripPass(t, qc.getQueryData<Tips>(['tips', t.id])); notify('Trip pass saved — it opens without internet. Open Local tips first to include them.'); } },
            ].map((a) => (
              <button key={a.label} type="button" onClick={a.onClick} className="flex h-10 items-center gap-2 rounded-full bg-white/15 px-3.5 text-sm font-medium ring-1 ring-white/20 backdrop-blur-md transition-colors hover:bg-white/25">
                <a.icon className="size-4" /><span className="hidden sm:inline">{a.label}</span>
              </button>
            ))}
            <Link href={`/trip/${t.id}/story`} className="flex h-10 items-center gap-2 rounded-full bg-white/15 px-3.5 text-sm font-medium ring-1 ring-white/20 backdrop-blur-md transition-colors hover:bg-white/25">
              <BookOpen className="size-4" /><span className="hidden sm:inline">Story</span>
            </Link>
            <AccountMenu />
          </div>
        </nav>
        <div className="absolute inset-x-0 bottom-0 z-10 mx-auto max-w-6xl px-6 pb-28 sm:px-8">
          <p className="eyebrow text-white/70">{when} · {t.days_count} {t.days_count === 1 ? 'day' : 'days'}</p>
          <h1 className="display mt-3 text-[clamp(3rem,10vw,7rem)] [filter:drop-shadow(0_4px_24px_rgba(0,0,0,0.35))]">
            <RevealWords text={t.destination} />
          </h1>
          <div className="mt-4 flex flex-wrap gap-2">
            {(t.travellers ?? 1) > 1 && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-sm ring-1 ring-white/20 backdrop-blur-md">
                <Users className="size-3.5" />{t.travellers} travellers · costs for everyone
              </span>
            )}
            {t.diet && t.diet !== 'any' && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-sm ring-1 ring-white/20 backdrop-blur-md">
                {t.diet === 'veg' ? <Leaf className="size-3.5" /> : <Drumstick className="size-3.5" />}{t.diet === 'veg' ? 'Vegetarian' : 'Non-veg'}
              </span>
            )}
            {(t.preferences ?? []).slice(0, 4).map((p) => (
              <span key={p} className="rounded-full bg-white/15 px-3 py-1 text-sm capitalize ring-1 ring-white/20 backdrop-blur-md">{p}</span>
            ))}
          </div>
        </div>
      </header>

      <main id="main" tabIndex={-1} className="relative z-10 mx-auto -mt-20 max-w-6xl px-4 pb-32 sm:px-6">
        <motion.div initial={{ opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 1, delay: 0.2 }}>
          <BudgetHeader trip={t} />
        </motion.div>

        <div className="sticky top-3 z-30 -mx-4 mt-10 overflow-x-auto px-4 pb-2 sm:mx-0 sm:flex sm:justify-center sm:px-0">
          <div className="glass inline-flex w-max rounded-full p-1.5 ring-1 ring-line shadow-[0_12px_40px_-20px_rgba(0,0,0,0.35)]" role="tablist">
            {TABS.map((x) => (
              <button key={x.id} role="tab" aria-selected={tab === x.id} onClick={() => setTab(x.id)} className="relative h-10 whitespace-nowrap rounded-full px-4 text-[15px] font-medium sm:px-5">
                {tab === x.id && <motion.span layoutId="trip-tab" className="absolute inset-0 rounded-full bg-ink" transition={{ type: 'spring', stiffness: 400, damping: 34 }} />}
                <span className={`relative ${tab === x.id ? 'text-bg' : 'text-ink-2'}`}>{x.label}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="mt-10 px-2">
          <AnimatePresence mode="wait">
            <motion.div key={tab} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.4 }}>
              {tab === 'plan' && <><Today trip={t} onNotice={notify} /><DayPlan trip={t} onNotice={notify} /></>}
              {tab === 'stays' && <Stays trip={t} />}
              {tab === 'travel' && <GettingThere trip={t} />}
              {tab === 'food' && <FoodNearby trip={t} coords={coords} onCoords={setCoords} />}
              {tab === 'split' && <Split trip={t} />}
              {tab === 'buddies' && <TripBuddies trip={t} />}
              {tab === 'tips' && <TipsPanel trip={t} />}
            </motion.div>
          </AnimatePresence>
        </div>
      </main>

      <AvaDrawer trip={t} coords={coords} onCoords={setCoords} onNotice={notify} />
      <AnimatePresence>{sharing && <ShareDialog trip={t} onClose={() => setSharing(false)} />}</AnimatePresence>
      <AnimatePresence>{grouping && <TripGroupDialog trip={t} onClose={() => setGrouping(false)} />}</AnimatePresence>

      <AnimatePresence>
        {notice && (
          <motion.div
            key={notice.at}
            role="status"
            initial={{ opacity: 0, y: 30 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 20 }}
            className="fixed inset-x-4 bottom-24 z-[65] mx-auto flex max-w-lg items-center gap-4 rounded-2xl bg-ink px-5 py-4 text-[15px] text-bg shadow-2xl sm:bottom-28"
          >
            <span className="min-w-0 flex-1">{notice.text}</span>
            {notice.action && (
              <button
                type="button"
                onClick={() => { notice.action?.run(); setNotice(null); }}
                className="shrink-0 rounded-full bg-bg/15 px-4 py-1.5 text-sm font-semibold text-bg transition-colors hover:bg-bg/25"
              >
                {notice.action.label}
              </button>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
