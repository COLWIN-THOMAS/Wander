'use client';

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowLeft, ArrowRight, ImagePlus, Loader2, MapPin, Plane, Star, X } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { upload, type Post } from '@/lib/social';
import type { TripSummary } from '@/lib/types';

const MAX_FILES = 10;
const MAX_IMAGE = 20 * 1024 * 1024;
const MAX_VIDEO = 150 * 1024 * 1024;
const MAX_SECONDS = 90;

type Item = { id: string; file: File; url: string; kind: 'image' | 'video' };

function videoSeconds(url: string): Promise<number> {
  return new Promise((resolve) => {
    const v = document.createElement('video');
    v.preload = 'metadata';
    v.onloadedmetadata = () => resolve(v.duration || 0);
    v.onerror = () => resolve(0);
    v.src = url;
  });
}

/** Make a post: up to 10 photos/videos (checked before anything uploads), caption, place, optional trip. */
export function Composer({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [caption, setCaption] = useState('');
  const [place, setPlace] = useState('');
  const [tripId, setTripId] = useState('');
  const [problem, setProblem] = useState<string | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [dragging, setDragging] = useState(false);
  const trips = useQuery({ queryKey: ['trips'], queryFn: () => api<TripSummary[]>('/trips'), staleTime: 60_000 });

  // free each preview's memory when it's removed, and all of them when the composer closes
  const live = useRef<Item[]>([]);
  useEffect(() => { live.current = items; }, [items]);
  useEffect(() => () => live.current.forEach((i) => URL.revokeObjectURL(i.url)), []);
  const busy = progress !== null;
  const close = useCallback(() => { if (!busy) onClose(); }, [busy, onClose]);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && close(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k); }, [close]);

  async function add(files: FileList | File[]) {
    setProblem(null);
    const next: Item[] = [];
    for (const f of Array.from(files)) {
      const kind = f.type.startsWith('image/') ? 'image' : f.type.startsWith('video/') ? 'video' : null;
      if (!kind) { setProblem(`“${f.name}” isn’t a photo or video.`); continue; }
      if (kind === 'image' && f.size > MAX_IMAGE) { setProblem(`“${f.name}” is over 20 MB.`); continue; }
      if (kind === 'video' && f.size > MAX_VIDEO) { setProblem(`“${f.name}” is over 150 MB.`); continue; }
      const url = URL.createObjectURL(f);
      if (kind === 'video' && (await videoSeconds(url)) > MAX_SECONDS + 0.5) {
        URL.revokeObjectURL(url); setProblem(`“${f.name}” is longer than ${MAX_SECONDS} seconds. Trim it first.`); continue;
      }
      next.push({ id: `${f.name}-${f.size}-${f.lastModified}-${Math.random()}`, file: f, url, kind });
    }
    setItems((cur) => {
      const all = [...cur, ...next];
      if (all.length > MAX_FILES) setProblem(`A post can have up to ${MAX_FILES} photos or videos.`);
      return all.slice(0, MAX_FILES);
    });
  }

  function move(i: number, d: number) {
    setItems((cur) => { const a = [...cur]; const j = i + d; if (j < 0 || j >= a.length) return a; [a[i], a[j]] = [a[j], a[i]]; return a; });
  }

  async function share() {
    if (!items.length || busy) return;
    setProblem(null);
    const form = new FormData();
    items.forEach((i) => form.append('files', i.file, i.file.name));
    if (caption.trim()) form.append('caption', caption.trim());
    if (place.trim()) form.append('place', place.trim());
    if (tripId) form.append('trip_id', tripId);
    setProgress(0);
    try {
      const r = await upload<{ post: Post }>('/social/posts', form, (f) => setProgress(f));
      await Promise.all([qc.invalidateQueries({ queryKey: ['feed'] }), qc.invalidateQueries({ queryKey: ['social-me'] }), qc.invalidateQueries({ queryKey: ['profile-posts'] })]);
      onClose();
      router.push(`/u/${r.post.author.username}`);
    } catch (e) {
      setProblem(e instanceof Error ? e.message : 'Couldn’t post that. Please try again.');
      setProgress(null);
    }
  }

  const field = 'w-full rounded-2xl bg-surface px-4 text-[15px] ring-1 ring-line outline-none focus:ring-2 focus:ring-accent';
  return (
    <motion.div className="fixed inset-0 z-[90] grid place-items-end bg-black/55 backdrop-blur-sm sm:place-items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} onClick={close}>
      <motion.div role="dialog" aria-modal="true" aria-label="New post" onClick={(e) => e.stopPropagation()} initial={{ y: 40, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 300, damping: 30 }}
        className="flex max-h-[92dvh] w-full max-w-2xl flex-col overflow-hidden rounded-t-[30px] bg-bg sm:rounded-[30px]">
        <header className="flex items-center justify-between border-b border-line px-5 py-4">
          <button type="button" onClick={close} disabled={busy} aria-label="Close" className="grid size-9 place-items-center rounded-full hover:bg-ink/5 disabled:opacity-30"><X className="size-5" /></button>
          <h2 className="text-[17px] font-semibold tracking-tight">New post</h2>
          <button type="button" onClick={share} disabled={!items.length || busy} className="h-9 rounded-full bg-ink px-4 text-sm font-semibold text-bg disabled:opacity-30">
            {busy ? <Loader2 className="size-4 animate-spin" /> : 'Share'}
          </button>
        </header>
        <div className="overflow-y-auto p-5">
          {items.length === 0 ? (
            <button type="button" onClick={() => input.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)}
              onDrop={(e) => { e.preventDefault(); setDragging(false); void add(e.dataTransfer.files); }}
              className={`flex aspect-[4/3] w-full flex-col items-center justify-center gap-3 rounded-[24px] border-2 border-dashed transition-colors ${dragging ? 'border-accent bg-accent-soft' : 'border-line bg-surface'}`}>
              <ImagePlus className="size-10 text-ink-3" strokeWidth={1.5} />
              <span className="text-[17px] font-medium">Add photos and videos</span>
              <span className="text-sm text-ink-3">Up to 10 · videos up to 90 seconds · or drop them here</span>
            </button>
          ) : (
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
              <AnimatePresence initial={false}>
                {items.map((it, k) => (
                  <motion.div key={it.id} layout initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.9 }}
                    className="group relative aspect-square overflow-hidden rounded-xl bg-surface-2">
                    {it.kind === 'image'
                      // eslint-disable-next-line @next/next/no-img-element -- local preview of a file being posted
                      ? <img src={it.url} alt="" className="size-full object-cover" />
                      : <video src={it.url} muted playsInline className="size-full object-cover" />}
                    {k === 0 && <span className="absolute left-1.5 top-1.5 inline-flex items-center gap-1 rounded-full bg-black/60 px-2 py-0.5 text-[11px] font-medium text-white"><Star className="size-3" />Cover</span>}
                    <button type="button" disabled={busy} onClick={() => { URL.revokeObjectURL(it.url); setItems((c) => c.filter((x) => x.id !== it.id)); }} aria-label="Remove" className="absolute right-1.5 top-1.5 grid size-7 place-items-center rounded-full bg-black/60 text-white"><X className="size-4" /></button>
                    <div className="absolute inset-x-1.5 bottom-1.5 flex justify-between opacity-100 sm:opacity-0 sm:transition-opacity sm:group-hover:opacity-100">
                      <button type="button" disabled={busy || k === 0} onClick={() => move(k, -1)} aria-label="Move earlier" className="grid size-7 place-items-center rounded-full bg-black/60 text-white disabled:opacity-0"><ArrowLeft className="size-3.5" /></button>
                      <button type="button" disabled={busy || k === items.length - 1} onClick={() => move(k, 1)} aria-label="Move later" className="grid size-7 place-items-center rounded-full bg-black/60 text-white disabled:opacity-0"><ArrowRight className="size-3.5" /></button>
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>
              {items.length < MAX_FILES && !busy && (
                <button type="button" onClick={() => input.current?.click()} aria-label="Add more" className="grid aspect-square place-items-center rounded-xl border-2 border-dashed border-line text-ink-3 hover:bg-surface"><ImagePlus className="size-6" /></button>
              )}
            </div>
          )}
          <input ref={input} type="file" accept="image/*,video/*" multiple hidden onChange={(e) => { if (e.target.files) void add(e.target.files); e.target.value = ''; }} />

          {items.length > 0 && (
            <div className="mt-5 space-y-3">
              <div className="relative">
                <textarea value={caption} onChange={(e) => setCaption(e.target.value.slice(0, 2200))} rows={3} disabled={busy} placeholder="Write a caption… what made this moment?" aria-label="Caption" className={`${field} resize-none py-3`} />
                <span className="absolute bottom-2 right-3 text-xs text-ink-3 tabular-nums">{caption.length}/2200</span>
              </div>
              <label className="flex h-12 items-center gap-2 rounded-2xl bg-surface px-4 ring-1 ring-line focus-within:ring-2 focus-within:ring-accent">
                <MapPin className="size-4 text-ink-3" />
                <input value={place} onChange={(e) => setPlace(e.target.value.slice(0, 120))} disabled={busy} placeholder="Add a place (e.g. Pangong Lake, Ladakh)" className="min-w-0 flex-1 bg-transparent text-[15px] outline-none" />
              </label>
              {(trips.data?.length ?? 0) > 0 && (
                <label className="flex h-12 items-center gap-2 rounded-2xl bg-surface px-4 ring-1 ring-line focus-within:ring-2 focus-within:ring-accent">
                  <Plane className="size-4 text-ink-3" />
                  <select value={tripId} onChange={(e) => setTripId(e.target.value)} disabled={busy} aria-label="Link a trip" className="min-w-0 flex-1 bg-transparent text-[15px] outline-none">
                    <option value="">Link one of your trips (optional)</option>
                    {trips.data!.map((t) => <option key={t.id} value={t.id}>{t.destination} · {t.days_count} days</option>)}
                  </select>
                </label>
              )}
              {tripId && <p className="text-[13px] text-ink-3">Followers see the destination. If you’ve shared the trip’s link, they can open the full plan too.</p>}
            </div>
          )}
          {problem && <p className="mt-4 text-sm text-danger" role="alert">{problem}</p>}
          {busy && (
            <div className="mt-5" aria-live="polite">
              <div className="h-1.5 overflow-hidden rounded-full bg-surface-2"><motion.div className="h-full rounded-full bg-accent" animate={{ width: `${Math.round((progress ?? 0) * 100)}%` }} /></div>
              <p className="mt-2 text-sm text-ink-2">{(progress ?? 0) < 1 ? `Uploading… ${Math.round((progress ?? 0) * 100)}%` : 'Finishing up…'}</p>
            </div>
          )}
        </div>
      </motion.div>
    </motion.div>
  );
}
