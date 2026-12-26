# Budget Trip Planner

A chat assistant that plans budget-friendly trips. Tell Ava, a talking 3D robot guide, where you want to go, for how long, how much you have and how you eat; she builds a day-by-day plan (morning, afternoon, evening, night) that fits the budget, suggests 3-4 stays inside it with photos, reviews and a booking link, finds good food near you, and tracks what you spend right on the plan.

- **Also on every trip:** "Getting there" compares flight / train / bus / cab with typical fares and one-tap links to Google Flights, Skyscanner, MakeMyTrip, ixigo, IRCTC and redBus; multi-city routes (Delhi → Jaipur → Udaipur) with a stay per city; split costs with friends (fewest payments to settle up); rain-aware days that swap outdoor stops for indoor ones; local tips (scams, fair prices, customs, emergency numbers); a read-only share link; a downloadable offline trip pass; an end-of-trip story with your own photos (kept only in your browser); and it installs on a phone as an app that works offline.
- **Chat → plan:** the assistant collects destination, budget, days, dates and interests (in any order), recaps, and on confirmation generates a structured itinerary grounded in real places.
- **During the trip:** tick places off, log expenses, watch spend vs. budget, see the weather per day, browse hotels / restaurants / things to do with photos and reviews, and jump straight to Uber or Booking.com to actually book.
- **Costs are bounded:** the LLM is used only for extraction, off-topic replies and planning; every other reply is templated (see `docs/conversation-flow.md`).
- **Overspend doesn't break the plan:** if real spending means the remaining budget can no longer cover the days that haven't started, the rebalancer automatically replans just those days — days already underway are never touched.

| Layer | Tech |
|---|---|
| Web | Next.js 16 (App Router), React 19, Tailwind CSS 4, Motion, React Three Fiber (3D robot), TanStack Query |
| Mobile (previous app) | React Native (Expo SDK 57) — kept in `frontend/` until the web redesign is ported |
| API | FastAPI (Python 3.9+), SQLAlchemy 2, Alembic, Pydantic v2 |
| Database | PostgreSQL |
| AI | Claude API — Haiku 4.5 (extraction, chat), Sonnet 5 (planning), structured outputs |
| Data | Google Places API (New), Open-Meteo (weather), OpenStreetMap Nominatim (geocoding) |

## Repository layout

```
backend/    FastAPI app  (app/routers, app/services, app/models, app/schemas, alembic/, tests/)
            app/services/route_optimizer.py  - clustering/ordering/budget-fit; reorders every generated day
            app/evaluation/                  - scoring + comparison harness for the optimizer
            scripts/run_evaluation.py        - CLI: writes evaluation/results/ (table, CSV, charts)
            scripts/load_test.py             - Locust load test against a running API
            scripts/smoke_chat.py            - one live conversation end-to-end, for sanity-checking a deploy
web/        Next.js site (src/app = pages, src/components/{landing,auth,home,plan,trip,robot,scenes,chat}, src/lib)
frontend/   previous Expo app (src/app = screens, src/components, src/lib = api/auth/hooks, src/__tests__)
docs/       design docs  (conversation-flow, data-model, db-schema, api-contract, privacy, wireframes/)
.github/workflows/ci.yml  - backend pytest + frontend tsc/lint/jest on every push/PR
```

The design docs describe **what was built**; `docs/api-contract.md` is the API reference, `docs/privacy.md` is the data/privacy note.

## Run it locally

### 1. Backend

Development uses a local PostgreSQL 18 (the same version as production on Neon): queries take well under a millisecond instead of ~300 ms to a remote region, and the whole test suite runs in under a minute.

```bash
brew install postgresql@18 && brew services start postgresql@18
createdb wander && createdb wander_test

cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # DATABASE_URL=postgresql://<you>@localhost:5432/wander, plus the keys below
alembic upgrade head
DATABASE_URL=postgresql://<you>@localhost:5432/wander_test alembic upgrade head
uvicorn app.main:app --reload

DATABASE_URL=postgresql://<you>@localhost:5432/wander_test pytest   # tests run in rolled-back transactions
```

