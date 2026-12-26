import { useSyncExternalStore } from 'react';

/** Links into the planner that carry what's known (a destination, days, group size, budget), so
 * "Plan a trip like this" opens a filled-in form - and a sign-in on the way comes back to it. */
export type Prefill = { destination?: string | null; days?: number | null; travellers?: number | null; budget?: number | null };

export function planPath(p: Prefill = {}): string {
  const q = new URLSearchParams();
  if (p.destination) q.set('to', p.destination.slice(0, 100));
  if (p.days) q.set('days', String(Math.round(p.days)));
  if (p.travellers) q.set('people', String(Math.round(p.travellers)));
  if (p.budget) q.set('budget', String(Math.round(p.budget)));
  const s = q.toString();
  return s ? `/plan?${s}` : '/plan';
}

export function readPrefill(q: URLSearchParams): Prefill | null {
  const n = (k: string, lo: number, hi: number) => {
    const v = Number(q.get(k));
    return Number.isFinite(v) && v >= lo && v <= hi ? Math.round(v) : null;
  };
  const destination = (q.get('to') ?? '').trim().slice(0, 100) || null;
  const p = { destination, days: n('days', 1, 30), travellers: n('people', 1, 20), budget: n('budget', 1000, 10_000_000) };
  return Object.values(p).some((v) => v != null) ? p : null;
}

/** Only our own pages: "/plan?..." yes; "//evil.com" or "https://..." no. */
export function safeNext(raw: string | null | undefined): string | null {
  if (!raw || !raw.startsWith('/') || raw.startsWith('//') || raw.startsWith('/\\')) return null;
  return raw;
}

/** Where a "plan" button goes: straight to the planner when signed in, else sign up and come back. */
export function planHref(signedIn: boolean, p: Prefill = {}): string {
  const path = planPath(p);
  return signedIn ? path : `/signup?next=${encodeURIComponent(path)}`;
}

export function nextParam(): string | null {
  if (typeof window === 'undefined') return null;
  return safeNext(new URLSearchParams(window.location.search).get('next'));
}

const noop = () => () => {};

/** Keep "?next=" when switching between sign-in and sign-up (server render: plain path, no mismatch). */
export function useWithNext(path: string): string {
  const next = useSyncExternalStore(noop, nextParam, () => null);
  return next ? `${path}?next=${encodeURIComponent(next)}` : path;
}
