import Link from 'next/link';
import { Logo } from '../Logo';

export const CONTACT = process.env.NEXT_PUBLIC_CONTACT_EMAIL || 'privacy@[your-domain]';
export const UPDATED = '2 December 2026';

/** Plain, readable legal pages: one column, real headings, no tricks. */
export function LegalPage({ title, intro, children }: { title: string; intro: string; children: React.ReactNode }) {
  return (
    <div className="min-h-dvh bg-bg">
      <header className="mx-auto flex max-w-3xl items-center justify-between px-6 pt-6">
        <Logo />
        <nav className="flex gap-4 text-sm text-ink-2">
          <Link href="/privacy" className="hover:text-ink">Privacy</Link>
          <Link href="/terms" className="hover:text-ink">Terms</Link>
        </nav>
      </header>
      <main id="main" tabIndex={-1} className="mx-auto max-w-3xl px-6 pb-24 pt-12">
        <h1 className="display text-[clamp(2.4rem,6vw,3.6rem)]">{title}</h1>
        <p className="mt-3 text-sm text-ink-3">Last updated {UPDATED}</p>
        <p className="mt-6 text-lg text-ink-2">{intro}</p>
        <div className="legal mt-10 space-y-8 text-[16px] leading-relaxed text-ink-2 [&_h2]:mb-3 [&_h2]:text-xl [&_h2]:font-semibold [&_h2]:tracking-tight [&_h2]:text-ink [&_li]:ml-5 [&_li]:list-disc [&_li]:pl-1 [&_strong]:text-ink [&_ul]:space-y-1.5">
          {children}
        </div>
      </main>
    </div>
  );
}
