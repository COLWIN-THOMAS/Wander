'use client';

import { useEffect } from 'react';
import { apiBase, isSignedIn } from './api';
import type { ProfileCard } from './social';

export interface ConversationSummary {
  id: string;
  kind: 'direct' | 'group';
  title: string;
  members: ProfileCard[];
  last_message: string | null;
  last_message_at: string;
  unread: number;
  status: 'active' | 'request';
  is_trip: boolean;
}
export interface ConversationMemberView extends ProfileCard { status: string; last_read_at: string | null; online: boolean }
export interface ConversationDetail {
  id: string;
  kind: 'direct' | 'group';
  title: string;
  custom_title: string | null;
  status: 'active' | 'request';
  is_owner: boolean;
  members: ConversationMemberView[];
  blocked: boolean;
  /** set for a trip group you're an active member of; trip_id only for the trip's planner */
  trip: { destination: string; days_count: number; start_date: string | null; is_planner: boolean; trip_id: string | null } | null;
}
export interface SharedPost { id: string; author: ProfileCard; caption: string; thumb_url: string | null; unavailable?: boolean }
export interface ChatMessage {
  id: string;
  conversation_id: string;
  created_at: string;
  is_mine: boolean;
  sender: ProfileCard | null;
  unsent: boolean;
  body: string | null;
  post: SharedPost | null;
}
export type ChatEvent =
  | { type: 'message'; message: ChatMessage }
  | { type: 'read'; conversation_id: string; user_id: string; at: string }
  | { type: 'unsent'; conversation_id: string; message_id: string }
  | { type: 'typing'; conversation_id: string; user_id: string }
  | { type: 'conversation'; conversation_id: string }
  | { type: 'pong' }
  | { type: 'notification' }
  | { type: 'trip_updated'; trip_id: string }
  | { type: 'ready' };

/* One live connection per browser tab, shared by every component that listens. It reconnects with
 * back-off after a drop, pings to stay alive, and reports whether it's up so screens can fall back
 * to polling while it isn't. */
type Listener = (e: ChatEvent) => void;
const listeners = new Set<Listener>();
const statusListeners = new Set<(up: boolean) => void>();
let socket: WebSocket | null = null;
let retry = 0;
let timer: ReturnType<typeof setTimeout> | null = null;
let ping: ReturnType<typeof setInterval> | null = null;
export let socketUp = false;

function setUp(v: boolean) {
  socketUp = v;
  statusListeners.forEach((l) => l(v));
}

function connect() {
  if (!isSignedIn() || socket) return;
  const url = `${apiBase().replace(/^http/, 'ws')}/dm/ws`; // the browser sends the session cookie with it
  const ws = new WebSocket(url);
  socket = ws;
  ws.onopen = () => {
    ping = setInterval(() => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ type: 'ping' })), 25_000);
  };
  ws.onmessage = (m) => {
    let e: ChatEvent;
    try { e = JSON.parse(m.data) as ChatEvent; } catch { return; }
    if (e.type === 'ready') { retry = 0; setUp(true); return; } // signed in: we're live
    listeners.forEach((l) => l(e));
  };
  ws.onclose = () => {
    socket = null;
    setUp(false);
    if (ping) clearInterval(ping);
    if (listeners.size && isSignedIn()) {
      const wait = Math.min(30_000, 1000 * 2 ** retry++); // 1s, 2s, 4s… up to 30s
      timer = setTimeout(connect, wait);
    }
  };
}

function maybeClose() {
  if (listeners.size) return;
  if (timer) clearTimeout(timer);
  socket?.close();
  socket = null;
}

/** Listen to live chat events while the component is on screen. */
export function useChatEvents(fn: Listener) {
  useEffect(() => {
    listeners.add(fn);
    connect();
    return () => { listeners.delete(fn); maybeClose(); };
  }, [fn]);
}

export function onSocketStatus(fn: (up: boolean) => void) {
  statusListeners.add(fn);
  return () => { statusListeners.delete(fn); };
}

export function sendTyping(conversationId: string) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: 'typing', conversation_id: conversationId }));
}
