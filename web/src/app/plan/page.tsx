'use client';

import { useQueryClient } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowLeft, RotateCcw, Volume2, VolumeX } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ButtonLink } from '@/components/Button';
import { ChatThread, type ThreadMessage } from '@/components/chat/ChatThread';
import { Composer } from '@/components/chat/Composer';
import { LiveBuild } from '@/components/plan/LiveBuild';
import { QuickForm, type QuickFormValues } from '@/components/plan/QuickForm';
import { ErrorState } from '@/components/ErrorState';
import { QuickReplies } from '@/components/plan/QuickReplies';
import { Stage } from '@/components/plan/Stage';
import type { Mood } from '@/components/robot/Robot';
import { Logo } from '@/components/Logo';
import { api } from '@/lib/api';
import { firstName, useAuth } from '@/lib/auth';
import { GUIDE } from '@/lib/brand';
import { uuid4 } from '@/lib/format';
import type { ChatHistory, ChatResponse, ConversationState, Slots, User } from '@/lib/types';
import { useVoice } from '@/lib/voice';
import { chatError } from '@/components/ErrorState';
import { readPrefill } from '@/lib/planLink';

const sessionKey = (userId: string) => `wander.plan.${userId}`;

/** What Ava says out loud. The trip summary is on screen and read in a second, so she doesn't recite it. */
function spokenReply(res: ChatResponse): string {
  const text = res.reply_text;
  if (res.conversation_state === 'CONFIRM' && text.includes('•')) {
    return 'Here’s your trip. Check the details, and if it all looks right, tap Build my plan.';
  }
  // any other list: say the lead-in only
  return text.includes('•') ? text.split('\n').filter((l) => !l.trim().startsWith('•')).join('\n') : text;
}

function readSession(userId: string): string | null {
  try { return window.localStorage.getItem(sessionKey(userId)); } catch { return null; }
}
function writeSession(userId: string, sid: string | null) {
  try {
    if (sid) window.localStorage.setItem(sessionKey(userId), sid);
    else window.localStorage.removeItem(sessionKey(userId));
  } catch { /* ignore */ }
}

function greeting(name: string) {
  return `Hello ${name}! I'm ${GUIDE}, and I'll plan this trip with you. Tell me where you'd like to go, your budget, how many days you have, when you're leaving, what you love doing, and whether you eat veg or non-veg. All at once, like you'd tell a friend — or one thing at a time.`;
}

export default function PlanPage() {
  const { status, user } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (status === 'signedOut') router.replace(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
  }, [status, router]);
  if (status !== 'signedIn' || !user) return <div className="min-h-dvh bg-night" />;
  return <Planner user={user} />;
}

