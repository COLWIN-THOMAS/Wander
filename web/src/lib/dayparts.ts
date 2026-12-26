import type { Day, ItineraryItem, TimeSlot, TripDetail } from './types';

export const DAYPARTS: { slot: TimeSlot; label: string; hours: string; gradient: string; dark: boolean }[] = [
  { slot: 'morning', label: 'Morning', hours: '7 – 11 am', gradient: 'linear-gradient(135deg,#fbe6c8 0%,#f4c39a 60%,#eaa27f 100%)', dark: false },
  { slot: 'afternoon', label: 'Afternoon', hours: '12 – 4 pm', gradient: 'linear-gradient(135deg,#dcefe9 0%,#a9d3cb 55%,#76b0a8 100%)', dark: false },
  { slot: 'evening', label: 'Evening', hours: '5 – 8 pm', gradient: 'linear-gradient(135deg,#f1a77f 0%,#b5607a 60%,#5b3a6e 100%)', dark: true },
  { slot: 'night', label: 'Night', hours: '8 pm onward', gradient: 'linear-gradient(135deg,#26305a 0%,#141a35 60%,#080b18 100%)', dark: true },
];

/** Older plans have no time slots: infer from position, exactly like the server does. */
export function slotOf(item: ItineraryItem, day: Day): TimeSlot {
  if (item.category === 'hotel') return 'morning'; // the stay is the day's base, shown first thing
  if (item.time_slot) return item.time_slot;
  const others = day.items.filter((i) => i.category !== 'hotel');
  const f = others.indexOf(item) / Math.max(others.length, 1);
  return f < 0.3 ? 'morning' : f < 0.6 ? 'afternoon' : f < 0.8 ? 'evening' : 'night';
}

export function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** What the plan says should have been spent by now: finished days in full, plus today's (or an undated trip's) done stops. */
export function plannedByNow(trip: TripDetail): number {
  // A stop counts as "should have been spent" once its day is over, it's ticked, or you've paid for it.
  // A stay counts as one thing: paying all its nights up front isn't overspending.
  const today = todayIso();
  let total = 0;
  const stays = new Map<string, { planned: number; due: number; paid: number }>();
  for (const d of trip.days) {
    const over = !!d.date && d.date < today;
    for (const i of d.items) {
      if (i.category === 'hotel') {
        const s = stays.get(i.place_name) ?? { planned: 0, due: 0, paid: 0 };
        s.planned += i.estimated_cost;
        if (over || i.visited) s.due += i.estimated_cost;
        s.paid += i.actual_cost;
        stays.set(i.place_name, s);
      } else if (over || i.visited || i.actual_cost > 0) {
        total += i.estimated_cost;
      }
    }
  }
  for (const s of stays.values()) total += Math.min(s.planned, Math.max(s.due, s.paid));
  return total;
}
