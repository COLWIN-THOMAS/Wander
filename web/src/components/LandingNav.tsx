'use client';

import { motion, useMotionValueEvent, useScroll } from 'motion/react';
import Link from 'next/link';
import { useState } from 'react';
import { Logo } from './Logo';
import { PlanButton } from './PlanButton';

/** Transparent over the dark hero, frosted light glass once the page scrolls past it. */
export function LandingNav() {
  const { scrollY } = useScroll();
  const [overHero, setOverHero] = useState(true);
  useMotionValueEvent(scrollY, 'change', (y) => setOverHero(y < window.innerHeight - 80));

  return (
    <motion.header
      initial={{ y: -24, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 1, delay: 0.2 }}
      className="fixed inset-x-0 top-0 z-50 px-4 pt-4 sm:px-6"
    >
      <nav
        className={`mx-auto flex h-14 max-w-6xl items-center justify-between rounded-full pl-5 pr-2 transition-[background-color,box-shadow] duration-500 ${
          overHero ? 'bg-white/[0.04] ring-1 ring-inset ring-white/10 backdrop-blur-md' : 'glass ring-1 ring-inset ring-line shadow-[0_8px_30px_-12px_rgba(0,0,0,0.18)]'
        }`}
      >
        <Logo tone={overHero ? 'light' : 'ink'} />
        <div className="flex items-center gap-1">
          <Link
            href="/login"
            className={`hidden h-10 items-center rounded-full px-4 text-[15px] font-medium transition-colors sm:inline-flex ${
              overHero ? 'text-white/80 hover:text-white' : 'text-ink-2 hover:text-ink'
            }`}
          >
            Sign in
          </Link>
          <PlanButton variant={overHero ? 'light' : 'primary'} arrow>
            Start planning
          </PlanButton>
        </div>
      </nav>
    </motion.header>
  );
}
