'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { Ban, Flag, Loader2, Lock, MapPin, MoreHorizontal, UserCheck, X } from 'lucide-react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { Suspense, useEffect, useRef, useState } from 'react';
import { ErrorState } from '@/components/ErrorState';
import { Avatar } from '@/components/social/Avatar';
import { EditProfile } from '@/components/social/EditProfile';
import { PostGrid } from '@/components/social/PostGrid';
import { ReportDialog } from '@/components/social/ReportDialog';
import { SocialGate } from '@/components/social/SocialGate';
import { allPosts, useLoadMore, usePostPages } from '@/components/social/useInfinite';
import { api } from '@/lib/api';
import { compact, type ProfileCard, type ProfileView } from '@/lib/social';

function PeopleSheet({ title, path, onClose }: { title: string; path: string; onClose: () => void }) {
  const q = useQuery({ queryKey: ['people-list', path], queryFn: () => api<{ people: ProfileCard[] }>(path) });
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k); }, [onClose]);
  return (
    <motion.div className="fixed inset-0 z-[90] grid place-items-end bg-black/50 backdrop-blur-sm sm:place-items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} onClick={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()} initial={{ y: 40 }} animate={{ y: 0 }} className="flex max-h-[80dvh] w-full max-w-md flex-col rounded-t-[28px] bg-bg sm:rounded-[28px]">
        <header className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="font-semibold">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-9 place-items-center rounded-full hover:bg-ink/5"><X className="size-5" /></button>
        </header>
        <div className="overflow-y-auto p-2">
          {q.isPending ? <Loader2 className="mx-auto my-8 size-5 animate-spin text-ink-3" />
            : q.isError ? <p className="p-6 text-center text-ink-2">{q.error.message}</p>
            : q.data.people.length ? q.data.people.map((p) => (
              <Link key={p.username} href={`/u/${p.username}`} onClick={onClose} className="flex items-center gap-3 rounded-2xl px-3 py-2.5 hover:bg-surface">
                <Avatar who={p} size={42} /><span className="min-w-0"><span className="block truncate font-semibold">{p.username}</span><span className="block truncate text-sm text-ink-3">{p.display_name}</span></span>
              </Link>
            )) : <p className="p-6 text-center text-ink-2">Nobody here yet.</p>}
        </div>
      </motion.div>
    </motion.div>
  );
}

