'use client';

import { useQuery } from '@tanstack/react-query';
import { Map as MapIcon, PenSquare, Users } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { onSocketStatus, socketUp, useChatEvents, type ChatEvent, type ConversationSummary } from '@/lib/dm';
import { ago } from '@/lib/social';
import { Avatar } from '../social/Avatar';

/** Your chats, newest first, with unread dots; message requests in their own tab. */
export function Inbox({ selected, onSelect, onNew }: { selected: string | null; onSelect: (id: string) => void; onNew: () => void }) {
  const [tab, setTab] = useState<'active' | 'request'>('active');
  const [live, setLive] = useState(socketUp);
  useEffect(() => onSocketStatus(setLive), []);
  const chats = useQuery({ queryKey: ['dm-inbox', 'active'], queryFn: () => api<{ conversations: ConversationSummary[] }>('/dm/conversations?box=active'), refetchInterval: live ? false : 10_000 });
  const reqs = useQuery({ queryKey: ['dm-inbox', 'request'], queryFn: () => api<{ conversations: ConversationSummary[] }>('/dm/conversations?box=request'), refetchInterval: live ? false : 15_000 });
  const refresh = useCallback((e: ChatEvent) => {
    if (e.type === 'message' || e.type === 'conversation' || e.type === 'unsent') { void chats.refetch(); void reqs.refetch(); }
  }, [chats, reqs]);
  useChatEvents(refresh);
  const list = (tab === 'active' ? chats.data : reqs.data)?.conversations ?? [];
  const reqCount = reqs.data?.conversations.length ?? 0;

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center justify-between px-5 pb-2 pt-5">
        <h1 className="text-[24px] font-semibold tracking-tight">Messages</h1>
        <button type="button" onClick={onNew} aria-label="New message" className="grid size-10 place-items-center rounded-full hover:bg-ink/5"><PenSquare className="size-5" /></button>
      </header>
      <div className="flex gap-1 px-4 pb-3" role="tablist">
        {([['active', 'Chats'], ['request', `Requests${reqCount ? ` (${reqCount})` : ''}`]] as const).map(([k, l]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`h-9 rounded-full px-4 text-sm font-medium ${tab === k ? 'bg-ink text-bg' : 'text-ink-2 hover:bg-ink/5'}`}>{l}</button>
        ))}
      </div>
      {tab === 'request' && list.length > 0 && <p className="px-5 pb-2 text-[13px] text-ink-3">From people you don’t follow. They won’t know you’ve seen them until you accept.</p>}
      <ul className="flex-1 overflow-y-auto px-2 pb-4">
        {(tab === 'active' ? chats : reqs).isPending ? Array.from({ length: 4 }).map((_, i) => <li key={i} className="mx-3 my-2 h-14 animate-pulse rounded-2xl bg-surface-2" />)
          : list.length === 0 ? (
            <li className="px-6 py-16 text-center text-ink-2">{tab === 'active' ? <>No chats yet.<br /><button type="button" onClick={onNew} className="mt-3 font-medium text-accent">Message a traveller</button></> : 'No message requests.'}</li>
          ) : list.map((c) => (
            <li key={c.id}>
              <button type="button" onClick={() => onSelect(c.id)} aria-current={selected === c.id}
                className={`flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left transition-colors ${selected === c.id ? 'bg-surface-2' : 'hover:bg-surface'}`}>
                {c.kind === 'group' || c.members.length !== 1
                  ? <span className={`grid size-12 shrink-0 place-items-center rounded-full ${c.is_trip ? 'bg-accent-soft' : 'bg-surface-2'}`}>{c.is_trip ? <MapIcon className="size-5 text-accent" aria-label="Trip group" /> : <Users className="size-5 text-ink-2" />}</span>
                  : <Avatar who={c.members[0]} size={48} />}
                <span className="min-w-0 flex-1">
                  <span className={`block truncate ${c.unread ? 'font-semibold' : 'font-medium'}`}>{c.title}</span>
                  <span className={`block truncate text-[14px] ${c.unread ? 'font-medium text-ink' : 'text-ink-3'}`}>{c.last_message ?? 'New conversation'} · {ago(c.last_message_at)}</span>
                </span>
                {c.unread > 0 && <span className="size-2.5 shrink-0 rounded-full bg-accent" aria-label={`${c.unread} unread`} />}
              </button>
            </li>
          ))}
      </ul>
    </div>
  );
}
