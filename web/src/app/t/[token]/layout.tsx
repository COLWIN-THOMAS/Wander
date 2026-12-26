import type { Metadata } from 'next';
import { SITE_URL, publicTrip, tripHighlights, tripTitle } from '@/lib/server';

type Props = { params: Promise<{ token: string }>; children: React.ReactNode };

/** Link previews (WhatsApp, iMessage, Slack…) for a shared trip: its title, highlights and a picture card. */
export async function generateMetadata({ params }: Omit<Props, 'children'>): Promise<Metadata> {
  const { token } = await params;
  const trip = await publicTrip(token);
  if (!trip) return { title: 'A trip on Wander', robots: { index: false } };
  const title = tripTitle(trip);
  const highlights = tripHighlights(trip, 3);
  const description = `${highlights.length ? highlights.join(', ') + ' and more. ' : ''}Every day planned, with real places, stays and a map. Made with Wander.`;
  return {
    metadataBase: new URL(SITE_URL),
    title: `${title} · Wander`,
    description,
    robots: { index: false }, // shared trips are private-by-link
    openGraph: { title, description, type: 'article', siteName: 'Wander' },
    twitter: { card: 'summary_large_image', title, description },
  };
}

export default function SharedTripLayout({ children }: Props) {
  return children;
}
