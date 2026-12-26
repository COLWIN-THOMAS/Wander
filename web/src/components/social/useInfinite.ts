'use client';

import { useInfiniteQuery } from '@tanstack/react-query';
import { useEffect, useRef } from 'react';
import { api } from '@/lib/api';
import type { PostPage } from '@/lib/social';

/** Cursor-paged posts. Pair with useLoadMore to fetch the next page as the end scrolls into view. */
export function usePostPages(key: unknown[], path: string, enabled = true) {
  return useInfiniteQuery({
    queryKey: key,
    queryFn: ({ pageParam }) => api<PostPage>(`${path}${pageParam ? `${path.includes('?') ? '&' : '?'}cursor=${encodeURIComponent(pageParam)}` : ''}`),
    initialPageParam: '' as string,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled,
  });
}

export function allPosts(q: ReturnType<typeof usePostPages>) {
  return q.data?.pages.flatMap((p) => p.posts) ?? [];
}

/** A ref for an element at the end of a list; when it nears the screen, the next page loads. */
export function useLoadMore(q: { hasNextPage?: boolean; isFetchingNextPage: boolean; fetchNextPage: () => unknown }) {
  const ref = useRef<HTMLDivElement>(null);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = q;
  useEffect(() => {
    const el = ref.current;
    if (!el || !hasNextPage) return;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting && !isFetchingNextPage) void fetchNextPage(); }, { rootMargin: '800px' });
    io.observe(el);
    return () => io.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);
  return ref;
}