function Planner({ user }: { user: User }) {
  const router = useRouter();
  const qc = useQueryClient();
  const voice = useVoice();
  const name = firstName(user);

  const [sessionId, setSessionId] = useState<string>(() => readSession(user.id) ?? uuid4());
  const [messages, setMessages] = useState<ThreadMessage[]>([]);
  const [state, setState] = useState<ConversationState | null>(null);
  const [nextField, setNextField] = useState<string | null>('destination');
  const [slots, setSlots] = useState<Slots>({});
  const [busy, setBusy] = useState(false);
  const [building, setBuilding] = useState(false);
  const [listening, setListening] = useState(false);
  const [tripId, setTripId] = useState<string | null>(null);
  const [started, setStarted] = useState(false);
  const [waveKey, setWaveKey] = useState(0);
  const [caption, setCaption] = useState<string | null>(null);
  const [speakingId, setSpeakingId] = useState<string | null>(null);
  const [mode, setMode] = useState<'form' | 'chat'>('form');
  const [quickError, setQuickError] = useState<unknown>(null);
  const [lastQuick, setLastQuick] = useState<QuickFormValues | null>(null);
  const loaded = useRef(false);
  // "Plan a trip like this" links arrive with the trip filled in (see lib/planLink)
  const [prefill] = useState(() => readPrefill(new URLSearchParams(window.location.search)));

  const say = useCallback(async (id: string, text: string) => {
    setCaption(text.split('\n')[0]);
    setSpeakingId(id);
    await voice.speak(text);
    setSpeakingId((cur) => (cur === id ? null : cur));
  }, [voice]);

  // Resume an unfinished planning conversation; a finished one (already a trip) starts fresh.
  useEffect(() => {
    if (loaded.current) return;
    loaded.current = true;
    const saved = readSession(user.id);
    if (!saved) return;
    api<ChatHistory>(`/chat/${saved}`).then((h) => {
      if (h.state === 'POST_PLAN' || h.trip_id) {
        const fresh = uuid4();
        writeSession(user.id, fresh);
        setSessionId(fresh);
        return;
      }
      if (!h.messages.length) return;
      setMessages(h.messages.map((m, i) => ({ id: `h${i}`, role: m.role, content: m.content })));
      setState(h.state);
      setNextField(h.next_field);
      setSlots(h.slots ?? {});
      setStarted(true);
      setMode('chat');
    }).catch(() => { /* a fresh chat is fine */ });
  }, [user.id]);

  function begin() {
    setStarted(true);
    setWaveKey((k) => k + 1);
    writeSession(user.id, sessionId);
    const resumed = messages.length > 0;
    const text = resumed ? `Welcome back, ${name}! Let's pick up where we left off.` : greeting(name);
    const id = `g${Date.now()}`;
    setMessages((m) => [...m, { id, role: 'assistant', content: text }]);
    void say(id, text);
  }

  async function send(text: string, retryOf?: string) {
    if (busy) return;
    voice.stop();
    const id = retryOf ?? `u${Date.now()}`;
    setMessages((m) => (retryOf ? m.map((x) => (x.id === retryOf ? { ...x, error: false } : x)) : [...m, { id, role: 'user', content: text }]));
    setBusy(true);
    const willBuild = state === 'CONFIRM';
    setBuilding(willBuild);
    setCaption(null);
    try {
      const res = await api<ChatResponse>('/chat', {
        method: 'POST',
        body: { session_id: sessionId, message: text },
        timeoutMs: 180_000,
      });
      writeSession(user.id, sessionId);
      setState(res.conversation_state);
      setNextField(res.next_field);
      setSlots(res.extracted_fields ?? {});
      const aid = `a${Date.now()}`;
      setMessages((m) => [...m, { id: aid, role: 'assistant', content: res.reply_text }]);
      if (res.trip_id && res.conversation_state === 'GENERATE_PLAN') {
        setTripId(res.trip_id);
        setWaveKey((k) => k + 1);
        writeSession(user.id, null);
        void qc.invalidateQueries({ queryKey: ['trips'] });
      }
      void say(aid, spokenReply(res));
    } catch (e) {
      setMessages((m) => m.map((x) => (x.id === id ? { ...x, error: true } : x)));
      const aid = `e${Date.now()}`;
      setMessages((m) => [...m, { id: aid, role: 'assistant', content: chatError(e) }]);
    } finally {
      setBusy(false);
      setBuilding(false);
    }
  }

  async function buildQuick(v: QuickFormValues) {
    if (busy) return;
    voice.stop();
    setLastQuick(v);
    setQuickError(null);
    setBusy(true);
    setBuilding(true);
    try {
      const res = await api<ChatResponse>('/chat/quick', { method: 'POST', body: { session_id: sessionId, ...v }, timeoutMs: 180_000 });
      setState(res.conversation_state);
      setSlots(res.extracted_fields ?? {});
      const aid = `a${Date.now()}`;
      setMessages((m) => [...m, { id: aid, role: 'assistant', content: res.reply_text }]);
      if (res.trip_id) {
        setTripId(res.trip_id);
        setWaveKey((k) => k + 1);
        writeSession(user.id, null);
        void qc.invalidateQueries({ queryKey: ['trips'] });
      }
      void say(aid, spokenReply(res));
    } catch (e) {
      setQuickError(e);
      if ((e as { status?: number })?.status === 409) setSessionId(uuid4()); // that session already made a trip
    } finally {
      setBusy(false);
      setBuilding(false);
    }
  }

  const onFormChange = useCallback((s: Slots) => setSlots(s), []);

  function startOver() {
    voice.stop();
    const fresh = uuid4();
    writeSession(user.id, fresh);
    setSessionId(fresh);
    setMessages([]);
    setState(null);
    setNextField('destination');
    setSlots({});
    setTripId(null);
    setCaption(null);
    setStarted(false);
  }

  // Once the trip is ready and Ava has finished announcing it, open it.
  useEffect(() => {
    if (!tripId || speakingId) return;
    const t = setTimeout(() => router.push(`/trip/${tripId}`), 2600);
    return () => clearTimeout(t);
  }, [tripId, speakingId, router]);

  const mood: Mood = building || busy ? 'thinking' : tripId ? 'happy' : voice.speaking ? 'speaking' : listening ? 'listening' : 'idle';

  return (
    <main id="main" tabIndex={-1} className="flex min-h-dvh flex-col bg-night lg:grid lg:h-dvh lg:grid-cols-[1.1fr_0.9fr]">
      <Stage mood={mood} energy={voice.energy} waveKey={waveKey} caption={caption} slots={slots} building={building}>
        <header className="relative z-20 flex items-center justify-between px-5 pt-5 sm:px-8 sm:pt-6">
          <div className="flex items-center gap-3">
            <Link href="/home" aria-label="Back to home" className="grid size-10 place-items-center rounded-full bg-white/10 text-white ring-1 ring-white/15 backdrop-blur-md transition-colors hover:bg-white/20">
              <ArrowLeft className="size-[18px]" />
            </Link>
            <Logo href="/home" tone="light" />
          </div>
          <div className="flex items-center gap-2">
            {voice.supported && (
              <button
                type="button"
                onClick={() => voice.setEnabled(!voice.enabled)}
                aria-label={voice.enabled ? 'Mute Ava' : 'Unmute Ava'}
                className="grid size-10 place-items-center rounded-full bg-white/10 text-white ring-1 ring-white/15 backdrop-blur-md transition-colors hover:bg-white/20"
              >
                {voice.enabled ? <Volume2 className="size-[18px]" /> : <VolumeX className="size-[18px]" />}
              </button>
            )}
            {messages.length > 0 && (
              <button
                type="button"
                onClick={startOver}
                className="flex h-10 items-center gap-2 rounded-full bg-white/10 px-4 text-sm font-medium text-white ring-1 ring-white/15 backdrop-blur-md transition-colors hover:bg-white/20"
              >
                <RotateCcw className="size-4" /> Start over
              </button>
            )}
          </div>
        </header>
      </Stage>

      <section className="relative flex min-h-[54svh] flex-col bg-bg lg:min-h-0 lg:rounded-l-[36px] lg:shadow-[-30px_0_80px_-40px_rgba(0,0,0,0.6)]">
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-5 sm:px-8">
          <div className="min-w-0">
            <p className="eyebrow text-ink-3">New trip</p>
            <h1 className="mt-1 text-lg font-semibold tracking-[-0.03em] sm:text-xl">Planning with {GUIDE}</h1>
          </div>
          {!tripId && !building && !(mode === 'chat' && messages.length > 0) ? (
            <div className="flex shrink-0 rounded-full bg-surface-2 p-1" role="tablist" aria-label="How to plan">
              {([['form', 'Quick form'], ['chat', `Chat with ${GUIDE}`]] as const).map(([m, l]) => (
                <button key={m} type="button" role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
                  className={`h-9 whitespace-nowrap rounded-full px-3 text-[13px] font-medium transition-colors sm:px-3.5 ${mode === m ? 'bg-ink text-bg' : 'text-ink-2 hover:text-ink'}`}>
                  {l}
                </button>
              ))}
            </div>
          ) : state && (
            <span className="rounded-full bg-accent-soft px-3 py-1 text-xs font-medium text-accent">
              {state === 'CONFIRM' ? 'Ready to build' : state === 'GENERATE_PLAN' || state === 'POST_PLAN' ? 'Trip ready' : 'Getting to know you'}
            </span>
          )}
        </div>

        <div className="relative flex-1 overflow-y-auto">
          {mode === 'form' && !tripId && !building ? (
            <>
              {quickError ? (
                <div className="px-5 pt-6 sm:px-8">
                  <ErrorState error={quickError} onRetry={lastQuick ? () => buildQuick(lastQuick) : undefined} retrying={busy} />
                </div>
              ) : null}
              <QuickForm onSubmit={buildQuick} onChange={onFormChange} busy={busy} initial={prefill} />
            </>
          ) : (
          <>
          <AnimatePresence>
            {mode === 'chat' && !started && (
              <motion.div
                key="gate"
                exit={{ opacity: 0, scale: 0.98 }}
                transition={{ duration: 0.4 }}
                className="absolute inset-0 z-10 grid place-items-center bg-bg px-8 text-center"
              >
                <div>
                  <p className="serif-accent text-[40px] leading-none">Hi {name},</p>
                  <p className="mx-auto mt-4 max-w-xs text-ink-2">{GUIDE} is ready when you are. Turn your sound on and you’ll be talked through it.</p>
                  <button
                    type="button"
                    onClick={begin}
                    className="group mt-8 inline-flex h-14 items-center gap-3 rounded-full bg-ink pl-2 pr-7 text-base font-medium text-bg transition-transform active:scale-[0.97]"
                  >
                    <span className="relative grid size-10 place-items-center rounded-full bg-accent text-accent-ink">
                      <motion.span className="absolute inset-0 rounded-full bg-accent" animate={{ scale: [1, 1.6], opacity: [0.6, 0] }} transition={{ duration: 1.6, repeat: Infinity }} />
                      <Volume2 className="relative size-5" />
                    </span>
                    {messages.length ? `Continue with ${GUIDE}` : `Say hello to ${GUIDE}`}
                  </button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          <ChatThread
            messages={messages}
            typing={busy && !building}
            speakingId={speakingId}
            onRetry={(m) => send(m.content, m.id)}
            footer={tripId ? (
              <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="ml-10 rounded-[24px] bg-night p-6 text-white">
                <p className="serif-accent text-3xl">It&apos;s ready.</p>
                <p className="mt-2 text-white/60">Your days, stays and budget are waiting. Want something different? Swap any stop, any time.</p>
                <ButtonLink href={`/trip/${tripId}`} variant="light" arrow className="mt-5">Open my trip</ButtonLink>
              </motion.div>
            ) : building ? <LiveBuild sessionId={sessionId} daysCount={slots.days_count} /> : null}
          />
          </>
          )}
        </div>

        {mode === 'chat' && started && !tripId && (
          <div className="border-t border-line bg-bg/80 pt-4 backdrop-blur">
            {!busy && (
              <div className="px-4 pb-3 sm:px-6">
                <QuickReplies state={state} nextField={nextField} onSend={(t) => send(t)} />
              </div>
            )}
            <Composer onSend={(t) => send(t)} disabled={busy} onListening={setListening} />
          </div>
        )}
      </section>
    </main>
  );
}
