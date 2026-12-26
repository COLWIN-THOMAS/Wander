import { cacheLife } from 'next/cache';
import type { PublicTrip } from './types';

/** Where the website's server reaches the API (the browser uses NEXT_PUBLIC_API_URL). */
export const API_INTERNAL = (process.env.API_INTERNAL_URL ?? process.env.NEXT_PUBLIC_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');
export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL ?? 'http://localhost:3000').replace(/\/$/, '');

/** A shared trip, for link previews. Null if the link is off or the API is unreachable. */
export async function publicTrip(token: string): Promise<PublicTrip | null> {
  'use cache';
  cacheLife('minutes'); // previews may lag an edit by a few minutes; that's fine
  if (!/^[A-Za-z0-9_-]{16,64}$/.test(token)) return null;
  try {
    const res = await fetch(`${API_INTERNAL}/public/trips/${token}`, { signal: AbortSignal.timeout(4000) });
    return res.ok ? ((await res.json()) as PublicTrip) : null;
  } catch {
    return null;
  }
}

export function tripTitle(t: PublicTrip): string {
  const who = t.traveller ? `${t.traveller}’s` : 'A';
  return `${who} ${t.days_count}-day ${t.destination} trip`;
}

export function tripHighlights(t: PublicTrip, n = 4): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const d of t.days) for (const i of d.items) {
    if (i.category === 'attraction' && !seen.has(i.place_name)) { seen.add(i.place_name); out.push(i.place_name); }
  }
  return out.slice(0, n);
}
