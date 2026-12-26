'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowRight, Plus, UserPlus, X } from 'lucide-react';
import { useState } from 'react';
import { Button } from '../Button';
import { api } from '@/lib/api';
import { inr } from '@/lib/format';
import type { Expense, SplitSummary, TripDetail } from '@/lib/types';
import { ErrorState } from '@/components/ErrorState';

const AVATAR = ['#1f4d3c', '#c4622d', '#5b3a6e', '#2a6f97', '#a0522d', '#3e7c59', '#8a3b5c', '#4b5563'];

export function Avatar({ name, i, size = 36 }: { name: string; i: number; size?: number }) {
  return (
    <span className="grid shrink-0 place-items-center rounded-full font-semibold text-white" style={{ background: AVATAR[i % AVATAR.length], width: size, height: size, fontSize: size * 0.4 }}>
      {name[0]?.toUpperCase()}
    </span>
  );
}

function Companions({ trip }: { trip: TripDetail }) {
  const qc = useQueryClient();
  const [name, setName] = useState('');
  const names = trip.companions ?? [];
  const save = useMutation({
    mutationFn: (list: string[]) => api(`/trips/${trip.id}/companions`, { method: 'PUT', body: { names: list } }),
    onSuccess: () => {
      setName('');
      void qc.invalidateQueries({ queryKey: ['trip', trip.id] });
      void qc.invalidateQueries({ queryKey: ['split', trip.id] });
    },
  });
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="flex h-10 items-center gap-2 rounded-full bg-surface pl-1 pr-4 ring-1 ring-line"><Avatar name="You" i={0} size={32} /> You</span>
      {names.map((n, i) => (
        <span key={n} className="flex h-10 items-center gap-2 rounded-full bg-surface pl-1 pr-1.5 ring-1 ring-line">
          <Avatar name={n} i={i + 1} size={32} /> {n}
          <button type="button" aria-label={`Remove ${n}`} onClick={() => save.mutate(names.filter((x) => x !== n))} className="grid size-7 place-items-center rounded-full text-ink-3 hover:bg-ink/5 hover:text-ink">
            <X className="size-3.5" />
          </button>
        </span>
      ))}
      <form onSubmit={(e) => { e.preventDefault(); if (name.trim()) save.mutate([...names, name.trim()]); }} className="flex h-10 items-center rounded-full bg-surface-2 pl-3 pr-1">
        <UserPlus className="size-4 text-ink-3" />
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Add a friend" maxLength={40} aria-label="Friend's name" className="w-32 bg-transparent px-2 text-[15px] outline-none" />
        <button type="submit" disabled={!name.trim() || save.isPending} className="h-8 rounded-full bg-ink px-3 text-sm font-medium text-bg disabled:opacity-25">Add</button>
      </form>
    </div>
  );
}

function AddExpense({ trip, people }: { trip: TripDetail; people: string[] }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [amount, setAmount] = useState('');
  const [note, setNote] = useState('');
  const [payer, setPayer] = useState('You');
  const [among, setAmong] = useState<string[]>(people);
  const add = useMutation({
    mutationFn: () => api(`/tracker/${trip.id}/expense`, {
      method: 'POST',
      body: { amount: Number(amount), note: note.trim() || null, paid_by: payer, split_between: among.length === people.length ? null : among },
    }),
    onSuccess: () => {
      setAmount(''); setNote(''); setOpen(false);
      for (const k of [['split', trip.id], ['expenses', trip.id], ['trip', trip.id], ['trips']]) void qc.invalidateQueries({ queryKey: k });
    },
  });
  const valid = Number(amount) > 0 && among.length > 0;
  if (!open) return <Button variant="primary" arrow onClick={() => { setAmong(people); setOpen(true); }}>Add a shared expense</Button>;
  return (
    <motion.form initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} onSubmit={(e) => { e.preventDefault(); if (valid) add.mutate(); }} className="w-full rounded-[24px] bg-surface p-5 ring-1 ring-line">
      <div className="flex flex-wrap gap-3">
        <label className="flex h-12 items-center gap-1 rounded-2xl bg-surface-2 px-4">
          <span className="text-ink-3">₹</span>
          <input autoFocus inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ''))} placeholder="Amount" aria-label="Amount" className="w-28 bg-transparent text-lg tabular-nums outline-none" />
        </label>
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="What for? (dinner, cab…)" maxLength={80} aria-label="What for" className="h-12 min-w-48 flex-1 rounded-2xl bg-surface-2 px-4 text-[15px] outline-none" />
      </div>
      <p className="mt-4 text-sm text-ink-3">Paid by</p>
      <div className="mt-2 flex flex-wrap gap-2">
        {people.map((p) => (
          <button key={p} type="button" onClick={() => setPayer(p)} aria-pressed={payer === p} className={`h-9 rounded-full px-4 text-sm font-medium ring-1 ring-inset ${payer === p ? 'bg-ink text-bg ring-ink' : 'ring-line'}`}>{p}</button>
        ))}
      </div>
      <p className="mt-4 text-sm text-ink-3">Split between</p>
      <div className="mt-2 flex flex-wrap gap-2">
        {people.map((p) => {
          const on = among.includes(p);
          return (
            <button key={p} type="button" onClick={() => setAmong(on ? among.filter((x) => x !== p) : [...among, p])} aria-pressed={on} className={`h-9 rounded-full px-4 text-sm font-medium ring-1 ring-inset ${on ? 'bg-accent text-accent-ink ring-accent' : 'ring-line text-ink-3'}`}>{p}</button>
          );
        })}
      </div>
      {add.isError && <p className="mt-3 text-sm text-danger">{add.error.message}</p>}
      <div className="mt-5 flex gap-2">
        <Button type="submit" loading={add.isPending} disabled={!valid}>Save</Button>
        <Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </motion.form>
  );
}

