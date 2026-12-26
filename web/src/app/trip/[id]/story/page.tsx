'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowLeft, Download, ImagePlus, Sparkles, Trash2 } from 'lucide-react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { Button } from '@/components/Button';
import { RevealWords } from '@/components/Reveal';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { inr, shortDate } from '@/lib/format';
import { addPhotos, blobToDataUrl, deletePhoto, listPhotos, type TripPhoto } from '@/lib/photos';
import type { TripDetail } from '@/lib/types';

export default function StoryPage() {
  return (
    <Suspense fallback={<div className="min-h-dvh bg-bg" />}>
      <StoryRoute />
    </Suspense>
  );
}

function StoryRoute() {
  const { status } = useAuth();
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  useEffect(() => { if (status === 'signedOut') router.replace('/login'); }, [status, router]);
  if (status !== 'signedIn') return <div className="min-h-dvh bg-bg" />;
  return <Story id={id} />;
}

function usePhotos(tripId: string) {
  const [photos, setPhotos] = useState<(TripPhoto & { url: string })[]>([]);
  const refresh = useCallback(async () => {
    const list = await listPhotos(tripId);
    setPhotos((old) => {
      old.forEach((p) => URL.revokeObjectURL(p.url));
      return list.map((p) => ({ ...p, url: URL.createObjectURL(p.blob) }));
    });
  }, [tripId]);
  useEffect(() => {
    let alive = true;
    listPhotos(tripId).then((list) => {
      if (alive) setPhotos(list.map((p) => ({ ...p, url: URL.createObjectURL(p.blob) })));
    }).catch(() => { /* storage unavailable: story still works without photos */ });
    return () => { alive = false; };
  }, [tripId]);
  return { photos, refresh };
}

function Story({ id }: { id: string }) {
  const qc = useQueryClient();
  const trip = useQuery({ queryKey: ['trip', id], queryFn: () => api<TripDetail>(`/trips/${id}`) });
  const { photos, refresh } = usePhotos(id);
  const write = useMutation({
    mutationFn: (refreshStory: boolean) => api<{ story: string }>(`/trips/${id}/story${refreshStory ? '?refresh=true' : ''}`, { method: 'POST', timeoutMs: 60_000 }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['trip', id] }),
  });
  const byDay = useMemo(() => {
    const m = new Map<number, typeof photos>();
    photos.forEach((p) => m.set(p.day, [...(m.get(p.day) ?? []), p]));
    return m;
  }, [photos]);

  if (trip.isPending) return <div className="min-h-dvh bg-bg" />;
  if (trip.isError) return <p className="p-10 text-ink-2">{trip.error.message}</p>;
  const t = trip.data;
  const story = write.data?.story ?? t.story;
  const spent = t.days.reduce((s, d) => s + d.spend_so_far, 0);

  async function exportStory() {
    const images = await Promise.all(photos.map(async (p) => ({ day: p.day, src: await blobToDataUrl(p.blob) })));
    const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!));
    const html = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(t.destination)} — a story</title>
