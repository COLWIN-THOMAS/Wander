import Link from 'next/link';
import { BRAND } from '@/lib/brand';

export function Logo({ href = '/', tone = 'ink' }: { href?: string; tone?: 'ink' | 'light' }) {
  const color = tone === 'light' ? 'text-white' : 'text-ink';
  return (
    <Link href={href} className={`group inline-flex items-center gap-2.5 ${color}`} aria-label={`${BRAND} home`}>
      <svg viewBox="0 0 32 32" className="size-7" aria-hidden>
        <circle cx="16" cy="16" r="14.5" fill="none" stroke="currentColor" strokeOpacity="0.35" />
        <path
          d="M5 19c4-6 8.5-9 11-9s5.5 3 11 9"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          className="transition-[stroke-dashoffset] duration-700 [stroke-dasharray:40] group-hover:[stroke-dashoffset:80]"
        />
        <circle cx="16" cy="10" r="2.2" fill="var(--sand)" />
      </svg>
      <span className="text-[19px] font-semibold tracking-[-0.04em]">{BRAND}</span>
    </Link>
  );
}
