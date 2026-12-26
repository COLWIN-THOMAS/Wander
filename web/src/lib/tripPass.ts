import { DAYPARTS, slotOf } from './dayparts';
import type { Tips, TripDetail } from './types';

const EMERGENCY = [
  ['All emergencies', '112'], ['Police', '100'], ['Ambulance', '108'], ['Fire', '101'],
  ["Women's helpline", '1091'], ['Tourist helpline', '1800-11-1363'],
];

const esc = (s: string | number | null | undefined) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!));

const inr = (n: number) => '₹' + Math.round(n).toLocaleString('en-IN');

/**
 * A single self-contained HTML page with the whole trip — every day, stays, budget, emergency numbers
 * and local tips — that opens with no internet (mountains, flights, bad signal) and prints cleanly.
 */
export function tripPassHtml(trip: TripDetail, tips?: Tips | null): string {
  const planned = trip.days.reduce((s, d) => s + d.estimated_total, 0);
  const stays = Array.from(new Set(trip.days.flatMap((d) => d.items.filter((i) => i.category === 'hotel').map((i) => i.place_name))));
  const days = trip.days.map((d) => {
    const parts = DAYPARTS.map((p) => {
      const items = d.items.filter((i) => slotOf(i, d) === p.slot);
      if (!items.length) return '';
      return `<div class="part"><h4>${p.label} <span>${p.hours}</span></h4><ul>${items.map((i) => `
        <li><span class="box">${i.visited ? '✓' : ''}</span><div><b>${esc(i.place_name)}</b>${i.notes ? `<small>${esc(i.notes)}</small>` : ''}</div><em>${i.estimated_cost > 0 ? inr(i.estimated_cost) : 'Free'}</em></li>`).join('')}</ul></div>`;
    }).join('');
    const label = [d.city, d.date ? new Date(d.date + 'T00:00:00').toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' }) : null].filter(Boolean).join(' · ');
    return `<section class="day"><h3>Day ${d.day_number}${label ? ` <span>${esc(label)}</span>` : ''}</h3>${parts}<p class="total">Day total ${inr(d.estimated_total)}</p></section>`;
  }).join('');

  const tipBlock = tips ? `
    <section class="day"><h3>Know before you go</h3>
      <div class="cols">
        <div><h4>Scams to avoid</h4><ul class="plain">${tips.scams.map((t) => `<li>${esc(t)}</li>`).join('')}</ul></div>
        <div><h4>Fair prices</h4><ul class="plain">${tips.fair_prices.map((p) => `<li>${esc(p.item)} — <b>${esc(p.price)}</b></li>`).join('')}</ul></div>
        <div><h4>Stay safe</h4><ul class="plain">${tips.safety.map((t) => `<li>${esc(t)}</li>`).join('')}</ul></div>
        <div><h4>Must eat</h4><ul class="plain">${tips.must_eat.map((t) => `<li>${esc(t)}</li>`).join('')}</ul></div>
      </div>
    </section>` : '';

  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(trip.destination)} — Trip pass</title>
<style>
:root{--ink:#0f100d;--ink2:#55574f;--line:#e6e2d9;--bg:#f6f4ef;--accent:#1f4d3c}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"SF Pro Text",Inter,"Helvetica Neue",sans-serif}
main{max-width:820px;margin:0 auto;padding:32px 20px 64px}
header{background:#07090a;color:#fff;border-radius:28px;padding:32px}
header p{margin:0;opacity:.6;letter-spacing:.14em;text-transform:uppercase;font-size:12px}
header h1{margin:8px 0 0;font-size:48px;letter-spacing:-.04em;line-height:1}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:24px}
.stats div{background:rgba(255,255,255,.08);border-radius:16px;padding:12px 14px}.stats small{display:block;opacity:.6;font-size:12px}.stats b{font-size:20px}
.day{background:#fff;border:1px solid var(--line);border-radius:24px;padding:22px;margin-top:16px;break-inside:avoid}
h3{margin:0 0 8px;font-size:22px;letter-spacing:-.03em}h3 span{font-weight:400;color:var(--ink2);font-size:15px}
h4{margin:14px 0 6px;font-size:13px;text-transform:uppercase;letter-spacing:.1em;color:var(--accent)}h4 span{color:var(--ink2);text-transform:none;letter-spacing:0;font-weight:400}
ul{list-style:none;margin:0;padding:0}li{display:flex;gap:10px;align-items:flex-start;padding:8px 0;border-top:1px solid var(--line)}
li div{flex:1}li small{display:block;color:var(--ink2)}li em{font-style:normal;color:var(--ink2);white-space:nowrap}
.box{width:18px;height:18px;border:1.5px solid var(--ink2);border-radius:50%;font-size:12px;display:grid;place-items:center;flex-shrink:0;margin-top:2px}
.total{margin:10px 0 0;text-align:right;color:var(--ink2)}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:4px 24px}.plain li{display:list-item;margin-left:18px;list-style:disc;border:0;padding:3px 0}
.sos{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px}.sos a{display:flex;justify-content:space-between;background:#07090a;color:#fff;text-decoration:none;border-radius:14px;padding:12px 14px}
footer{margin-top:24px;text-align:center;color:var(--ink2);font-size:12px}
@media print{body{background:#fff}header{background:#fff;color:#000;border:1px solid #ccc}.stats div{background:#f3f3f3}.sos a{background:#fff;color:#000;border:1px solid #ccc}}
</style></head><body><main>
<header><p>${trip.start_date ? esc(new Date(trip.start_date + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' })) : 'Dates not set'} · ${trip.days_count} days</p>
<h1>${esc(trip.destination)}</h1>
<div class="stats"><div><small>Budget</small><b>${inr(trip.budget_total)}</b></div><div><small>Plan total</small><b>${inr(planned)}</b></div>
<div><small>Staying at</small><b style="font-size:15px">${esc(stays.join(' · ') || '—')}</b></div></div></header>
${days}
${tipBlock}
<section class="day"><h3>Emergency numbers</h3><div class="sos">${EMERGENCY.map(([n, num]) => `<a href="tel:${num.replace(/\D/g, '')}"><span>${n}</span><b>${num}</b></a>`).join('')}</div></section>
<footer>Saved ${new Date().toLocaleString('en-IN')} · works offline · made with Wander</footer>
</main></body></html>`;
}

export function downloadTripPass(trip: TripDetail, tips?: Tips | null) {
  const blob = new Blob([tripPassHtml(trip, tips)], { type: 'text/html' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${trip.destination.replace(/[^\w]+/g, '-').toLowerCase()}-trip-pass.html`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
