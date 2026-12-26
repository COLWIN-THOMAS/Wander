'use client';

import { useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, ApiError, setSignedIn, setUnauthorizedHandler } from './api';
import type { TokenResponse, User } from './types';

/* Older versions kept the login token in localStorage. It's swapped once for the secure cookie, then
 * deleted - nothing readable by scripts is kept any more. */
const LEGACY_KEY = 'wander.auth_token';
const legacy = {
  get: () => { try { return window.localStorage.getItem(LEGACY_KEY); } catch { return null; } },
  clear: () => { try { window.localStorage.removeItem(LEGACY_KEY); } catch { /* ignore */ } },
};

type Status = 'loading' | 'signedOut' | 'signedIn' | 'error';

interface AuthContextValue {
  status: Status;
  user: User | null;
  bootError: string | null;
  signIn: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  signOut: () => void;
  /** after a password reset or change: the API has set a fresh cookie */
  adopt: (res: TokenResponse) => void;
  refreshUser: () => Promise<void>;
  retryBoot: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<Status>('loading');
  const [user, setUser] = useState<User | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [bootAttempt, setBootAttempt] = useState(0);

  const forget = useCallback(() => {
    legacy.clear();
    // offline copies of this account's trips must not outlive the session
    navigator.serviceWorker?.controller?.postMessage('clear-data');
    setSignedIn(false);
    queryClient.clear();
    setUser(null);
    setStatus('signedOut');
  }, [queryClient]);

  const signOut = useCallback(() => {
    void api('/auth/logout', { method: 'POST', auth: false }).catch(() => { /* the cookie expires anyway */ });
    forget();
  }, [forget]);

  useEffect(() => {
    setUnauthorizedHandler(forget); // the session ended elsewhere (expired, or signed out everywhere)
    return () => setUnauthorizedHandler(null);
  }, [forget]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const old = legacy.get();
      if (old) {
        try { await api('/auth/session', { method: 'POST', auth: false, headers: { Authorization: `Bearer ${old}` } }); } catch { /* expired: sign in again */ }
        legacy.clear();
      }
      try {
        const me = await api<User>('/auth/me', { auth: false });
        if (!cancelled) { setSignedIn(true); setUser(me); setStatus('signedIn'); }
      } catch (e) {
        if (cancelled) return;
        if (e instanceof ApiError && e.status === 401) { setSignedIn(false); setStatus('signedOut'); return; }
        setBootError(e instanceof Error ? e.message : 'Could not reach the server');
        setStatus('error');
      }
    })();
    return () => { cancelled = true; };
  }, [bootAttempt]);

  const finish = useCallback((res: TokenResponse) => {
    setSignedIn(true); // the API set the session cookie; the token in the body isn't kept
    queryClient.clear();
    setUser(res.user);
    setStatus('signedIn');
  }, [queryClient]);

  const signIn = useCallback(async (email: string, password: string) => {
    finish(await api<TokenResponse>('/auth/login', { method: 'POST', body: { email: email.trim(), password }, auth: false }));
  }, [finish]);

  const register = useCallback(async (name: string, email: string, password: string) => {
    finish(await api<TokenResponse>('/auth/register', {
      method: 'POST', body: { name: name.trim(), email: email.trim(), password, accept_terms: true }, auth: false,
    }));
  }, [finish]);

  const refreshUser = useCallback(async () => { setUser(await api<User>('/auth/me')); }, []);

  const retryBoot = useCallback(() => { setBootError(null); setStatus('loading'); setBootAttempt((n) => n + 1); }, []);

  const value = useMemo(
    () => ({ status, user, bootError, signIn, register, signOut, adopt: finish, refreshUser, retryBoot }),
    [status, user, bootError, signIn, register, signOut, finish, refreshUser, retryBoot],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}

/** Older accounts have no saved name; greet them by their email's local part instead. */
export function firstName(user: User | null): string {
  if (!user) return '';
  const raw = user.name?.trim() || user.email.split('@')[0].replace(/[._\-\d]+/g, ' ').trim();
  const first = raw.split(/\s+/)[0] ?? '';
  return first ? first[0].toUpperCase() + first.slice(1) : 'traveller';
}
