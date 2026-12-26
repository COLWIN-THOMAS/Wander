'use client';

import { motion } from 'motion/react';
import { Check } from 'lucide-react';
import { useState } from 'react';
import type { ConversationState } from '@/lib/types';

const PRESETS: Record<string, string[]> = {
  destination: ['Goa', 'Jaipur', 'Kerala backwaters', 'Leh, Ladakh', 'Varanasi', 'Rishikesh'],
  budget_total: ['₹15,000', '₹30,000', '₹50,000', '₹1 lakh'],
  days_count: ['A weekend', '3 days', '5 days', 'A week'],
};
const INTERESTS = ['Food', 'Adventure', 'Culture', 'Beaches', 'Nature', 'Nightlife', 'Shopping', 'Relaxed'];

function Chip({ children, onClick, on, delay = 0 }: { children: React.ReactNode; onClick: () => void; on?: boolean; delay?: number }) {
  return (
    <motion.button
      type="button"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay, duration: 0.4 }}
      onClick={onClick}
      aria-pressed={on}
      className={`inline-flex h-10 items-center gap-1.5 rounded-full px-4 text-[14px] font-medium ring-1 ring-inset transition-colors ${
        on ? 'bg-ink text-bg ring-ink' : 'bg-surface text-ink ring-line hover:bg-surface-2'
      }`}
    >
      {on && <Check className="size-3.5" strokeWidth={2.5} />}
      {children}
    </motion.button>
  );
}

function Interests({ onSend }: { onSend: (t: string) => void }) {
  const [picked, setPicked] = useState<string[]>([]);
  const [diet, setDiet] = useState<'veg' | 'non-veg' | 'both' | null>(null);
  const toggle = (x: string) => setPicked((p) => (p.includes(x) ? p.filter((y) => y !== x) : [...p, x]));
  const ready = picked.length > 0;
  function send() {
    const loves = `I love ${picked.map((p) => p.toLowerCase()).join(', ')}.`;
    const food = diet === 'veg' ? " I'm vegetarian." : diet === 'non-veg' ? ' I eat non-veg.' : diet === 'both' ? ' I eat anything.' : '';
    onSend(loves + food);
  }
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {INTERESTS.map((x, i) => <Chip key={x} on={picked.includes(x)} onClick={() => toggle(x)} delay={i * 0.03}>{x}</Chip>)}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="mr-1 text-sm text-ink-3">Food</span>
        {(['veg', 'non-veg', 'both'] as const).map((d) => (
          <Chip key={d} on={diet === d} onClick={() => setDiet(diet === d ? null : d)}>{d === 'veg' ? 'Vegetarian' : d === 'non-veg' ? 'Non-veg' : 'Anything'}</Chip>
        ))}
        <button
          type="button"
          disabled={!ready}
          onClick={send}
          className="ml-auto h-10 rounded-full bg-accent px-5 text-[14px] font-medium text-accent-ink transition-opacity disabled:opacity-30"
        >
          Done
        </button>
      </div>
    </div>
  );
}

function DatePick({ onSend }: { onSend: (t: string) => void }) {
  const [value, setValue] = useState('');
  const today = new Date().toISOString().slice(0, 10);
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label className="flex h-10 items-center gap-2 rounded-full bg-surface pl-4 pr-1 ring-1 ring-inset ring-line">
        <span className="text-sm text-ink-3">Start</span>
        <input type="date" min={today} value={value} onChange={(e) => setValue(e.target.value)} className="bg-transparent text-[14px] text-ink outline-none" />
        <button
          type="button"
          disabled={!value}
          onClick={() => onSend(`Starting ${new Date(value + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' })}`)}
          className="h-8 rounded-full bg-ink px-3 text-sm font-medium text-bg disabled:opacity-25"
        >
          Set
        </button>
      </label>
      <Chip onClick={() => onSend('Next weekend')}>Next weekend</Chip>
      <Chip onClick={() => onSend("I haven't decided the dates yet")}>Not decided yet</Chip>
    </div>
  );
}

export function QuickReplies({ state, nextField, onSend }: { state: ConversationState | null; nextField: string | null; onSend: (t: string) => void }) {
  if (state === 'CONFIRM') {
    return (
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => onSend('Yes, build my trip')}
          className="h-10 rounded-full bg-accent px-5 text-[14px] font-semibold text-white shadow-[0_8px_24px_-10px_rgba(0,0,0,0.5)] transition-transform active:scale-[0.97]">
          Build my plan
        </button>
        <Chip onClick={() => onSend('I want to change the budget')}>Change budget</Chip>
        <Chip onClick={() => onSend('I want to change the dates')}>Change dates</Chip>
      </div>
    );
  }
  if (!nextField) return null;
  if (nextField === 'preferences') return <Interests onSend={onSend} />;
  if (nextField === 'start_date') return <DatePick onSend={onSend} />;
  const list = PRESETS[nextField];
  if (!list) return null;
  return (
    <div className="flex flex-wrap gap-2">
      {list.map((x, i) => <Chip key={x} onClick={() => onSend(x)} delay={i * 0.04}>{x}</Chip>)}
    </div>
  );
}
