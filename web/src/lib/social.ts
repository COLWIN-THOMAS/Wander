import { ApiError, apiBase, CSRF_HEADER, extractMessage } from './api';

export interface ProfileCard { username: string; display_name: string; avatar_url: string | null; is_private: boolean }
export interface ProfileView extends ProfileCard {
  bio: string | null;
  home_city: string | null;
  travel_styles: string[];
  counts: { posts: number; followers: number; following: number };
  is_me: boolean;
  follow_status: 'pending' | 'accepted' | null;
  follows_you: boolean;
  blocked_by_me: boolean;
  can_view_posts: boolean;
}
export interface PostMedia { kind: 'image' | 'video'; url: string | null; thumb_url: string | null; width: number | null; height: number | null; duration: number | null }
export interface Post {
  id: string;
  author: ProfileCard;
  caption: string | null;
  place: string | null;
  trip: { destination: string; days: number; share_token: string | null } | null;
  media: PostMedia[];
  like_count: number;
  liked_by_me: boolean;
  comment_count: number;
  created_at: string;
  status: 'processing' | 'ready' | 'failed';
  is_mine: boolean;
  /** taken down by a moderator - only its author still sees it */
  hidden?: boolean;
}
export interface PostPage { posts: Post[]; next_cursor: string | null }
export interface PostComment { id: string; author: ProfileCard; body: string; created_at: string; can_delete: boolean }

export const TRAVEL_STYLES = ['backpacker', 'foodie', 'culture', 'history', 'adventure', 'nature', 'beaches', 'mountains',
  'spiritual', 'luxury', 'budget', 'photography', 'nightlife', 'slow travel', 'road trips', 'solo'];
export const REPORT_REASONS: { id: string; label: string }[] = [
  { id: 'spam', label: 'Spam' }, { id: 'harassment', label: 'Bullying or harassment' }, { id: 'hate', label: 'Hate speech' },
  { id: 'nudity', label: 'Nudity or sexual content' }, { id: 'violence', label: 'Violence' }, { id: 'scam', label: 'Scam or fraud' },
  { id: 'impersonation', label: 'Pretending to be someone' }, { id: 'self_harm', label: 'Self-harm' }, { id: 'other', label: 'Something else' },
];

/** Media links from the API are relative to it (local storage) or absolute (a cloud store later). */
export const mediaUrl = (u: string | null | undefined) => (!u ? null : u.startsWith('http') ? u : `${apiBase()}${u}`);

/** A multipart upload with real progress (fetch can't report upload progress; XHR can). */
export function upload<T>(path: string, form: FormData, onProgress?: (fraction: number) => void, method: 'POST' | 'PUT' = 'POST'): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open(method, `${apiBase()}${path}`);
    xhr.withCredentials = true; // the session cookie
    Object.entries(CSRF_HEADER).forEach(([k, v]) => xhr.setRequestHeader(k, v));
    xhr.timeout = 10 * 60 * 1000;
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress?.(e.loaded / e.total); };
    xhr.onload = () => {
      let data: unknown = null;
      try { data = JSON.parse(xhr.responseText); } catch { /* not JSON */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as T);
      else reject(new ApiError(xhr.status, extractMessage(data, xhr.status)));
    };
    xhr.onerror = () => reject(new ApiError(0, "Can't reach the server. Check your connection and try again."));
    xhr.ontimeout = () => reject(new ApiError(0, 'The upload timed out. Please try again.'));
    xhr.send(form);
  });
}

const rtf = typeof Intl !== 'undefined' ? new Intl.RelativeTimeFormat('en', { numeric: 'auto', style: 'short' }) : null;
/** "3m", "2h", "5d", then a date - the compact times social apps use. */
export function ago(iso: string): string {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return 'now';
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h`;
  if (s < 7 * 86400) return `${Math.floor(s / 86400)}d`;
  return new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) || (rtf ? rtf.format(-Math.round(s / 86400), 'day') : '');
}

export const compact = (n: number) => new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 }).format(n);
