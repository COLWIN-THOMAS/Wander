"""First-party product analytics: `track()` records an event in our own database (no cookies, no third
parties), and `metrics()` turns them into the numbers that matter - the sign-up -> plan -> return funnel,
popular destinations and budgets, plan failures, and what the AI costs per plan.

Events never hold an email, a message or a caption - only what's needed to count."""
import datetime
import logging
import uuid
from collections import Counter
from typing import Optional

from sqlalchemy import Date, cast, func
from sqlalchemy.orm import Session

from app.models.event import Event
from app.models.usage import AiUsage
from app.models.user import User

log = logging.getLogger(__name__)

# what a browser may report itself (everything else is recorded by the server where it happens)
CLIENT_EVENTS = {"booking_clicked", "ride_clicked", "trains_clicked", "whatsapp_shared", "trip_pass_saved", "story_viewed"}


def track(db: Session, user_id, name: str, **props) -> None:
    """Record an event in the current transaction. Never breaks the feature it measures."""
    try:
        clean = {k: (v if isinstance(v, (int, float, bool)) or v is None else str(v)[:80]) for k, v in props.items()}
        db.add(Event(id=uuid.uuid4(), user_id=user_id, name=name[:40], props=clean or None))
    except Exception as e:  # pragma: no cover - defensive
        log.warning("event not recorded: %s", e)


def _since(days: int) -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)


def metrics(db: Session, days: int = 30) -> dict:
    since = _since(days)
    count = lambda name: db.query(func.count(Event.id)).filter(Event.name == name, Event.created_at > since).scalar() or 0  # noqa: E731

    def users_with(name: str) -> set:
        return {r[0] for r in db.query(Event.user_id).filter(Event.name == name, Event.created_at > since, Event.user_id.isnot(None)).distinct()}

    signed_up = users_with("signed_up")
    planned = users_with("plan_created")
    came_back = {u for u, d in db.query(Event.user_id, func.count(func.distinct(cast(Event.created_at, Date))))
                 .filter(Event.created_at > since, Event.user_id.isnot(None)).group_by(Event.user_id) if d >= 2}

    plans = db.query(Event.props).filter(Event.name == "plan_created", Event.created_at > since).all()
    destinations = Counter((p[0] or {}).get("destination", "?").strip().title() for p in plans)
    styles = Counter((p[0] or {}).get("style", "?") for p in plans)
    secs = [float((p[0] or {}).get("secs") or 0) for p in plans if (p[0] or {}).get("secs")]
    failed = db.query(Event.props).filter(Event.name == "plan_failed", Event.created_at > since).all()
    fail_reasons = Counter((p[0] or {}).get("reason", "other") for p in failed)

    ai_total = float(db.query(func.coalesce(func.sum(AiUsage.cost_usd), 0)).filter(AiUsage.created_at > since).scalar() or 0)
    ai_plans = float(db.query(func.coalesce(func.sum(AiUsage.cost_usd), 0)).filter(AiUsage.created_at > since, AiUsage.kind == "plan").scalar() or 0)
    by_kind = {k or "other": round(float(v), 4) for k, v in db.query(AiUsage.kind, func.sum(AiUsage.cost_usd))
               .filter(AiUsage.created_at > since).group_by(AiUsage.kind)}

    day = cast(Event.created_at, Date)
    active = [{"day": d.isoformat(), "users": n} for d, n in db.query(day, func.count(func.distinct(Event.user_id)))
              .filter(Event.created_at > _since(14), Event.user_id.isnot(None)).group_by(day).order_by(day)]
    price_reports = [p[0] for p in db.query(Event.props).filter(Event.name == "price_reported", Event.created_at > since)
                     .order_by(Event.created_at.desc()).limit(20)]
    return {
        "days": days,
        "funnel": {"signed_up": len(signed_up), "made_a_plan": len(planned & signed_up) if signed_up else len(planned),
                   "came_back": len(came_back & (planned or came_back))},
        "plans": {"created": len(plans), "failed": len(failed), "failure_rate": round(len(failed) / max(len(plans) + len(failed), 1), 3),
                  "failure_reasons": dict(fail_reasons), "median_seconds": sorted(secs)[len(secs) // 2] if secs else None},
        "top_destinations": destinations.most_common(10),
        "budget_styles": dict(styles),
        "ai": {"spend_usd": round(ai_total, 4), "per_plan_usd": round(ai_plans / len(plans), 4) if plans else None, "by_kind": by_kind},
        "engagement": {k: count(k) for k in ("trip_opened", "stop_swapped", "stop_added", "stay_chosen", "post_created",
                                             "message_sent", "buddy_search", "booking_clicked", "share_created")},
        "daily_active": active,
        "price_reports": price_reports,
        "accounts_total": db.query(func.count(User.id)).scalar(),
    }
