function resolveBaseUrl(): string {
  const fromEnv = process.env.NEXT_PUBLIC_API_URL;
  if (fromEnv) return fromEnv.replace(/\/$/, '');
  const host = typeof window !== 'undefined' ? window.location.hostname : '127.0.0.1';
  return `http://${host}:8000`;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

/* The login lives in an httpOnly cookie set by the API - page scripts never see it, so a malicious
 * script can't steal it. Requests just carry the cookie (credentials: 'include'), plus a header the
 * API requires on writes so another website can't make them on a visitor's behalf. */
let signedIn = false;
let onUnauthorized: (() => void) | null = null;
export const setSignedIn = (v: boolean) => { signedIn = v; };
export const isSignedIn = () => signedIn;
export const CSRF_HEADER = { 'X-Requested-With': 'wander' } as const;
export const apiBase = () => resolveBaseUrl();
export const setUnauthorizedHandler = (fn: (() => void) | null) => { onUnauthorized = fn; };

export function extractMessage(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: unknown[] };
    const field = Array.isArray(first.loc) ? String(first.loc[first.loc.length - 1]) : '';
    const msg = (first.msg ?? 'Invalid input').replace(/^Value error, /, '');
    return field && field !== 'body' ? `${field.replace(/_/g, ' ')}: ${msg}` : msg;
  }
  if (status >= 500) return 'Something went wrong on our side. Please try again.';
  return `Request failed (${status})`;
}

interface Options {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  timeoutMs?: number;
  /** false for login/register: a 401 is not treated as an expired session */
  auth?: boolean;
  /** extra headers (the one-time swap of an old saved login sends it as a Bearer token) */
  headers?: Record<string, string>;
}

export async function api<T>(path: string, { method = 'GET', body, timeoutMs = 30000, auth = true, headers: extra }: Options = {}): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const headers: Record<string, string> = { Accept: 'application/json', ...CSRF_HEADER, ...extra };
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  let res: Response;
  try {
    res = await fetch(`${resolveBaseUrl()}${path}`, {
      method,
      headers,
      credentials: 'include',
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
  } catch (e) {
    if ((e as { name?: string })?.name === 'AbortError') throw new ApiError(0, 'The request timed out. Please try again.');
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  } finally {
    clearTimeout(timer);
  }

  if (res.status === 204) return undefined as T;

  let data: unknown = null;
  const raw = await res.text();
  if (raw) {
    try { data = JSON.parse(raw); } catch { data = null; }
  }

  if (!res.ok) {
    if (res.status === 401 && auth) onUnauthorized?.();
    throw new ApiError(res.status, extractMessage(data, res.status));
  }
  return data as T;
}

/** Photo links from the API are relative and pre-signed; the Google key never reaches the browser. */
export const photoUrl = (path: string) => (path.startsWith('http') ? path : `${resolveBaseUrl()}${path}`);
