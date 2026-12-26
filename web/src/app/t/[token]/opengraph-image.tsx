import { ImageResponse } from 'next/og';
import { publicTrip, tripHighlights, tripTitle } from '@/lib/server';

export const alt = 'A trip planned with Wander';
export const size = { width: 1200, height: 630 };
export const contentType = 'image/png';

/** The picture card a shared trip shows in WhatsApp and other apps. Drawn from the trip itself, no photos needed. */
export default async function Image({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const trip = await publicTrip(token);
  const title = trip ? tripTitle(trip) : 'A trip planned with Wander';
  const places = trip ? tripHighlights(trip, 4) : [];
  return new ImageResponse(
    (
      <div style={{ width: '100%', height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'space-between', padding: 72,
        background: 'radial-gradient(70% 90% at 80% 10%, rgba(201,164,106,0.45), transparent 60%), linear-gradient(150deg, #1f4d3c 0%, #0b0d0c 75%)', color: 'white' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 16, fontSize: 30, letterSpacing: 2, color: '#c9a46a' }}>WANDER</div>
        <div style={{ display: 'flex', flexDirection: 'column' }}>
          <div style={{ fontSize: 76, fontWeight: 700, lineHeight: 1.05, letterSpacing: -2 }}>{title}</div>
          {places.length > 0 && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14, marginTop: 36 }}>
              {places.map((p) => (
                <div key={p} style={{ display: 'flex', fontSize: 28, padding: '10px 22px', borderRadius: 999, background: 'rgba(255,255,255,0.12)', border: '1px solid rgba(255,255,255,0.22)' }}>{p}</div>
              ))}
            </div>
          )}
        </div>
        <div style={{ display: 'flex', fontSize: 28, color: 'rgba(255,255,255,0.65)' }}>Every day planned · real places · stays and a map</div>
      </div>
    ),
    { ...size },
  );
}
