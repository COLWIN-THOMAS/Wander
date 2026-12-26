'use client';

import { AnimatePresence, motion } from 'motion/react';
import { useEffect, useRef } from 'react';
import { AvaFace } from '../robot/AvaFace';

export interface ThreadMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  error?: boolean;
}

function Dots() {
  return (
    <span className="inline-flex items-center gap-1 py-1" aria-label="Ava is typing">
      {[0, 1, 2].map((i) => (
        <motion.span key={i} className="size-1.5 rounded-full bg-ink-3" animate={{ y: [0, -4, 0], opacity: [0.4, 1, 0.4] }} transition={{ duration: 0.9, repeat: Infinity, delay: i * 0.15 }} />
      ))}
    </span>
  );
}

/** Ava sometimes writes **bold** for place names; show it as real bold instead of asterisks. */
function Rich({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return <>{parts.map((p, i) => (p.startsWith('**') && p.endsWith('**') && p.length > 4 ? <strong key={i} className="font-semibold">{p.slice(2, -2)}</strong> : p))}</>;
}

export function ChatThread({ messages, typing, speakingId, footer, onRetry }: {
  messages: ThreadMessage[];
  typing: boolean;
  speakingId?: string | null;
  footer?: React.ReactNode;
  onRetry?: (m: ThreadMessage) => void;
}) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [messages.length, typing, footer]);

  return (
    <div className="flex flex-col gap-4 px-5 py-6 sm:px-7" aria-live="polite">
      <AnimatePresence initial={false}>
        {messages.map((m) => (
          <motion.div
            key={m.id}
            layout="position"
            initial={{ opacity: 0, y: 14, filter: 'blur(4px)' }}
            animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
            transition={{ duration: 0.5 }}
            className={`flex items-end gap-2.5 ${m.role === 'user' ? 'justify-end' : ''}`}
          >
            {m.role === 'assistant' && <AvaFace size={30} talking={speakingId === m.id} />}
            <div
              className={`max-w-[85%] whitespace-pre-line rounded-[22px] px-4 py-3 text-[15px] leading-relaxed ${
                m.role === 'user'
                  ? m.error
                    ? 'rounded-br-md bg-danger/10 text-danger'
                    : 'rounded-br-md bg-ink text-bg'
                  : 'rounded-bl-md bg-surface text-ink ring-1 ring-line'
              }`}
            >
              <Rich text={m.content} />
              {m.error && onRetry && (
                <button type="button" onClick={() => onRetry(m)} className="mt-1 block text-sm font-medium underline underline-offset-4">
                  Didn&apos;t send — tap to retry
                </button>
              )}
            </div>
          </motion.div>
        ))}
        {typing && (
          <motion.div key="typing" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="flex items-end gap-2.5">
            <AvaFace size={30} />
            <div className="rounded-[22px] rounded-bl-md bg-surface px-4 py-3 ring-1 ring-line"><Dots /></div>
          </motion.div>
        )}
      </AnimatePresence>
      {footer}
      <div ref={end} />
    </div>
  );
}
