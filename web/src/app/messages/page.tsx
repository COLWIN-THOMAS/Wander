'use client';

import { useQueryClient } from '@tanstack/react-query';
import { MessageCircle } from 'lucide-react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useState } from 'react';
import { Inbox } from '@/components/messages/Inbox';
import { PeoplePicker } from '@/components/messages/PeoplePicker';
import { Thread } from '@/components/messages/Thread';
import { SocialGate } from '@/components/social/SocialGate';
import { api } from '@/lib/api';
import type { ConversationDetail } from '@/lib/dm';
import type { ProfileView } from '@/lib/social';

function Messenger({ me }: { me: ProfileView }) {
  const router = useRouter();
  const qc = useQueryClient();
  const params = useSearchParams();
  const selected = params.get('c');
  const [picking, setPicking] = useState(false);
  const open = (id: string | null) => router.replace(id ? `/messages?c=${id}` : '/messages', { scroll: false });

  async function start(usernames: string[], groupName?: string) {
    const r = usernames.length === 1
      ? await api<{ conversation: ConversationDetail }>('/dm/conversations/direct', { method: 'POST', body: { username: usernames[0] } })
      : await api<{ conversation: ConversationDetail }>('/dm/conversations/group', { method: 'POST', body: { usernames, title: groupName } });
    setPicking(false);
    void qc.invalidateQueries({ queryKey: ['dm-inbox'] });
    open(r.conversation.id);
  }

  return (
    <div className="mx-auto grid h-[calc(100dvh-8rem)] max-w-5xl overflow-hidden rounded-[28px] bg-surface/60 ring-1 ring-line md:grid-cols-[340px_1fr]">
      <div className={`${selected ? 'hidden md:block' : 'block'} min-h-0 min-w-0 border-r border-line`}>
        <Inbox selected={selected} onSelect={open} onNew={() => setPicking(true)} />
      </div>
      <div className={`${selected ? 'block' : 'hidden md:block'} min-h-0 min-w-0 bg-bg`}>
        {selected ? (
          <Thread key={selected} id={selected} me={me} onBack={() => open(null)} onLeft={() => { void qc.invalidateQueries({ queryKey: ['dm-inbox'] }); open(null); }} />
        ) : (
          <div className="grid h-full place-items-center p-8 text-center">
            <div>
              <span className="mx-auto grid size-20 place-items-center rounded-full ring-2 ring-ink"><MessageCircle className="size-9" strokeWidth={1.5} /></span>
              <p className="mt-5 text-xl font-semibold">Your messages</p>
              <p className="mt-1 text-ink-2">Plan trips with friends, or say hi to a traveller you met here.</p>
              <button type="button" onClick={() => setPicking(true)} className="mt-6 h-11 rounded-full bg-ink px-6 font-medium text-bg">Send a message</button>
            </div>
          </div>
        )}
      </div>
      {picking && <PeoplePicker title="New message" me={me} confirm="Chat" allowGroupName onPick={start} onClose={() => setPicking(false)} />}
    </div>
  );
}

function Route() {
  return <SocialGate>{(me) => <Messenger me={me} />}</SocialGate>;
}

export default function MessagesPage() {
  return <Suspense fallback={<div className="min-h-dvh bg-bg" />}><Route /></Suspense>;
}
