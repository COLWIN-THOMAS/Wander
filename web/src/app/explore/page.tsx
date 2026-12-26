'use client';

import { useQuery } from '@tanstack/react-query';
import { Loader2, Search, X } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { ErrorState } from '@/components/ErrorState';
import { Avatar } from '@/components/social/Avatar';
import { FindBuddies } from '@/components/social/Buddies';
import { PostGrid } from '@/components/social/PostGrid';
import { SocialGate } from '@/components/social/SocialGate';
import { allPosts, useLoadMore, usePostPages } from '@/components/social/useInfinite';
import { api } from '@/lib/api';
import type { ProfileCard } from '@/lib/social';

function Explore() {
  const [q, setQ] = useState('');
  const [term, setTerm] = useState('');
  useEffect(() => { const t = setTimeout(() => setTerm(q.trim()), 250); return () => clearTimeout(t); }, [q]);
  const people = useQuery({ queryKey: ['people', term], queryFn: () => api<{ people: ProfileCard[] }>(`/social/search?q=${encodeURIComponent(term)}`), enabled: term.length > 0, staleTime: 30_000 });
  const grid = usePostPages(['explore'], '/social/explore');
  const gridPosts = allPosts(grid);
  const gridEnd = useLoadMore(grid);
  return (
    <div className="mx-auto max-w-4xl">
      <div className="relative mx-auto max-w-xl">
        <label className="flex h-12 items-center gap-3 rounded-full bg-surface px-5 ring-1 ring-line focus-within:ring-2 focus-within:ring-accent">
          <Search className="size-[18px] text-ink-3" />
          <input value={q} onChange={(e) => setQ(e.target.value.slice(0, 40))} placeholder="Search travellers" aria-label="Search travellers" className="min-w-0 flex-1 bg-transparent text-[16px] outline-none" />
          {people.isFetching ? <Loader2 className="size-4 animate-spin text-ink-3" /> : q && <button type="button" onClick={() => setQ('')} aria-label="Clear"><X className="size-4 text-ink-3" /></button>}
        </label>
        {term && (
          <div className="absolute inset-x-0 top-14 z-30 overflow-hidden rounded-[22px] bg-surface shadow-[0_24px_60px_-24px_rgba(0,0,0,0.4)] ring-1 ring-line">
            {people.data?.people.length ? people.data.people.map((p) => (
              <Link key={p.username} href={`/u/${p.username}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-surface-2">
                <Avatar who={p} size={40} />
                <span className="min-w-0"><span className="block truncate font-semibold">{p.username}</span><span className="block truncate text-sm text-ink-3">{p.display_name}</span></span>
              </Link>
            )) : !people.isFetching && <p className="px-5 py-4 text-sm text-ink-3">No travellers found for “{term}”.</p>}
          </div>
        )}
      </div>
      <FindBuddies />
      <h1 className="mt-10 text-[22px] font-semibold tracking-tight">From the road</h1>
      <div className="mt-4">
        {grid.isPending ? <div className="grid grid-cols-3 gap-1.5">{Array.from({ length: 9 }).map((_, i) => <div key={i} className="aspect-square animate-pulse rounded-xl bg-surface-2" />)}</div>
          : grid.isError ? <ErrorState error={grid.error} onRetry={() => grid.refetch()} retrying={grid.isFetching} />
          : gridPosts.length ? <PostGrid posts={gridPosts} />
          : <p className="py-16 text-center text-ink-2">No public posts yet. Be the first to share a moment from your trip.</p>}
        <div ref={gridEnd} className="grid h-14 place-items-center text-ink-3">{grid.isFetchingNextPage && <Loader2 className="size-5 animate-spin" />}</div>
      </div>
    </div>
  );
}

export default function ExplorePage() {
  return <SocialGate>{() => <Explore />}</SocialGate>;
}
