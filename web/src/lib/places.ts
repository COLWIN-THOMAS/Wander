import data from './places.json';

export type PlacePhoto = {
  key: string;
  src: string;
  small: string;
  width: number;
  height: number;
  place: string;
  region: string;
  credit: { author: string; license: string | null; licenseUrl: string | null; source: string };
};

/** Real photographs from Wikimedia Commons under free licences. Each one's photographer, licence and
 *  source are kept in places.json for the credits to be added before the site goes public. */
export const PLACES: PlacePhoto[] = Object.entries(data).map(([key, v]) => ({ key, ...(v as Omit<PlacePhoto, 'key'>) }));

const MATCH: Record<string, string[]> = {
  ladakh: ['leh', 'ladakh', 'spiti', 'kashmir', 'srinagar', 'zanskar', 'pangong'],
  manali: ['manali', 'himachal', 'shimla', 'kasol', 'dharamshala', 'mcleod', 'kullu', 'solang'],
  rishikesh: ['rishikesh', 'haridwar', 'uttarakhand', 'dehradun', 'mussoorie', 'nainital'],
  udaipur: ['udaipur'],
  jaipur: ['jaipur', 'rajasthan', 'jodhpur', 'jaisalmer', 'pushkar', 'bikaner'],
  agra: ['agra', 'taj', 'delhi', 'mathura', 'vrindavan'],
  varanasi: ['varanasi', 'banaras', 'benaras', 'kashi', 'prayagraj', 'ayodhya'],
  goa: ['goa', 'gokarna', 'beach', 'andaman', 'pondicherry', 'puducherry', 'varkala'],
  kerala: ['kerala', 'alleppey', 'alappuzha', 'kochi', 'cochin', 'munnar', 'kumarakom', 'wayanad'],
  hampi: ['hampi', 'karnataka', 'mysuru', 'mysore', 'badami', 'coorg'],
};

/** The photo for a destination ("Udaipur", "Delhi → Agra"), or null if we don't have one yet. */
export function photoFor(destination?: string | null): PlacePhoto | null {
  const d = (destination ?? '').toLowerCase();
  if (!d) return null;
  // the first city named wins on multi-city trips
  let best: { at: number; key: string } | null = null;
  for (const [key, words] of Object.entries(MATCH)) {
    for (const w of words) {
      const at = d.indexOf(w);
      if (at >= 0 && (!best || at < best.at)) best = { at, key };
    }
  }
  return best ? PLACES.find((p) => p.key === best.key) ?? null : null;
}
