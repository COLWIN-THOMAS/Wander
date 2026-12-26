'use client';

import { AnimatePresence, motion } from 'motion/react';
import { CircleAlert } from 'lucide-react';

/** Form-level error that slides in and gives a small shake each time a new message arrives. */
export function FormError({ message, attempt }: { message: string | null; attempt: number }) {
  return (
    <AnimatePresence initial={false}>
      {message && (
        <motion.div
          key={attempt}
          role="alert"
          initial={{ opacity: 0, height: 0 }}
          animate={{ opacity: 1, height: 'auto', x: [0, -6, 6, -3, 3, 0] }}
          exit={{ opacity: 0, height: 0 }}
          transition={{ duration: 0.45 }}
          className="overflow-hidden"
        >
          <div className="mb-4 flex items-start gap-3 rounded-2xl bg-danger/10 px-4 py-3 text-sm text-danger">
            <CircleAlert className="mt-px size-4 shrink-0" />
            <span>{message}</span>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
