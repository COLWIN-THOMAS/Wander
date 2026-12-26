'use client';

import Link from 'next/link';
import { Logo } from '../Logo';
import { FadeUp, RevealWords } from '../Reveal';
import { BRAND, GUIDE } from '@/lib/brand';
import { ClipBackground } from '../media/KenBurns';
import { PlanButton } from '@/components/PlanButton';

export function Closing() {
  return (
    <section className="grain relative overflow-hidden bg-night px-6 pb-10 pt-32 text-white sm:px-8 md:pt-44">
      {/* the last thing people see is the thing they remember: end on golden light, not an empty screen */}
      <div className="pointer-events-none absolute inset-0 opacity-70"><ClipBackground clipKey="goa" /></div>
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-night/40 via-night/55 to-night" />
      <div className="relative mx-auto max-w-6xl text-center">
        <h2 className="display text-[clamp(3.4rem,11vw,9rem)]">
          <RevealWords inView text="Where to next?" accent={['next?']} stagger={0.08} />
        </h2>
        <FadeUp delay={0.3}>
          <p className="mx-auto mt-8 max-w-md text-[17px] text-white/60">Twenty seconds with {GUIDE}. A whole trip, ready to go.</p>
          <div className="mt-10 flex justify-center">
            <PlanButton variant="light" size="lg" arrow>Plan my trip, free</PlanButton>
          </div>
        </FadeUp>
        <footer className="mt-32 flex flex-col items-center justify-between gap-6 border-t border-white/10 pt-8 text-sm text-white/45 sm:flex-row">
          <Logo tone="light" />
          <p>© {new Date().getFullYear()} {BRAND}. Made for travellers who want more from every rupee.</p>
          <nav className="flex gap-5"><Link href="/privacy" className="hover:text-white">Privacy</Link><Link href="/terms" className="hover:text-white">Terms</Link></nav>
        </footer>
      </div>
    </section>
  );
}
