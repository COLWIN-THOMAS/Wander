'use client';

import { ButtonLink } from './Button';
import { useAuth } from '@/lib/auth';
import { planHref, type Prefill } from '@/lib/planLink';

/** A "Plan my trip" button: signed-in travellers go straight to the planner (prefilled when we know
 * the trip), everyone else signs up first and lands back on it. */
export function PlanButton({ prefill, ...rest }: Omit<React.ComponentProps<typeof ButtonLink>, 'href'> & { prefill?: Prefill }) {
  const { status } = useAuth();
  return <ButtonLink href={planHref(status === 'signedIn', prefill)} {...rest} />;
}
