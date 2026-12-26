'use client';

import { useInfiniteQuery, useQuery, useQueryClient, type InfiniteData } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowLeft, ArrowUp, Ban, ChevronRight, Flag, Loader2, LogOut, Map as MapIcon, MoreHorizontal, Pencil, Trash2, UserMinus, UserPlus, Users, X } from 'lucide-react';
import Link from 'next/link';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { onSocketStatus, sendTyping, socketUp, useChatEvents, type ChatEvent, type ChatMessage, type ConversationDetail } from '@/lib/dm';
import { shortDate } from '@/lib/format';
import { mediaUrl, type ProfileView } from '@/lib/social';
import { Avatar } from '../social/Avatar';
import { ReportDialog } from '../social/ReportDialog';
import { PeoplePicker } from './PeoplePicker';

type Page = { messages: ChatMessage[]; next_cursor: string | null };
const dayFmt = new Intl.DateTimeFormat('en-IN', { weekday: 'long', day: 'numeric', month: 'long' });
const timeFmt = new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit' });

function dayLabel(iso: string) {
  const d = new Date(iso);
  const today = new Date();
  const y = new Date(); y.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return 'Today';
  if (d.toDateString() === y.toDateString()) return 'Yesterday';
  return dayFmt.format(d);
}

function Bubble({ m, group, onUnsend }: { m: ChatMessage; group: boolean; onUnsend: () => void }) {
  const mine = m.is_mine;
  return (
    <div className={`group flex items-end gap-2 ${mine ? 'justify-end' : 'justify-start'}`}>
      {!mine && group && m.sender && <Avatar who={m.sender} size={26} />}
      {mine && !m.unsent && !m.id.startsWith('tmp-') && (
        <button type="button" onClick={onUnsend} aria-label="Unsend" className="hidden size-7 place-items-center rounded-full text-ink-3 hover:bg-ink/5 group-hover:grid"><Trash2 className="size-3.5" /></button>
      )}
      <div className={`max-w-[75%] ${mine ? 'items-end' : 'items-start'} flex flex-col`}>
        {!mine && group && m.sender && <span className="mb-0.5 px-1 text-[11px] text-ink-3">{m.sender.display_name}</span>}
        {m.unsent ? (
          <span className="rounded-[20px] px-4 py-2 text-[14px] italic text-ink-3 ring-1 ring-line">Message unsent</span>
        ) : (
          <>
            {m.post && (m.post.unavailable ? (
              <span className="rounded-[18px] bg-surface-2 px-4 py-3 text-sm text-ink-3">This post isn’t available</span>
            ) : (
              <Link href={`/p/${m.post.id}`} className="mb-1 block w-56 overflow-hidden rounded-[18px] bg-surface ring-1 ring-line">
                <span className="flex items-center gap-2 px-3 py-2 text-[13px] font-semibold"><Avatar who={m.post.author} size={22} />{m.post.author.username}</span>
                {m.post.thumb_url && (
                  // eslint-disable-next-line @next/next/no-img-element -- shared post thumbnail
                  <img src={mediaUrl(m.post.thumb_url) ?? undefined} alt="" className="aspect-square w-full object-cover" loading="lazy" />
                )}
                {m.post.caption && <span className="line-clamp-2 block px-3 py-2 text-[13px] text-ink-2">{m.post.caption}</span>}
              </Link>
            ))}
            {m.body && (
              <span title={timeFmt.format(new Date(m.created_at))}
                className={`whitespace-pre-wrap break-words rounded-[20px] px-4 py-2 text-[15px] leading-snug ${mine ? 'bg-accent text-accent-ink' : 'bg-surface-2 text-ink'} ${m.id.startsWith('tmp-') ? 'opacity-60' : ''}`}>
                {m.body}
              </span>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function Menu({ c, me, onLeft, onChanged }: { c: ConversationDetail; me: ProfileView; onLeft: () => void; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [members, setMembers] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);
  const other = c.kind === 'direct' ? c.members[0] : null;
  const item = 'flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-[15px] hover:bg-surface-2';
  return (
    <div ref={ref} className="relative">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-label="Conversation options" aria-expanded={open} className="grid size-10 place-items-center rounded-full hover:bg-ink/5"><MoreHorizontal className="size-5" /></button>
      {open && (
        <div role="menu" className="absolute right-0 top-11 z-30 w-60 rounded-2xl bg-surface p-1.5 shadow-[0_20px_50px_-20px_rgba(0,0,0,0.45)] ring-1 ring-line">
          {c.kind === 'group' && (
            <>
              <button type="button" role="menuitem" className={item} onClick={async () => {
                const t = window.prompt('Name this group', c.custom_title ?? '');
                if (t === null) return;
                await api(`/dm/conversations/${c.id}`, { method: 'PATCH', body: { title: t } }); setOpen(false); onChanged();
              }}><Pencil className="size-4" />Rename group</button>
              <button type="button" role="menuitem" className={item} onClick={() => { setOpen(false); setMembers(true); }}><Users className="size-4" />Members</button>
              {(!c.trip || c.trip.is_planner) && <button type="button" role="menuitem" className={item} onClick={() => { setOpen(false); setAdding(true); }}><UserPlus className="size-4" />Add people</button>}
            </>
          )}
          {other && <Link role="menuitem" href={`/u/${other.username}`} className={item}><Users className="size-4" />View profile</Link>}
          <button type="button" role="menuitem" className={`${item} text-danger`} onClick={async () => {
            if (!window.confirm(c.kind === 'group' ? 'Leave this group?' : 'Delete this chat for you? It comes back if they message again.')) return;
            await api(`/dm/conversations/${c.id}`, { method: 'DELETE' }); onLeft();
          }}>{c.kind === 'group' ? <><LogOut className="size-4" />Leave group</> : <><Trash2 className="size-4" />Delete chat</>}</button>
          {other && (
            <>
              <button type="button" role="menuitem" className={`${item} text-danger`} onClick={async () => {
                if (!window.confirm(`Block ${other.username}? They won’t be able to message you or see your profile.`)) return;
                await api(`/social/users/${other.username}/block`, { method: 'POST' }); onLeft();
              }}><Ban className="size-4" />Block</button>
              <button type="button" role="menuitem" className={`${item} text-danger`} onClick={() => { setOpen(false); setReporting(true); }}><Flag className="size-4" />Report</button>
            </>
          )}
        </div>
      )}
      {adding && <PeoplePicker title="Add people" me={me} exclude={c.members.map((m) => m.username)} confirm="Add" onClose={() => setAdding(false)}
        onPick={async (names) => { await api(`/dm/conversations/${c.id}/members`, { method: 'POST', body: { usernames: names } }); setAdding(false); onChanged(); }} />}
      {reporting && other && <ReportDialog target={{ type: 'user', username: other.username }} onClose={() => setReporting(false)} />}
      <AnimatePresence>{members && <Members c={c} onClose={() => setMembers(false)} onChanged={onChanged} />}</AnimatePresence>
    </div>
  );
}

/** Who's in a group. The owner can take someone out (in a trip group they also lose the plan). */
function Members({ c, onClose, onChanged }: { c: ConversationDetail; onClose: () => void; onChanged: () => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k); }, [onClose]);
  async function remove(username: string, name: string) {
    if (!window.confirm(c.trip ? `Remove ${name}? They'll leave the chat and lose access to the trip plan.` : `Remove ${name} from this group?`)) return;
    setBusy(username); setError(null);
    try { await api(`/dm/conversations/${c.id}/members/${username}`, { method: 'DELETE' }); onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong.'); }
    finally { setBusy(null); }
  }
  return (
    <motion.div className="fixed inset-0 z-[95] grid place-items-end bg-black/50 backdrop-blur-sm sm:place-items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-label="Members" onClick={(e) => e.stopPropagation()} initial={{ y: 40 }} animate={{ y: 0 }}
        className="flex max-h-[80dvh] w-full max-w-md flex-col rounded-t-[28px] bg-bg sm:rounded-[28px]">
        <header className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="font-semibold">{c.members.length + 1} people</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-9 place-items-center rounded-full hover:bg-ink/5"><X className="size-5" /></button>
        </header>
        {error && <p role="alert" className="px-5 pt-3 text-sm text-danger">{error}</p>}
        <ul className="overflow-y-auto p-2">
          {c.members.map((m) => (
            <li key={m.username} className="flex items-center gap-3 rounded-2xl px-3 py-2.5">
              <Link href={`/u/${m.username}`} className="flex min-w-0 flex-1 items-center gap-3">
                <Avatar who={m} size={40} />
                <span className="min-w-0"><span className="block truncate font-medium">{m.display_name}</span>
                  <span className="block truncate text-[13px] text-ink-3">@{m.username}{m.status === 'request' ? ' · invited' : ''}</span></span>
              </Link>
              {c.is_owner && (
                <button type="button" onClick={() => remove(m.username, m.display_name)} disabled={busy === m.username} aria-label={`Remove ${m.display_name}`}
                  className="grid size-9 place-items-center rounded-full text-ink-2 hover:bg-ink/5 hover:text-danger disabled:opacity-40">
                  {busy === m.username ? <Loader2 className="size-4 animate-spin" /> : <UserMinus className="size-4" />}
                </button>
              )}
            </li>
          ))}
        </ul>
      </motion.div>
    </motion.div>
  );
}

/** The trip behind a trip group: one tap to the plan everyone is following. */
function TripBanner({ id, trip }: { id: string; trip: NonNullable<ConversationDetail['trip']> }) {
  const when = [trip.start_date ? shortDate(trip.start_date) : null, `${trip.days_count} days`].filter(Boolean).join(' · ');
  return (
    <div className="flex items-center gap-2 border-b border-line bg-accent-soft/60 px-3 py-2 sm:px-5">
      <Link href={`/g/${id}`} className="flex min-w-0 flex-1 items-center gap-3 rounded-2xl px-2 py-1.5 hover:bg-ink/5">
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-accent text-white"><MapIcon className="size-[18px]" /></span>
        <span className="min-w-0">
          <span className="block truncate text-[15px] font-semibold">{trip.destination} plan</span>
          <span className="block truncate text-[13px] text-ink-2">{when}</span>
        </span>
        <ChevronRight className="ml-auto size-4 shrink-0 text-ink-3" />
      </Link>
      {trip.is_planner && trip.trip_id && <Link href={`/trip/${trip.trip_id}`} className="h-9 shrink-0 rounded-full px-3.5 text-[13px] font-semibold leading-9 ring-1 ring-line hover:bg-ink/5">Edit plan</Link>}
    </div>
  );
}

/** One conversation: messages (older ones load as you scroll up), live updates, seen/typing, composer. */
export function Thread({ id, me, onBack, onLeft }: { id: string; me: ProfileView; onBack: () => void; onLeft: () => void }) {
  const qc = useQueryClient();
  const [live, setLive] = useState(socketUp);
  useEffect(() => onSocketStatus((up) => {
    setLive(up);
    if (up) void qc.invalidateQueries({ queryKey: ['dm-msgs', id] }); // back online: pick up anything missed
  }), [qc, id]);
  const detail = useQuery({ queryKey: ['dm-conv', id], queryFn: () => api<{ conversation: ConversationDetail }>(`/dm/conversations/${id}`) });
  const msgs = useInfiniteQuery({
    queryKey: ['dm-msgs', id],
    queryFn: ({ pageParam }) => api<Page>(`/dm/conversations/${id}/messages${pageParam ? `?before=${encodeURIComponent(pageParam)}` : ''}`),
    initialPageParam: '' as string,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    refetchInterval: live ? false : 5000, // the live connection is down: check every few seconds instead
  });
  const [text, setText] = useState('');
  const [typing, setTyping] = useState<string | null>(null);
  const [sendError, setSendError] = useState<string | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const top = useRef<HTMLDivElement>(null);
  const lastTyping = useRef(0);
  const typingTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const markRead = useCallback(() => {
    void api(`/dm/conversations/${id}/read`, { method: 'POST' }).then(() => {
      void qc.invalidateQueries({ queryKey: ['dm-inbox'] }); void qc.invalidateQueries({ queryKey: ['dm-unread'] });
    }).catch(() => {});
  }, [id, qc]);
  useEffect(() => { markRead(); }, [markRead]);

  const upsert = useCallback((m: ChatMessage) => {
    qc.setQueryData<InfiniteData<Page>>(['dm-msgs', id], (old) => {
      if (!old) return old;
      const exists = old.pages.some((p) => p.messages.some((x) => x.id === m.id));
      if (exists) return { ...old, pages: old.pages.map((p) => ({ ...p, messages: p.messages.map((x) => (x.id === m.id ? m : x)) })) };
      const [first, ...rest] = old.pages;
      return { ...old, pages: [{ ...first, messages: [m, ...first.messages.filter((x) => !(x.id.startsWith('tmp-') && x.body === m.body && m.is_mine))] }, ...rest] };
    });
  }, [qc, id]);

  const onEvent = useCallback((e: ChatEvent) => {
    if (e.type === 'message' && e.message.conversation_id === id) {
      // Opened before the first message arrived (the chat wasn't ours yet): load it properly now.
      if (detail.isError || !detail.data) void detail.refetch();
      if (msgs.isError || !msgs.data) void msgs.refetch();
      upsert(e.message);
      setTyping(null);
      if (!e.message.is_mine) markRead();
    } else if (e.type === 'unsent' && e.conversation_id === id) {
      qc.setQueryData<InfiniteData<Page>>(['dm-msgs', id], (old) => old && ({ ...old, pages: old.pages.map((p) => ({ ...p, messages: p.messages.map((x) => (x.id === e.message_id ? { ...x, unsent: true, body: null, post: null } : x)) })) }));
    } else if (e.type === 'read' && e.conversation_id === id) {
      void detail.refetch(); // someone read the chat: refresh "Seen"
    } else if (e.type === 'typing' && e.conversation_id === id) {
      const conv = detail.data?.conversation;
      setTyping(conv?.kind === 'direct' ? conv.members[0]?.display_name ?? 'They' : 'Someone');
      if (typingTimer.current) clearTimeout(typingTimer.current);
      typingTimer.current = setTimeout(() => setTyping(null), 4000);
    } else if (e.type === 'conversation' && e.conversation_id === id) {
      void detail.refetch();
    }
  }, [id, upsert, markRead, qc, detail, msgs]);
  useChatEvents(onEvent);

  const list = useMemo(() => [...(msgs.data?.pages.flatMap((p) => p.messages) ?? [])].reverse(), [msgs.data]);
  const newest = list[list.length - 1]?.id;

  // stick to the bottom as new messages arrive (and on first load)
  useLayoutEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [newest, typing, detail.data]); // detail: "Seen" appearing also grows the list

  // older messages load when the top comes into view, keeping your place
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = msgs;
  useEffect(() => {
    const el = top.current;
    if (!el || !hasNextPage) return;
    const io = new IntersectionObserver(async ([e]) => {
      if (!e.isIntersecting || isFetchingNextPage) return;
      const s = scroller.current;
      const before = s ? s.scrollHeight - s.scrollTop : 0;
      await fetchNextPage();
      requestAnimationFrame(() => { if (s) s.scrollTop = s.scrollHeight - before; });
    });
    io.observe(el);
    return () => io.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

  async function send() {
    const body = text.trim();
    if (!body) return;
    setText(''); setSendError(null);
    const tmp: ChatMessage = { id: `tmp-${Date.now()}`, conversation_id: id, created_at: new Date().toISOString(), is_mine: true, sender: null, unsent: false, body, post: null };
    upsert(tmp);
    try {
      const r = await api<{ message: ChatMessage }>(`/dm/conversations/${id}/messages`, { method: 'POST', body: { body } });
      qc.setQueryData<InfiniteData<Page>>(['dm-msgs', id], (old) => old && ({ ...old, pages: old.pages.map((p) => ({ ...p, messages: p.messages.filter((x) => x.id !== tmp.id) })) }));
      upsert(r.message);
      void qc.invalidateQueries({ queryKey: ['dm-inbox'] });
      if (detail.data?.conversation.status === 'request') void detail.refetch();
    } catch (e) {
      qc.setQueryData<InfiniteData<Page>>(['dm-msgs', id], (old) => old && ({ ...old, pages: old.pages.map((p) => ({ ...p, messages: p.messages.filter((x) => x.id !== tmp.id) })) }));
      setText(body);
      setSendError(e instanceof Error ? e.message : 'Couldn’t send that.');
    }
  }

  function onType(v: string) {
    setText(v.slice(0, 4000));
    const t = Date.now();
    if (v && t - lastTyping.current > 2500) { lastTyping.current = t; sendTyping(id); }
  }

  if (detail.isPending) return <div className="grid h-full place-items-center"><Loader2 className="size-6 animate-spin text-ink-3" /></div>;
  if (detail.isError) return <div className="grid h-full place-items-center p-8 text-center text-ink-2">This conversation isn’t available.</div>;
  const c = detail.data.conversation;
  const other = c.kind === 'direct' ? c.members[0] : null;
  const lastMine = [...list].reverse().find((m) => m.is_mine && !m.id.startsWith('tmp-'));
  const seenBy = lastMine ? c.members.filter((m) => m.last_read_at && new Date(m.last_read_at) >= new Date(lastMine.created_at)) : [];

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center gap-3 border-b border-line px-3 py-3 sm:px-5">
        <button type="button" onClick={onBack} aria-label="Back to chats" className="grid size-10 place-items-center rounded-full hover:bg-ink/5 md:hidden"><ArrowLeft className="size-5" /></button>
        {other ? (
          <Link href={`/u/${other.username}`} className="flex min-w-0 flex-1 items-center gap-3">
            <span className="relative"><Avatar who={other} size={40} />{other.online && <span className="absolute bottom-0 right-0 size-3 rounded-full bg-[#2fbf71] ring-2 ring-bg" aria-label="Online" />}</span>
            <span className="min-w-0"><span className="block truncate font-semibold">{other.display_name}</span><span className="block truncate text-[13px] text-ink-3">{other.online ? 'Active now' : `@${other.username}`}</span></span>
          </Link>
        ) : (
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <span className="grid size-10 place-items-center rounded-full bg-surface-2">{c.trip ? <MapIcon className="size-5 text-accent" /> : <Users className="size-5 text-ink-2" />}</span>
            <span className="min-w-0"><span className="block truncate font-semibold">{c.title}</span><span className="block truncate text-[13px] text-ink-3">{c.members.length + 1} people</span></span>
          </div>
        )}
        <Menu c={c} me={me} onLeft={onLeft} onChanged={() => { void detail.refetch(); void qc.invalidateQueries({ queryKey: ['dm-inbox'] }); }} />
      </header>
      {c.trip && <TripBanner id={c.id} trip={c.trip} />}

      <div ref={scroller} className="flex-1 space-y-1.5 overflow-y-auto px-3 py-4 sm:px-5" aria-live="polite">
        <div ref={top} />
        {isFetchingNextPage && <Loader2 className="mx-auto mb-2 size-4 animate-spin text-ink-3" />}
        {msgs.isPending ? <Loader2 className="mx-auto mt-10 size-5 animate-spin text-ink-3" /> : list.length === 0 ? (
          <div className="grid h-full place-items-center text-center text-ink-2">
            <div>{other && <Avatar who={other} size={72} />}<p className="mt-3 font-semibold text-ink">{c.title}</p><p className="text-sm">Say hello. Plan the next trip together.</p></div>
          </div>
        ) : list.map((m, k) => {
          const prev = list[k - 1];
          const newDay = !prev || new Date(prev.created_at).toDateString() !== new Date(m.created_at).toDateString();
          return (
            <div key={m.id}>
              {newDay && <p className="my-4 text-center text-[12px] font-medium text-ink-3">{dayLabel(m.created_at)}</p>}
              <Bubble m={m} group={c.kind === 'group'} onUnsend={async () => { await api(`/dm/messages/${m.id}`, { method: 'DELETE' }); upsert({ ...m, unsent: true, body: null, post: null }); }} />
            </div>
          );
        })}
        {lastMine && seenBy.length > 0 && list[list.length - 1]?.id === lastMine.id && (
          <p className="pr-1 text-right text-[12px] text-ink-3">{c.kind === 'direct' ? 'Seen' : `Seen by ${seenBy.map((s) => s.display_name).slice(0, 3).join(', ')}`}</p>
        )}
        <AnimatePresence>
          {typing && (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="flex items-center gap-2 pt-1 text-[13px] text-ink-3">
              <span className="flex gap-1 rounded-full bg-surface-2 px-3 py-2.5">{[0, 1, 2].map((i) => <motion.span key={i} className="size-1.5 rounded-full bg-ink-3" animate={{ y: [0, -3, 0] }} transition={{ duration: 0.8, repeat: Infinity, delay: i * 0.15 }} />)}</span>
              {typing} is typing
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {c.status === 'request' ? (
        <div className="border-t border-line p-4 text-center">
          <p className="text-[15px]"><span className="font-semibold">{c.kind === 'group' ? 'You were invited to this group' : `${other?.display_name ?? 'Someone'} wants to message you`}</span></p>
          <p className="mt-1 text-sm text-ink-2">They won’t know you’ve seen it until you accept.</p>
          <div className="mt-3 flex justify-center gap-2">
            {other && <button type="button" onClick={async () => { await api(`/social/users/${other.username}/block`, { method: 'POST' }); onLeft(); }} className="h-10 rounded-full px-4 text-sm font-medium text-danger ring-1 ring-line">Block</button>}
            <button type="button" onClick={async () => { await api(`/dm/conversations/${id}/decline`, { method: 'POST' }); onLeft(); }} className="h-10 rounded-full px-4 text-sm font-medium ring-1 ring-line">Delete</button>
            <button type="button" onClick={async () => { await api(`/dm/conversations/${id}/accept`, { method: 'POST' }); void detail.refetch(); void qc.invalidateQueries({ queryKey: ['dm-inbox'] }); }} className="h-10 rounded-full bg-ink px-5 text-sm font-semibold text-bg">Accept</button>
          </div>
        </div>
      ) : c.blocked ? (
        <p className="border-t border-line p-4 text-center text-sm text-ink-2">You can’t message this account.</p>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); void send(); }} className="border-t border-line p-3 sm:p-4">
          {sendError && <p className="mb-2 text-sm text-danger" role="alert">{sendError}</p>}
          <div className="flex items-end gap-2 rounded-[24px] bg-surface px-3 py-2 ring-1 ring-line focus-within:ring-2 focus-within:ring-accent">
            <Avatar who={me} size={30} />
            <textarea value={text} onChange={(e) => onType(e.target.value)} rows={1} placeholder="Message…" aria-label="Message"
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void send(); } }}
              className="field-bare max-h-36 min-h-9 flex-1 resize-none bg-transparent py-1.5 text-[15px] outline-none [field-sizing:content]" />
            <button type="submit" disabled={!text.trim()} aria-label="Send" className="grid size-9 shrink-0 place-items-center rounded-full bg-ink text-bg disabled:opacity-25"><ArrowUp className="size-4" /></button>
          </div>
        </form>
      )}
    </div>
  );
}
