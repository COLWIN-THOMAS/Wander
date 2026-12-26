'use client';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MotionConfig } from 'motion/react';
import { useEffect, useState } from 'react';
import { ServiceWorker } from '@/components/ServiceWorker';
import { AuthProvider } from '@/lib/auth';
import { installErrorReporting } from '@/lib/errors';

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () => new QueryClient({ defaultOptions: { queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false } } }),
  );
  useEffect(() => installErrorReporting(), []);
  return (
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="user" transition={{ ease: [0.16, 1, 0.3, 1], duration: 0.8 }}>
        <AuthProvider>{children}</AuthProvider>
        <ServiceWorker />
      </MotionConfig>
    </QueryClientProvider>
  );
}
