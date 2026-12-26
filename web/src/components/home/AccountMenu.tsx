'use client';

import { AnimatePresence, motion } from 'motion/react';
import { LogOut, Map, Settings, ShieldCheck, UserRound } from 'lucide-react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import { Avatar } from '../social/Avatar';
import { useMe } from '../social/hooks';
import { firstName, useAuth } from '@/lib/auth';

/** The one account button: your photo (or initial). Its menu has your profile, your trips and sign out. */
export function AccountMenu() {
  const { user, signOut } = useAuth();
  const me = useMe(!!user);
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', close);
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', close); };
  }, [open]);

  if (!user) return null;
  const profile = me.data?.profile ?? null;
  const name = profile?.display_name || user.name || firstName(user);
  const item = 'flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-[15px] text-ink-2 transition-colors hover:bg-ink/5 hover:text-ink';
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label="Your account"
        className="grid size-10 place-items-center rounded-full transition-transform active:scale-95"
      >
        {profile
          ? <Avatar who={profile} size={36} ring={open || path === `/u/${profile.username}`} />
          : <span className="grid size-9 place-items-center rounded-full bg-ink text-[15px] font-semibold text-bg">{name[0]?.toUpperCase()}</span>}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            role="menu"
            initial={{ opacity: 0, y: -6, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.97 }}
            transition={{ duration: 0.2 }}
            className="glass absolute right-0 top-12 z-50 w-64 origin-top-right rounded-2xl p-2 text-ink shadow-[0_20px_50px_-20px_rgba(0,0,0,0.35)] ring-1 ring-line"
          >
            <div className="flex items-center gap-3 px-3 py-2.5">
              {profile && <Avatar who={profile} size={40} />}
              <div className="min-w-0">
                <p className="truncate font-medium">{name}</p>
                <p className="truncate text-sm text-ink-3">{profile ? `@${profile.username}` : user.email}</p>
              </div>
            </div>
            <div className="my-1 h-px bg-line" />
            <Link role="menuitem" onClick={() => setOpen(false)} href={profile ? `/u/${profile.username}` : '/feed'} className={item}>
              <UserRound className="size-4" /> {profile ? 'Your profile' : 'Set up your profile'}
            </Link>
            <Link role="menuitem" onClick={() => setOpen(false)} href="/home" className={item}>
              <Map className="size-4" /> Your trips
            </Link>
            <Link role="menuitem" onClick={() => setOpen(false)} href="/settings" className={item}>
              <Settings className="size-4" /> Settings & privacy
            </Link>
            {user.is_admin && (
              <Link role="menuitem" onClick={() => setOpen(false)} href="/admin" className={item}>
                <ShieldCheck className="size-4" /> Moderation
              </Link>
            )}
            <div className="my-1 h-px bg-line" />
            <button role="menuitem" type="button" onClick={signOut} className={item}>
              <LogOut className="size-4" /> Sign out
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
