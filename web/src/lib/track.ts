import { apiBase, CSRF_HEADER } from './api';

/** Report one of the few things only the browser knows (a booking link was opened). Fire and forget. */
export function track(name: 'booking_clicked' | 'ride_clicked' | 'trains_clicked' | 'whatsapp_shared' | 'trip_pass_saved' | 'story_viewed',
                      props?: Record<string, string | number | boolean>) {
  try {
    void fetch(`${apiBase()}/events`, {
      method: 'POST', credentials: 'include', keepalive: true,
      headers: { 'Content-Type': 'application/json', ...CSRF_HEADER }, body: JSON.stringify({ name, props }),
    }).catch(() => {});
  } catch { /* counting must never get in the way */ }
}
