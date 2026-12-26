'use client';

import { useCallback, useEffect, useRef, useState } from 'react';

const VOICE_KEY = 'wander.voice';
// Natural-sounding voices, best first; Indian-English voices lead because the app is India-first.
const PREFERRED = ['Veena', 'Neerja', 'Google UK English Female', 'Samantha', 'Microsoft Aria', 'Karen', 'Moira', 'Google US English'];

function pickVoice(): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis?.getVoices() ?? [];
  for (const name of PREFERRED) {
    const v = voices.find((x) => x.name.includes(name));
    if (v) return v;
  }
  return voices.find((v) => v.lang.startsWith('en-IN')) ?? voices.find((v) => v.lang.startsWith('en')) ?? null;
}

/** Turns chat text into something pleasant to hear: rupees spoken, bullets and symbols dropped. */
export function speakable(text: string): string {
  return text
    .replace(/₹\s?([\d,]+)/g, (_, n: string) => `${n.replace(/,/g, '')} rupees`)
    .replace(/[•*_#>]/g, ' ')
    .replace(/\s*\n+\s*/g, '. ')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

function readEnabled() {
  try { return window.localStorage.getItem(VOICE_KEY) !== 'off'; } catch { return true; }
}

/**
 * Ava's voice, via the browser's built-in speech (free, nothing leaves the device).
 * `energy` holds the time of the last spoken word so the robot's mouth can follow the speech.
 * Mount only on the client.
 */
export function useVoice() {
  const [enabled, setEnabledState] = useState(readEnabled);
  const [speaking, setSpeaking] = useState(false);
  const energy = useRef(0);
  const supported = typeof window !== 'undefined' && 'speechSynthesis' in window;

  useEffect(() => {
    if (!supported) return;
    const warm = () => window.speechSynthesis.getVoices();
    warm();
    window.speechSynthesis.addEventListener('voiceschanged', warm);
    return () => {
      window.speechSynthesis.removeEventListener('voiceschanged', warm);
      window.speechSynthesis.cancel();
    };
  }, [supported]);

  const stop = useCallback(() => {
    if (supported) window.speechSynthesis.cancel();
    setSpeaking(false);
  }, [supported]);

  const speak = useCallback((text: string): Promise<void> => {
    if (!supported || !enabled) return Promise.resolve();
    window.speechSynthesis.cancel();
    // Chrome cuts long utterances off after ~15s, so speak sentence by sentence.
    const parts = speakable(text).match(/[^.!?]+[.!?]*/g)?.map((s) => s.trim()).filter(Boolean) ?? [];
    if (!parts.length) return Promise.resolve();
    const voice = pickVoice();
    return new Promise((resolve) => {
      parts.forEach((part, i) => {
        const u = new SpeechSynthesisUtterance(part);
        if (voice) u.voice = voice;
        u.lang = voice?.lang ?? 'en-IN';
        u.rate = 1.02;
        u.pitch = 1.08;
        u.onboundary = () => { energy.current = performance.now(); };
        if (i === 0) u.onstart = () => setSpeaking(true);
        if (i === parts.length - 1) {
          u.onend = () => { setSpeaking(false); resolve(); };
          u.onerror = () => { setSpeaking(false); resolve(); };
        }
        window.speechSynthesis.speak(u);
      });
    });
  }, [supported, enabled]);

  const setEnabled = useCallback((on: boolean) => {
    setEnabledState(on);
    try { window.localStorage.setItem(VOICE_KEY, on ? 'on' : 'off'); } catch { /* ignore */ }
    if (!on && supported) { window.speechSynthesis.cancel(); setSpeaking(false); }
  }, [supported]);

  return { supported, enabled, setEnabled, speak, stop, speaking, energy };
}

interface RecognitionResult { isFinal: boolean; 0: { transcript: string } }
interface RecognitionEvent { resultIndex: number; results: ArrayLike<RecognitionResult> }
interface Recognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: RecognitionEvent) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
  start(): void;
  stop(): void;
}
type RecognitionCtor = new () => Recognition;

function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

/** Talk instead of typing (Chrome, Edge, Safari). Calls `onFinal` with what was said. */
export function useDictation(onFinal: (text: string) => void) {
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState('');
  const rec = useRef<Recognition | null>(null);
  const finalCb = useRef(onFinal);
  useEffect(() => { finalCb.current = onFinal; }, [onFinal]);
  const supported = recognitionCtor() !== null;

  const start = useCallback(() => {
    const Ctor = recognitionCtor();
    if (!Ctor || listening) return;
    const r = new Ctor();
    r.lang = 'en-IN';
    r.interimResults = true;
    r.continuous = false;
    let finalText = '';
    r.onresult = (e) => {
      let live = '';
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (res.isFinal) finalText += res[0].transcript;
        else live += res[0].transcript;
      }
      setInterim(finalText + live);
    };
    r.onend = () => {
      setListening(false);
      setInterim('');
      if (finalText.trim()) finalCb.current(finalText.trim());
    };
    r.onerror = () => { setListening(false); setInterim(''); };
    rec.current = r;
    setListening(true);
    r.start();
  }, [listening]);

  const stop = useCallback(() => { rec.current?.stop(); }, []);

  return { supported, listening, interim, start, stop };
}
