'use client';

import { motion } from 'motion/react';
import { Birds, Cloud, Palm, Stars, hills, ridge, rng } from './shapes';

export type Layer = { depth: number; node: React.ReactNode };
export type SceneDef = {
  id: string;
  place: string;
  region: string;
  line: string;
  /** Words in a destination that should show this scene. */
  match: string[];
  sky: [string, string, string];
  tone: 'light' | 'dark';
  layers: () => Layer[];
};

/** The sky-side region above a jagged snowline; clipped to a ridge it paints the peaks' caps. */
function snowcap(seed: number, y: number, amp: number, n: number): string {
  const r = rng(seed);
  let d = `M0 0 L1600 0 L1600 ${y}`;
  for (let i = n; i >= 0; i--) d += ` L${((i / n) * 1600).toFixed(1)} ${(y + (r() - 0.5) * amp).toFixed(1)}`;
  return d + ' Z';
}

/* ---------- Ladakh: dawn over snow peaks, prayer flags in the wind ---------- */
function ladakh(): Layer[] {
  const flagColors = ['#3b6fd8', '#f4f1ea', '#d2453a', '#3e9b5f', '#f2c230'];
  return [
    { depth: 0.1, node: (
      <g>
        <motion.circle cx={1060} cy={430} r={70} fill="#fff4dc" animate={{ cy: [450, 420, 450] }} transition={{ duration: 16, repeat: Infinity, ease: 'easeInOut' }} />
        <circle cx={1060} cy={430} r={220} fill="url(#sunGlow)" />
        <Cloud x={320} y={210} s={1.1} color="#fde7d2" opacity={0.55} duration={120} />
        <Cloud x={1250} y={150} s={0.8} color="#fde7d2" opacity={0.45} duration={100} delay={5} />
      </g>
    ) },
    { depth: 0.25, node: (
      <g>
        <defs>
          <linearGradient id="lkFar" x1="0" y1="0.3" x2="0" y2="1"><stop offset="0" stopColor="#b7b2d8" /><stop offset="1" stopColor="#8582b0" /></linearGradient>
          <linearGradient id="lkMid" x1="0" y1="0.45" x2="0" y2="1"><stop offset="0" stopColor="#6f6c9e" /><stop offset="1" stopColor="#47456f" /></linearGradient>
          <linearGradient id="lkHaze" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#f2c6a6" stopOpacity="0" /><stop offset="1" stopColor="#f2c6a6" stopOpacity="0.55" /></linearGradient>
          <linearGradient id="lkNear" x1="0" y1="0.7" x2="0" y2="1"><stop offset="0" stopColor="#9b6a50" /><stop offset="1" stopColor="#6d4636" /></linearGradient>
        </defs>
        <path d={ridge(11, 600, 340, 6)} fill="url(#lkFar)" />
        <clipPath id="ladakhSnow"><path d={ridge(11, 600, 340, 6)} /></clipPath>
        <path d={snowcap(91, 410, 70, 34)} fill="#f8f5fc" clipPath="url(#ladakhSnow)" />
        <path d={snowcap(91, 410, 70, 34)} fill="#c9c3e6" clipPath="url(#ladakhSnow)" transform="translate(26,8)" opacity={0.55} />
        <rect x={-50} y={420} width={1700} height={280} fill="url(#lkHaze)" />
      </g>
    ) },
    { depth: 0.45, node: (
      <g>
        <path d={ridge(27, 700, 230, 7)} fill="url(#lkMid)" />
        <rect x={-50} y={600} width={1700} height={200} fill="url(#lkHaze)" opacity={0.6} />
      </g>
    ) },
    { depth: 0.7, node: <path d={hills(5, 800, 150, 4)} fill="url(#lkNear)" /> },
    { depth: 1, node: (
      <g>
        <path d={hills(8, 920, 120, 3)} fill="#3f2722" />
        <path d="M-20 700 Q 400 640 800 690 T 1640 650" stroke="#2c1b17" strokeWidth={2} fill="none" />
        {Array.from({ length: 26 }, (_, i) => {
          const x = i * 64 + 10;
          const y = 700 - Math.sin((i / 25) * Math.PI) * 44 + (i > 12 ? -8 : 0);
          return (
            <motion.path
              key={i}
              d={`M${x} ${y} l30 6 l-26 24 Z`}
              fill={flagColors[i % 5]}
              style={{ transformOrigin: `${x}px ${y}px`, transformBox: 'view-box' }}
              animate={{ skewY: [0, 8, -4, 0], scaleX: [1, 0.9, 1.05, 1] }}
              transition={{ duration: 2.4 + (i % 4) * 0.3, repeat: Infinity, ease: 'easeInOut', delay: i * 0.08 }}
            />
          );
        })}
        <Birds x={0} y={300} color="#3b3350" duration={34} />
      </g>
    ) },
  ];
}

