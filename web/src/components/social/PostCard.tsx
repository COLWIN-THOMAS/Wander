'use client';

import { useQueryClient } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { AlertTriangle, Heart, Link2, Loader2, MapPin, MessageCircle, MoreHorizontal, Plane, Send, Trash2, Flag } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { ago, compact, type Post } from '@/lib/social';
import { Avatar } from './Avatar';
import { MediaCarousel } from './MediaCarousel';
import { ReportDialog } from './ReportDialog';
import { ShareToChat } from '../messages/ShareToChat';
import { useMe } from './hooks';

function Menu({ post, onDeleted, onReport }: { post: Post; onDeleted: () => void; onReport: () => void }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);
  const item = 'flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-[15px] hover:bg-surface-2';
  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-label="Post options" aria-expanded={open} className="grid size-9 place-items-center rounded-full text-ink-2 hover:bg-ink/5">
        <MoreHorizontal className="size-5" />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-10 z-20 w-56 rounded-2xl bg-surface p-1.5 shadow-[0_20px_50px_-20px_rgba(0,0,0,0.45)] ring-1 ring-line">
          <button type="button" role="menuitem" className={item} onClick={async () => {
            try { await navigator.clipboard.writeText(`${window.location.origin}/p/${post.id}`); setCopied(true); setTimeout(() => setOpen(false), 700); } catch { /* blocked */ }
          }}><Link2 className="size-4" />{copied ? 'Link copied' : 'Copy link'}</button>
          {post.is_mine ? (
            <button type="button" role="menuitem" className={`${item} text-danger`} onClick={async () => {
              if (!window.confirm('Delete this post? This can’t be undone.')) return;
              await api(`/social/posts/${post.id}`, { method: 'DELETE' });
              setOpen(false); onDeleted();
            }}><Trash2 className="size-4" />Delete post</button>
          ) : (
            <button type="button" role="menuitem" className={`${item} text-danger`} onClick={() => { setOpen(false); onReport(); }}><Flag className="size-4" />Report post</button>
          )}
        </div>
      )}
    </div>
  );
}

