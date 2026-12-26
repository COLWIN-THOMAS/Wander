'use client';

import 'leaflet/dist/leaflet.css';
import type * as Leaflet from 'leaflet';
import { Map as MapIcon, Route } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

export type Pin = { id: string; n: number | null; name: string; lat: number; lon: number; hotel: boolean };

/** Straight-line distance; real roads are longer, so the label says "about". */
function km(a: Pin, b: Pin) {
  const r = Math.PI / 180;
  const h = Math.sin(((b.lat - a.lat) * r) / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(((b.lon - a.lon) * r) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

function isDark() {
  const t = document.documentElement.dataset.theme;
  return t ? t === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
}

/** The day on a map: numbered pins in the order you'll visit them, joined by a dotted route. */
export function DayMap({ pins, onPick, locating }: { pins: Pin[]; onPick: (id: string) => void; locating: boolean }) {
  const el = useRef<HTMLDivElement>(null);
  const lib = useRef<typeof Leaflet | null>(null);
  const map = useRef<Leaflet.Map | null>(null);
  const layer = useRef<Leaflet.LayerGroup | null>(null);
  const [ready, setReady] = useState(false);
  const pick = useRef(onPick);
  useEffect(() => { pick.current = onPick; }, [onPick]);

  useEffect(() => {
    let cancelled = false;
    // Leaflet needs `window`, so it's loaded in the browser only.
    import('leaflet').then((mod) => {
      if (cancelled || !el.current) return;
      const L = (mod as unknown as { default?: typeof Leaflet }).default ?? (mod as unknown as typeof Leaflet);
      lib.current = L;
      const m = L.map(el.current, { zoomControl: false, scrollWheelZoom: false, attributionControl: true });
      L.control.zoom({ position: 'bottomright' }).addTo(m);
      // Free OpenStreetMap tiles (credit required, shown bottom-right); softened to sit with the page, dimmed in dark mode.
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        maxZoom: 19,
        className: isDark() ? 'wander-tiles-dark' : 'wander-tiles',
      }).addTo(m);
      m.attributionControl.setPrefix(false);
      layer.current = L.layerGroup().addTo(m);
      map.current = m;
      setReady(true);
    });
    return () => {
      cancelled = true;
      map.current?.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const L = lib.current, m = map.current, g = layer.current;
    if (!ready || !L || !m || !g) return;
    g.clearLayers();
    if (!pins.length) return;
    const route = pins.filter((p) => !p.hotel);
    if (route.length > 1) {
      L.polyline(route.map((p) => [p.lat, p.lon] as [number, number]), { color: '#c9a46a', weight: 3, opacity: 0.9, dashArray: '2 8', lineCap: 'round' }).addTo(g);
    }
    for (const p of pins) {
      const icon = L.divIcon({
        className: '',
        html: `<span class="wander-pin${p.hotel ? ' wander-pin-stay' : ''}">${p.hotel ? '⌂' : p.n ?? ''}</span>`,
        iconSize: [30, 30],
        iconAnchor: [15, 15],
      });
      L.marker([p.lat, p.lon], { icon, title: p.name, alt: p.name, keyboard: true })
        .bindTooltip(p.name, { direction: 'top', offset: [0, -14] })
        .on('click', () => pick.current(p.id))
        .addTo(g);
    }
    const bounds = L.latLngBounds(pins.map((p) => [p.lat, p.lon] as [number, number]));
    if (pins.length === 1) m.setView(bounds.getCenter(), 14);
    else m.fitBounds(bounds, { padding: [36, 36], maxZoom: 15 });
  }, [pins, ready]);

  const route = pins.filter((p) => !p.hotel);
  const distance = route.slice(1).reduce((s, p, i) => s + km(route[i], p), 0);

  return (
    <section aria-label="Today on the map" className="relative mt-6 overflow-hidden rounded-[26px] ring-1 ring-line">
      <div ref={el} className="h-[260px] w-full bg-surface-2 sm:h-[320px]" />
      <div className="pointer-events-none absolute left-3 top-3 z-[400] flex flex-wrap gap-2">
        <span className="glass inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[13px] font-medium ring-1 ring-line">
          <MapIcon className="size-3.5" /> {pins.length ? `${route.length} ${route.length === 1 ? 'stop' : 'stops'} on the map` : locating ? 'Finding your stops…' : 'No stops to map yet'}
        </span>
        {distance >= 0.5 && (
          <span className="glass inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[13px] text-ink-2 ring-1 ring-line">
            <Route className="size-3.5" /> about {distance < 10 ? distance.toFixed(1) : Math.round(distance)} km between stops
          </span>
        )}
      </div>
    </section>
  );
}
