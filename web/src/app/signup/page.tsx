'use client';

import Link from 'next/link';
import { useState } from 'react';
import { AuthShell } from '@/components/auth/AuthShell';
import { Field } from '@/components/auth/Field';
import { FormError } from '@/components/auth/FormError';
import { Button } from '@/components/Button';
import { useAuth } from '@/lib/auth';
import { useWithNext } from '@/lib/planLink';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function SignupPage() {
  const switchHref = useWithNext('/login');
  const { register } = useAuth();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [agreed, setAgreed] = useState(false);

  const nameErr = touched && !name.trim() ? 'Tell us what to call you.' : null;
  const emailErr = touched && !EMAIL_RE.test(email.trim()) ? 'Enter a valid email address.' : null;
  const pwErr = touched && password.length < 8 ? 'Use at least 8 characters.' : null;
  const termsErr = touched && !agreed ? 'Please agree to continue.' : null;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (!name.trim() || !EMAIL_RE.test(email.trim()) || password.length < 8 || !agreed) return;
    setBusy(true);
    setError(null);
    try {
      await register(name, email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create your account.');
      setAttempt((n) => n + 1);
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Let’s plan something good."
      subtitle="Create your free account. It takes ten seconds."
      footer={<>Already have an account? <Link href={switchHref} className="font-medium text-ink underline-offset-4 hover:underline">Sign in</Link></>}
    >
      <form onSubmit={onSubmit} noValidate>
        <FormError message={error} attempt={attempt} />
        <div className="space-y-3">
          <Field label="Your first name" autoComplete="given-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} error={nameErr} />
          <Field label="Email" type="email" autoComplete="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} error={emailErr} />
          <Field
            label="Password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            maxLength={72}
            error={pwErr}
            hint="At least 8 characters."
          />
        </div>
        <label className="mt-5 flex items-start gap-3 text-[14px] leading-snug text-ink-2">
          <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} className="mt-0.5 size-4 shrink-0 accent-[var(--accent)]" />
          <span>I agree to the <Link href="/terms" target="_blank" className="font-medium text-ink underline underline-offset-2">Terms</Link> and <Link href="/privacy" target="_blank" className="font-medium text-ink underline underline-offset-2">Privacy Policy</Link>, and I&apos;m 18 or older.</span>
        </label>
        {termsErr && <p role="alert" className="mt-1.5 text-sm text-danger">{termsErr}</p>}
        <Button type="submit" size="lg" className="mt-6 w-full" loading={busy} arrow>
          Create account
        </Button>
      </form>
    </AuthShell>
  );
}
