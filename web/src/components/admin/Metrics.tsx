'use client';

import { useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';

type M = {
  days: number;
  funnel: { signed_up: number; made_a_plan: number; came_back: number };
  plans: { created: number; failed: number; failure_rate: number; failure_reasons: Record<string, number>; median_seconds: number | null };
  top_destinations: [string, number][];
  budget_styles: Record<string, number>;
  ai: { spend_usd: number; per_plan_usd: number | null; by_kind: Record<string, number> };
  engagement: Record<string, number>;
  daily_active: { day: string; users: number }[];
  price_reports: { place?: string; destination?: string; estimate?: number; actual?: number | null }[];
  accounts_total: number;
};

function Stat({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <div className="rounded-2xl bg-surface p-4 ring-1 ring-line">
      <p className="text-[13px] text-ink-3">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums tracking-tight">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-ink-3">{hint}</p>}
    </div>
  );
}

function Bars({ rows }: { rows: [string, number][] }) {
  const max = Math.max(1, ...rows.map((r) => r[1]));
  if (!rows.length) return <p className="text-sm text-ink-3">Nothing yet.</p>;
  return (
    <ul className="space-y-1.5">
      {rows.map(([k, v]) => (
        <li key={k} className="grid grid-cols-[120px_1fr_40px] items-center gap-3 text-sm">
          <span className="truncate">{k}</span>
          <span className="h-2.5 rounded-full bg-accent" style={{ width: `${(v / max) * 100}%` }} />
          <span className="text-right tabular-nums text-ink-2">{v}</span>
        </li>
      ))}
    </ul>
  );
}

const pct = (a: number, b: number) => (b ? `${Math.round((a / b) * 100)}%` : '–');
const usd = (n: number | null) => (n == null ? '–' : `$${n.toFixed(n < 1 ? 3 : 2)}`);

/** The numbers that matter, last 30 days, from our own events table. */
export function Metrics() {
  const q = useQuery({ queryKey: ['admin-metrics'], queryFn: () => api<M>('/admin/metrics?days=30') });
  if (q.isPending) return <div className="mt-6 h-60 animate-pulse rounded-[24px] bg-surface-2" />;
  if (q.isError) return <p className="mt-6 text-danger">{q.error.message}</p>;
  const m = q.data;
  const reports = m.price_reports;
  return (
    <div className="mt-6 space-y-8">
      <section>
        <h2 className="mb-3 font-semibold">Funnel · last {m.days} days</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Stat label="Signed up" value={m.funnel.signed_up} hint={`${m.accounts_total} accounts in all`} />
          <Stat label="Made a plan" value={m.funnel.made_a_plan} hint={`${pct(m.funnel.made_a_plan, m.funnel.signed_up)} of sign-ups`} />
          <Stat label="Came back another day" value={m.funnel.came_back} hint={`${pct(m.funnel.came_back, m.funnel.made_a_plan)} of planners`} />
          <Stat label="Plans made" value={m.plans.created} hint={`median ${m.plans.median_seconds ?? '–'}s to build`} />
        </div>
      </section>
      <section className="grid gap-6 md:grid-cols-2">
        <div>
          <h2 className="mb-3 font-semibold">Top destinations</h2>
          <Bars rows={m.top_destinations} />
        </div>
        <div>
          <h2 className="mb-3 font-semibold">Budgets</h2>
          <Bars rows={Object.entries(m.budget_styles)} />
          <h2 className="mb-3 mt-6 font-semibold">Plans that failed · {Math.round(m.plans.failure_rate * 100)}%</h2>
          <Bars rows={Object.entries(m.plans.failure_reasons)} />
        </div>
      </section>
      <section>
        <h2 className="mb-3 font-semibold">AI cost</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Stat label="Spent" value={usd(m.ai.spend_usd)} />
          <Stat label="Per plan" value={usd(m.ai.per_plan_usd)} />
          {Object.entries(m.ai.by_kind).slice(0, 2).map(([k, v]) => <Stat key={k} label={`On ${k}`} value={usd(v)} />)}
        </div>
      </section>
      <section className="grid gap-6 md:grid-cols-2">
        <div>
          <h2 className="mb-3 font-semibold">What people do</h2>
          <Bars rows={Object.entries(m.engagement).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]).map(([k, v]) => [k.replace(/_/g, ' '), v])} />
        </div>
        <div>
          <h2 className="mb-3 font-semibold">Daily active (14 days)</h2>
          <Bars rows={m.daily_active.map((d) => [d.day.slice(5), d.users])} />
        </div>
      </section>
      <section>
        <h2 className="mb-3 font-semibold">“Price wrong?” reports</h2>
        {reports.length ? (
          <ul className="divide-y divide-line rounded-2xl bg-surface ring-1 ring-line">
            {reports.map((r, i) => (
              <li key={i} className="flex justify-between gap-3 px-4 py-2.5 text-sm">
                <span className="truncate">{r.place} · {r.destination}</span>
                <span className="shrink-0 tabular-nums text-ink-2">planned ₹{Math.round(r.estimate ?? 0)}{r.actual != null ? ` · really ₹${Math.round(r.actual)}` : ''}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-ink-3">None yet.</p>}
      </section>
    </div>
  );
}
