'use client';

import { useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { Volume2, VolumeX, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { ChatThread, type ThreadMessage } from '../chat/ChatThread';
import { Composer } from '../chat/Composer';
import { AvaFace } from '../robot/AvaFace';
import type { Coords } from './FoodNearby';
import { api } from '@/lib/api';
import { GUIDE } from '@/lib/brand';
import type { ChatHistory, ChatResponse, TripDetail } from '@/lib/types';
import { useVoice } from '@/lib/voice';
import { chatError, friendlyError } from '@/components/ErrorState';

const SUGGESTIONS = [
  'Where’s good breakfast near me?',
  'Add a famous temple or church',
  'Swap one of the places for me',
  'How am I doing on budget?',
];

const ASK_EVENT = 'ava:ask';

/** Open Ava from anywhere on the trip page with a message ready to send. */
export function askAva(message: string) {
  window.dispatchEvent(new CustomEvent<string>(ASK_EVENT, { detail: message }));
}

const NEAR_ME = /near me|nearby|around me|close to me|around here/i;

function locate(): Promise<Coords | null> {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve(null);
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: p.coords.latitude, lon: p.coords.longitude }),
      () => resolve(null),
      { timeout: 8000, maximumAge: 300_000 },
    );
  });
}

export function AvaDrawer({ trip, coords, onCoords, onNotice }: {
  trip: TripDetail;
  coords: Coords | null;
  onCoords: (c: Coords) => void;
  onNotice: (m: string) => void;
}) {
  const qc = useQueryClient();
  const voice = useVoice();
  const [open, setOpen] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ThreadMessage[]>([]);
  const [busy, setBusy] = useState(false);
  const [speakingId, setSpeakingId] = useState<string | null>(null);
  const [queued, setQueued] = useState<string | null>(null);

  useEffect(() => {
    const onAsk = (e: Event) => { setOpen(true); setQueued((e as CustomEvent<string>).detail); };
    window.addEventListener(ASK_EVENT, onAsk);
    return () => window.removeEventListener(ASK_EVENT, onAsk);
  }, []);

  useEffect(() => {
    if (!open || sessionId) return;
    let cancelled = false;
    (async () => {
      try {
        const { session_id } = await api<{ session_id: string }>(`/chat/trip/${trip.id}`, { method: 'POST' });
        const h = await api<ChatHistory>(`/chat/${session_id}`);
        if (cancelled) return;
        setSessionId(session_id);
        const recent = h.messages.slice(-12).map((m, i) => ({ id: `h${i}`, role: m.role, content: m.content }));
        setMessages(recent.length ? recent : [{ id: 'hello', role: 'assistant', content: `Hi! I'm right here for your ${trip.destination} trip. Want to change something? Add a place, swap one you don't fancy, find food nearby or tell me what you've spent. Anything goes.` }]);
      } catch (e) {
        if (!cancelled) setMessages([{ id: 'err', role: 'assistant', content: (({ title, detail }) => `${title}. ${detail}`)(friendlyError(e)) }]);
      }
    })();
    return () => { cancelled = true; };
  }, [open, sessionId, trip.id, trip.destination]);

  async function send(text: string, retryOf?: string) {
    if (!sessionId || busy) return;
    voice.stop();
    const id = retryOf ?? `u${Date.now()}`;
    setMessages((m) => (retryOf ? m.map((x) => (x.id === retryOf ? { ...x, error: false } : x)) : [...m, { id, role: 'user', content: text }]));
    setBusy(true);
    let where = coords;
    if (!where && NEAR_ME.test(text)) {
      where = await locate();
      if (where) onCoords(where);
    }
    try {
      const res = await api<ChatResponse>('/chat', {
        method: 'POST',
        body: { session_id: sessionId, message: text, ...(where ? { lat: where.lat, lon: where.lon } : {}) },
        timeoutMs: 180_000,
      });
      const aid = `a${Date.now()}`;
      setMessages((m) => [...m, { id: aid, role: 'assistant', content: res.reply_text }]);
      if (res.itinerary || res.actions.length) {
        void qc.invalidateQueries({ queryKey: ['trip', trip.id] });
        void qc.invalidateQueries({ queryKey: ['stays', trip.id] });
        void qc.invalidateQueries({ queryKey: ['trips'] });
      }
      if (res.itinerary) onNotice('Your plan was updated.');
      setSpeakingId(aid);
      await voice.speak(res.reply_text);
      setSpeakingId((c) => (c === aid ? null : c));
    } catch (e) {
      setMessages((m) => [...m.map((x) => (x.id === id ? { ...x, error: true } : x)), { id: `e${Date.now()}`, role: 'assistant', content: chatError(e) }]);
    } finally {
      setBusy(false);
    }
  }

  // A message handed over from the page goes out as soon as the chat is ready.
  useEffect(() => {
    if (!queued || !sessionId || busy) return;
    const text = queued;
    setQueued(null);
    void send(text);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queued, sessionId, busy]);

  return (
    <>
      <AnimatePresence>
        {!open && (
          <motion.button
            type="button"
            onClick={() => setOpen(true)}
            initial={{ opacity: 0, y: 20, scale: 0.9 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.9 }}
            whileHover={{ y: -3 }}
            aria-label={`Ask ${GUIDE}`}
            className="fixed bottom-5 right-5 z-[60] flex h-14 items-center gap-3 rounded-full bg-ink p-2 text-[15px] font-medium text-bg shadow-[0_20px_50px_-15px_rgba(0,0,0,0.5)] sm:bottom-8 sm:right-8 sm:pr-6"
          >
            <span className="grid size-10 place-items-center rounded-full bg-bg"><AvaFace size={30} /></span>
            <span className="hidden sm:inline">Ask {GUIDE}</span>
          </motion.button>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {open && (
          <>
            <motion.div className="fixed inset-0 z-[70] bg-black/30 backdrop-blur-[2px]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setOpen(false)} />
            <motion.aside
              role="dialog"
              aria-label={`Chat with ${GUIDE}`}
              initial={{ x: '100%' }}
              animate={{ x: 0 }}
              exit={{ x: '100%' }}
              transition={{ type: 'spring', stiffness: 260, damping: 32 }}
              className="fixed inset-y-0 right-0 z-[80] flex w-full max-w-md flex-col bg-bg shadow-[-30px_0_80px_-30px_rgba(0,0,0,0.5)] sm:inset-y-3 sm:right-3 sm:rounded-[30px]"
            >
              <header className="flex items-center justify-between border-b border-line px-5 py-4">
                <div className="flex items-center gap-3">
                  <AvaFace size={40} talking={!!speakingId} />
                  <div>
                    <p className="font-semibold tracking-tight">{GUIDE}</p>
                    <p className="text-xs text-ink-3">{busy ? 'Thinking…' : speakingId ? 'Speaking' : `Your ${trip.destination} companion`}</p>
                  </div>
                </div>
                <div className="flex items-center gap-1">
                  {voice.supported && (
                    <button type="button" onClick={() => voice.setEnabled(!voice.enabled)} aria-label={voice.enabled ? 'Mute Ava' : 'Unmute Ava'} className="grid size-10 place-items-center rounded-full text-ink-2 hover:bg-ink/5">
                      {voice.enabled ? <Volume2 className="size-[18px]" /> : <VolumeX className="size-[18px]" />}
                    </button>
                  )}
                  <button type="button" onClick={() => { voice.stop(); setOpen(false); }} aria-label="Close" className="grid size-10 place-items-center rounded-full text-ink-2 hover:bg-ink/5">
                    <X className="size-5" />
                  </button>
                </div>
              </header>
              <div className="flex-1 overflow-y-auto">
                <ChatThread messages={messages} typing={busy || !sessionId} speakingId={speakingId} onRetry={(m) => send(m.content, m.id)} />
              </div>
              {!busy && messages.length <= 2 && sessionId && (
                <div className="flex flex-wrap gap-2 px-4 pb-3">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} type="button" onClick={() => send(s)} className="rounded-full bg-surface px-3.5 py-2 text-left text-[13px] text-ink ring-1 ring-inset ring-line transition-colors hover:bg-surface-2">{s}</button>
                  ))}
                </div>
              )}
              <Composer onSend={(t) => send(t)} disabled={busy || !sessionId} placeholder={`Ask ${GUIDE} anything about your trip…`} />
            </motion.aside>
          </>
        )}
      </AnimatePresence>
    </>
  );
}
