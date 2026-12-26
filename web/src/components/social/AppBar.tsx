'use client';

import { motion } from 'motion/react';
import { Bell, Compass, Home, Map, MessageCircle, PlusSquare } from 'lucide-react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import { useCallback, useState } from 'react';
import { api } from '@/lib/api';
import { useChatEvents, type ChatEvent } from '@/lib/dm';
import { Logo } from '../Logo';
import { AccountMenu } from '../home/AccountMenu';
import { Composer } from './Composer';
import { useMe } from './hooks';

const TABS = [
  { href: '/home', label: 'Trips', icon: Map },
  { href: '/feed', label: 'Feed', icon: Home },
  { href: '/explore', label: 'Explore', icon: Compass },
];

/** The signed-in app's navigation: trips, the travel community, and making a post - from any page. */
export function AppBar() {
  const path = usePathname();
  const me = useMe();
  const profile = me.data?.profile;
  const [composing, setComposing] = useState(false);
  const unread = useQuery({ queryKey: ['dm-unread'], queryFn: () => api<{ unread_chats: number; requests: number }>('/dm/unread'), enabled: !!profile, refetchInterval: 30_000 });
  const alerts = useQuery({ queryKey: ['notif-unread'], queryFn: () => api<{ unread: number }>('/notifications/unread'), enabled: !!profile, refetchInterval: 60_000 });
  const onEvent = useCallback((e: ChatEvent) => {
    if (e.type === 'message' || e.type === 'read') void unread.refetch();
    if (e.type === 'notification') void alerts.refetch(); // something happened: a like, a follow, an invite…
  }, [unread, alerts]);
  useChatEvents(onEvent);
  const badge = (unread.data?.unread_chats ?? 0) + (unread.data?.requests ?? 0);
  return (
    <>
      <header className="sticky top-0 z-40 px-4 pt-4 sm:px-6">
        <nav className="glass mx-auto flex h-14 max-w-6xl items-center justify-between gap-2 rounded-full pl-5 pr-2 ring-1 ring-inset ring-line" aria-label="Main">
          <span className="hidden sm:block"><Logo href="/home" /></span>
          <div className="flex items-center gap-1 sm:gap-1.5">
            {TABS.map((t) => {
              const active = path === t.href || (t.href !== '/home' && path.startsWith(t.href));
              return (
                <Link key={t.href} href={t.href} aria-current={active ? 'page' : undefined}
                  className="relative flex h-10 items-center gap-2 rounded-full px-3 text-[14px] font-medium sm:px-4">
                  {active && <motion.span layoutId="appbar-tab" className="absolute inset-0 rounded-full bg-ink" transition={{ type: 'spring', stiffness: 420, damping: 34 }} />}
                  <t.icon className={`relative size-[18px] ${active ? 'text-bg' : 'text-ink-2'}`} strokeWidth={1.9} />
                  <span className={`relative hidden sm:inline ${active ? 'text-bg' : 'text-ink-2'}`}>{t.label}</span>
                </Link>
              );
            })}
          </div>
          <div className="flex items-center gap-1.5">
            {profile && (
              <Link href="/messages" aria-label={badge ? `Messages, ${badge} unread` : 'Messages'} className="relative grid size-10 place-items-center rounded-full text-ink-2 transition-colors hover:bg-ink/5 hover:text-ink">
                <MessageCircle className="size-[20px]" strokeWidth={1.9} />
                {badge > 0 && <span className="absolute right-1 top-1 grid min-w-4 place-items-center rounded-full bg-[#ff3b5c] px-1 text-[10px] font-bold leading-4 text-white">{badge > 9 ? '9+' : badge}</span>}
              </Link>
            )}
            {profile && (
              <Link href="/notifications" aria-label={alerts.data?.unread ? `Notifications, ${alerts.data.unread} new` : 'Notifications'} className="relative grid size-10 place-items-center rounded-full text-ink-2 transition-colors hover:bg-ink/5 hover:text-ink">
                <Bell className="size-[20px]" strokeWidth={1.9} />
                {(alerts.data?.unread ?? 0) > 0 && <span className="absolute right-1.5 top-1.5 size-2.5 rounded-full bg-[#ff3b5c] ring-2 ring-bg" />}
              </Link>
            )}
            {profile && (
              <button type="button" onClick={() => setComposing(true)} aria-label="New post"
                className="grid size-10 place-items-center rounded-full text-ink-2 transition-colors hover:bg-ink/5 hover:text-ink">
                <PlusSquare className="size-[20px]" strokeWidth={1.9} />
              </button>
            )}
            <AccountMenu />
          </div>
        </nav>
      </header>
      {composing && <Composer onClose={() => setComposing(false)} />}
    </>
  );
}
