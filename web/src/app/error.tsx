'use client';

import { useEffect } from 'react';
import { Button } from '@/components/Button';
import { reportError } from '@/lib/errors';

/** Any page that crashes lands here instead of a blank screen - and we hear about it. */
export default function PageError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => { reportError(error.message || 'Page error', error.stack); }, [error]);
  return (
    <main id="main" className="grid min-h-dvh place-items-center bg-bg px-6 text-center">
      <div>
        <p className="serif-accent text-4xl">Something went wrong here.</p>
        <p className="mx-auto mt-3 max-w-sm text-ink-2">We’ve been told about it. Try again - your trips are safe.</p>
        <Button className="mt-8" onClick={reset}>Try again</Button>
      </div>
    </main>
  );
}
