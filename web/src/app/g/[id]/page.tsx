'use client';

import { useQuery } from '@tanstack/react-query';
import { useParams, useRouter } from 'next/navigation';
import { Suspense, useEffect, useState } from 'react';
import { ButtonLink } from '@/components/Button';
import { friendlyError } from '@/components/ErrorState';
import { PlanView } from '@/components/trip/PlanView';
import { api, ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { ConversationDetail } from '@/lib/dm';
import type { PublicTrip } from '@/lib/types';

/** A trip group's plan, for its members. It's the planner's live plan, so it refreshes while open. */
function GroupPlan() {
  const { id } = useParams<{ id: string }>();
  const { status } = useAuth();
  const router = useRouter();
  useEffect(() => { if (status === 'signedOut') router.replace('/login'); }, [status, router]);
  const plan = useQuery({
    queryKey: ['group-trip', id],
    queryFn: () => api<{ trip: PublicTrip; conversation: ConversationDetail }>(`/dm/conversations/${id}/trip`),
    enabled: status === 'signedIn',
    retry: (n, e) => !(e instanceof ApiError && e.status === 404) && n < 2,
    refetchInterval: 60_000, // the planner may be changing it
  });
  const [day, setDay] = useState(0);

  if (status !== 'signedIn' || plan.isPending) return <div className="min-h-dvh bg-night" />;
  if (plan.isError) {
    return (
      <main id="main" tabIndex={-1} className="grid min-h-dvh place-items-center bg-bg px-6 text-center">
        <div>
          <p className="serif-accent text-4xl">This plan isn&apos;t available.</p>
          <p className="mx-auto mt-3 max-w-sm text-ink-2">{plan.error instanceof ApiError && plan.error.status === 404
            ? 'Only people in the trip’s group can see it. If you were invited, accept the invite in Messages first.'
            : friendlyError(plan.error).detail}</p>
          <ButtonLink href="/messages" className="mt-8" arrow>Go to Messages</ButtonLink>
        </div>
      </main>
    );
  }
  const { trip, conversation } = plan.data;
  const safeDay = Math.min(day, Math.max(trip.days.length - 1, 0));
  return <PlanView t={trip} d={trip.days[safeDay]} day={safeDay} setDay={setDay} group={{ chatHref: `/messages?c=${id}`, members: conversation.members }} />;
}

export default function GroupPlanPage() {
  return <Suspense fallback={<div className="min-h-dvh bg-night" />}><GroupPlan /></Suspense>;
}