/** One post: who and where, the photos/videos, like/comment/share, caption and a peek at comments. */
export function PostCard({ post, onDeleted }: { post: Post; onDeleted?: () => void }) {
  const qc = useQueryClient();
  const [liked, setLiked] = useState(post.liked_by_me);
  const [likes, setLikes] = useState(post.like_count);
  const [expanded, setExpanded] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [gone, setGone] = useState(false);
  const [sharing, setSharing] = useState(false);
  const me = useMe().data?.profile;

  async function toggleLike(force?: boolean) {
    const next = force ?? !liked;
    if (next === liked) return;
    setLiked(next); setLikes((n) => n + (next ? 1 : -1)); // instant; the server confirms
    try {
      const r = await api<{ liked_by_me: boolean; like_count: number }>(`/social/posts/${post.id}/like`, { method: next ? 'POST' : 'DELETE' });
      setLiked(r.liked_by_me); setLikes(r.like_count);
    } catch {
      setLiked(!next); setLikes((n) => n + (next ? -1 : 1));
    }
  }

  if (gone) return null;
  const caption = post.caption ?? '';
  const long = caption.length > 140;
  return (
    <motion.article initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}
      className="overflow-hidden rounded-[26px] bg-surface ring-1 ring-line">
      {post.hidden && (
        <p role="status" className="bg-danger/10 px-4 py-2 text-[13px] font-medium text-danger">
          A moderator hid this post after reports - only you can see it. You can delete it from the menu.
        </p>
      )}
      <header className="flex items-center gap-3 px-4 py-3">
        <Link href={`/u/${post.author.username}`} className="flex min-w-0 flex-1 items-center gap-3">
          <Avatar who={post.author} size={38} />
          <span className="min-w-0">
            <span className="block truncate text-[15px] font-semibold tracking-tight">{post.author.username}</span>
            {(post.place || post.trip) && (
              <span className="flex items-center gap-1 truncate text-[13px] text-ink-3"><MapPin className="size-3" />{post.place ?? post.trip?.destination}</span>
            )}
          </span>
        </Link>
        <span className="text-[13px] text-ink-3">{ago(post.created_at)}</span>
        <Menu post={post} onDeleted={() => { setGone(true); onDeleted?.(); void qc.invalidateQueries({ queryKey: ['social-me'] }); }} onReport={() => setReporting(true)} />
      </header>

      {post.status === 'ready' || post.media.some((m) => m.url) ? (
        <MediaCarousel media={post.media} alt={caption.slice(0, 120) || `A post by ${post.author.display_name}`} onDoubleTap={() => void toggleLike(true)} />
      ) : (
        <div className="grid aspect-square place-items-center bg-surface-2 text-center text-ink-2">
          {post.status === 'failed'
            ? <p className="flex max-w-xs flex-col items-center gap-2 px-6"><AlertTriangle className="size-6 text-danger" />We couldn’t process this video. Try posting a shorter one (up to 90 seconds).</p>
            : <p className="flex flex-col items-center gap-2"><Loader2 className="size-6 animate-spin" />Getting your video ready…<span className="text-sm text-ink-3">Only you can see it until it’s done.</span></p>}
        </div>
      )}

      <div className="px-4 pb-4 pt-2">
        <div className="-ml-2 flex items-center">
          <button type="button" onClick={() => void toggleLike()} aria-pressed={liked} aria-label={liked ? 'Unlike' : 'Like'} className="grid size-10 place-items-center rounded-full">
            <motion.span key={String(liked)} initial={{ scale: 0.6 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 500, damping: 14 }}>
              <Heart className={`size-[25px] ${liked ? 'fill-[#ff3b5c] text-[#ff3b5c]' : 'text-ink'}`} strokeWidth={1.9} />
            </motion.span>
          </button>
          <Link href={`/p/${post.id}`} aria-label="Comments" className="grid size-10 place-items-center rounded-full"><MessageCircle className="size-[24px]" strokeWidth={1.9} /></Link>
          {me && post.status === 'ready' && <button type="button" onClick={() => setSharing(true)} aria-label="Send to a chat" className="grid size-10 place-items-center rounded-full"><Send className="size-[22px]" strokeWidth={1.9} /></button>}
          {post.trip?.share_token && (
            <Link href={`/t/${post.trip.share_token}`} className="ml-auto inline-flex h-8 items-center gap-1.5 rounded-full bg-accent-soft px-3 text-[13px] font-medium text-accent">
              <Plane className="size-3.5" />See the {post.trip.days}-day plan
            </Link>
          )}
        </div>
        {likes > 0 && <p className="mt-1 text-[15px] font-semibold tabular-nums">{compact(likes)} {likes === 1 ? 'like' : 'likes'}</p>}
        {caption && (
          <p className="mt-1 whitespace-pre-line text-[15px] leading-snug">
            <Link href={`/u/${post.author.username}`} className="mr-1.5 font-semibold">{post.author.username}</Link>
            {long && !expanded ? <>{caption.slice(0, 140).trimEnd()}… <button type="button" onClick={() => setExpanded(true)} className="text-ink-3">more</button></> : caption}
          </p>
        )}
        {post.comment_count > 0 && (
          <Link href={`/p/${post.id}`} className="mt-1.5 block text-[15px] text-ink-3">
            {post.comment_count === 1 ? 'View 1 comment' : `View all ${post.comment_count} comments`}
          </Link>
        )}
      </div>
      {reporting && <ReportDialog target={{ type: 'post', id: post.id }} onClose={() => setReporting(false)} />}
      {sharing && me && <ShareToChat postId={post.id} me={me} onClose={() => setSharing(false)} />}
    </motion.article>
  );
}