For production, use a managed PostgreSQL in the region closest to your users and host the API beside it (e.g. Neon in AWS Singapore for India), so every query is a few milliseconds.

`.env` (never commit it — it is git-ignored):

| Variable | Needed for |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string: local Postgres for development, a managed one (Neon/Supabase) in production |
| `JWT_SECRET` | signing login tokens and photo links — `python3 -c "import secrets;print(secrets.token_urlsafe(48))"` |
| `ANTHROPIC_API_KEY` | the chat assistant. Without it `/chat` returns 503; everything else works |
| `GOOGLE_PLACES_API_KEY` | hotels / restaurants / attractions / photos / reviews. Restrict the key to *Places API (New)* |

Optional: `BOOKING_AFFILIATE_ID` (Booking.com affiliate id added to every "View & book" link), `EXTRACTION_MODEL`, `CHAT_MODEL`, `PLANNER_MODEL`, `MAX_MESSAGES_PER_DAY` (default 300), `JWT_EXPIRE_MINUTES`, `CORS_ORIGINS`. The server logs a warning at startup for any missing required key.

API docs: http://127.0.0.1:8000/docs

### 2. Website

```bash
cd web
npm install
npm run dev          # http://localhost:3000
```

The site calls the API on the same host, port 8000; set `NEXT_PUBLIC_API_URL` to point elsewhere. `localhost:3000` is already in the default `CORS_ORIGINS`. Ava's voice and talk-to-type use the browser's built-in speech (free; best in Chrome, Edge and Safari).

### 3. Previous mobile app (optional)

```bash
cd frontend
npm install
npm run web          # or: npx expo start  (then press i / a, or scan with Expo Go)
```

The app finds the API automatically in development (same host as the Expo dev server, port 8000; `10.0.2.2` on the Android emulator). To point elsewhere set `EXPO_PUBLIC_API_URL` (see `frontend/.env.example`). Web dev uses CORS origins `localhost:8081/19006`; add others via `CORS_ORIGINS`.

## Tests

```bash
cd backend  && pytest                 # 193 tests: API, auth, tracker, dates & history, rebalancing, route optimizer,
                                       # evaluation harness, deep links, conversation state machine,
                                       # planner (incl. single-item swap), tool loop, SDK request shapes
cd frontend && npm test && npm run typecheck && npx expo lint
```

Backend tests run inside a rolled-back transaction on the configured database (nothing persists) and never call Claude or Google: the LLM layer is scripted, and `tests/test_llm_sdk.py` drives the real Anthropic SDK against a mock HTTP transport to check request shapes and structured-output parsing. `pytest.ini` restricts collection to `tests/` — without it, bare `pytest` also tries to import `scripts/load_test.py` (it matches the default `*_test.py` glob by filename), which pulls in Locust's gevent monkey-patch and corrupts socket state for every test that runs afterward.

### Route optimizer evaluation

```bash
cd backend && python scripts/run_evaluation.py           # scripted sample data, no API calls, no cost
cd backend && python scripts/run_evaluation.py --live    # + N real planner calls against Claude (uses API credit)
```

Writes a comparison table (`evaluation/results/comparison.md`/`.csv`) and bar charts scoring an LLM-order baseline against the same places run through the route optimizer (`app/services/route_optimizer.py`: geographic clustering, nearest-neighbour + 2-opt ordering, 0/1-knapsack budget fit) on budget adherence, travel distance per day, and interest match. On the bundled sample data this cuts average daily travel distance from ~20 km to ~1.2 km.

### Hotel prices

Google Places rarely publishes room rates, so each hotel's nightly price comes from Google's own price range when it has one, otherwise from one cached, batched Claude Haiku estimate of the typical rate for that hotel and season. Every stay option is labelled with where its price came from.

### Load test

