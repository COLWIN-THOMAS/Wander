'use client';

import { useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';
import type { ProfileView } from '@/lib/social';

/** The signed-in traveller's community profile (null until they create one). */
export function useMe(enabled = true) {
  return useQuery({
    queryKey: ['social-me'],
    queryFn: () => api<{ profile: ProfileView | null; suggested_username?: string | null }>('/social/me'),
    staleTime: 60_000,
    enabled,
  });
}
