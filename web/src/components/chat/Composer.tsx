'use client';

import { motion } from 'motion/react';
import { ArrowUp, Mic, Square } from 'lucide-react';
import { useState } from 'react';
import { useDictation } from '@/lib/voice';

export function Composer({ onSend, disabled, placeholder = 'Message Ava…', onListening }: {
  onSend: (text: string) => void;
  disabled?: boolean;
  placeholder?: string;
  onListening?: (on: boolean) => void;
}) {
  const [text, setText] = useState('');
  const dictation = useDictation((spoken) => { onListening?.(false); onSend(spoken); });

  function submit(e?: React.FormEvent) {
    e?.preventDefault();
    const t = text.trim();
    if (!t || disabled) return;
    onSend(t);
    setText('');
  }

  const value = dictation.listening ? dictation.interim : text;

  return (
    <form onSubmit={submit} className="px-4 pb-4 sm:px-6 sm:pb-6">
      <div className={`flex items-end gap-2 rounded-[26px] bg-surface p-2 ring-1 transition-shadow ${dictation.listening ? 'ring-2 ring-accent' : 'ring-line focus-within:ring-2 focus-within:ring-accent'}`}>
        <textarea
          value={value}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); } }}
          rows={1}
          maxLength={1000}
          placeholder={dictation.listening ? 'Listening…' : placeholder}
          aria-label="Message"
          readOnly={dictation.listening}
          className="max-h-36 min-h-11 flex-1 resize-none bg-transparent px-3 py-2.5 text-[16px] text-ink outline-none [field-sizing:content] placeholder:text-ink-3"
        />
        {dictation.supported && (
          <button
            type="button"
            onClick={() => {
              if (dictation.listening) { dictation.stop(); onListening?.(false); }
              else { dictation.start(); onListening?.(true); }
            }}
            disabled={disabled}
            aria-label={dictation.listening ? 'Stop listening' : 'Speak to Ava'}
            className={`relative grid size-11 shrink-0 place-items-center rounded-full transition-colors disabled:opacity-40 ${dictation.listening ? 'bg-accent text-accent-ink' : 'text-ink-2 hover:bg-ink/5'}`}
          >
            {dictation.listening && (
              <motion.span className="absolute inset-0 rounded-full bg-accent" animate={{ scale: [1, 1.5], opacity: [0.5, 0] }} transition={{ duration: 1.2, repeat: Infinity }} />
            )}
            {dictation.listening ? <Square className="relative size-4 fill-current" /> : <Mic className="size-5" />}
          </button>
        )}
        <button
          type="submit"
          disabled={disabled || !text.trim() || dictation.listening}
          aria-label="Send"
          className="grid size-11 shrink-0 place-items-center rounded-full bg-ink text-bg transition-[opacity,transform] active:scale-95 disabled:opacity-25"
        >
          <ArrowUp className="size-5" strokeWidth={2.25} />
        </button>
      </div>
    </form>
  );
}