```bash
cd backend && pip install locust && locust -f scripts/load_test.py --host http://127.0.0.1:8000
```

Simulates users hitting the read-heavy, non-LLM screens (`/trips`, `/itinerary`, `/tracker`); chat/planning calls are deliberately excluded since they cost real money per request.

## Design decisions worth knowing

- **Server-side conversation memory.** The client sends a `session_id` on every message; slots and state live in `chat_sessions`, so the bot never forgets earlier answers and never re-derives them from text.
- **Derived money, not stored money.** Spend per item/day/trip is always `SUM(expenses)`; there is no cached total that can drift.
- **Plans are validated, not trusted.** The planner must return exactly N days and a total within budget; otherwise it retries once with concrete feedback, then tells the user rather than saving a bad plan.
- **Change anything, nothing repeats.** Every stop has Swap and Skip, every part of the day has "Add something" ("a famous church", "street food"), and Ava can do the same in chat (`replace_item`, `add_item`, `remove_item`). Each change touches only that one stop. Anything swapped out or skipped is remembered on the trip (`trips.skipped_places`) and never suggested again, by a swap or by any later rebuild. Plans are also checked for near-duplicates ("Amber Fort" / "Amer Fort", "Hawa Mahal, Jaipur") and must include the destination's famous sights, including well-known temples, churches, mosques and gurudwaras.
- **Undo.** Swap and Skip return a snapshot of the old stop; the "Undo" button in the confirmation message sends it to `POST /itinerary/{trip_id}/undo`, which puts the stop back exactly (photo and pin included) and takes it off the skipped list. A double tap can't add it twice.
- **Watch the plan being built.** The planner streams Claude's structured output (`messages.stream(..., output_format=ItineraryPlan)`), picks each finished day out of the partial JSON as it arrives (`planner.completed_days`) and records it in a short-lived, per-user progress store (`services/progress.py`). The plan page polls `GET /chat/{session_id}/progress` and shows the famous places found, then each day the moment it's written. The final message is still validated exactly as before.
- **Photos and day maps.** After a plan is saved, each stop is linked once to its real Google place (`services/locate.py`, `POST /itinerary/{trip_id}/locate`): first by matching the searches the planner just ran (free), otherwise with one text search accepted only if the names agree. The trip and share pages then show a photo per stop (a large visitor photo is preferred over small, often watermarked stock previews, and the photographer is credited as Google requires) and a map of the day with numbered pins in visiting order (Leaflet + OpenStreetMap tiles, no key). Photo links are signed and stable for a day so the browser cache reuses them instead of fetching (and paying for) them again.
- **Fast plans (~20s).** Stays shown to the planner are filtered to the nightly limit (45% of the budget over the nights, per room), all Google searches run in parallel and start while the traveller is still filling in the trip (`planner.prefetch`, `POST /chat/prefetch`), and the planner runs at low effort (`PLANNER_EFFORT`) - measured at ~13s versus 50-90s at medium with the same sights and budget fit. A stalled stream is retried after 25s of silence.
- **Plans that fit small budgets.** The planner gets the money per person per day and plans to match: shoestring (hostel beds, dharamshalas, street food and thalis, free sights, buses, shared autos and metro), value (budget hotels, local restaurants, main must-sees, ~10% kept spare) or comfort (spend it well). Stays above the nightly limit are never offered; if the last attempt is still over, the plan is trimmed (cheapest priced stay, then the priciest paid extras, always keeping a sight each day) instead of failing. A budget below what even the leanest trip costs gets an instant answer with a realistic figure and no paid planner call (`planner.budget_style`, `minimum_budget`, `fit_to_budget`).
- **Group trips.** `trips.travellers`: every cost is for the whole group, a stay is priced per room (two people per room) and the Stays tab filters by the per-room limit.
- **Quick form.** `POST /chat/quick` builds a trip from one form (where, when, days, travellers, budget, interests, food) with no chat turns; Ava's chat stays available.
- **Today view.** On a travel day the trip page opens with the next stop, directions and an instant "I'm done".
- **Sharing.** Shared trips have link previews (title, highlights and a generated picture card, `app/t/[token]/opengraph-image.tsx`) and a WhatsApp button. Previews need `NEXT_PUBLIC_SITE_URL` (public address) and `API_INTERNAL_URL` when deployed.
- **Sample trips.** Landing-page examples are copies of real plans owned by an account nobody can sign in to (`SAMPLES_EMAIL`); make them with `python -m scripts.make_samples <trip-id>...` (no API cost).
- **Real video.** Six short destination clips from Canva's free library (Ladakh, Taj Mahal, Goa, Rajasthan, Kerala, Varanasi), trimmed and compressed to 0.6-1.2 MB each with poster frames (`web/public/media/clips`, `src/lib/clips.ts`). They play as the landing background and in Goa/Kerala/Ladakh/Varanasi/Agra trip headers. A still is shown instead for reduced-motion or data-saver visitors, or if a clip fails. Check Canva's content licence for web use before launch.
- **Cinematic landing.** After the hero, a scroll-driven story (`components/landing/Chapters.tsx`) holds the screen on full-bleed real clips while three lines advance (what you do, what you get, then what), and the page ends on "Where to next?" over a Goa clip. Video is decided after load (`useCanPlayVideo`) so server and browser render the same first frame.
- **Typography and transitions.** Headings use Cabinet Grotesk (Indian Type Foundry, self-hosted from `web/src/app/fonts` under the ITF Free Font License: own-site use and commercial use allowed, no modifying or redistributing the files); body text stays Inter. Every page change crossfades via React view transitions (`<ViewTransition>` in the root layout; instant for reduced motion). Trip cards preload their trip on hover.
- **Real stays on the landing page.** The features grid shows the hotels from the sample plans at the nightly price the plan used, with the Google photo only where one exists.
- **Travel community (Phase 1).** Instagram-style profiles (`/u/<username>`), posts of up to 10 photos/videos with caption, place and an optional linked trip, a following feed (`/feed`), Explore with people search (`/explore`), likes (double-tap), comments, follows with private accounts and follow requests, block and report. Models in `app/models/social.py`, rules in `app/services/social.py` (all visibility decisions go through `relationship()`), API under `/social/*`.
- **Messages and trip groups.** One-to-one and group chats (`/messages`) delivered live over a WebSocket (`/dm/ws`; the login token is sent in the first frame, never in the URL, so it stays out of logs), with message requests from people you don't follow, typing, Seen, unsend, sharing posts, block and report. A trip's planner can start a **trip group** from the trip page (Group button): everyone active in that chat can open the plan read-only at `/g/<chat id>` with what it costs each person, and leaving or being removed from the chat ends that access at once. Only the planner edits the plan and adds or removes people; their spending log is never shown. Rules in `app/services/dm.py`, the shared read-only plan in `app/services/trip_view.py`.
  - Uploads: photos are decoded, rotated upright and re-encoded to WebP (1440 px + 640 px), which strips all metadata including GPS location. Videos (up to 90 s) are converted in the background with ffmpeg (`imageio-ffmpeg`) to H.264 MP4, again with metadata (location) removed. A post with a video is visible only to its author until ready.
  - Storage is behind `services/media_store.py` (`MEDIA_BACKEND=local` stores under `backend/media_uploads/` and serves `/media/<key>` with year-long caching, since keys are random and never reused); a cloud store is a one-class swap.
  - Safety: 18+ confirmation, blocks hide both people from each other everywhere, reports with reasons, daily limits on posts, comments, follows and reports. Lists use keyset pagination.
