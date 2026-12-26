'use client';

import { useQuery } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { Backpack, HandHeart, IndianRupee, Phone, ShieldAlert, ShieldCheck, UtensilsCrossed } from 'lucide-react';
import { api } from '@/lib/api';
import type { Tips, TripDetail } from '@/lib/types';
import { ErrorState } from '@/components/ErrorState';

function Card({ icon: Icon, title, children, tone = 'default', index }: { icon: React.ElementType; title: string; children: React.ReactNode; tone?: 'default' | 'warn' | 'night'; index: number }) {
  const shell = tone === 'night' ? 'bg-night text-white' : tone === 'warn' ? 'bg-[#fbeee6] text-[#3b1f12] dark:bg-[#2a1a12] dark:text-[#f6dccb]' : 'bg-surface ring-1 ring-line';
  return (
    <motion.section initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: index * 0.06, duration: 0.6 }} className={`rounded-[28px] p-6 ${shell}`}>
      <div className="flex items-center gap-2.5"><Icon className="size-5" strokeWidth={1.75} /><h3 className="font-semibold tracking-tight">{title}</h3></div>
      <div className="mt-4">{children}</div>
    </motion.section>
  );
}

const List = ({ items }: { items: string[] }) => (
  <ul className="space-y-2.5 text-[15px] leading-relaxed">{items.map((t, i) => <li key={i} className="flex gap-2.5"><span className="mt-2 size-1.5 shrink-0 rounded-full bg-current opacity-40" />{t}</li>)}</ul>
);

export function TipsPanel({ trip }: { trip: TripDetail }) {
  const tips = useQuery({ queryKey: ['tips', trip.id], queryFn: () => api<Tips>(`/trips/${trip.id}/tips`, { timeoutMs: 60_000 }), staleTime: Infinity, retry: 0 });
  if (tips.isPending) {
    return <div className="grid gap-4 md:grid-cols-2">{[0, 1, 2, 3].map((i) => <div key={i} className="h-56 animate-pulse rounded-[28px] bg-surface-2" />)}</div>;
  }
  if (tips.isError) {
    return (
      <ErrorState error={tips.error} onRetry={() => tips.refetch()} retrying={tips.isFetching} />
    );
  }
  const t = tips.data;
  return (
    <div>
      <h2 className="text-[28px] font-semibold tracking-[-0.035em]">Know before you go</h2>
      <p className="mt-1 max-w-2xl text-ink-2">{t.summary}</p>
      <div className="mt-8 grid gap-4 md:grid-cols-2">
        <Card icon={ShieldAlert} title="Scams to watch for" tone="warn" index={0}><List items={t.scams} /></Card>
        <Card icon={IndianRupee} title="Fair prices" index={1}>
          <ul className="divide-y divide-line text-[15px]">
            {t.fair_prices.map((p) => <li key={p.item} className="flex justify-between gap-4 py-2.5"><span className="text-ink-2">{p.item}</span><span className="text-right font-medium tabular-nums">{p.price}</span></li>)}
          </ul>
        </Card>
        <Card icon={ShieldCheck} title="Stay safe" index={2}><List items={t.safety} /></Card>
        <Card icon={HandHeart} title="Local customs" index={3}><List items={t.etiquette} /></Card>
        <Card icon={UtensilsCrossed} title="Must eat" index={4}><List items={t.must_eat} /></Card>
        <Card icon={Backpack} title="Pack" index={5}><List items={t.pack} /></Card>
      </div>
      <div className="mt-4" />
      <Card icon={Phone} title="Emergency numbers — work anywhere in India" tone="night" index={6}>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {t.emergency.map((e) => (
            <a key={e.number} href={`tel:${e.number.replace(/[^\d]/g, '')}`} className="flex items-center justify-between rounded-2xl bg-white/10 px-4 py-3 transition-colors hover:bg-white/15">
              <span className="text-sm text-white/70">{e.name}</span>
              <span className="text-lg font-semibold tabular-nums">{e.number}</span>
            </a>
          ))}
        </div>
      </Card>
    </div>
  );
}
