'use client';

import { Compass, Loader2 } from 'lucide-react';
import Link from 'next/link';
import { ErrorState } from '@/components/ErrorState';
import { PostCard } from '@/components/social/PostCard';
import { SocialGate } from '@/components/social/SocialGate';
import { allPosts, useLoadMore, usePostPages } from '@/components/social/useInfinite';

function Feed() {
  const feed = usePostPages(['feed'], '/social/feed');
  const feedPosts = allPosts(feed);
  const feedEnd = useLoadMore(feed);
  if (feed.isPending) return <div className="mx-auto max-w-[560px] space-y-6 pt-4">{[0, 1].map((i) => <div key={i} className="aspect-[4/5] animate-pulse rounded-[26px] bg-surface-2" />)}</div>;
  if (feed.isError) return <ErrorState className="mx-auto mt-10 max-w-xl" error={feed.error} onRetry={() => feed.refetch()} retrying={feed.isFetching} />;
  if (!feedPosts.length) {
    return (
      <section className="mx-auto mt-16 max-w-md text-center">
        <p className="serif-accent text-4xl">Your feed is waiting.</p>
        <p className="mt-4 text-ink-2">Follow travellers whose trips you love, or share your first moment from the road with the + button.</p>
        <Link href="/explore" className="mt-8 inline-flex h-12 items-center gap-2 rounded-full bg-ink px-6 font-medium text-bg"><Compass className="size-5" />Find travellers</Link>
      </section>
    );
  }
  return (
    <div className="mx-auto max-w-[560px] space-y-6 pt-2">
      {feedPosts.map((p) => <PostCard key={p.id} post={p} />)}
      <div ref={feedEnd} className="grid h-16 place-items-center text-ink-3">
        {feed.isFetchingNextPage ? <Loader2 className="size-5 animate-spin" /> : !feed.hasNextPage ? <span className="text-sm">You’re all caught up.</span> : null}
      </div>
    </div>
  );
}

export default function FeedPage() {
  return <SocialGate>{() => <Feed />}</SocialGate>;
}