- **Opening film.** A skippable eagle intro on the landing page (`components/landing/EagleIntro.tsx`), once per visit, never with reduced motion. The eagle is drawn in code with two-part wings (the outer primaries lag the arm on every beat); the montage uses real photographs.
- **Real photography.** Destination photos are real, freely licensed pictures from Wikimedia Commons (`web/public/media/places`, metadata in `src/lib/places.json`), shown with slow camera moves (`components/media/KenBurns.tsx`) as the landing hero, trip and shared-trip headers and the planning backdrop (`photoFor(destination)` picks one). Each photo's photographer, licence and source are stored in `places.json`; credits are not shown yet and must be added before the site goes public (CC BY / BY-SA require them).
- **Friendly failures.** Every screen that loads data shows a plain-language message for being offline, a slow connection or a busy service, with "Try again" (`components/ErrorState.tsx`); the chats use the same wording.
- **Real dates, frozen history.** Trips have a start date picked on an in-app calendar (or asked for in chat); each day gets its calendar date and weather is matched by date. Days that have started - a place ticked, or the date has passed - are never rewritten by any replan (automatic rebalance, Adjust plan, or the chat assistant).
- **Trip history.** Every trip stays in the Trips screen (happening now / upcoming / past) with dates, spend versus budget and places visited, until you delete it.
- **Real places.** The planner is given Google Places candidates for the destination so plans use real names.
- **Grounded hotel prices.** The planner is shown a typical nightly rate for each hotel candidate and its own number is overridden with that rate afterward, so stays aren't priced from thin air.
- **Every generated day is route-optimized.** After the LLM plan is validated, `app/services/route_optimizer.py` reorders each day's stops (nearest-neighbour + 2-opt on real coordinates from the candidate list) to cut backtracking; places the optimizer can't geographically locate keep their original slot rather than being dropped or guessed at.
- **Google's key never reaches clients.** Photos are served through a proxy that only honours URLs the server signed (HMAC, expiring).
- **Price tiers, not invented prices.** Google returns a price *tier*, so the app shows ₹–₹₹₹₹ and a "Budget-friendly" badge for Free/Inexpensive rather than fabricating rupee amounts.
- **Auth.** bcrypt password hashing (direct, not passlib), JWT bearer tokens, constant-shape login errors, ownership enforced on every trip/session route. Account deletion (`DELETE /auth/me`, password-reconfirmed) cascades through the database via foreign keys, not application code, so no linked row can be left behind by a bug in one endpoint — see `docs/privacy.md`.
- **Deep links are either real or honest, never guessed.** Uber and Booking.com links are built from each provider's actual documented/public URL format, carrying real coordinates and dates. Rapido and IRCTC have no public deep-link scheme to build from — rather than fabricate one that would silently fail on a real phone, those links say so (`prefilled: false`) and open the plain site instead.