/* ---------- Jaipur: Hawa Mahal at golden hour, kites over the pink city ---------- */
function hawaMahal(cx: number, base: number) {
  const tiers = [
    { w: 760, h: 110, cols: 15 },
    { w: 640, h: 100, cols: 13 },
    { w: 520, h: 95, cols: 11 },
    { w: 380, h: 85, cols: 8 },
    { w: 220, h: 80, cols: 5 },
  ];
  let y = base;
  const out: React.ReactNode[] = [];
  tiers.forEach((t, ti) => {
    y -= t.h;
    const x0 = cx - t.w / 2;
    out.push(<rect key={`t${ti}`} x={x0} y={y} width={t.w} height={t.h + 2} fill={ti % 2 ? '#d9826f' : '#cf735f'} />);
    const cw = t.w / t.cols;
    for (let c = 0; c < t.cols; c++) {
      const wx = x0 + c * cw + cw * 0.22;
      const ww = cw * 0.56;
      const wy = y + t.h * 0.28;
      const wh = t.h * 0.55;
      out.push(
        <path key={`w${ti}-${c}`} d={`M${wx} ${wy + wh} L${wx} ${wy + ww / 2} Q${wx + ww / 2} ${wy - ww * 0.3} ${wx + ww} ${wy + ww / 2} L${wx + ww} ${wy + wh} Z`} fill="#7a3b33" />,
      );
      out.push(<rect key={`b${ti}-${c}`} x={wx - 2} y={wy + wh} width={ww + 4} height={4} fill="#efb59d" />);
    }
    for (let c = 0; c <= Math.min(t.cols, 6); c++) {
      const dx = x0 + (c / Math.min(t.cols, 6)) * t.w;
      out.push(<path key={`d${ti}-${c}`} d={`M${dx - 16} ${y} Q${dx} ${y - 30} ${dx + 16} ${y} Z`} fill="#e29a83" />);
    }
  });
  return out;
}

function jaipur(): Layer[] {
  const kites = [
    { x: 300, y: 260, c: '#e94f6b', d: 0 }, { x: 520, y: 180, c: '#f2b632', d: 1.2 },
    { x: 1240, y: 230, c: '#3aa38f', d: 0.6 }, { x: 1420, y: 330, c: '#7b5cd6', d: 2 },
  ];
  return [
    { depth: 0.1, node: (
      <g>
        <circle cx={1180} cy={520} r={110} fill="#ffe2b0" />
        <circle cx={1180} cy={520} r={300} fill="url(#sunGlow)" />
      </g>
    ) },
    { depth: 0.25, node: (
      <g>
        <path d={hills(3, 600, 120, 5)} fill="#c98a73" opacity={0.7} />
        <path d={`M0 560 ${Array.from({ length: 24 }, (_, i) => `L${i * 30} 520 L${i * 30} 510 L${i * 30 + 14} 510 L${i * 30 + 14} 520`).join(' ')} L720 520 L760 560 Z`} fill="#b97965" opacity={0.75} />
        <path d="M80 520 L80 470 Q 110 440 140 470 L140 520 Z M300 520 L300 480 Q 325 455 350 480 L350 520 Z" fill="#b97965" opacity={0.75} />
      </g>
    ) },
    { depth: 0.5, node: (
      <g>
        {kites.map((k, i) => (
          <motion.g key={i} animate={{ x: [0, 30, -20, 0], y: [0, -24, 10, 0], rotate: [0, 6, -4, 0] }} transition={{ duration: 9 + i, repeat: Infinity, ease: 'easeInOut', delay: k.d }}>
            <path d={`M${k.x} ${k.y - 30} L${k.x + 22} ${k.y} L${k.x} ${k.y + 34} L${k.x - 22} ${k.y} Z`} fill={k.c} />
            <path d={`M${k.x} ${k.y + 34} q 40 120 -10 260`} stroke="#7a4a3a" strokeWidth={1} fill="none" opacity={0.5} />
          </motion.g>
        ))}
        <Birds x={0} y={340} color="#8a4a3e" duration={30} scale={0.9} />
      </g>
    ) },
    { depth: 0.75, node: <g>{hawaMahal(780, 880)}</g> },
    { depth: 1, node: <rect x={-50} y={860} width={1700} height={60} fill="#8f4d41" /> },
  ];
}

