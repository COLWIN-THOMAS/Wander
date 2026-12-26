'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { motion } from 'motion/react';
import { Camera, Loader2, Lock, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { TRAVEL_STYLES, upload, type ProfileCard, type ProfileView } from '@/lib/social';
import { Avatar } from './Avatar';

/** Everything about your public self in one sheet: photo, name, username, bio, styles, privacy, blocks. */
export function EditProfile({ me, onClose }: { me: ProfileView; onClose: () => void }) {
  const qc = useQueryClient();
  const file = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState({ display_name: me.display_name, username: me.username, bio: me.bio ?? '', home_city: me.home_city ?? '', travel_styles: me.travel_styles, is_private: me.is_private });
  const [avatar, setAvatar] = useState(me.avatar_url);
  const [busy, setBusy] = useState<'save' | 'avatar' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const blocks = useQuery({ queryKey: ['blocks'], queryFn: () => api<{ people: ProfileCard[] }>('/social/blocks') });
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k); }, [onClose]);

  function done(p: ProfileView, previous: string) {
    qc.setQueryData(['social-me'], { profile: p });
    qc.setQueryData(['profile', p.username], { profile: p });
    if (previous !== p.username) window.history.replaceState(null, '', `/u/${p.username}`);
    void qc.invalidateQueries({ queryKey: ['profile'] });
  }

  async function save() {
    setBusy('save'); setError(null);
    try {
      const r = await api<{ profile: ProfileView }>('/social/profile', { method: 'PATCH', body: form });
      done(r.profile, me.username);
      onClose();
    } catch (e) { setError(e instanceof Error ? e.message : 'Couldn’t save.'); } finally { setBusy(null); }
  }

  async function changeAvatar(f: File) {
    setBusy('avatar'); setError(null);
    const fd = new FormData(); fd.append('file', f, f.name);
    try {
      const r = await upload<{ profile: ProfileView }>('/social/profile/avatar', fd, undefined, 'PUT');
      setAvatar(r.profile.avatar_url); done(r.profile, me.username);
    } catch (e) { setError(e instanceof Error ? e.message : 'Couldn’t upload that photo.'); } finally { setBusy(null); }
  }

  const field = 'w-full rounded-2xl bg-surface px-4 text-[15px] ring-1 ring-line outline-none focus:ring-2 focus:ring-accent';
  const set = (k: keyof typeof form, v: unknown) => setForm((f) => ({ ...f, [k]: v }));
  return (
    <motion.div className="fixed inset-0 z-[90] grid place-items-end bg-black/55 backdrop-blur-sm sm:place-items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} onClick={onClose}>
      <motion.div role="dialog" aria-modal="true" aria-label="Edit profile" onClick={(e) => e.stopPropagation()} initial={{ y: 40 }} animate={{ y: 0 }}
        className="flex max-h-[92dvh] w-full max-w-lg flex-col overflow-hidden rounded-t-[30px] bg-bg sm:rounded-[30px]">
        <header className="flex items-center justify-between border-b border-line px-5 py-4">
          <button type="button" onClick={onClose} aria-label="Close" className="grid size-9 place-items-center rounded-full hover:bg-ink/5"><X className="size-5" /></button>
          <h2 className="text-[17px] font-semibold tracking-tight">Edit profile</h2>
          <button type="button" onClick={save} disabled={busy !== null} className="h-9 rounded-full bg-ink px-4 text-sm font-semibold text-bg disabled:opacity-40">{busy === 'save' ? <Loader2 className="size-4 animate-spin" /> : 'Save'}</button>
        </header>
        <div className="space-y-4 overflow-y-auto p-5">
          <div className="flex items-center gap-4">
            <button type="button" onClick={() => file.current?.click()} className="relative rounded-full" aria-label="Change profile photo">
              <Avatar who={{ ...me, avatar_url: avatar }} size={76} />
              <span className="absolute -bottom-0.5 -right-0.5 grid size-7 place-items-center rounded-full bg-ink text-bg ring-2 ring-bg">{busy === 'avatar' ? <Loader2 className="size-3.5 animate-spin" /> : <Camera className="size-3.5" />}</span>
            </button>
            <input ref={file} type="file" accept="image/*" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void changeAvatar(f); e.target.value = ''; }} />
            <p className="text-sm text-ink-2">A clear photo helps fellow travellers recognise you.</p>
          </div>
          <label className="block"><span className="mb-1.5 block text-sm font-medium">Name</span><input value={form.display_name} onChange={(e) => set('display_name', e.target.value.slice(0, 50))} className={`${field} h-12`} /></label>
          <label className="block"><span className="mb-1.5 block text-sm font-medium">Username</span><input value={form.username} onChange={(e) => set('username', e.target.value.replace(/\s/g, '').toLowerCase().slice(0, 30))} autoCapitalize="none" spellCheck={false} className={`${field} h-12`} /></label>
          <label className="block"><span className="mb-1.5 block text-sm font-medium">Bio</span><textarea value={form.bio} onChange={(e) => set('bio', e.target.value.slice(0, 300))} rows={3} placeholder="Chai in the hills, trains over planes…" className={`${field} resize-none py-3`} /></label>
          <label className="block"><span className="mb-1.5 block text-sm font-medium">Home city</span><input value={form.home_city} onChange={(e) => set('home_city', e.target.value.slice(0, 80))} placeholder="e.g. Pune" className={`${field} h-12`} /></label>
          <div>
            <span className="mb-1.5 block text-sm font-medium">How you travel <span className="font-normal text-ink-3">(up to 6)</span></span>
            <div className="flex flex-wrap gap-1.5">
              {TRAVEL_STYLES.map((s) => {
                const on = form.travel_styles.includes(s);
                return <button key={s} type="button" aria-pressed={on} onClick={() => set('travel_styles', on ? form.travel_styles.filter((x) => x !== s) : [...form.travel_styles, s].slice(-6))}
                  className={`h-8 rounded-full px-3 text-[13px] font-medium capitalize ${on ? 'bg-ink text-bg' : 'bg-surface text-ink-2 ring-1 ring-inset ring-line'}`}>{s}</button>;
              })}
            </div>
          </div>
          <label className="flex cursor-pointer items-start gap-3 rounded-2xl bg-surface p-4 ring-1 ring-line">
            <input type="checkbox" checked={form.is_private} onChange={(e) => set('is_private', e.target.checked)} className="mt-1 size-4 accent-[var(--accent)]" />
            <span><span className="flex items-center gap-1.5 font-medium"><Lock className="size-3.5" />Private account</span><span className="text-sm text-ink-2">Only approved followers see your posts. Switching to public approves everyone waiting.</span></span>
          </label>
          {(blocks.data?.people.length ?? 0) > 0 && (
            <div>
              <span className="mb-1.5 block text-sm font-medium">Blocked</span>
              <ul className="divide-y divide-line rounded-2xl bg-surface ring-1 ring-line">
                {blocks.data!.people.map((p) => (
                  <li key={p.username} className="flex items-center gap-3 px-4 py-2.5">
                    <Avatar who={p} size={32} /><span className="flex-1 text-[15px]">{p.username}</span>
                    <button type="button" className="text-sm font-medium text-accent" onClick={async () => { await api(`/social/users/${p.username}/block`, { method: 'DELETE' }); void blocks.refetch(); }}>Unblock</button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {error && <p className="text-sm text-danger" role="alert">{error}</p>}
        </div>
      </motion.div>
    </motion.div>
  );
}
