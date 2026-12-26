import type { Metadata, Viewport } from 'next';
import { Inter, Instrument_Serif } from 'next/font/google';
import localFont from 'next/font/local';
import { ViewTransition } from 'react';
import { Providers } from './providers';
import './globals.css';

const inter = Inter({ variable: '--font-inter', subsets: ['latin'], display: 'swap' });
const instrument = Instrument_Serif({
  variable: '--font-instrument',
  subsets: ['latin'],
  weight: '400',
  style: ['normal', 'italic'],
  display: 'swap',
});

// Cabinet Grotesk by Indian Type Foundry (Fontshare, ITF Free Font License - self-hosting on our own site is
// permitted; the font files must not be modified or redistributed). Used for headings only.
const cabinet = localFont({
  variable: '--font-cabinet',
  display: 'swap',
  src: [
    { path: './fonts/CabinetGrotesk-Medium.woff2', weight: '500', style: 'normal' },
    { path: './fonts/CabinetGrotesk-Bold.woff2', weight: '700', style: 'normal' },
    { path: './fonts/CabinetGrotesk-Extrabold.woff2', weight: '800', style: 'normal' },
  ],
});

export const metadata: Metadata = {
  title: 'Wander — Trips planned beautifully',
  description: 'Tell Ava your budget and dates. Get a day-by-day plan with stays, food and live spending, all in one place.',
};

export const viewport: Viewport = {
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: '#f6f4ef' },
    { media: '(prefers-color-scheme: dark)', color: '#0b0d0c' },
  ],
};

export default function RootLayout({ children }: LayoutProps<'/'>) {
  return (
    <html lang="en" className={`${inter.variable} ${instrument.variable} ${cabinet.variable} antialiased`}>
      <body className="min-h-dvh">
        <a href="#main" className="sr-only z-[100] rounded-full bg-ink px-5 py-3 font-medium text-bg focus:not-sr-only focus:fixed focus:left-4 focus:top-4">
          Skip to content
        </a>
        {/* every page change is a short crossfade (React view transitions; route changes trigger them) */}
        <Providers><ViewTransition>{children}</ViewTransition></Providers>
      </body>
    </html>
  );
}
