import { apiBase } from './api';

/** Tell the server about errors that happen in someone's browser, so they don't go unnoticed. At most a
 * few per page, the same error only once, and no query strings (reset links carry one-time codes). */
const sent = new Set<string>();

export function reportError(message: string, stack?: string | null) {
  if (typeof window === 'undefined' || sent.size >= 5) return;
  const key = message.slice(0, 200);
  if (!key || sent.has(key)) return;
  sent.add(key);
  const body = JSON.stringify({ message: message.slice(0, 1000), stack: (stack ?? '').slice(0, 8000), path: window.location.pathname });
  try {
    const blob = new Blob([body], { type: 'application/json' });
    if (!navigator.sendBeacon?.(`${apiBase()}/client-errors`, blob)) {
      void fetch(`${apiBase()}/client-errors`, { method: 'POST', body, headers: { 'Content-Type': 'application/json' }, keepalive: true }).catch(() => {});
    }
  } catch { /* reporting must never cause an error itself */ }
}

export function installErrorReporting(): () => void {
  const onError = (e: ErrorEvent) => reportError(e.message || 'Error', e.error?.stack);
  const onRejection = (e: PromiseRejectionEvent) => {
    const r = e.reason as { message?: string; stack?: string; name?: string; status?: number } | undefined;
    if (r?.name === 'ApiError' || r?.name === 'AbortError') return; // handled in the UI already
    reportError(r?.message ?? String(e.reason), r?.stack);
  };
  window.addEventListener('error', onError);
  window.addEventListener('unhandledrejection', onRejection);
  return () => { window.removeEventListener('error', onError); window.removeEventListener('unhandledrejection', onRejection); };
}
