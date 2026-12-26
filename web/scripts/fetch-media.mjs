#!/usr/bin/env node
/**
 * Real photos and video for the site, from Pexels (free for commercial use; we credit the creators).
 *
 *   node scripts/fetch-media.mjs search            -> previews of the top matches for every item, to choose from
 *   node scripts/fetch-media.mjs download          -> downloads the chosen ids (media.picks.json) into public/media
 *
 * The key comes from PEXELS_API_KEY or ../backend/.env. Media is downloaded once and served by the site
 * itself, so visitors never wait on (or count against) the Pexels API.
 */
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const OUT = path.join(ROOT, 'public', 'media');
const PREVIEWS = process.env.MEDIA_PREVIEW_DIR ?? path.join(ROOT, '.media-previews');
const PICKS = path.join(ROOT, 'scripts', 'media.picks.json');
const MANIFEST = path.join(ROOT, 'src', 'lib', 'media.json');

/** What the site needs. `query` is what we search; `kind` photo or video. */
export const ITEMS = [
  { name: 'eagle-flight', kind: 'video', query: 'eagle flying slow motion sky' },
  { name: 'eagle-soar', kind: 'video', query: 'eagle soaring overhead' },
  { name: 'ladakh', kind: 'photo', query: 'ladakh mountains road' },
  { name: 'jaipur', kind: 'photo', query: 'jaipur hawa mahal' },
  { name: 'udaipur', kind: 'photo', query: 'udaipur lake palace' },
  { name: 'goa', kind: 'photo', query: 'goa beach sunset palm' },
  { name: 'kerala', kind: 'photo', query: 'kerala backwaters houseboat' },
  { name: 'varanasi', kind: 'photo', query: 'varanasi ghats ganga' },
  { name: 'rishikesh', kind: 'photo', query: 'rishikesh ganga bridge' },
  { name: 'hampi', kind: 'photo', query: 'hampi temple ruins' },
  { name: 'manali', kind: 'photo', query: 'manali snow valley' },
  { name: 'friends-travel', kind: 'photo', query: 'friends travelling india' },
];

async function key() {
  if (process.env.PEXELS_API_KEY) return process.env.PEXELS_API_KEY.trim();
  const env = path.join(ROOT, '..', 'backend', '.env');
  if (existsSync(env)) {
    const line = (await readFile(env, 'utf8')).split('\n').find((l) => l.startsWith('PEXELS_API_KEY='));
    if (line) return line.slice('PEXELS_API_KEY='.length).trim().replace(/^["']|["']$/g, '');
  }
  throw new Error('PEXELS_API_KEY is not set (env or backend/.env)');
}

async function api(url, k) {
  const res = await fetch(url, { headers: { Authorization: k } });
  if (!res.ok) throw new Error(`Pexels ${res.status} for ${url}`);
  return res.json();
}

async function save(url, file) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`download ${res.status}: ${url}`);
  await writeFile(file, Buffer.from(await res.arrayBuffer()));
}

/** The best mp4 for the web: HD-ish width, not 4K (keeps the page light). */
function pickVideoFile(v) {
  const files = (v.video_files ?? []).filter((f) => f.file_type === 'video/mp4' && f.width);
  files.sort((a, b) => Math.abs(a.width - 1600) - Math.abs(b.width - 1600));
  return files[0];
}

async function search() {
  const k = await key();
  await mkdir(PREVIEWS, { recursive: true });
  const all = {};
  for (const item of ITEMS) {
    const q = encodeURIComponent(item.query);
    const data = item.kind === 'video'
      ? await api(`https://api.pexels.com/videos/search?query=${q}&orientation=landscape&per_page=6&size=medium`, k)
      : await api(`https://api.pexels.com/v1/search?query=${q}&orientation=landscape&per_page=6`, k);
    const hits = (item.kind === 'video' ? data.videos : data.photos) ?? [];
    all[item.name] = [];
    for (const [i, h] of hits.entries()) {
      const preview = item.kind === 'video' ? h.image : h.src?.medium;
      const file = path.join(PREVIEWS, `${item.name}-${i}-${h.id}.jpg`);
      if (preview) await save(preview, file);
      all[item.name].push({ id: h.id, by: h.user?.name ?? h.photographer, duration: h.duration, w: h.width, h: h.height, alt: h.alt, preview: file });
    }
    console.log(`${item.name}: ${hits.length} options`);
  }
  await writeFile(path.join(PREVIEWS, 'candidates.json'), JSON.stringify(all, null, 2));
  console.log(`previews in ${PREVIEWS}; put chosen ids in scripts/media.picks.json then run "download"`);
}

async function download() {
  const k = await key();
  const picks = JSON.parse(await readFile(PICKS, 'utf8'));
  await mkdir(OUT, { recursive: true });
  const manifest = {};
  for (const item of ITEMS) {
    const id = picks[item.name];
    if (!id) continue;
    if (item.kind === 'video') {
      const v = await api(`https://api.pexels.com/videos/videos/${id}`, k);
      const f = pickVideoFile(v);
      const file = `${item.name}.mp4`;
      await save(f.link, path.join(OUT, file));
      await save(v.image, path.join(OUT, `${item.name}-poster.jpg`));
      manifest[item.name] = { kind: 'video', src: `/media/${file}`, poster: `/media/${item.name}-poster.jpg`, width: f.width, height: f.height, by: v.user?.name, url: v.url };
    } else {
      const p = await api(`https://api.pexels.com/v1/photos/${id}`, k);
      const file = `${item.name}.jpg`;
      // a 2000px-wide, compressed JPEG: sharp on big screens, still small
      await save(`${p.src.original}?auto=compress&cs=tinysrgb&w=2000`, path.join(OUT, file));
      manifest[item.name] = { kind: 'photo', src: `/media/${file}`, width: p.width, height: p.height, by: p.photographer, url: p.url, alt: p.alt, color: p.avg_color };
    }
    console.log(`saved ${item.name}`);
  }
  await writeFile(MANIFEST, JSON.stringify(manifest, null, 2) + '\n');
  console.log(`wrote ${path.relative(ROOT, MANIFEST)}`);
}

const cmd = process.argv[2];
if (cmd === 'search') await search();
else if (cmd === 'download') await download();
else console.log('usage: node scripts/fetch-media.mjs search|download');