/* ---------- Goa: the sun sinking into the Arabian Sea ---------- */
function goa(): Layer[] {
  return [
    { depth: 0.1, node: (
      <g>
        <motion.circle cx={800} cy={560} r={120} fill="#ffd29a" animate={{ cy: [540, 590, 540] }} transition={{ duration: 18, repeat: Infinity, ease: 'easeInOut' }} />
        <circle cx={800} cy={560} r={360} fill="url(#sunGlow)" />
        <Cloud x={300} y={260} s={1.2} color="#f6a38f" opacity={0.6} duration={110} />
        <Cloud x={1300} y={200} s={0.9} color="#f6a38f" opacity={0.5} duration={95} delay={8} />
      </g>
    ) },
    { depth: 0.3, node: (
      <g>
        <rect x={-50} y={600} width={1700} height={320} fill="#5b3a72" />
        <rect x={-50} y={600} width={1700} height={320} fill="url(#seaShade)" />
        {Array.from({ length: 14 }, (_, i) => (
          <motion.rect
            key={i}
            x={800 - (60 + i * 26) / 2}
            y={612 + i * 18}
            width={60 + i * 26}
            height={3}
            rx={1.5}
            fill="#ffd8a6"
            animate={{ opacity: [0.2, 0.85, 0.2], scaleX: [0.85, 1.1, 0.85] }}
            style={{ transformOrigin: '800px 0px', transformBox: 'view-box' }}
            transition={{ duration: 2.5 + (i % 4) * 0.6, repeat: Infinity, ease: 'easeInOut', delay: i * 0.15 }}
          />
        ))}
      </g>
    ) },
    { depth: 0.55, node: (
      <motion.g animate={{ x: [0, 40, 0] }} transition={{ duration: 22, repeat: Infinity, ease: 'easeInOut' }}>
        <path d="M1120 640 l120 0 l-18 18 l-86 0 Z" fill="#2a1631" />
        <path d="M1176 640 L1176 560 L1222 636 Z" fill="#2a1631" />
      </motion.g>
    ) },
    { depth: 0.8, node: (
      <g>
        <path d="M-50 800 Q 400 740 900 780 T 1700 760 L1700 920 L-50 920 Z" fill="#e9b38a" />
        <motion.path d="M-50 790 Q 400 730 900 770 T 1700 750" stroke="#fff3e4" strokeWidth={3} fill="none" animate={{ opacity: [0, 0.8, 0], y: [8, -2, 8] }} transition={{ duration: 5, repeat: Infinity, ease: 'easeInOut' }} />
      </g>
    ) },
    { depth: 1, node: (
      <g>
        <Palm x={140} y={920} h={520} lean={70} color="#1f1226" />
        <Palm x={300} y={940} h={380} lean={-40} color="#1f1226" delay={1.5} />
        <Palm x={1450} y={930} h={480} lean={-90} color="#1f1226" delay={0.8} />
        <Birds x={0} y={280} color="#3a1f3d" duration={32} />
      </g>
    ) },
  ];
}