function Requests({ onChange }: { onChange: () => void }) {
  const q = useQuery({ queryKey: ['follow-requests'], queryFn: () => api<{ people: ProfileCard[] }>('/social/follow-requests') });
  if (!q.data?.people.length) return null;
  async function answer(u: string, accept: boolean) {
    await api(`/social/follow-requests/${u}`, { method: accept ? 'POST' : 'DELETE' });
    void q.refetch(); onChange();
  }
  return (
    <section className="mt-8 rounded-[24px] bg-surface p-4 ring-1 ring-line" aria-label="Follow requests">
      <h2 className="px-1 text-[15px] font-semibold">Follow requests <span className="text-ink-3">· {q.data.people.length}</span></h2>
      <ul className="mt-2 divide-y divide-line">
        {q.data.people.map((p) => (
          <li key={p.username} className="flex items-center gap-3 px-1 py-2.5">
            <Link href={`/u/${p.username}`} className="flex min-w-0 flex-1 items-center gap-3"><Avatar who={p} size={38} /><span className="truncate font-medium">{p.username}</span></Link>
            <button type="button" onClick={() => void answer(p.username, true)} className="h-8 rounded-full bg-ink px-4 text-sm font-semibold text-bg">Confirm</button>
            <button type="button" onClick={() => void answer(p.username, false)} className="h-8 rounded-full px-3 text-sm text-ink-2 ring-1 ring-line">Delete</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function OptionsMenu({ p, onBlocked, onReport }: { p: ProfileView; onBlocked: () => void; onReport: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);
  const item = 'flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-[15px] text-danger hover:bg-surface-2';
  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-label="More options" aria-expanded={open} className="grid size-10 place-items-center rounded-full ring-1 ring-line hover:bg-ink/5"><MoreHorizontal className="size-5" /></button>
      {open && (
        <div role="menu" className="absolute right-0 top-12 z-20 w-56 rounded-2xl bg-surface p-1.5 shadow-[0_20px_50px_-20px_rgba(0,0,0,0.45)] ring-1 ring-line">
          <button type="button" role="menuitem" className={item} onClick={async () => {
            if (!window.confirm(`Block ${p.username}? They won’t be able to find your profile or posts, and you’ll stop following each other.`)) return;
            await api(`/social/users/${p.username}/block`, { method: 'POST' }); setOpen(false); onBlocked();
          }}><Ban className="size-4" />Block</button>
          <button type="button" role="menuitem" className={item} onClick={() => { setOpen(false); onReport(); }}><Flag className="size-4" />Report</button>
        </div>
      )}
    </div>
  );
}

function Profile({ username }: { username: string }) {
  const qc = useQueryClient();
  const router = useRouter();
  const q = useQuery({ queryKey: ['profile', username], queryFn: () => api<{ profile: ProfileView }>(`/social/users/${encodeURIComponent(username)}`) });
  const p = q.data?.profile;
  const grid = usePostPages(['profile-posts', username], `/social/users/${encodeURIComponent(username)}/posts`, !!p?.can_view_posts);
  const gridPosts = allPosts(grid);
  const gridEnd = useLoadMore(grid);
  const [sheet, setSheet] = useState<'followers' | 'following' | null>(null);
  const [editing, setEditing] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [busy, setBusy] = useState(false);

  if (q.isPending) return <div className="mx-auto mt-6 h-48 max-w-3xl animate-pulse rounded-[28px] bg-surface-2" />;
  if (q.isError || blocked) {
    return (q.error as { status?: number } | null)?.status === 404 || blocked
      ? <section className="mx-auto mt-20 max-w-md text-center"><p className="serif-accent text-4xl">This profile isn’t available.</p><p className="mt-3 text-ink-2">The link may be broken, or the account may have been removed.</p><Link href="/explore" className="mt-6 inline-block text-accent underline">Explore travellers</Link></section>
      : <ErrorState className="mx-auto mt-10 max-w-xl" error={q.error} onRetry={() => q.refetch()} retrying={q.isFetching} />;
  }
  if (!p) return null;

  async function toggleFollow() {
    if (!p) return;
    setBusy(true);
    try {
      await api(`/social/users/${p.username}/follow`, { method: p.follow_status ? 'DELETE' : 'POST' });
      await Promise.all([q.refetch(), qc.invalidateQueries({ queryKey: ['feed'] })]);
      void grid.refetch();
    } finally { setBusy(false); }
  }
  const followLabel = p.follow_status === 'accepted' ? 'Following' : p.follow_status === 'pending' ? 'Requested' : p.follows_you ? 'Follow back' : 'Follow';
  const stat = (n: number, label: string, onClick?: () => void) => (
    <button type="button" onClick={onClick} disabled={!onClick || !p.can_view_posts} className="text-left disabled:cursor-default">
      <span className="block text-[18px] font-semibold tabular-nums">{compact(n)}</span><span className="text-sm text-ink-2">{label}</span>
    </button>
  );

  return (
    <div className="mx-auto max-w-3xl">
      <motion.header initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="flex flex-col gap-6 pt-4 sm:flex-row sm:items-center sm:gap-10">
        <Avatar who={p} size={112} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-[26px] font-semibold tracking-tight">{p.username}</h1>
            {p.is_private && <Lock className="size-4 text-ink-3" aria-label="Private account" />}
            {p.follows_you && <span className="rounded-full bg-surface-2 px-2.5 py-0.5 text-xs text-ink-2">Follows you</span>}
          </div>
          <div className="mt-4 flex gap-8">
            {stat(p.counts.posts, p.counts.posts === 1 ? 'post' : 'posts')}
            {stat(p.counts.followers, 'followers', () => setSheet('followers'))}
            {stat(p.counts.following, 'following', () => setSheet('following'))}
          </div>
          <div className="mt-4">
            <p className="font-semibold">{p.display_name}</p>
            {p.home_city && <p className="mt-0.5 flex items-center gap-1 text-sm text-ink-3"><MapPin className="size-3.5" />{p.home_city}</p>}
            {p.bio && <p className="mt-1.5 whitespace-pre-line text-[15px] leading-snug">{p.bio}</p>}
            {p.travel_styles.length > 0 && <div className="mt-3 flex flex-wrap gap-1.5">{p.travel_styles.map((s) => <span key={s} className="rounded-full bg-surface-2 px-2.5 py-1 text-[12px] capitalize text-ink-2">{s}</span>)}</div>}
          </div>
          <div className="mt-5 flex items-center gap-2">
            {p.is_me ? (
              <button type="button" onClick={() => setEditing(true)} className="h-10 rounded-full px-5 text-[15px] font-medium ring-1 ring-line hover:bg-ink/5">Edit profile</button>
            ) : (
              <>
                <button type="button" onClick={toggleFollow} disabled={busy}
                  className={`inline-flex h-10 items-center gap-1.5 rounded-full px-6 text-[15px] font-semibold transition-colors disabled:opacity-60 ${p.follow_status ? 'ring-1 ring-line hover:bg-ink/5' : 'bg-ink text-bg'}`}>
                  {busy ? <Loader2 className="size-4 animate-spin" /> : p.follow_status === 'accepted' && <UserCheck className="size-4" />}{followLabel}
                </button>
                <button type="button" onClick={async () => {
                  const r = await api<{ conversation: { id: string } }>('/dm/conversations/direct', { method: 'POST', body: { username: p.username } });
                  router.push(`/messages?c=${r.conversation.id}`);
                }} className="h-10 rounded-full px-5 text-[15px] font-semibold ring-1 ring-line hover:bg-ink/5">Message</button>
                <OptionsMenu p={p} onBlocked={() => setBlocked(true)} onReport={() => setReporting(true)} />
              </>
            )}
          </div>
        </div>
      </motion.header>

      {p.is_me && <Requests onChange={() => void q.refetch()} />}

      <div className="mt-10 border-t border-line pt-6">
        {!p.can_view_posts ? (
          <div className="py-16 text-center"><Lock className="mx-auto size-8 text-ink-3" /><p className="mt-4 font-semibold">This account is private</p><p className="mt-1 text-ink-2">Follow to see their photos and videos.</p></div>
        ) : grid.isPending ? (
          <div className="grid grid-cols-3 gap-1.5">{Array.from({ length: 6 }).map((_, i) => <div key={i} className="aspect-square animate-pulse rounded-xl bg-surface-2" />)}</div>
        ) : gridPosts.length ? (
          <>
            <PostGrid posts={gridPosts} />
            <div ref={gridEnd} className="grid h-14 place-items-center text-ink-3">{grid.isFetchingNextPage && <Loader2 className="size-5 animate-spin" />}</div>
          </>
        ) : (
          <p className="py-16 text-center text-ink-2">{p.is_me ? 'Share your first moment from the road with the + button.' : 'No posts yet.'}</p>
        )}
      </div>

      {sheet && <PeopleSheet title={sheet === 'followers' ? 'Followers' : 'Following'} path={`/social/users/${p.username}/${sheet}`} onClose={() => setSheet(null)} />}
      {editing && <EditProfile me={p} onClose={() => setEditing(false)} />}
      {reporting && <ReportDialog target={{ type: 'user', username: p.username }} onClose={() => setReporting(false)} />}
    </div>
  );
}

function Route() {
  const { username } = useParams<{ username: string }>();
  return <SocialGate>{() => <Profile key={username} username={decodeURIComponent(username)} />}</SocialGate>;
}

// The username is only known per request; it's read inside Suspense so the rest can prerender.
export default function ProfilePage() {
  return <Suspense fallback={<div className="min-h-dvh bg-bg" />}><Route /></Suspense>;
}
