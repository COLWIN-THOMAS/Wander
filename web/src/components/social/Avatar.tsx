'use client';

import { mediaUrl, type ProfileCard } from '@/lib/social';

/** A traveller's photo, or the first letter of their name on a warm gradient when there isn't one. */
export function Avatar({ who, size = 40, ring = false }: { who: Pick<ProfileCard, 'display_name' | 'username' | 'avatar_url'>; size?: number; ring?: boolean }) {
  const src = mediaUrl(who.avatar_url);
  const letter = (who.display_name || who.username || '?')[0]?.toUpperCase();
  return (
    <span
      className={`relative inline-grid shrink-0 place-items-center overflow-hidden rounded-full bg-[linear-gradient(135deg,#c9a46a,#1f4d3c)] font-semibold text-white ${ring ? 'ring-2 ring-sand ring-offset-2 ring-offset-bg' : ''}`}
      style={{ width: size, height: size, fontSize: Math.max(11, size * 0.4) }}
      aria-hidden
    >
      {src
        // eslint-disable-next-line @next/next/no-img-element -- small user avatar from our media store
        ? <img src={src} alt="" className="size-full object-cover" loading="lazy" />
        : letter}
    </span>
  );
}
