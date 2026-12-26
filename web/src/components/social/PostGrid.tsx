'use client';

import { Copy, Heart, Loader2, MessageCircle, Play } from 'lucide-react';
import Link from 'next/link';
import { compact, mediaUrl, type Post } from '@/lib/social';

/** The square photo grid of a profile or Explore. */
export function PostGrid({ posts }: { posts: Post[] }) {
  return (
    <div className="grid grid-cols-3 gap-1 sm:gap-1.5">
      {posts.map((p) => {
        const m = p.media[0];
        return (
          <Link key={p.id} href={`/p/${p.id}`} className="group relative aspect-square overflow-hidden rounded-md bg-surface-2 sm:rounded-xl" aria-label={`Open post by ${p.author.username}`}>
            {m?.thumb_url
              // eslint-disable-next-line @next/next/no-img-element -- grid thumbnail from our media store
              ? <img src={mediaUrl(m.thumb_url) ?? undefined} alt="" loading="lazy" decoding="async" className="size-full object-cover transition-transform duration-700 group-hover:scale-105" />
              : <span className="grid size-full place-items-center text-ink-3">{p.status === 'failed' ? '!' : <Loader2 className="size-5 animate-spin" />}</span>}
            <span className="absolute right-2 top-2 text-white drop-shadow">
              {p.media.length > 1 ? <Copy className="size-4" /> : m?.kind === 'video' ? <Play className="size-4 fill-white" /> : null}
            </span>
            <span className="absolute inset-0 hidden items-center justify-center gap-5 bg-black/35 font-semibold text-white group-hover:flex">
              <span className="flex items-center gap-1.5"><Heart className="size-5 fill-white" />{compact(p.like_count)}</span>
              <span className="flex items-center gap-1.5"><MessageCircle className="size-5 fill-white" />{compact(p.comment_count)}</span>
            </span>
          </Link>
        );
      })}
    </div>
  );
}
