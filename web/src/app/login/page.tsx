'use client';

import Link from 'next/link';
import { useState } from 'react';
import { AuthShell } from '@/components/auth/AuthShell';
import { Field } from '@/components/auth/Field';
import { FormError } from '@/components/auth/FormError';
import { Button } from '@/components/Button';
import { useAuth } from '@/lib/auth';
import { useWithNext } from '@/lib/planLink';

export default function LoginPage() {
  const switchHref = useWithNext('/signup');
  const { signIn } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not sign in.');
      setAttempt((n) => n + 1);
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Welcome back."
      subtitle="Sign in and pick up right where you left off."
      footer={<>New here? <Link href={switchHref} className="font-medium text-ink underline-offset-4 hover:underline">Create an account</Link></>}
    >
      <form onSubmit={onSubmit} noValidate>
        <FormError message={error} attempt={attempt} />
        <div className="space-y-3">
          <Field label="Email" type="email" autoComplete="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <Field label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </div>
        <p className="mt-3 text-right text-sm"><Link href="/forgot" className="font-medium text-ink-2 underline-offset-4 hover:text-ink hover:underline">Forgot password?</Link></p>
        <Button type="submit" size="lg" className="mt-6 w-full" loading={busy} disabled={!email || !password}>
          Sign in
        </Button>
      </form>
    </AuthShell>
  );
}
