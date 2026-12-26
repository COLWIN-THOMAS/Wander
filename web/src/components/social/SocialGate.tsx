'use client';

import { useRouter } from 'next/navigation';
import { useEffect } from 'react';
import { ErrorState } from '../ErrorState';
import { firstName, useAuth } from '@/lib/auth';
import type { ProfileView } from '@/lib/social';
import { VerifyBanner } from '../auth/VerifyBanner';
import { AppBar } from './AppBar';
import { useMe } from './hooks';
import { ProfileSetup } from './ProfileSetup';

/** Every community page: signed in, with a profile (setting one up first if needed), under the app bar. */
export function SocialGate({ children }: { children: (me: ProfileView) => React.ReactNode }) {
  const { status, user } = useAuth();
  const router = useRouter();
  useEffect(() => { if (status === 'signedOut') router.replace('/login'); }, [status, router]);
  const me = useMe(status === 'signedIn');
  if (status !== 'signedIn' || !user) return <div className="min-h-dvh bg-bg" />;
  return (
    <>
      <AppBar />
      <div className="px-4 sm:px-6"><VerifyBanner /></div>
      <main id="main" tabIndex={-1} className="mx-auto max-w-6xl px-4 pb-28 pt-8 sm:px-6">
        {me.isPending ? (
          <div className="mx-auto mt-16 h-40 max-w-md animate-pulse rounded-[28px] bg-surface-2" />
        ) : me.isError ? (
          <ErrorState className="mx-auto mt-16 max-w-xl" error={me.error} onRetry={() => me.refetch()} retrying={me.isFetching} />
        ) : !me.data.profile ? (
          <ProfileSetup suggested={me.data.suggested_username} defaultName={user.name || firstName(user)} />
        ) : (
          children(me.data.profile)
        )}
      </main>
    </>
  );
}
