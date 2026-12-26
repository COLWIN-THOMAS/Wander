'use client';

import { motion } from 'motion/react';

/** Deterministic pseudo-random so every render of a scene draws the same skyline. */
export function rng(seed: number) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

/** A jagged mountain ridge across the full width, closed down to the bottom of the frame. */
export function ridge(seed: number, baseY: number, amp: number, peaks: number, w = 1600, h = 900): string {
  const r = rng(seed);
  const step = w / peaks;
  let d = `M0 ${h} L0 ${baseY - r() * amp * 0.4}`;
  for (let i = 0; i < peaks; i++) {
    const x0 = i * step;
    const peakX = x0 + step * (0.35 + r() * 0.3);
    const peakY = baseY - amp * (0.55 + r() * 0.45);
    const valleyY = baseY - amp * r() * 0.3;
    const prevY = baseY - amp * 0.3;
    // shoulders on both flanks so peaks read as rock, not paper triangles
    const s1x = x0 + (peakX - x0) * (0.45 + r() * 0.2);
    const s1y = prevY + (peakY - prevY) * (0.5 + r() * 0.25) + amp * 0.06 * r();
    const s2x = peakX + (x0 + step - peakX) * (0.3 + r() * 0.25);
    const s2y = peakY + (valleyY - peakY) * (0.3 + r() * 0.25) - amp * 0.05 * r();
    d += ` L${s1x.toFixed(1)} ${s1y.toFixed(1)} L${peakX.toFixed(1)} ${peakY.toFixed(1)} L${s2x.toFixed(1)} ${s2y.toFixed(1)} L${(x0 + step).toFixed(1)} ${valleyY.toFixed(1)}`;
  }
  return d + ` L${w} ${h} Z`;
}

/** Soft rolling hills (curves instead of peaks). */
export function hills(seed: number, baseY: number, amp: number, bumps: number, w = 1600, h = 900): string {
  const r = rng(seed);
  const step = w / bumps;
  let d = `M0 ${h} L0 ${baseY}`;
  for (let i = 0; i < bumps; i++) {
    const x1 = i * step + step / 2;
    const y1 = baseY - amp * (0.4 + r() * 0.6);
    d += ` Q${x1.toFixed(1)} ${y1.toFixed(1)} ${((i + 1) * step).toFixed(1)} ${(baseY - r() * amp * 0.2).toFixed(1)}`;
  }
  return d + ` L${w} ${h} Z`;
}

function frond(tx: number, ty: number, deg: number, len: number): string {
  const rad = (deg * Math.PI) / 180;
  const ex = tx + Math.cos(rad) * len;
  // fronds arc up and then droop under their own weight
  const ey = ty + Math.sin(rad) * len * 0.45 + len * 0.42;
  const nx = -Math.sin(rad);
  const midX = tx + Math.cos(rad) * len * 0.55;
  const midY = ty + Math.sin(rad) * len * 0.35 - len * 0.18;
  const t = len * 0.13;
  return `M${tx} ${ty} Q${(midX + nx * t).toFixed(1)} ${(midY - t).toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)} Q${(midX - nx * t * 0.4).toFixed(1)} ${(midY + t * 0.9).toFixed(1)} ${tx} ${ty + 2} Z`;
}

export function Palm({ x, y, h, lean = 0, color, sway = true, delay = 0 }: {
  x: number; y: number; h: number; lean?: number; color: string; sway?: boolean; delay?: number;
}) {
  const topX = x + lean;
  const topY = y - h;
  const angles = [-170, -140, -110, -78, -50, -20, 10, 40];
  const w = h * 0.028;
  return (
    <g>
      <path
        d={`M${x - w * 1.4} ${y} Q${x + lean * 0.25} ${y - h * 0.55} ${topX - w * 0.6} ${topY + 6} L${topX + w * 0.6} ${topY + 6} Q${x + lean * 0.25 + w * 2} ${y - h * 0.55} ${x + w * 1.4} ${y} Z`}
        fill={color}
      />
      <motion.g
        style={{ transformOrigin: `${topX}px ${topY}px`, transformBox: 'view-box' }}
        animate={sway ? { rotate: [-2.5, 2.5, -2.5] } : undefined}
        transition={{ duration: 6, repeat: Infinity, ease: 'easeInOut', delay }}
      >
        {angles.map((deg, i) => (
          <path key={i} d={frond(topX, topY, deg, h * (0.36 + ((i * 7) % 5) * 0.025))} fill={color} />
        ))}
        <circle cx={topX - 6} cy={topY + 10} r={h * 0.022} fill={color} />
        <circle cx={topX + 7} cy={topY + 12} r={h * 0.02} fill={color} />
      </motion.g>
    </g>
  );
}

export function Birds({ x, y, scale = 1, color, duration = 26, delay = 0 }: {
  x: number; y: number; scale?: number; color: string; duration?: number; delay?: number;
}) {
  const flock = [[0, 0], [38, 14], [70, -6], [22, 30], [96, 20]];
  return (
    <motion.g
      initial={{ x: -200 }}
      animate={{ x: 1900 }}
      transition={{ duration, repeat: Infinity, ease: 'linear', delay }}
    >
      {flock.map(([dx, dy], i) => (
        <motion.path
          key={i}
          d={`M${x + dx} ${y + dy} q ${7 * scale} ${-7 * scale} ${14 * scale} 0 q ${7 * scale} ${-7 * scale} ${14 * scale} 0`}
          stroke={color}
          strokeWidth={2}
          fill="none"
          strokeLinecap="round"
          animate={{ scaleY: [1, 0.4, 1] }}
          style={{ transformOrigin: `${x + dx + 14 * scale}px ${y + dy}px`, transformBox: 'view-box' }}
          transition={{ duration: 0.9 + i * 0.07, repeat: Infinity, ease: 'easeInOut' }}
        />
      ))}
    </motion.g>
  );
}

export function Cloud({ x, y, s, color, duration = 90, delay = 0, opacity = 0.8 }: {
  x: number; y: number; s: number; color: string; duration?: number; delay?: number; opacity?: number;
}) {
  return (
    <motion.g
      initial={{ x: 0 }}
      animate={{ x: [0, 260, 0] }}
      transition={{ duration, repeat: Infinity, ease: 'easeInOut', delay }}
      opacity={opacity}
    >
      <ellipse cx={x} cy={y} rx={120 * s} ry={26 * s} fill={color} />
      <ellipse cx={x - 50 * s} cy={y - 14 * s} rx={60 * s} ry={30 * s} fill={color} />
      <ellipse cx={x + 40 * s} cy={y - 22 * s} rx={70 * s} ry={38 * s} fill={color} />
    </motion.g>
  );
}

export function Stars({ count, seed, maxY, color = '#fff' }: { count: number; seed: number; maxY: number; color?: string }) {
  const r = rng(seed);
  const stars = Array.from({ length: count }, () => ({ x: r() * 1600, y: r() * maxY, s: 0.6 + r() * 1.6, d: r() * 4 }));
  return (
    <g>
      {stars.map((st, i) => (
        <motion.circle
          key={i}
          cx={st.x}
          cy={st.y}
          r={st.s}
          fill={color}
          animate={{ opacity: [0.25, 1, 0.25] }}
          transition={{ duration: 2.5 + st.d, repeat: Infinity, ease: 'easeInOut', delay: st.d }}
        />
      ))}
    </g>
  );
}
