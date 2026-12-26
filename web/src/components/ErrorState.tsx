'use client';

import { CloudOff, Hourglass, RefreshCw, ServerCrash, WifiOff } from 'lucide-react';
import { ApiError } from '@/lib/api';
import { GUIDE } from '@/lib/brand';

/** Turns any failure into a calm, human sentence plus what to do about it. */
export function friendlyError(error: unknown): { title: string; detail: string; icon: React.ElementType } {
  const status = error instanceof ApiError ? error.status : -1;
  const raw = error instanceof Error ? error.message : '';
  if (status === 0 && /timed out/i.test(raw)) {
    return { title: 'This is taking longer than usual', detail: 'The connection may be slow. Give it another go.', icon: Hourglass };
  }
  if (status === 0) {
    return { title: 'You seem to be offline', detail: 'Check your internet connection, then try again. Your trip is saved.', icon: WifiOff };
  }
  if (status === 429) {
    return { title: 'Let’s take a short breather', detail: raw || 'You’ve asked a lot in a short time. Try again in a minute.', icon: Hourglass };
  }
  if (status === 503 && /short break/i.test(raw)) {
    // the day's AI budget is used up: say so plainly
    return { title: `${GUIDE} is taking a short break`, detail: raw, icon: Hourglass };
  }
  if (status === 503) {
    return { title: `${GUIDE} couldn’t finish that just now`, detail: 'The AI service was slow to answer. Please try again - nothing was lost.', icon: CloudOff };
  }
  if (status === 502 || status === 504) {
    return { title: `${GUIDE}’s sources are busy right now`, detail: 'Maps and travel data can be slow at peak times. Try again in a moment.', icon: CloudOff };
  }
  if (status >= 500) {
    return { title: 'Something slipped on our side', detail: 'It’s not you. Please try again; if it keeps happening, come back a little later.', icon: ServerCrash };
  }
  return { title: 'That didn’t work', detail: raw || 'Please try again.', icon: CloudOff };
}

/** The same thing as one chat line, e.g. "You seem to be offline. Check your internet connection…" */
export function chatError(error: unknown): string {
  const { title, detail } = friendlyError(error);
  return `${title}. ${detail} Tap retry on your message when you’re ready.`;
}

export function ErrorState({ error, onRetry, retrying, className = '' }: { error: unknown; onRetry?: () => void; retrying?: boolean; className?: string }) {
  const { title, detail, icon: Icon } = friendlyError(error);
  return (
    <div role="alert" className={`flex flex-col items-start gap-4 rounded-[28px] bg-surface p-7 ring-1 ring-line sm:flex-row sm:items-center ${className}`}>
      <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-surface-2 text-ink-2"><Icon className="size-[22px]" strokeWidth={1.75} /></span>
      <div className="min-w-0 flex-1">
        <p className="font-semibold tracking-tight">{title}</p>
        <p className="mt-1 text-[15px] text-ink-2">{detail}</p>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          disabled={retrying}
          className="inline-flex h-10 shrink-0 items-center gap-2 rounded-full bg-ink px-5 text-sm font-medium text-bg transition-opacity disabled:opacity-50"
        >
          <RefreshCw className={`size-4 ${retrying ? 'animate-spin' : ''}`} /> {retrying ? 'Trying…' : 'Try again'}
        </button>
      )}
    </div>
  );
}
