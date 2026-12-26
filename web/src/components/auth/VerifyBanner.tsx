'use client';

import { MailCheck } from 'lucide-react';
import { useState } from 'react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';

/** Shown until the email is confirmed: posting and messaging need it (it keeps out throwaway spam accounts). */
export function VerifyBanner() {
  const { user } = useAuth();
  const [state, setState] = useState<'idle' | 'sending' | 'sent' | 'error'>('idle');
  const [message, setMessage] = useState('');
  if (!user || user.email_verified) return null;
  async function resend() {
    setState('sending');
    try { await api('/auth/verify/resend', { method: 'POST' }); setState('sent'); }
    catch (e) { setMessage(e instanceof Error ? e.message : 'Could not send it.'); setState('error'); }
  }
  return (
    <div role="status" className="mx-auto mt-3 flex max-w-6xl flex-wrap items-center gap-x-3 gap-y-1 rounded-2xl bg-accent-soft px-4 py-2.5 text-[14px] text-ink">
      <MailCheck className="size-4 shrink-0 text-accent" />
      <span className="flex-1">Confirm your email ({user.email}) to post and message other travellers.</span>
      {state === 'sent' ? <span className="font-medium text-accent">Sent - check your inbox.</span>
        : state === 'error' ? <span className="text-danger">{message}</span>
          : <button type="button" onClick={resend} disabled={state === 'sending'} className="font-semibold underline underline-offset-2 disabled:opacity-50">{state === 'sending' ? 'Sending…' : 'Send the link again'}</button>}
    </div>
  );
}
