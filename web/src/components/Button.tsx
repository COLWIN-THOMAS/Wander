'use client';

import Link from 'next/link';
import { ArrowUpRight, Loader2 } from 'lucide-react';

type Variant = 'primary' | 'accent' | 'light' | 'outline-light' | 'ghost';
type Size = 'md' | 'lg';

const base =
  'group relative inline-flex items-center justify-center gap-2 rounded-full font-medium tracking-[-0.01em] ' +
  'transition-[transform,background-color,color,box-shadow,opacity] duration-300 ease-out-expo ' +
  'active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50 select-none whitespace-nowrap';

const variants: Record<Variant, string> = {
  primary: 'bg-ink text-bg hover:shadow-[0_10px_30px_-10px_rgba(0,0,0,0.45)]',
  accent: 'bg-accent text-accent-ink hover:shadow-[0_12px_32px_-12px_var(--accent)]',
  light: 'bg-white text-[#0f100d] hover:shadow-[0_10px_40px_-10px_rgba(255,255,255,0.5)]',
  'outline-light': 'text-white ring-1 ring-inset ring-white/25 hover:bg-white/10',
  ghost: 'text-ink hover:bg-ink/5',
};

const sizes: Record<Size, string> = {
  md: 'h-11 px-5 text-[15px]',
  lg: 'h-14 px-7 text-base',
};

interface Common {
  variant?: Variant;
  size?: Size;
  arrow?: boolean;
  className?: string;
  children: React.ReactNode;
}

function Inner({ arrow, loading, children }: { arrow?: boolean; loading?: boolean; children: React.ReactNode }) {
  return (
    <>
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      <span className="inline-flex items-center gap-2">{children}</span>
      {arrow && !loading && (
        <span className="relative size-4 overflow-hidden" aria-hidden>
          <ArrowUpRight className="absolute inset-0 size-4 transition-transform duration-500 ease-out-expo group-hover:translate-x-4 group-hover:-translate-y-4" />
          <ArrowUpRight className="absolute inset-0 size-4 -translate-x-4 translate-y-4 transition-transform duration-500 ease-out-expo group-hover:translate-x-0 group-hover:translate-y-0" />
        </span>
      )}
    </>
  );
}

export function ButtonLink({ href, variant = 'primary', size = 'md', arrow, className = '', children }: Common & { href: string }) {
  return (
    <Link href={href} className={`${base} ${variants[variant]} ${sizes[size]} ${className}`}>
      <Inner arrow={arrow}>{children}</Inner>
    </Link>
  );
}

export function Button({
  variant = 'primary', size = 'md', arrow, loading, className = '', children, ...rest
}: Common & { loading?: boolean } & Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, 'children'>) {
  return (
    <button {...rest} disabled={rest.disabled || loading} className={`${base} ${variants[variant]} ${sizes[size]} ${className}`}>
      <Inner arrow={arrow} loading={loading}>{children}</Inner>
    </button>
  );
}