<style>body{margin:0;background:#f6f4ef;color:#0f100d;font:17px/1.7 Georgia,serif}main{max-width:760px;margin:auto;padding:48px 20px}
h1{font:600 56px/1 -apple-system,Inter,sans-serif;letter-spacing:-.04em;margin:0}h2{font:600 22px -apple-system,Inter,sans-serif;margin:48px 0 6px}
p.lede{font-size:20px}small{color:#777;font-family:-apple-system,Inter,sans-serif}.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px;margin-top:12px}
.g img{width:100%;height:220px;object-fit:cover;border-radius:16px}</style></head><body><main>
<small>${t.days_count} days · ${inr(spent)} spent</small><h1>${esc(t.destination)}</h1>
${(story ?? '').split(/\n+/).map((p) => `<p class="lede">${esc(p)}</p>`).join('')}
${t.days.map((d) => `<h2>Day ${d.day_number}${d.city ? ' · ' + esc(d.city) : ''}</h2><small>${d.items.filter((i) => i.visited).map((i) => esc(i.place_name)).join(' · ') || 'A day of the plan'}</small>
<div class="g">${images.filter((i) => i.day === d.day_number).map((i) => `<img src="${i.src}" alt="">`).join('')}</div>`).join('')}
</main></body></html>`;
    const url = URL.createObjectURL(new Blob([html], { type: 'text/html' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: `${t.destination.replace(/[^\w]+/g, '-').toLowerCase()}-story.html` });
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }

  return (
    <main id="main" tabIndex={-1} className="min-h-dvh bg-bg pb-32">
      <nav className="mx-auto flex max-w-4xl items-center justify-between px-6 pt-6">
        <Link href={`/trip/${id}`} className="flex h-10 items-center gap-2 rounded-full px-3 text-[15px] font-medium text-ink-2 hover:bg-ink/5"><ArrowLeft className="size-4" /> Back to trip</Link>
        <Button variant="ghost" onClick={exportStory}><Download className="size-4" /> Save as page</Button>
      </nav>

      <header className="mx-auto max-w-4xl px-6 pt-16">
        <p className="eyebrow text-ink-3">{t.start_date ? `${shortDate(t.start_date)} · ` : ''}{t.days_count} days · {inr(spent)} spent of {inr(t.budget_total)}</p>
        <h1 className="display mt-4 text-[clamp(3rem,9vw,6.5rem)]">
          <RevealWords text={`Your ${t.destination} story`} accent={['story']} />
        </h1>
      </header>

      <section className="mx-auto mt-10 max-w-3xl px-6">
        <AnimatePresence mode="wait">
          {story ? (
            <motion.div key="story" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.9 }}>
              {story.split(/\n+/).map((p, i) => <p key={i} className="serif-accent mb-5 text-[clamp(1.35rem,2.4vw,1.7rem)] !not-italic leading-[1.45] text-ink">{p}</p>)}
              <button type="button" onClick={() => write.mutate(true)} disabled={write.isPending} className="text-sm text-ink-3 underline-offset-4 hover:underline">
                {write.isPending ? 'Rewriting…' : 'Rewrite with my latest visits'}
              </button>
            </motion.div>
          ) : (
            <motion.div key="cta" initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="rounded-[28px] bg-night p-8 text-white">
              <p className="serif-accent text-3xl">Every trip is a story.</p>
              <p className="mt-2 max-w-md text-white/60">Ava writes yours from the places you ticked off and how the money went. Add your photos to each day below.</p>
              <Button variant="light" className="mt-6" loading={write.isPending} onClick={() => write.mutate(false)}><Sparkles className="size-4" /> Write my story</Button>
              {write.isError && <p className="mt-3 text-sm text-[#ffb4a8]">{write.error.message}</p>}
            </motion.div>
          )}
        </AnimatePresence>
      </section>

      <section className="mx-auto mt-16 max-w-4xl space-y-14 px-6">
        {t.days.map((d) => {
          const visited = d.items.filter((i) => i.visited && i.category !== 'transport');
          const dayPhotos = byDay.get(d.day_number) ?? [];
          return (
            <motion.article key={d.id} initial={{ opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: '-10%' }} transition={{ duration: 0.8 }}>
              <div className="flex flex-wrap items-end justify-between gap-3 border-b border-line pb-3">
                <div>
                  <p className="eyebrow text-accent">Day {d.day_number}{d.city ? ` · ${d.city}` : ''}{d.date ? ` · ${shortDate(d.date)}` : ''}</p>
                  <p className="mt-1 text-ink-2">{visited.length ? visited.map((i) => i.place_name).join(' · ') : 'Nothing ticked off yet'}</p>
                </div>
                <label className="inline-flex h-10 cursor-pointer items-center gap-2 rounded-full bg-ink px-4 text-sm font-medium text-bg">
                  <ImagePlus className="size-4" /> Add photos
                  <input type="file" accept="image/*" multiple className="sr-only" onChange={async (e) => { if (e.target.files?.length) { await addPhotos(id, d.day_number, e.target.files); e.target.value = ''; void refresh(); } }} />
                </label>
              </div>
              {dayPhotos.length > 0 && (
                <div className="mt-5 columns-2 gap-3 sm:columns-3">
                  {dayPhotos.map((p, i) => (
                    <motion.figure key={p.id} initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: i * 0.04 }} className="group relative mb-3 break-inside-avoid overflow-hidden rounded-2xl">
                      {/* eslint-disable-next-line @next/next/no-img-element -- local blob URLs from this browser's storage */}
                      <img src={p.url} alt={`Day ${d.day_number} photo`} className="w-full transition-transform duration-700 group-hover:scale-[1.03]" />
                      <button type="button" aria-label="Remove photo" onClick={async () => { await deletePhoto(p.id); void refresh(); }} className="glass absolute right-2 top-2 grid size-8 place-items-center rounded-full opacity-0 ring-1 ring-line transition-opacity group-hover:opacity-100 focus:opacity-100">
                        <Trash2 className="size-4" />
                      </button>
                    </motion.figure>
                  ))}
                </div>
              )}
            </motion.article>
          );
        })}
        <p className="text-center text-sm text-ink-3">Photos stay in this browser only — nothing is uploaded.</p>
      </section>
    </main>
  );
}
