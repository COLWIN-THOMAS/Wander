import type { MetadataRoute } from 'next';

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: 'Wander — trips planned beautifully',
    short_name: 'Wander',
    description: 'Plan a trip by chatting with Ava, then follow it day by day — stays, food, budget and friends, even offline.',
    start_url: '/home',
    display: 'standalone',
    background_color: '#07090a',
    theme_color: '#07090a',
    icons: [
      { src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
      { src: '/icon-512.png', sizes: '512x512', type: 'image/png' },
      { src: '/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
  };
}
