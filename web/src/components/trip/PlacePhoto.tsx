'use client';

import { useState } from 'react';
import { photoUrl } from '@/lib/api';

/** A real photo of the stop, with its number on the day map and the photographer's credit (Google requires it). */
export function PlacePhoto({ photo, author, n }: { photo?: string | null; author?: string | null; n?: number | null }) {
  const [state, setState] = useState<'loading' | 'ok' | 'failed'>('loading');
  if (!photo || state === 'failed') return null;
  return (
    <div className="relative size-14 shrink-0 overflow-hidden rounded-xl bg-surface-2 sm:size-[84px]">
      {/* eslint-disable-next-line @next/next/no-img-element -- signed links from our own API, cached by the browser */}
      <img
        src={photoUrl(photo)}
        alt=""
        loading="lazy"
        decoding="async"
        onLoad={() => setState('ok')}
        onError={() => setState('failed')}
        className={`size-full object-cover transition-[opacity,transform] duration-700 group-hover:scale-105 ${state === 'ok' ? 'opacity-100' : 'opacity-0'}`}
      />
      {author && (
        <span className="absolute inset-x-0 bottom-0 truncate bg-gradient-to-t from-black/70 to-transparent px-1.5 pb-1 pt-3 text-[9px] leading-none text-white/85" title={`Photo by ${author} on Google`}>
          {author}
        </span>
      )}
      {n != null && <span aria-hidden className="absolute left-1.5 top-1.5 grid size-5 place-items-center rounded-full bg-black/65 text-[11px] font-semibold text-white backdrop-blur-sm">{n}</span>}
    </div>
  );
}
