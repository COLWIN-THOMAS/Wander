'use client';

import { useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useRef, useState } from 'react';
import { AuthShell } from '@/components/auth/AuthShell';
import { ButtonLink } from '@/components/Button';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';

function Verify() {
  const token = useSearchParams().get('token') ?? '';
  const { status, refreshUser } = useAuth();
  const [state, setState] = useState<'working' | 'done' | 'failed'>(token ? 'working' : 'failed');
  const [message, setMessage] = useState('This link is missing its code.');
  const ran = useRef(false);
  useEffect(() => {
    if (!token || ran.current) return;
    ran.current = true; // a link works once - never send it twice
    api('/auth/verify', { method: 'POST', body: { token }, auth: false })
      .then(() => { setState('done'); if (status === 'signedIn') void refreshUser(); })
      .catch((e) => { setMessage(e instanceof Error ? e.message : 'This link didn’t work.'); setState('failed'); });
  }, [token, status, refreshUser]);
  return (
    <AuthShell redirectSignedIn={false}
      title={state === 'done' ? 'Email confirmed.' : state === 'working' ? 'Confirming…' : 'That link didn’t work.'}
      subtitle={state === 'done' ? 'You can post, comment and message other travellers now.' : state === 'working' ? 'One moment.' : message}
      footer={null}>
      {state !== 'working' && <ButtonLink href={status === 'signedIn' ? '/feed' : '/login'} arrow>{status === 'signedIn' ? 'Go to the feed' : 'Sign in'}</ButtonLink>}
    </AuthShell>
  );
}

export default function VerifyPage() {
  return <Suspense fallback={<div className="min-h-dvh bg-bg" />}><Verify /></Suspense>;
}
