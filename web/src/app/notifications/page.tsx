'use client';

import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query';
import { Bell, Loader2 } from 'lucide-react';
import Link from 'next/link';
import { useCallback, useEffect } from 'react';
import { ErrorState } from '@/components/ErrorState';
import { Avatar } from '@/components/social/Avatar';
import { SocialGate } from '@/components/social/SocialGate';
import { useLoadMore } from '@/components/social/useInfinite';
import { api } from '@/lib/api';
import { useChatEvents, type ChatEvent } from '@/lib/dm';
import { ago, mediaUrl, type ProfileCard } from '@/lib/social';

type Note = {
  id: string; kind: 'like' | 'comment' | 'follow' | 'follow_request' | 'follow_accepted' | 'group_invite' | 'trip_invite';
  actor: ProfileCard; post_id: string | null; thumb_url: string | null; conversation_id: string | null;
  text: string | null; created_at: string; read: boolean;
};
type Page = { notifications: Note[]; next_cursor: string | null };

function what(n: Note): string {
  switch (n.kind) {
    case 'like': return 'liked your post.';
    case 'comment': return `commented: “${n.text ?? ''}”`;
    case 'follow': return 'started following you.';
    case 'follow_request': return 'asked to follow you.';
    case 'follow_accepted': return 'accepted your follow request.';
    case 'trip_invite': return `added you to the ${n.text ?? 'trip'} group - open it to see the plan.`;
    case 'group_invite': return `added you to ${n.text ? `“${n.text}”` : 'a group chat'}.`;
  }
}

function href(n: Note): string {
  if (n.post_id) return `/p/${n.post_id}`;
  if (n.conversation_id) return `/messages?c=${n.conversation_id}`;
  if (n.kind === 'follow_request') return `/u/${n.actor.username}?requests=1`;
  return `/u/${n.actor.username}`;
}

function Notifications() {
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ['notifications'],
    queryFn: ({ pageParam }) => api<Page>(`/notifications${pageParam ? `?cursor=${encodeURIComponent(pageParam)}` : ''}`),
    initialPageParam: '' as string,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const end = useLoadMore(list);
  // seeing the list marks everything read (the badge clears)
  useEffect(() => {
    if (!list.data) return;
    void api('/notifications/read', { method: 'POST' }).then(() => qc.invalidateQueries({ queryKey: ['notif-unread'] })).catch(() => {});
  }, [list.data, qc]);
  const onEvent = useCallback((e: ChatEvent) => { if (e.type === 'notification') void list.refetch(); }, [list]);
  useChatEvents(onEvent);

  if (list.isPending) return <div className="mx-auto max-w-xl space-y-3 pt-4">{[0, 1, 2].map((i) => <div key={i} className="h-16 animate-pulse rounded-2xl bg-surface-2" />)}</div>;
  if (list.isError) return <ErrorState className="mx-auto mt-10 max-w-xl" error={list.error} onRetry={() => list.refetch()} retrying={list.isFetching} />;
  const items = list.data.pages.flatMap((p) => p.notifications);
  if (!items.length) {
    return (
      <section className="mx-auto mt-16 max-w-md text-center">
        <span className="mx-auto grid size-20 place-items-center rounded-full ring-2 ring-ink"><Bell className="size-9" strokeWidth={1.5} /></span>
        <p className="mt-5 text-xl font-semibold">Nothing yet</p>
        <p className="mt-1 text-ink-2">Likes, comments, new followers and trip invites will show up here.</p>
      </section>
    );
  }
  return (
    <div className="mx-auto max-w-xl pt-2">
      <h1 className="display mb-4 text-3xl">Notifications</h1>
      <ul className="space-y-1">
        {items.map((n) => (
          <li key={n.id}>
            <Link href={href(n)} className={`flex items-center gap-3 rounded-2xl px-3 py-3 transition-colors hover:bg-ink/5 ${n.read ? '' : 'bg-accent-soft/50'}`}>
              <Avatar who={n.actor} size={44} />
              <p className="min-w-0 flex-1 text-[15px] leading-snug">
                <span className="font-semibold">{n.actor.username}</span> <span className="text-ink-2">{what(n)}</span>
                <span className="ml-1.5 whitespace-nowrap text-[13px] text-ink-3">{ago(n.created_at)}</span>
              </p>
              {n.thumb_url && (
                // eslint-disable-next-line @next/next/no-img-element -- small thumbnail of the post
                <img src={mediaUrl(n.thumb_url) ?? ''} alt="" className="size-11 shrink-0 rounded-lg object-cover" />
              )}
            </Link>
          </li>
        ))}
      </ul>
      <div ref={end} className="grid h-14 place-items-center text-ink-3">{list.isFetchingNextPage && <Loader2 className="size-5 animate-spin" />}</div>
    </div>
  );
}

export default function NotificationsPage() {
  return <SocialGate>{() => <Notifications />}</SocialGate>;
}