/* ---------- Kerala: a houseboat drifting through morning mist ---------- */
function kerala(): Layer[] {
  const r = rng(42);
  const shoreline = Array.from({ length: 9 }, (_, i) => ({ x: i * 200 + r() * 80, h: 180 + r() * 120 }));
  return [
    { depth: 0.1, node: (
      <g>
        <circle cx={420} cy={300} r={70} fill="#fffaf0" opacity={0.9} />
        <circle cx={420} cy={300} r={240} fill="url(#sunGlow)" opacity={0.7} />
      </g>
    ) },
    { depth: 0.3, node: (
      <g opacity={0.55}>
        <rect x={-50} y={560} width={1700} height={30} fill="#7fa596" />
        {shoreline.map((p, i) => <Palm key={i} x={p.x} y={580} h={p.h} lean={(i % 2 ? 1 : -1) * 20} color="#6e9584" sway={false} />)}
      </g>
    ) },
    { depth: 0.45, node: (
      <g>
        <rect x={-50} y={590} width={1700} height={330} fill="#9ec3b6" />
        <rect x={-50} y={590} width={1700} height={330} fill="url(#seaShade)" opacity={0.5} />
        <defs><filter id="mist" x="-20%" y="-200%" width="140%" height="500%"><feGaussianBlur stdDeviation="22" /></filter></defs>
        {[0, 1, 2].map((i) => (
          <motion.ellipse key={i} cx={800} cy={560 + i * 34} rx={1100} ry={30} fill="#f7faf6" filter="url(#mist)"
            animate={{ cx: [700, 900, 700], opacity: [0.45, 0.75, 0.45] }} transition={{ duration: 20 + i * 6, repeat: Infinity, ease: 'easeInOut' }} />
        ))}
      </g>
    ) },
    { depth: 0.7, node: (
      <motion.g initial={{ x: -400 }} animate={{ x: 1500 }} transition={{ duration: 60, repeat: Infinity, ease: 'linear' }}>
        <path d="M0 700 Q 160 740 320 700 L300 720 Q 160 756 20 720 Z" fill="#3c2a1f" />
        <path d="M40 700 Q 60 640 160 632 Q 260 640 280 700 Z" fill="#c69a5b" />
        <path d="M70 700 L70 668 M120 700 L120 650 M170 700 L170 646 M220 700 L220 656" stroke="#7a5631" strokeWidth={3} />
      </motion.g>
    ) },
    { depth: 1, node: (
      <g>
        <Palm x={60} y={940} h={620} lean={120} color="#1e3a30" />
        <Palm x={1540} y={940} h={560} lean={-130} color="#1e3a30" delay={1} />
        <path d={hills(14, 920, 60, 3)} fill="#1e3a30" />
        <Birds x={0} y={250} color="#41665a" duration={40} scale={0.8} />
      </g>
    ) },
  ];
}

/* ---------- Varanasi: diyas floating past the ghats at night ---------- */
function temple(x: number, base: number, h: number, w: number, fill: string) {
  return (
    <g key={`${x}`}>
      <rect x={x - w * 0.6} y={base - h * 0.3} width={w * 1.2} height={h * 0.3} fill={fill} />
      <path d={`M${x - w / 2} ${base - h * 0.3} Q${x - w * 0.45} ${base - h * 0.85} ${x} ${base - h} Q${x + w * 0.45} ${base - h * 0.85} ${x + w / 2} ${base - h * 0.3} Z`} fill={fill} />
      <path d={`M${x} ${base - h} l0 -26`} stroke={fill} strokeWidth={4} />
      <path d={`M${x} ${base - h - 26} l18 6 l-18 6`} fill="#e8833a" />
    </g>
  );
}

