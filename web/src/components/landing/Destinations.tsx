'use client';

import { FadeUp } from '../Reveal';

const ROW_ONE = ['Jaipur', 'Goa', 'Manali', 'Varanasi', 'Udaipur', 'Munnar', 'Rishikesh', 'Hampi', 'Amritsar', 'Pondicherry'];
const ROW_TWO = ['Leh', 'Darjeeling', 'Alleppey', 'Jaisalmer', 'Coorg', 'Agra', 'Gokarna', 'Shillong', 'Mysuru', 'Kasol'];

function Row({ places, reverse }: { places: string[]; reverse?: boolean }) {
  const loop = [...places, ...places];
  return (
    <div className="marquee-mask overflow-hidden">
      <div className={`flex w-max items-center gap-10 pr-10 ${reverse ? 'marquee-reverse' : 'marquee'}`} aria-hidden>
        {loop.map((p, i) => (
          <span key={`${p}${i}`} className="flex items-center gap-10 whitespace-nowrap">
            <span className={`text-[clamp(2.6rem,7vw,5.5rem)] leading-none tracking-[-0.04em] ${i % 3 === 1 ? 'serif-accent text-accent' : 'font-semibold text-ink'}`}>{p}</span>
            <span className="size-2 rounded-full bg-sand" />
          </span>
        ))}
      </div>
    </div>
  );
}

/** A slow, endless ribbon of places: the feeling of "anywhere", without a word of explanation. */
export function Destinations() {
  return (
    <section className="overflow-hidden bg-bg py-24 md:py-32" aria-label="Places you could go">
      <FadeUp className="mx-auto mb-12 max-w-6xl px-6 sm:px-8">
        <p className="eyebrow text-accent">Mountains, beaches, old cities</p>
        <p className="mt-4 max-w-xl text-[clamp(1.4rem,2.4vw,1.9rem)] font-semibold leading-snug tracking-[-0.03em]">
          Wherever you’re dreaming of, it starts with a single message.
        </p>
      </FadeUp>
      <div className="space-y-6">
        <Row places={ROW_ONE} />
        <Row places={ROW_TWO} reverse />
      </div>
      <p className="sr-only">Plan trips to {[...ROW_ONE, ...ROW_TWO].join(', ')} and anywhere else.</p>
    </section>
  );
}
