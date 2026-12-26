export type Category = 'hotel' | 'restaurant' | 'attraction' | 'transport';
export type PlaceCategory = 'hotel' | 'restaurant' | 'attraction';

export interface User { id: string; email: string; name: string | null; email_verified: boolean; is_admin: boolean }
export interface TokenResponse { access_token: string; token_type: string; user: User }

export type Diet = 'veg' | 'non_veg' | 'any';
export type TimeSlot = 'morning' | 'afternoon' | 'evening' | 'night';

export type TripPhase = 'undated' | 'upcoming' | 'ongoing' | 'completed';

export interface Trip {
  id: string;
  /** how many people the plan is for; every cost is for the whole group */
  travellers?: number;
  user_id: string;
  destination: string;
  budget_total: number;
  days_count: number;
  start_date: string | null; // YYYY-MM-DD; null = dates not decided
  end_date: string | null;
  phase: TripPhase;
  preferences: string[] | null;
  diet: Diet | null;
  stay_place_id: string | null;
  cities: string[] | null;
  origin: string | null;
  companions: string[] | null;
  share_token: string | null;
  open_to_buddies?: boolean;
  /** what the plan's final check fixed before it was shown (opening hours, repeats, budget) */
  plan_checks?: { day: number | null; place: string; problem: string; fix: string }[] | null;
  story: string | null;
  status: string;
  created_at: string;
}

/** A trip as listed in the history: the trip plus how it actually went. */
export interface TripSummary extends Trip {
  estimated_total: number;
  spend_total: number;
  items_total: number;
  items_visited: number;
}

export interface ItineraryItem {
  id: string;
  place_name: string;
  category: Category;
  estimated_cost: number;
  actual_cost: number;
  visited: boolean;
  order_in_day: number;
  notes: string | null;
  time_slot: TimeSlot | null;
  /** null = not looked up yet, '' = no reliable match */
  place_id?: string | null;
  lat?: number | null;
  lon?: number | null;
  /** signed, relative photo link — pass through photoUrl() */
  photo?: string | null;
  /** Google requires crediting the photographer */
  photo_author?: string | null;
}

export interface Day {
  id: string;
  day_number: number;
  date: string | null;
  city: string | null;
  estimated_total: number;
  spend_so_far: number;
  items: ItineraryItem[];
}

export interface Itinerary { days: Day[] }

export interface TrackerSummary {
  spend_total: number;
  budget_total: number;
  remaining: number;
  percent_used: number;
  items_total: number;
  items_visited: number;
  spent_by_category: Record<string, number>;
}

export interface Expense {
  id: string;
  amount: number;
  category: string | null;
  itinerary_item_id: string | null;
  paid_by: string | null;
  split_between: string[] | null;
  logged_at: string | null;
}

export interface ItineraryNotice {
  rebalanced: boolean;
  message: string;
  days_from: number | null;
  days_to: number | null;
}

export interface VisitResult extends ItineraryItem { itinerary_notice: ItineraryNotice | null }

export interface ExpenseLogResponse {
  expense: Expense;
  spend_total: number;
  budget_remaining: number;
  itinerary_notice: ItineraryNotice | null;
}

export interface PlaceSummary {
  id: string;
  name: string;
  category: PlaceCategory;
  price_level: string | null;
  rating: number | null;
  address: string | null;
  lat: number | null;
  lon: number | null;
}

export interface Review { author_name: string | null; rating: number | null; text: string | null }

export interface PlaceDetail {
  id: string;
  name: string;
  address: string | null;
  lat: number | null;
  lon: number | null;
  rating: number | null;
  price_level: string | null;
  opening_hours: string[] | null;
  website: string | null;
  phone: string | null;
  description: string | null;
  photos: string[];
  reviews: Review[];
}

export interface DayForecast {
  day_number: number;
  date: string;
  temp_max: number;
  temp_min: number;
  condition: string;
  icon: 'sun' | 'partly' | 'cloud' | 'fog' | 'rain' | 'snow' | 'storm';
  precipitation_probability: number;
  advisory: string;
}
export interface Weather {
  destination: string;
  days: DayForecast[];
  note: string | null;
  stale: boolean;
  stale_age_minutes: number | null;
}

export type ConversationState = 'GREETING' | 'COLLECTING' | 'CONFIRM' | 'GENERATE_PLAN' | 'POST_PLAN' | 'FALLBACK';

export interface Slots {
  destination?: string;
  budget_total?: number;
  days_count?: number;
  start_date?: string; // YYYY-MM-DD, or "undecided"
  preferences?: string[];
  diet?: Diet;
  travellers?: number;
}