export function Split({ trip }: { trip: TripDetail }) {
  const split = useQuery({ queryKey: ['split', trip.id], queryFn: () => api<SplitSummary>(`/trips/${trip.id}/split`) });
  const expenses = useQuery({ queryKey: ['expenses', trip.id], queryFn: () => api<Expense[]>(`/tracker/${trip.id}/expenses`) });
  const people = ['You', ...(trip.companions ?? [])];
  const itemName = new Map(trip.days.flatMap((d) => d.items.map((i) => [i.id, i.place_name] as const)));
  const solo = people.length === 1;

  return (
    <div>
      <h2 className="text-[28px] font-semibold tracking-[-0.035em]">Travelling together</h2>
      <p className="mt-1 max-w-xl text-ink-2">Add who&apos;s coming, note who paid for what, and see exactly who owes whom — in as few payments as possible.</p>
      <div className="mt-6"><Companions trip={trip} /></div>

      {solo ? (
        <p className="mt-8 rounded-[28px] border border-dashed border-line p-8 text-center text-ink-2">Add a friend above to start splitting costs.</p>
      ) : split.isError || expenses.isError ? (
        <ErrorState
          className="mt-8"
          error={split.error ?? expenses.error}
          onRetry={() => { void split.refetch(); void expenses.refetch(); }}
          retrying={split.isFetching || expenses.isFetching}
        />
      ) : (
        <>
          <div className="mt-8 grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
            <section className="rounded-[28px] bg-surface p-6 ring-1 ring-line">
              <h3 className="font-semibold tracking-tight">Settle up</h3>
              {split.data && split.data.transfers.length ? (
                <ul className="mt-4 space-y-2">
                  <AnimatePresence>
                    {split.data.transfers.map((t, i) => (
                      <motion.li key={`${t.from}-${t.to}`} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.06 }} className="flex items-center gap-3 rounded-2xl bg-surface-2 px-4 py-3">
                        <Avatar name={t.from} i={people.indexOf(t.from)} size={30} />
                        <span className="font-medium">{t.from}</span>
                        <ArrowRight className="size-4 text-ink-3" />
                        <Avatar name={t.to} i={people.indexOf(t.to)} size={30} />
                        <span className="font-medium">{t.to}</span>
                        <span className="ml-auto text-lg font-semibold tabular-nums">{inr(t.amount)}</span>
                      </motion.li>
                    ))}
                  </AnimatePresence>
                </ul>
              ) : (
                <p className="mt-3 text-ink-2">{split.data?.total ? 'All square — nobody owes anyone.' : 'No shared expenses yet.'}</p>
              )}
            </section>
            <section className="rounded-[28px] bg-surface p-6 ring-1 ring-line">
              <h3 className="font-semibold tracking-tight">Everyone&apos;s share <span className="font-normal text-ink-3">· {inr(split.data?.total ?? 0)} total</span></h3>
              <ul className="mt-4 space-y-3">
                {people.map((p, i) => {
                  const net = split.data?.net[p] ?? 0;
                  return (
                    <li key={p} className="flex items-center gap-3">
                      <Avatar name={p} i={i} size={30} />
                      <div className="min-w-0 flex-1">
                        <p className="font-medium">{p}</p>
                        <p className="text-xs text-ink-3 tabular-nums">paid {inr(split.data?.paid[p] ?? 0)} · share {inr(split.data?.share[p] ?? 0)}</p>
                      </div>
                      <span className={`text-sm font-medium tabular-nums ${net > 0.5 ? 'text-accent' : net < -0.5 ? 'text-[#c4622d]' : 'text-ink-3'}`}>
                        {net > 0.5 ? `gets ${inr(net)}` : net < -0.5 ? `owes ${inr(-net)}` : 'square'}
                      </span>
                    </li>
                  );
                })}
              </ul>
            </section>
          </div>
          <div className="mt-6"><AddExpense key={people.join('|')} trip={trip} people={people} /></div>
        </>
      )}

      {expenses.data && expenses.data.length > 0 && (
        <section className="mt-10">
          <h3 className="font-semibold tracking-tight">All expenses</h3>
          <ul className="mt-3 divide-y divide-line overflow-hidden rounded-[24px] bg-surface ring-1 ring-line">
            {expenses.data.map((e) => (
              <li key={e.id} className="flex items-center gap-3 px-5 py-3.5">
                <Plus className="size-4 text-ink-3" />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{(e.itinerary_item_id && itemName.get(e.itinerary_item_id)) || e.category || 'Expense'}</p>
                  <p className="text-xs text-ink-3">
                    {e.paid_by ?? 'You'} paid{e.split_between ? ` · split with ${e.split_between.join(', ')}` : solo ? '' : ' · split with everyone'}
                    {e.logged_at ? ` · ${new Date(e.logged_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}` : ''}
                  </p>
                </div>
                <span className="font-semibold tabular-nums">{inr(e.amount)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
