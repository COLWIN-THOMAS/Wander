'use client';

import { useQuery } from '@tanstack/react-query';
import { useParams } from 'next/navigation';
import { Suspense, useState } from 'react';
import { ButtonLink } from '@/components/Button';
import { friendlyError } from '@/components/ErrorState';
import { api, ApiError } from '@/lib/api';
import { PlanView } from '@/components/trip/PlanView';
import type { PublicTrip } from '@/lib/types';

export default function SharedTripPage() {
  return (
    <Suspense fallback={<div className="min-h-dvh bg-night" />}>
      <SharedTrip />
    </Suspense>
  );
}

function SharedTrip() {
  const { token } = useParams<{ token: string }>();
  const trip = useQuery({ queryKey: ['public', token], queryFn: () => api<PublicTrip>(`/public/trips/${token}`, { auth: false }), retry: 0 });
  const [day, setDay] = useState(0);

  if (trip.isPending) return <div className="min-h-dvh bg-night" />;
  if (trip.isError) {
    return (
      <main id="main" tabIndex={-1} className="grid min-h-dvh place-items-center bg-bg px-6 text-center">
        <div>
          <p className="serif-accent text-4xl">This link isn&apos;t available.</p>
          <p className="mt-3 text-ink-2">{trip.error instanceof ApiError && trip.error.status === 404 ? trip.error.message : friendlyError(trip.error).detail}</p>
          <ButtonLink href="/" className="mt-8" arrow>Discover Wander</ButtonLink>
        </div>
      </main>
    );
  }
  const t = trip.data;
  const d = t.days[day];
  return <PlanView t={t} d={d} day={day} setDay={setDay} />;
}