export interface ChatResponse {
  session_id: string;
  reply_text: string;
  conversation_state: ConversationState;
  extracted_fields: Slots;
  next_field: string | null;
  trip_id: string | null;
  itinerary: Itinerary | null;
  actions: string[];
}

export interface ChatMessage { role: 'user' | 'assistant'; content: string; created_at?: string | null; pending?: boolean }

export interface ChatHistory {
  session_id: string;
  state: ConversationState;
  slots: Slots;
  next_field: string | null;
  trip_id: string | null;
  messages: ChatMessage[];
}

export interface DeepLink { app_url: string | null; web_url: string; prefilled: boolean }
export interface RideLinks { uber: DeepLink; rapido: DeepLink }

export interface BuildSegment { index: number; base: string; area: string; from_day: number; to_day: number; days: number; transfer_km: number; status: 'ready' | 'planning' | 'failed' }
/** long trips are planned base by base: later bases fill in while you look at the first */
export interface TripBuild { status: 'building' | 'ready' | 'partial'; region: string | null; segments: BuildSegment[] }
export interface TripDetail extends Trip {
  days: Day[];
  /** every expense logged on the trip, including ones not tied to a stop */
  spend_total?: number;
  build?: TripBuild | null;
}

export interface StayOption {
  /** null for the plan's own stay when Google's search didn't return it */
  id: string | null;
  name: string;
  rating: number | null;
  rating_count: number | null;
  address: string | null;
  nightly_price: number;
  price_source: 'google' | 'plan' | 'estimate' | 'reported';
  photos: string[];
  booking_url: string;
  is_current: boolean;
  /** what choosing it would add to the trip (0 = fits the budget) */
  over_budget_by: number;
}
export interface StaysResponse {
  city: string | null;
  cities: string[] | null;
  nightly_budget: number;
  nights: number;
  current_stay: string | null;
  selected_place_id: string | null;
  options: StayOption[];
}

export type Meal = 'breakfast' | 'lunch' | 'snacks' | 'dinner';
export interface FoodPlace {
  id: string;
  name: string;
  rating: number | null;
  rating_count: number | null;
  address: string | null;
  price_level: string | null;
  lat: number | null;
  lon: number | null;
  photo: string | null;
}
export interface FoodResponse { meal: Meal; diet: Diet; places: FoodPlace[] }

export interface TravelLink { name: string; url: string; prefilled: boolean }
export interface TravelMode {
  mode: 'flight' | 'train' | 'bus' | 'cab';
  label: string;
  unavailable?: boolean;
  duration?: string;
  duration_hours?: number;
  fare_min?: number;
  fare_max?: number;
  detail: string;
  classes?: { name: string; fare: number }[];
  links: TravelLink[];
  cheapest?: boolean;
  fastest?: boolean;
}
export interface GettingThere { origin: string; destination: string; distance_km: number; date: string; modes: TravelMode[]; disclaimer: string }

export interface SplitSummary {
  people: string[];
  total: number;
  paid: Record<string, number>;
  share: Record<string, number>;
  net: Record<string, number>;
  transfers: { from: string; to: string; amount: number }[];
}

export interface Tips {
  summary: string;
  scams: string[];
  fair_prices: { item: string; price: string }[];
  etiquette: string[];
  safety: string[];
  must_eat: string[];
  pack: string[];
  emergency: { name: string; number: string }[];
}

export interface RainRisk { day_number: number; probability: number; condition: string; outdoor_items: string[] }

export interface PublicTrip {
  traveller: string | null;
  /** a ready-made example from the landing page */
  sample?: boolean;
  estimated_total?: number | null;
  /** trip groups only: the plan cost split across the travellers */
  per_person?: number | null;
  travellers?: number;
  destination: string;
  cities: string[] | null;
  days_count: number;
  start_date: string | null;
  end_date: string | null;
  diet: Diet | null;
  preferences: string[] | null;
  days: { day_number: number; date: string | null; city: string | null; items: Pick<ItineraryItem, 'place_name' | 'category' | 'time_slot' | 'notes' | 'visited' | 'lat' | 'lon' | 'photo' | 'photo_author'>[] }[];
}

export interface SampleTrip {
  token: string;
  destination: string;
  days_count: number;
  travellers: number;
  estimated_total: number;
  highlights: string[];
  photo: string | null;
  photo_author: string | null;
  stays?: { name: string; city: string; nightly: number; photo: string | null; photo_author: string | null }[];
}
