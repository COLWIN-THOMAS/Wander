'use client';

import { motion } from 'motion/react';
import { useRouter } from 'next/navigation';
import { useEffect } from 'react';
import { Logo } from '../Logo';
import { ClipReel } from '../media/KenBurns';
import { useAuth } from '@/lib/auth';
import { nextParam } from '@/lib/planLink';

export function AuthShell({ title, subtitle, children, footer, redirectSignedIn = true }: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
  footer: React.ReactNode;
  /** false for links from emails (reset, verify) that a signed-in person may open too */
  redirectSignedIn?: boolean;
}) {
  const { status } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (redirectSignedIn && status === 'signedIn') router.replace(nextParam() ?? '/home'); // back to where they were headed
  }, [status, router, redirectSignedIn]);

  return (
    <main className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <section className="flex flex-col px-6 py-6 sm:px-10 lg:px-16">
        <Logo />
        <div className="flex flex-1 items-center py-14">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 1 }}
            className="mx-auto w-full max-w-[400px]"
          >
            <h1 className="display text-[clamp(2.4rem,4vw,3.2rem)] !leading-[1.02]">{title}</h1>
            <p className="mt-4 text-[17px] text-ink-2">{subtitle}</p>
            <div className="mt-10">{children}</div>
            <div className="mt-8 text-center text-[15px] text-ink-2">{footer}</div>
          </motion.div>
        </div>
        <p className="text-xs text-ink-3">Your trips stay private to your account.</p>
      </section>

      <aside className="relative isolate hidden overflow-hidden bg-night lg:block">
        <motion.div initial={{ opacity: 0, scale: 1.06 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 1.8 }} className="absolute inset-0">
          <ClipReel captionClassName="bottom-10 right-10" />
        </motion.div>
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/45 via-transparent to-transparent" />
      </aside>
    </main>
  );
}
