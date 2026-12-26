'use client';

import { Download, KeyRound, LogOut, ShieldAlert, Trash2 } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Field } from '@/components/auth/Field';
import { VerifyBanner } from '@/components/auth/VerifyBanner';
import { Button } from '@/components/Button';
import { AppBar } from '@/components/social/AppBar';
import { api, apiBase, CSRF_HEADER } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { TokenResponse } from '@/lib/types';

function Section({ icon: Icon, title, children, danger = false }: { icon: typeof KeyRound; title: string; children: React.ReactNode; danger?: boolean }) {
  return (
    <section className="rounded-[26px] bg-surface p-6 ring-1 ring-line">
      <h2 className={`flex items-center gap-2 text-lg font-semibold tracking-tight ${danger ? 'text-danger' : ''}`}><Icon className="size-5" />{title}</h2>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Note({ ok, text }: { ok: boolean; text: string | null }) {
  return text ? <p role="status" className={`mt-3 text-sm ${ok ? 'text-accent' : 'text-danger'}`}>{text}</p> : null;
}

export default function SettingsPage() {
  const { status, user, adopt, signOut } = useAuth();
  const router = useRouter();
  useEffect(() => { if (status === 'signedOut') router.replace('/login?next=%2Fsettings'); }, [status, router]);

  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [pw, setPw] = useState<{ ok: boolean; text: string | null; busy: boolean }>({ ok: true, text: null, busy: false });
  const [everywhere, setEverywhere] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);
  const [delPw, setDelPw] = useState('');
  const [del, setDel] = useState<{ text: string | null; busy: boolean }>({ text: null, busy: false });

  if (status !== 'signedIn' || !user) return <div className="min-h-dvh bg-bg" />;

  async function changePassword(e: React.FormEvent) {
    e.preventDefault();
    setPw({ ok: true, text: null, busy: true });
    try {
      adopt(await api<TokenResponse>('/auth/password', { method: 'POST', body: { current_password: current, new_password: next } }));
      setCurrent(''); setNext('');
      setPw({ ok: true, text: 'Password changed. Other devices have been signed out.', busy: false });
    } catch (err) { setPw({ ok: false, text: err instanceof Error ? err.message : 'Could not change it.', busy: false }); }
  }

  async function signOutEverywhere() {
    if (!window.confirm('Sign out of Wander on every device, including this one?')) return;
    setEverywhere(true);
    try { await api('/auth/logout-all', { method: 'POST' }); } finally { signOut(); router.replace('/login'); }
  }

  async function download() {
    setExporting('Preparing your file…');
    try {
      const res = await fetch(`${apiBase()}/auth/me/export`, { credentials: 'include', headers: { ...CSRF_HEADER } });
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? 'Could not prepare your data.');
      const url = URL.createObjectURL(await res.blob());
      const a = Object.assign(document.createElement('a'), { href: url, download: `wander-data-${new Date().toISOString().slice(0, 10)}.json` });
      a.click();
      URL.revokeObjectURL(url);
      setExporting(null);
    } catch (err) { setExporting(err instanceof Error ? err.message : 'Could not prepare your data.'); }
  }

  async function deleteAccount(e: React.FormEvent) {
    e.preventDefault();
    if (!window.confirm('Delete your account and everything in it - trips, posts, messages? This can’t be undone.')) return;
    setDel({ text: null, busy: true });
    try { await api('/auth/me', { method: 'DELETE', body: { password: delPw } }); signOut(); router.replace('/'); }
    catch (err) { setDel({ text: err instanceof Error ? err.message : 'Could not delete the account.', busy: false }); }
  }

  return (
    <>
      <AppBar />
      <VerifyBanner />
      <main id="main" tabIndex={-1} className="mx-auto max-w-2xl space-y-5 px-4 pb-28 pt-8 sm:px-6">
        <div>
          <h1 className="display text-4xl">Settings</h1>
          <p className="mt-2 text-ink-2">{user.email}{user.email_verified ? ' · confirmed' : ' · not confirmed yet'}</p>
        </div>

        <Section icon={KeyRound} title="Password">
          <form onSubmit={changePassword} className="space-y-3">
            <Field label="Current password" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} maxLength={72} />
            <Field label="New password" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} maxLength={72} hint="At least 8 characters. Changing it signs out your other devices." />
            <Button type="submit" loading={pw.busy} disabled={!current || next.length < 8}>Change password</Button>
          </form>
          <Note ok={pw.ok} text={pw.text} />
        </Section>

        <Section icon={LogOut} title="Devices">
          <p className="text-[15px] text-ink-2">Lost a phone, or signed in somewhere you shouldn’t have? End every session at once.</p>
          <Button variant="ghost" className="mt-4 ring-1 ring-line" loading={everywhere} onClick={signOutEverywhere}>Sign out everywhere</Button>
        </Section>

        <Section icon={Download} title="Your data">
          <p className="text-[15px] text-ink-2">Download everything Wander holds about you - trips, spending, posts, comments and the messages you sent - as one file.</p>
          <Button variant="ghost" className="mt-4 ring-1 ring-line" onClick={download} loading={exporting === 'Preparing your file…'}>Download my data</Button>
          {exporting && exporting !== 'Preparing your file…' && <Note ok={false} text={exporting} />}
        </Section>

        <Section icon={ShieldAlert} title="Delete account" danger>
          <p className="text-[15px] text-ink-2">Removes your account and everything linked to it, for good. Enter your password to confirm.</p>
          <form onSubmit={deleteAccount} className="mt-4 space-y-3">
            <Field label="Password" type="password" autoComplete="current-password" value={delPw} onChange={(e) => setDelPw(e.target.value)} maxLength={72} />
            <Button type="submit" variant="ghost" className="text-danger ring-1 ring-danger/40" loading={del.busy} disabled={!delPw}><Trash2 className="size-4" /> Delete my account</Button>
          </form>
          <Note ok={false} text={del.text} />
        </Section>
      </main>
    </>
  );
}
