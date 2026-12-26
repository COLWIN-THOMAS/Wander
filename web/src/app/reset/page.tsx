'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useState } from 'react';
import { AuthShell } from '@/components/auth/AuthShell';
import { Field } from '@/components/auth/Field';
import { FormError } from '@/components/auth/FormError';
import { Button } from '@/components/Button';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { TokenResponse } from '@/lib/types';

function Reset() {
  const token = useSearchParams().get('token') ?? '';
  const { adopt } = useAuth();
  const router = useRouter();
  const [password, setPassword] = useState('');
  const [again, setAgain] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mismatch = again.length > 0 && again !== password;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (password.length < 8 || mismatch) return;
    setBusy(true); setError(null);
    try {
      adopt(await api<TokenResponse>('/auth/reset', { method: 'POST', body: { token, password }, auth: false }));
      router.replace('/home');
    } catch (err) { setError(err instanceof Error ? err.message : 'Something went wrong.'); setBusy(false); }
  }

  return (
    <AuthShell redirectSignedIn={false} title="Choose a new password." subtitle="Every device signed in with the old one will be signed out."
      footer={<>Link not working? <Link href="/forgot" className="font-medium text-ink underline-offset-4 hover:underline">Get a new one</Link></>}>
      <form onSubmit={onSubmit} noValidate>
        <FormError message={error} attempt={0} />
        <div className="space-y-3">
          <Field label="New password" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} maxLength={72} hint="At least 8 characters." />
          <Field label="Type it again" type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} maxLength={72} error={mismatch ? 'These don’t match.' : null} />
        </div>
        <Button type="submit" size="lg" className="mt-6 w-full" loading={busy} disabled={!token || password.length < 8 || again !== password}>Save and sign in</Button>
      </form>
    </AuthShell>
  );
}

export default function ResetPage() {
  return <Suspense fallback={<div className="min-h-dvh bg-bg" />}><Reset /></Suspense>;
}
