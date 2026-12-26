'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { EyeOff, Flag, ShieldBan, X } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Metrics } from '@/components/admin/Metrics';
import { AppBar } from '@/components/social/AppBar';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { ago, mediaUrl } from '@/lib/social';

type Report = {
  id: string; target_type: 'user' | 'post' | 'comment' | 'message'; reason: string; details: string | null;
  status: string; action: string | null; created_at: string; reporter: string | null; times_reported: number;
  owner: { username: string; display_name: string; suspended: boolean } | null;
  preview: { caption?: string | null; thumb_url?: string | null; text?: string | null; hidden?: boolean; gone?: boolean; post_id?: string };
};
const TABS = [['open', 'To review'], ['actioned', 'Actioned'], ['dismissed', 'Dismissed'], ['metrics', 'Metrics']] as const;

/** The moderation queue: oldest reports first, with what was reported and who posted it. */
export default function AdminPage() {
  const { status, user } = useAuth();
  const router = useRouter();
  const qc = useQueryClient();
  const [tab, setTab] = useState<(typeof TABS)[number][0]>('open');
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { if (status === 'signedOut') router.replace('/login'); }, [status, router]);
  const reports = useQuery({ queryKey: ['admin-reports', tab], queryFn: () => api<{ reports: Report[] }>(`/admin/reports?status=${tab}`), enabled: !!user?.is_admin && tab !== 'metrics' });

  if (status !== 'signedIn' || !user) return <div className="min-h-dvh bg-bg" />;
  if (!user.is_admin) return <><AppBar /><main id="main" className="grid min-h-[60dvh] place-items-center text-ink-2">This page isn’t available.</main></>;

  async function act(r: Report, action: 'dismiss' | 'hide' | 'suspend') {
    let reason: string | null = null;
    if (action === 'suspend') {
      reason = window.prompt(`Suspend @${r.owner?.username}? They’ll be signed out everywhere and their posts hidden. Reason (they’ll see it):`, 'Breaking the community rules.');
      if (reason === null) return;
    }
    setBusy(r.id); setError(null);
    try { await api(`/admin/reports/${r.id}`, { method: 'POST', body: { action, reason } }); await qc.invalidateQueries({ queryKey: ['admin-reports'] }); }
    catch (e) { setError(e instanceof Error ? e.message : 'That didn’t work.'); }
    finally { setBusy(null); }
  }

  const list = reports.data?.reports ?? [];
  return (
    <>
      <AppBar />
      <main id="main" tabIndex={-1} className="mx-auto max-w-3xl px-4 pb-28 pt-8 sm:px-6">
        <h1 className="display text-4xl">Moderation & metrics</h1>
        <div className="-mx-4 mt-5 flex gap-2 overflow-x-auto px-4 pb-1" role="tablist">
          {TABS.map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
              className={`h-10 shrink-0 whitespace-nowrap rounded-full px-4 text-[14px] font-medium ${tab === k ? 'bg-ink text-bg' : 'ring-1 ring-line'}`}>{label}</button>
          ))}
        </div>
        {error && <p role="alert" className="mt-4 text-sm text-danger">{error}</p>}
        {tab === 'metrics' ? <Metrics /> : reports.isPending ? <div className="mt-6 h-40 animate-pulse rounded-[24px] bg-surface-2" />
          : list.length === 0 ? <p className="mt-10 text-center text-ink-2">{tab === 'open' ? 'Nothing to review. 🎉' : 'Nothing here yet.'}</p>
          : (
            <ul className="mt-6 space-y-4">
              {list.map((r) => (
                <li key={r.id} className="rounded-[24px] bg-surface p-5 ring-1 ring-line">
                  <div className="flex flex-wrap items-center gap-2 text-[13px] text-ink-3">
                    <Flag className="size-4 text-danger" />
                    <span className="font-semibold capitalize text-ink">{r.reason.replace(/_/g, ' ')}</span>
                    <span>· a {r.target_type}</span>{r.times_reported > 1 && <span className="font-medium text-danger">· reported {r.times_reported}×</span>}
                    <span>· {ago(r.created_at)}</span>{r.reporter && <span>· by @{r.reporter}</span>}
                  </div>
                  <div className="mt-3 flex gap-4">
                    {r.preview.thumb_url && (
                      // eslint-disable-next-line @next/next/no-img-element -- moderation preview of the reported media
                      <img src={mediaUrl(r.preview.thumb_url) ?? ''} alt="" className="size-24 shrink-0 rounded-xl object-cover" />
                    )}
                    <div className="min-w-0 flex-1">
                      {r.owner && <p className="font-medium"><Link href={`/u/${r.owner.username}`} className="hover:underline">{r.owner.display_name} @{r.owner.username}</Link>{r.owner.suspended && <span className="ml-2 rounded-full bg-danger/10 px-2 py-0.5 text-xs text-danger">suspended</span>}</p>}
                      <p className="mt-1 whitespace-pre-wrap break-words text-[15px] text-ink-2">{r.preview.gone ? 'Already deleted.' : r.preview.caption ?? r.preview.text ?? ''}</p>
                      {r.details && <p className="mt-2 rounded-xl bg-surface-2 px-3 py-2 text-sm">“{r.details}”</p>}
                      {r.action && <p className="mt-2 text-sm text-ink-3">Outcome: {r.action.replace(/_/g, ' ')}</p>}
                    </div>
                  </div>
                  {tab === 'open' && (
                    <div className="mt-4 flex flex-wrap gap-2">
                      <button type="button" disabled={busy === r.id} onClick={() => act(r, 'dismiss')} className="inline-flex h-9 items-center gap-1.5 rounded-full px-4 text-sm font-medium ring-1 ring-line hover:bg-ink/5 disabled:opacity-40"><X className="size-4" />Dismiss</button>
                      {r.target_type === 'post' && !r.preview.gone && <button type="button" disabled={busy === r.id} onClick={() => act(r, 'hide')} className="inline-flex h-9 items-center gap-1.5 rounded-full px-4 text-sm font-medium ring-1 ring-line hover:bg-ink/5 disabled:opacity-40"><EyeOff className="size-4" />Hide post</button>}
                      {r.owner && !r.owner.suspended && <button type="button" disabled={busy === r.id} onClick={() => act(r, 'suspend')} className="inline-flex h-9 items-center gap-1.5 rounded-full bg-danger px-4 text-sm font-medium text-white disabled:opacity-40"><ShieldBan className="size-4" />Suspend account</button>}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
      </main>
    </>
  );
}
