import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
GOOGLE_PLACES_API_KEY = os.getenv("GOOGLE_PLACES_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

JWT_SECRET = os.getenv("JWT_SECRET")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", str(60 * 24 * 7)))

# Cheap model for extraction/fallback/chat; stronger model for itinerary planning.
EXTRACTION_MODEL = os.getenv("EXTRACTION_MODEL", "claude-haiku-4-5")
CHAT_MODEL = os.getenv("CHAT_MODEL", "claude-haiku-4-5")
PLANNER_MODEL = os.getenv("PLANNER_MODEL", "claude-sonnet-5")
# Measured on real trips: "medium" thinks silently for up to ~55s before writing (50-90s per plan,
# varying a lot by trip); "low" writes straight away and finishes in ~13s with the same sights, budget
# fit and checks passed - the hard rules are enforced in code (validate_plan + one retry) either way.
PLANNER_EFFORT = os.getenv("PLANNER_EFFORT", "low")

CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8081,http://localhost:19006,http://127.0.0.1:8081").split(",")
    if o.strip()
]

# Optional Booking.com affiliate id: when set, every "Book" link carries it so bookings earn commission.
BOOKING_AFFILIATE_ID = os.getenv("BOOKING_AFFILIATE_ID")

MAX_MESSAGES_PER_DAY = int(os.getenv("MAX_MESSAGES_PER_DAY", "150"))
# Paid AI guardrails (see app/services/usage.py). 0 turns a limit off.
AI_DAILY_BUDGET_USD = float(os.getenv("AI_DAILY_BUDGET_USD", "10"))
AI_LIMIT_PLANS = int(os.getenv("AI_LIMIT_PLANS", "10"))
AI_LIMIT_EDITS = int(os.getenv("AI_LIMIT_EDITS", "40"))
AI_LIMIT_ASK = int(os.getenv("AI_LIMIT_ASK", "60"))
AI_LIMIT_EXTRAS = int(os.getenv("AI_LIMIT_EXTRAS", "20"))
SIGNUPS_PER_HOUR_PER_IP = int(os.getenv("SIGNUPS_PER_HOUR_PER_IP", "5"))
SIGNUPS_PER_DAY_PER_IP = int(os.getenv("SIGNUPS_PER_DAY_PER_IP", "20"))
# Only behind a proxy you control: trust its X-Forwarded-For for the client address.
TRUST_PROXY = os.getenv("TRUST_PROXY", "false").lower() == "true"
# Shared state for running more than one server (rate limits, plan progress, live chat). Optional.
REDIS_URL = os.getenv("REDIS_URL") or None

# Owner of the sample trips shown on the landing page (an account nobody can sign in to).
SAMPLES_EMAIL = os.getenv("SAMPLES_EMAIL", "samples@wander.invalid")

# Uploaded photos and videos. "local" keeps them on this server's disk under MEDIA_ROOT (development);
# a cloud store can be added in services/media_store.py and selected here at launch.
MEDIA_BACKEND = os.getenv("MEDIA_BACKEND", "local")
# MEDIA_BACKEND=s3: an S3-compatible bucket (Cloudflare R2: set S3_ENDPOINT_URL to its account endpoint).
S3_BUCKET = os.getenv("S3_BUCKET") or None
S3_ENDPOINT_URL = os.getenv("S3_ENDPOINT_URL") or None
S3_REGION = os.getenv("S3_REGION") or None
S3_ACCESS_KEY_ID = os.getenv("S3_ACCESS_KEY_ID") or None
S3_SECRET_ACCESS_KEY = os.getenv("S3_SECRET_ACCESS_KEY") or None
MEDIA_PUBLIC_BASE_URL = os.getenv("MEDIA_PUBLIC_BASE_URL") or None  # where the bucket's files are served from
MEDIA_ROOT = os.getenv("MEDIA_ROOT", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "media_uploads"))

# Account emails. "console" writes them to the log (local); "resend" sends them (needs RESEND_API_KEY).
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "console")
RESEND_API_KEY = os.getenv("RESEND_API_KEY") or None
EMAIL_FROM = os.getenv("EMAIL_FROM", "Wander <hello@example.com>")
APP_URL = os.getenv("APP_URL", "http://localhost:3000")  # the website, for links in emails
# Login cookie. Secure (https-only) unless turned off for plain-http local setups other than localhost.
COOKIE_NAME = "wander_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() == "true"
COOKIE_DOMAIN = os.getenv("COOKIE_DOMAIN") or None  # e.g. ".wander.app" when the API is on a subdomain
# Posting, commenting and messaging need a confirmed email (stops throwaway spam accounts).
REQUIRE_VERIFIED_FOR_SOCIAL = os.getenv("REQUIRE_VERIFIED_FOR_SOCIAL", "true").lower() == "true"

# Error monitoring (optional): a Sentry project DSN. Nothing personal is sent (see services/monitoring).
SENTRY_DSN = os.getenv("SENTRY_DSN") or None
SENTRY_TRACES_RATE = float(os.getenv("SENTRY_TRACES_RATE", "0.05"))
APP_ENV = os.getenv("APP_ENV", "development")
