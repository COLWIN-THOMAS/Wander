'use client';

import Link from 'next/link';
import { useState } from 'react';
import { AuthShell } from '@/components/auth/AuthShell';
import { Field } from '@/components/auth/Field';
import { FormError } from '@/components/auth/FormError';
import { Button } from '@/components/Button';
import { api } from '@/lib/api';

export default function ForgotPage() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try { await api('/auth/forgot', { method: 'POST', body: { email: email.trim() }, auth: false }); setSent(true); }
    catch (err) { setError(err instanceof Error ? err.message : 'Something went wrong.'); }
    finally { setBusy(false); }
  }

  return (
    <AuthShell
      title={sent ? 'Check your inbox.' : 'Forgot your password?'}
      subtitle={sent ? `If ${email.trim()} has a Wander account, a reset link is on its way. It works once, for 30 minutes.` : 'Tell us your email and we’ll send a link to choose a new one.'}
      footer={<>Remembered it? <Link href="/login" className="font-medium text-ink underline-offset-4 hover:underline">Sign in</Link></>}
    >
      {sent ? (
        <p className="text-sm text-ink-2">Nothing after a few minutes? Check spam, or <button type="button" className="font-medium text-ink underline" onClick={() => setSent(false)}>try again</button>.</p>
      ) : (
        <form onSubmit={onSubmit} noValidate>
          <FormError message={error} attempt={0} />
          <Field label="Email" type="email" autoComplete="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <Button type="submit" size="lg" className="mt-6 w-full" loading={busy} disabled={!email.includes('@')}>Send reset link</Button>
        </form>
      )}
    </AuthShell>
  );
}
