'use client';

import { useEffect } from 'react';

/** Registers offline support in production builds only, so development always shows fresh code. */
export function ServiceWorker() {
  useEffect(() => {
    if (process.env.NODE_ENV !== 'production' || !('serviceWorker' in navigator)) return;
    navigator.serviceWorker.register('/sw.js', { scope: '/', updateViaCache: 'none' }).catch(() => { /* offline support is optional */ });
  }, []);
  return null;
}
