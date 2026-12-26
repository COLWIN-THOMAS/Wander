'use client';

import { motion } from 'motion/react';

/** Small 2D version of Ava for chat bubbles and buttons — same face as the 3D robot. */
export function AvaFace({ size = 36, talking = false }: { size?: number; talking?: boolean }) {
  return (
    <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden className="shrink-0">
      <rect x="2" y="4" width="36" height="32" rx="12" fill="#f5f2ec" stroke="rgba(0,0,0,0.08)" />
      <rect x="7" y="10" width="26" height="19" rx="8" fill="#0a0e12" />
      <motion.g
        animate={{ scaleY: [1, 1, 0.1, 1, 1] }}
        transition={{ duration: 4, times: [0, 0.9, 0.93, 0.96, 1], repeat: Infinity }}
        style={{ transformOrigin: '20px 17px' }}
      >
        <rect x="12.5" y="13.5" width="4" height="6" rx="2" fill="#9ff3d4" />
        <rect x="23.5" y="13.5" width="4" height="6" rx="2" fill="#9ff3d4" />
      </motion.g>
      <motion.rect
        x="16"
        y="23"
        width="8"
        height="1.6"
        rx="0.8"
        fill="#9ff3d4"
        animate={talking ? { scaleY: [1, 2.6, 1, 2, 1] } : { scaleY: 1 }}
        transition={talking ? { duration: 0.6, repeat: Infinity } : undefined}
        style={{ transformOrigin: '20px 23.8px' }}
      />
      <circle cx="20" cy="2.5" r="2" fill="#9ff3d4" />
    </svg>
  );
}
