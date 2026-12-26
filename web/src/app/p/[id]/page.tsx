'use client';

import { useQuery } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowUp, Flag, Loader2, Trash2 } from 'lucide-react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { Suspense, useState } from 'react';
import { ErrorState } from '@/components/ErrorState';
import { Avatar } from '@/components/social/Avatar';
import { PostCard } from '@/components/social/PostCard';
import { ReportDialog } from '@/components/social/ReportDialog';
import { SocialGate } from '@/components/social/SocialGate';
import { api } from '@/lib/api';
import { ago, type Post, type PostComment, type ProfileView } from '@/lib/social';

function Comments({ postId, me }: { postId: string; me: ProfileView }) {
  const q = useQuery({ queryKey: ['comments', postId], queryFn: () => api<{ comments: PostComment[] }>(`/social/posts/${postId}/comments`) });
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reporting, setReporting] = useState<string | null>(null);

  async function send() {
    const body = text.trim();
    if (!body || sending) return;
    setSending(true); setError(null);
    try {
      await api(`/social/posts/${postId}/comments`, { method: 'POST', body: { body } });
      setText(''); await q.refetch();
    } catch (e) { setError(e instanceof Error ? e.message : 'Couldn’t post that.'); } finally { setSending(false); }
  }

  return (
    <section className="mt-4 rounded-[26px] bg-surface p-4 ring-1 ring-line" aria-label="Comments">
      {q.isPending ? <Loader2 className="mx-auto my-6 size-5 animate-spin text-ink-3" />
        : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} retrying={q.isFetching} />
        : q.data.comments.length === 0 ? <p className="py-6 text-center text-ink-2">No comments yet. Say something kind.</p>
        : (
          <ul className="space-y-4">
            <AnimatePresence initial={false}>
              {q.data.comments.map((c) => (
                <motion.li key={c.id} layout initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="group flex gap-3">
                  <Link href={`/u/${c.author.username}`}><Avatar who={c.author} size={34} /></Link>
                  <div className="min-w-0 flex-1">
                    <p className="text-[15px] leading-snug"><Link href={`/u/${c.author.username}`} className="mr-1.5 font-semibold">{c.author.username}</Link><span className="whitespace-pre-line break-words">{c.body}</span></p>
                    <p className="mt-0.5 text-xs text-ink-3">{ago(c.created_at)}</p>
                  </div>
                  {c.can_delete ? (
                    <button type="button" aria-label="Delete comment" onClick={async () => { await api(`/social/comments/${c.id}`, { method: 'DELETE' }); void q.refetch(); }}
                      className="grid size-8 place-items-center rounded-full text-ink-3 opacity-100 hover:bg-ink/5 sm:opacity-0 sm:group-hover:opacity-100"><Trash2 className="size-4" /></button>
                  ) : c.author.username !== me.username && (
                    <button type="button" aria-label="Report comment" onClick={() => setReporting(c.id)}
                      className="grid size-8 place-items-center rounded-full text-ink-3 opacity-100 hover:bg-ink/5 sm:opacity-0 sm:group-hover:opacity-100"><Flag className="size-4" /></button>
                  )}
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
        )}
      <form onSubmit={(e) => { e.preventDefault(); void send(); }} className="mt-4 flex items-center gap-3 border-t border-line pt-4">
        <Avatar who={me} size={34} />
        <input value={text} onChange={(e) => setText(e.target.value.slice(0, 1000))} placeholder={`Add a comment as ${me.username}…`} aria-label="Add a comment" className="min-w-0 flex-1 bg-transparent text-[15px] outline-none" />
        <button type="submit" disabled={!text.trim() || sending} aria-label="Post comment" className="grid size-9 place-items-center rounded-full bg-ink text-bg disabled:opacity-25">
          {sending ? <Loader2 className="size-4 animate-spin" /> : <ArrowUp className="size-4" />}
        </button>
      </form>
      {error && <p className="mt-2 text-sm text-danger">{error}</p>}
      {reporting && <ReportDialog target={{ type: 'comment', id: reporting }} onClose={() => setReporting(null)} />}
    </section>
  );
}

function PostView({ id, me }: { id: string; me: ProfileView }) {
  const router = useRouter();
  const q = useQuery({
    queryKey: ['post', id],
    queryFn: () => api<{ post: Post }>(`/social/posts/${id}`),
    // a video still being processed: check again every few seconds until it's ready
    refetchInterval: (query) => (query.state.data?.post.status === 'processing' ? 4000 : false),
  });
  if (q.isPending) return <div className="mx-auto mt-4 aspect-[4/5] max-w-[560px] animate-pulse rounded-[26px] bg-surface-2" />;
  if (q.isError) {
    return (q.error as { status?: number }).status === 404
      ? <section className="mx-auto mt-20 max-w-md text-center"><p className="serif-accent text-4xl">This post isn’t available.</p><p className="mt-3 text-ink-2">It may have been deleted, or it’s from a private account.</p></section>
      : <ErrorState className="mx-auto mt-10 max-w-xl" error={q.error} onRetry={() => q.refetch()} retrying={q.isFetching} />;
  }
  return (
    <div className="mx-auto max-w-[560px] pt-2">
      <PostCard key={q.data.post.status} post={q.data.post} onDeleted={() => router.push(`/u/${me.username}`)} />
      <Comments postId={id} me={me} />
    </div>
  );
}

function Route() {
  const { id } = useParams<{ id: string }>();
  return <SocialGate>{(me) => <PostView id={id} me={me} />}</SocialGate>;
}

export default function PostPage() {
  return <Suspense fallback={<div className="min-h-dvh bg-bg" />}><Route /></Suspense>;
}
