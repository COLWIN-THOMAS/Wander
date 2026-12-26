'use client';

import { AnimatePresence } from 'motion/react';
import { useRouter } from 'next/navigation';
import { useEffect } from 'react';
import { DayAnatomy } from '@/components/landing/DayAnatomy';
import { Features } from '@/components/landing/Features';
import { Chapters } from '@/components/landing/Chapters';
import { Closing } from '@/components/landing/Closing';
import { Destinations } from '@/components/landing/Destinations';
import { EagleIntro, useIntro } from '@/components/landing/EagleIntro';
import { Hero } from '@/components/landing/Hero';
import { SampleTrips } from '@/components/landing/SampleTrips';
import { YoursToChange } from '@/components/landing/YoursToChange';
import { LandingNav } from '@/components/LandingNav';
import { SmoothScroll } from '@/components/SmoothScroll';
import { useAuth } from '@/lib/auth';

export default function Landing() {
  const { status } = useAuth();
  const router = useRouter();
  const intro = useIntro();

  useEffect(() => {
    if (status === 'signedIn') router.replace('/home');
  }, [status, router]);

  // Hold on the hero's night colour while the saved session is checked, so returning users never see the landing flash.
  if (status === 'loading' || status === 'signedIn') return <div className="min-h-dvh bg-night" />;

  return (
    <>
    <AnimatePresence>{intro.playing && <EagleIntro onDone={intro.done} />}</AnimatePresence>
    <main id="main" tabIndex={-1}>
      <SmoothScroll />
      <LandingNav />
      {intro.playing ? <div className="min-h-[100svh] bg-night" /> : <Hero />}
      <Chapters />
      <Destinations />
      <SampleTrips />
      <DayAnatomy />
      <YoursToChange />
      <Features />
      <Closing />
    </main>
    </>
  );
}