function varanasi(): Layer[] {
  const r = rng(7);
  const diyas = Array.from({ length: 18 }, () => ({ x: r() * 1600, y: 700 + r() * 170, d: r() * 10, s: 0.7 + r() * 0.8 }));
  return [
    { depth: 0.05, node: (
      <g>
        <Stars count={90} seed={3} maxY={480} />
        <circle cx={1250} cy={190} r={52} fill="#f8f1dc" />
        <circle cx={1250} cy={190} r={160} fill="url(#moonGlow)" />
      </g>
    ) },
    { depth: 0.35, node: (
      <g>
        {[temple(260, 600, 260, 120, '#1b1d3a'), temple(470, 600, 330, 150, '#1b1d3a'), temple(1020, 600, 280, 130, '#1b1d3a'), temple(1340, 600, 220, 110, '#1b1d3a')]}
        <rect x={-50} y={560} width={1700} height={60} fill="#1b1d3a" />
        {Array.from({ length: 40 }, (_, i) => (
          <motion.rect key={i} x={i * 40 + 12} y={572 + (i % 3) * 12} width={6} height={9} fill="#ffb25c"
            animate={{ opacity: [0.4, 1, 0.4] }} transition={{ duration: 1.6 + (i % 5) * 0.4, repeat: Infinity, delay: i * 0.1 }} />
        ))}
      </g>
    ) },
    { depth: 0.5, node: (
      <g>
        {Array.from({ length: 6 }, (_, i) => <rect key={i} x={-50} y={620 + i * 14} width={1700} height={8} fill="#24264a" opacity={1 - i * 0.12} />)}
      </g>
    ) },
    { depth: 0.75, node: (
      <g>
        <rect x={-50} y={700} width={1700} height={220} fill="#101634" />
        {diyas.map((d, i) => (
          <motion.g key={i} initial={{ x: 0 }} animate={{ x: [0, 180] , opacity: [0, 1, 1, 0] }} transition={{ duration: 18, repeat: Infinity, ease: 'linear', delay: d.d }}>
            <ellipse cx={d.x} cy={d.y} rx={10 * d.s} ry={4 * d.s} fill="#7a4a20" />
            <circle cx={d.x} cy={d.y - 6 * d.s} r={3.5 * d.s} fill="#ffd27a" />
            <circle cx={d.x} cy={d.y - 6 * d.s} r={16 * d.s} fill="url(#diyaGlow)" />
            <ellipse cx={d.x} cy={d.y + 16 * d.s} rx={4 * d.s} ry={14 * d.s} fill="url(#diyaGlow)" opacity={0.6} />
          </motion.g>
        ))}
      </g>
    ) },
    { depth: 1, node: (
      <motion.g animate={{ x: [0, 60, 0] }} transition={{ duration: 26, repeat: Infinity, ease: 'easeInOut' }}>
        <path d="M200 860 Q 330 890 460 860 L440 880 Q 330 900 220 880 Z" fill="#05071a" />
        <path d="M330 860 L330 800" stroke="#05071a" strokeWidth={3} />
      </motion.g>
    ) },
  ];
}

export const SCENES: SceneDef[] = [
  { id: 'ladakh', place: 'Leh, Ladakh', region: 'Himalaya', line: 'Roads above the clouds.', match: ['leh', 'ladakh', 'manali', 'spiti', 'himachal', 'kashmir', 'srinagar', 'shimla', 'mountain', 'sikkim', 'darjeeling', 'uttarakhand', 'rishikesh'], sky: ['#2a3460', '#d98b7a', '#f6d3a6'], tone: 'dark', layers: ladakh },
  { id: 'jaipur', place: 'Jaipur', region: 'Rajasthan', line: 'Pink walls at golden hour.', match: ['jaipur', 'rajasthan', 'udaipur', 'jodhpur', 'jaisalmer', 'pushkar', 'agra', 'delhi'], sky: ['#f3b58a', '#f7cfa0', '#fde8c8'], tone: 'light', layers: jaipur },
  { id: 'goa', place: 'Goa', region: 'Konkan coast', line: 'Long lunches, longer sunsets.', match: ['goa', 'gokarna', 'beach', 'andaman', 'pondicherry', 'puducherry', 'varkala', 'mumbai'], sky: ['#2c1d52', '#c4547a', '#ffb07c'], tone: 'dark', layers: goa },
  { id: 'kerala', place: 'Alleppey', region: 'Kerala', line: 'Slow mornings on the backwaters.', match: ['kerala', 'alleppey', 'alappuzha', 'kochi', 'cochin', 'munnar', 'kumarakom', 'wayanad'], sky: ['#cfe1da', '#e8efe6', '#f7f3e8'], tone: 'light', layers: kerala },
  { id: 'varanasi', place: 'Varanasi', region: 'Uttar Pradesh', line: 'Lamps floating on the Ganga.', match: ['varanasi', 'banaras', 'kashi', 'prayagraj', 'ayodhya', 'haridwar'], sky: ['#070a1f', '#141a3f', '#2b2a5a'], tone: 'dark', layers: varanasi },
];

export function sceneFor(destination?: string | null): SceneDef | null {
  const d = (destination ?? '').toLowerCase();
  if (!d) return null;
  return SCENES.find((s) => s.match.some((m) => d.includes(m))) ?? null;
}