## CI

`.github/workflows/ci.yml` runs on every push/PR to `main`: backend tests against a real Postgres service container (Python 3.9, matching local dev), and frontend typecheck + lint + jest (Node 20). No secrets are required — the backend suite mocks the LLM layer (see Tests above).

## Known limitations

- Route optimization only kicks in for candidates Google Places actually returned with enough data (coordinates) — an LLM-invented place falls back to the LLM's own ordering rather than guessing further.
- Costs are estimates in ₹ for one traveller; there are no live prices or bookings.
- Weather comes from a 16-day forecast window, so days further out than that show no forecast until the trip gets closer. Trips created before dates existed have no dates; for them "Day k" is still treated as today + (k−1).
- Place data is only cached for 10 minutes in memory, per Google's terms; each place detail view is a billable Enterprise-tier call (Google's free monthly quota is generous for development).
- The chat assistant needs `ANTHROPIC_API_KEY`; the LLM-dependent behaviour was verified with scripted/mock models, so run a few real conversations before relying on prompt quality.
- In-process caches and the per-session lock assume a single API process or Postgres-level locking; use a shared cache (Redis) if you scale out.

## Running it for real: safety, scale and settings

Everything below works locally with no accounts; each outside service switches on when its setting is filled in.

| Area | What it does | Settings (backend `.env` unless noted) |
|---|---|---|
| AI budget | Every Claude call is metered from real token usage (`ai_usage`). Per-person daily limits: plans, AI edits, questions to Ava, extras. One overall daily cap pauses every AI feature with a friendly message. | `AI_DAILY_BUDGET_USD` (10), `AI_LIMIT_PLANS` (10), `AI_LIMIT_EDITS` (40), `AI_LIMIT_ASK` (60), `AI_LIMIT_EXTRAS` (20), `MAX_MESSAGES_PER_DAY` (150) |
| Sign-up abuse | Accounts per network: 5 an hour, 20 a day. | `SIGNUPS_PER_HOUR_PER_IP`, `SIGNUPS_PER_DAY_PER_IP`, `TRUST_PROXY=true` only behind your own proxy |
| Sign-in | httpOnly, Secure, SameSite=Lax session cookie (scripts can't read it) + a required `X-Requested-With` header on writes (CSRF). Every login carries a token version: changing/resetting a password or "Sign out everywhere" ends all other sessions. Old localStorage logins are swapped for the cookie once. | `COOKIE_SECURE` (true), `COOKIE_DOMAIN` (e.g. `.yourdomain` when the API is on a subdomain), `CORS_ORIGINS` |
| Emails | Verify-your-email and reset-password links (single use, hashed, 3 days / 30 minutes). Posting, commenting and messaging need a confirmed email. Locally the email is printed to the server log. | `EMAIL_BACKEND=resend`, `RESEND_API_KEY`, `EMAIL_FROM`, `APP_URL` |
| Page security | Content-Security-Policy, Permissions-Policy and HSTS on every page (`web/next.config.ts`); nosniff/frame/CSP headers on the API. | web: `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_MEDIA_URL` |
| Several servers | Rate limits, plan progress, live chat/notification delivery, "online" dots and the Google search cache go through Redis (verified with two servers: a message crossed between them in 13 ms). | `REDIS_URL` (e.g. a free Upstash database) |
| Uploads | Photos/videos in an S3-compatible bucket (Cloudflare R2, S3, Backblaze), served straight from the bucket with year-long caching. | `MEDIA_BACKEND=s3`, `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_REGION`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `MEDIA_PUBLIC_BASE_URL` |
| Backups | `backend/scripts/backup_db.sh` writes a verified `pg_dump`, keeping 14. On Neon, also turn on point-in-time restore. | `DATABASE_URL` |
| Moderation | `/admin` for moderators: the report queue (dismiss / hide post / suspend account), plus metrics. Suspending ends every session, hides the person's posts and makes them unfindable. Make someone a moderator: `venv/bin/python -m scripts.make_admin EMAIL`. | – |
| Privacy (DPDP) | `/privacy` and `/terms`, consent at sign-up, Settings → Download my data (`GET /auth/me/export`) and Delete account. Only one essential cookie, so no cookie banner. Have the texts reviewed before launch. | web: `NEXT_PUBLIC_CONTACT_EMAIL` |
| Monitoring | Server and browser errors to Sentry (no personal data: no cookies, auth headers, bodies, emails or query strings). `/health` for an uptime checker. | `SENTRY_DSN`, `APP_ENV` |
| Product numbers | First-party `events` table (no cookies, no third parties): sign-up → plan → return funnel, top destinations, budget styles, plan failures and why, AI cost per plan, daily actives, "Price wrong?" reports - in `/admin` → Metrics. | – |
| Community | Notifications (likes, comments, follows, requests, trip/group invites) with a live bell; travel buddies: opt a trip in, then find people going to the same place and month (`/social/discover`) - never shows budgets or plans. | – |
| Plan checks | After a plan is written, every stop is checked against real Google opening hours and repeats; the fixes are saved with the trip (`trips.plan_checks`) and shown as "Checked before you saw it". | – |

Backend runs on Python 3.12 (`venv/`). The previous 3.9 environment is kept as `backend/venv-py39-backup/` and can be deleted.
