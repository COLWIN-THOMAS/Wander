"""Social rules in one place: who can see what, follows, posts, the feed, likes, comments, search,
blocks and reports. Routers stay thin; every visibility decision goes through `relationship()` /
`can_view_posts()` so the rules can't drift between screens.

Visibility
- A block (either direction) hides two people from each other completely: profile, posts, comments,
  search results and follows. To the blocked person it looks like the profile doesn't exist (404).
- Posts of a private profile: the owner and accepted followers only.
- Only "ready" posts are shown to others (videos are processed in the background first).

Lists use keyset pagination on (created_at, id) so pages stay correct while new posts arrive.
"""
import base64
import datetime
import logging
import os
import re
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Iterable, List, Optional, Tuple

from fastapi import HTTPException, UploadFile
from sqlalchemy import and_, func, or_, select, tuple_
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.social import Block, Comment, Follow, Post, PostLike, PostMedia, Profile, Report
from app.models.trip import Trip
from app.services import media_processing as mp
from app.services.media_store import get_store, new_key, url_for

log = logging.getLogger(__name__)

USERNAME_RE = re.compile(r"^(?!.*\.\.)(?!\.)[a-z0-9._]{3,30}(?<!\.)$")
RESERVED = {
    "admin", "administrator", "wander", "ava", "support", "help", "explore", "feed", "settings", "login", "signup",
    "logout", "home", "plan", "trip", "trips", "api", "media", "about", "privacy", "terms", "official", "staff", "moderator",
    "me", "you", "null", "undefined", "root", "system", "security", "contact", "team", "new", "edit", "p", "u", "t",
}
TRAVEL_STYLES = {"backpacker", "foodie", "culture", "history", "adventure", "nature", "beaches", "mountains",
                 "spiritual", "luxury", "budget", "photography", "nightlife", "slow travel", "road trips", "solo"}
MAX_MEDIA_PER_POST = 10
MAX_CAPTION = 2200
REPORT_REASONS = {"spam", "harassment", "hate", "nudity", "violence", "scam", "impersonation", "self_harm", "other"}
LIMITS = {"posts_per_day": 25, "comments_per_hour": 120, "follows_per_day": 300, "reports_per_day": 50}

NOT_FOUND = HTTPException(status_code=404, detail="This profile isn't available.")


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


# ---------------------------------------------------------------------------------------------- profiles

def normalize_username(raw: str) -> str:
    return (raw or "").strip().lstrip("@").lower()


def username_problem(name: str) -> Optional[str]:
    if not USERNAME_RE.match(name):
        return "Usernames are 3-30 characters: letters, numbers, dots and underscores (no dot at the start or end, no '..')."
    if name in RESERVED:
        return "That username is reserved."
    return None


def clean_styles(styles: Optional[Iterable[str]]) -> Optional[List[str]]:
    if styles is None:
        return None
    out = []
    for s in styles:
        s = (s or "").strip().lower()
        if s in TRAVEL_STYLES and s not in out:
            out.append(s)
    return out[:6]


def my_profile(db: Session, user_id) -> Optional[Profile]:
    return db.get(Profile, user_id)


def require_profile(db: Session, user_id) -> Profile:
    p = my_profile(db, user_id)
    if p is None:
        raise HTTPException(status_code=409, detail="Create your traveller profile first.")
    return p


def require_poster(db: Session, user) -> Profile:
    """Posting, commenting and messaging: a profile and (unless turned off) a confirmed email address."""
    from app import config
    if config.REQUIRE_VERIFIED_FOR_SOCIAL and getattr(user, "email_verified_at", None) is None:
        raise HTTPException(status_code=403, detail="Confirm your email first - we sent you a link. You can send a new one from the banner.")
    return require_profile(db, user.id)


def by_username(db: Session, username: str) -> Optional[Profile]:
    """A traveller by @username - suspended accounts can't be found, followed or messaged."""
    from app.models.user import User
    return (db.query(Profile).join(User, User.id == Profile.user_id)
            .filter(Profile.username == normalize_username(username), User.banned_at.is_(None)).first())


def create_profile(db: Session, user, data: dict) -> Profile:
    if my_profile(db, user.id) is not None:
        raise HTTPException(status_code=409, detail="You already have a profile.")
    if not data.get("adult_confirmed"):
        raise HTTPException(status_code=422, detail="You need to be 18 or older to use the travel community.")
    name = normalize_username(data["username"])
    problem = username_problem(name)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    if by_username(db, name):
        raise HTTPException(status_code=409, detail="That username is taken.")
    p = Profile(
        user_id=user.id, username=name, display_name=data["display_name"].strip()[:50] or name,
        bio=(data.get("bio") or "").strip()[:300] or None, home_city=(data.get("home_city") or "").strip()[:80] or None,
        travel_styles=clean_styles(data.get("travel_styles")) or None, is_private=bool(data.get("is_private")),
        adult_confirmed_at=now(),
    )
    db.add(p)
    db.flush()
    return p


def update_profile(db: Session, profile: Profile, data: dict) -> Profile:
    if "username" in data and data["username"] is not None:
        name = normalize_username(data["username"])
        if name != profile.username:
            problem = username_problem(name)
            if problem:
                raise HTTPException(status_code=422, detail=problem)
            if by_username(db, name):
                raise HTTPException(status_code=409, detail="That username is taken.")
            profile.username = name
    if data.get("display_name") is not None:
        profile.display_name = data["display_name"].strip()[:50] or profile.username
    for field, limit in (("bio", 300), ("home_city", 80)):
        if field in data and data[field] is not None:
            setattr(profile, field, data[field].strip()[:limit] or None)
    if data.get("travel_styles") is not None:
        profile.travel_styles = clean_styles(data["travel_styles"]) or None
    if data.get("is_private") is not None:
        was_private, profile.is_private = profile.is_private, bool(data["is_private"])
        if was_private and not profile.is_private:  # going public: waiting requests become followers
            db.query(Follow).filter(Follow.followee_id == profile.user_id, Follow.status == "pending").update({"status": "accepted"})
    db.flush()
    return profile


def set_avatar(db: Session, profile: Profile, upload: UploadFile) -> Profile:
    data = upload.file.read(mp.MAX_IMAGE_BYTES + 1)
    img = mp.process_image(data)
    store = get_store()
    key = new_key(profile.user_id, "webp")
    store.put(key, img.thumb, "image/webp")  # 640px is plenty for an avatar
    old, profile.avatar_key = profile.avatar_key, key
    db.flush()
    if old:
        store.delete(old)
    return profile


# ---------------------------------------------------------------------------------------------- relationships

def relationship(db: Session, viewer, target) -> dict:
    """Everything about two people's relationship in ONE query: blocks either way, and follows both ways."""
    if viewer is None or target is None or viewer == target:
        return {"blocked": False, "i_blocked": False, "my_follow": None, "their_follow": None}
    row = db.execute(select(
        select(Block.blocker_id).where(Block.blocker_id == viewer, Block.blocked_id == target).exists().label("i_blocked"),
        select(Block.blocker_id).where(Block.blocker_id == target, Block.blocked_id == viewer).exists().label("they_blocked"),
        select(Follow.status).where(Follow.follower_id == viewer, Follow.followee_id == target).scalar_subquery().label("my_follow"),
        select(Follow.status).where(Follow.follower_id == target, Follow.followee_id == viewer).scalar_subquery().label("their_follow"),
    )).one()
    return {"blocked": row.i_blocked or row.they_blocked, "i_blocked": row.i_blocked, "my_follow": row.my_follow, "their_follow": row.their_follow}


def is_blocked_between(db: Session, a, b) -> bool:
    return relationship(db, a, b)["blocked"]


def follow_status(db: Session, follower, followee) -> Optional[str]:
    if follower is None:
        return None
    f = db.get(Follow, (follower, followee))
    return f.status if f else None


def _can_view(author: Profile, viewer_id, rel: dict) -> bool:
    if viewer_id == author.user_id:
        return True
    if rel["blocked"]:
        return False
    return not author.is_private or rel["my_follow"] == "accepted"


def can_view_posts(db: Session, viewer_id, author: Profile) -> bool:
    return _can_view(author, viewer_id, relationship(db, viewer_id, author.user_id))


def visible_profile(db: Session, viewer_id, username: str) -> Profile:
    p = by_username(db, username)
    if p is None or (viewer_id != p.user_id and is_blocked_between(db, viewer_id, p.user_id)):
        raise NOT_FOUND
    return p


def _blocked_ids(db: Session, viewer_id) -> set:
    rows = db.query(Block.blocker_id, Block.blocked_id).filter(or_(Block.blocker_id == viewer_id, Block.blocked_id == viewer_id)).all()
    return {b if a == viewer_id else a for a, b in rows}


def _counts(db: Session, user_id) -> Dict[str, int]:
    """Posts, followers and following in one query."""
    row = db.execute(select(
        select(func.count(Post.id)).where(Post.author_id == user_id, Post.status == "ready", Post.hidden_at.is_(None)).scalar_subquery().label("posts"),
        select(func.count()).select_from(Follow).where(Follow.followee_id == user_id, Follow.status == "accepted").scalar_subquery().label("followers"),
        select(func.count()).select_from(Follow).where(Follow.follower_id == user_id, Follow.status == "accepted").scalar_subquery().label("following"),
    )).one()
    return {"posts": row.posts, "followers": row.followers, "following": row.following}


def profile_card(p: Profile) -> dict:
    """The small version used in lists, posts and comments."""
    return {"username": p.username, "display_name": p.display_name, "avatar_url": url_for(p.avatar_key), "is_private": p.is_private}


def profile_view(db: Session, viewer_id, p: Profile) -> dict:
    me = viewer_id == p.user_id
    rel = relationship(db, viewer_id, p.user_id)
    return {
        **profile_card(p),
        "bio": p.bio, "home_city": p.home_city, "travel_styles": p.travel_styles or [],
        "counts": _counts(db, p.user_id),
        "is_me": me,
        "follow_status": None if me else rel["my_follow"],  # None | pending | accepted
        "follows_you": False if me else rel["their_follow"] == "accepted",
        "blocked_by_me": False if me else rel["i_blocked"],
        "can_view_posts": _can_view(p, viewer_id, rel),
    }


def _limit(db: Session, model, col, user_id, since: datetime.timedelta, cap: int, message: str):
    n = db.query(func.count()).select_from(model).filter(col == user_id, model.created_at > now() - since).scalar()
    if n >= cap:
        raise HTTPException(status_code=429, detail=message)


def follow(db: Session, me, target: Profile) -> str:
    if me == target.user_id:
        raise HTTPException(status_code=422, detail="You can't follow yourself.")
    if is_blocked_between(db, me, target.user_id):
        raise NOT_FOUND
    existing = db.get(Follow, (me, target.user_id))
    if existing:
        return existing.status
    _limit(db, Follow, Follow.follower_id, me, datetime.timedelta(days=1), LIMITS["follows_per_day"], "You've followed a lot of people today. Try again tomorrow.")
    f = Follow(follower_id=me, followee_id=target.user_id, status="pending" if target.is_private else "accepted")
    db.add(f)
    db.flush()
    from app.services import notifications
    notifications.notify(db, target.user_id, me, "follow_request" if f.status == "pending" else "follow")
    return f.status


def unfollow(db: Session, me, target: Profile) -> None:
    db.query(Follow).filter(Follow.follower_id == me, Follow.followee_id == target.user_id).delete()
    from app.services import notifications
    notifications.retract(db, target.user_id, me, "follow")
    notifications.retract(db, target.user_id, me, "follow_request")


def follow_requests(db: Session, me) -> List[dict]:
    rows = (db.query(Profile).join(Follow, Follow.follower_id == Profile.user_id)
            .filter(Follow.followee_id == me, Follow.status == "pending").order_by(Follow.created_at.desc()).limit(200).all())
    return [profile_card(p) for p in rows]


def answer_request(db: Session, me, requester: Profile, accept: bool) -> None:
    f = db.get(Follow, (requester.user_id, me))
    if f is None or f.status != "pending":
        raise HTTPException(status_code=404, detail="No such follow request.")
    from app.services import notifications
    notifications.retract(db, me, requester.user_id, "follow_request")  # answered: it leaves your list
    if accept:
        f.status = "accepted"
        notifications.notify(db, requester.user_id, me, "follow_accepted")
    else:
        db.delete(f)
    db.flush()


def remove_follower(db: Session, me, follower: Profile) -> None:
    db.query(Follow).filter(Follow.follower_id == follower.user_id, Follow.followee_id == me).delete()


def people(db: Session, viewer_id, p: Profile, which: str, limit: int = 200) -> List[dict]:
    """Followers / following of a profile (hidden on private profiles unless you can see their posts)."""
    if not can_view_posts(db, viewer_id, p):
        raise HTTPException(status_code=403, detail="This account is private.")
    if which == "followers":
        q = db.query(Profile).join(Follow, Follow.follower_id == Profile.user_id).filter(Follow.followee_id == p.user_id)
    else:
        q = db.query(Profile).join(Follow, Follow.followee_id == Profile.user_id).filter(Follow.follower_id == p.user_id)
    hidden = _blocked_ids(db, viewer_id)
    rows = q.filter(Follow.status == "accepted").order_by(Follow.created_at.desc()).limit(limit).all()
    return [profile_card(x) for x in rows if x.user_id not in hidden]


def block(db: Session, me, target: Profile) -> None:
    if me == target.user_id:
        raise HTTPException(status_code=422, detail="You can't block yourself.")
    if db.get(Block, (me, target.user_id)) is None:
        db.add(Block(blocker_id=me, blocked_id=target.user_id))
    # a block ends every follow between the two, both ways
    db.query(Follow).filter(or_(and_(Follow.follower_id == me, Follow.followee_id == target.user_id),
                                and_(Follow.follower_id == target.user_id, Follow.followee_id == me))).delete(synchronize_session=False)
    db.flush()


def unblock(db: Session, me, target: Profile) -> None:
    db.query(Block).filter(Block.blocker_id == me, Block.blocked_id == target.user_id).delete()


def blocked_list(db: Session, me) -> List[dict]:
    rows = db.query(Profile).join(Block, Block.blocked_id == Profile.user_id).filter(Block.blocker_id == me).all()
    return [profile_card(p) for p in rows]


def search(db: Session, viewer_id, q: str, limit: int = 20) -> List[dict]:
    q = (q or "").strip().lstrip("@").lower()
    if len(q) < 1:
        return []
    like = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    hidden = _blocked_ids(db, viewer_id)
    from app.models.user import User
    rows = (db.query(Profile).join(User, User.id == Profile.user_id).filter(User.banned_at.is_(None))
            .filter(or_(Profile.username.like(like, escape="\\"), func.lower(Profile.display_name).like(like, escape="\\"),
                        func.lower(Profile.display_name).like("% " + like, escape="\\")))
            .order_by((Profile.username == q).desc(), func.length(Profile.username)).limit(limit + len(hidden)).all())
    return [profile_card(p) for p in rows if p.user_id not in hidden][:limit]


# ---------------------------------------------------------------------------------------------- posts

def _cursor_encode(created_at: datetime.datetime, pid) -> str:
    return base64.urlsafe_b64encode("{}|{}".format(created_at.isoformat(), pid).encode()).decode()


def _cursor_decode(cursor: Optional[str]) -> Optional[Tuple[datetime.datetime, uuid.UUID]]:
    if not cursor:
        return None
    try:
        ts, pid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.datetime.fromisoformat(ts), uuid.UUID(pid)
    except Exception:
        raise HTTPException(status_code=422, detail="Bad cursor")


def _serialize(db: Session, viewer_id, posts: List[Post]) -> List[dict]:
    """Many posts in a fixed number of queries (no query per post)."""
    if not posts:
        return []
    ids = [p.id for p in posts]
    media: Dict[uuid.UUID, list] = {i: [] for i in ids}
    for m in db.query(PostMedia).filter(PostMedia.post_id.in_(ids)).order_by(PostMedia.position):
        media[m.post_id].append({
            "kind": m.kind, "url": url_for(m.key), "thumb_url": url_for(m.thumb_key), "width": m.width, "height": m.height,
            "duration": m.duration,
        })
    stats = {r.id: r for r in db.execute(select(
        Post.id,
        select(func.count()).select_from(PostLike).where(PostLike.post_id == Post.id).scalar_subquery().label("likes"),
        select(PostLike.user_id).where(PostLike.post_id == Post.id, PostLike.user_id == viewer_id).exists().label("mine"),
        select(func.count()).select_from(Comment).where(Comment.post_id == Post.id).scalar_subquery().label("comments"),
    ).where(Post.id.in_(ids)))}
    authors = {p.user_id: p for p in db.query(Profile).filter(Profile.user_id.in_({p.author_id for p in posts}))}
    trip_ids = {p.trip_id for p in posts if p.trip_id}
    trips = {t.id: t for t in db.query(Trip).filter(Trip.id.in_(trip_ids))} if trip_ids else {}
    out = []
    for p in posts:
        t = trips.get(p.trip_id)
        out.append({
            "id": p.id, "author": profile_card(authors[p.author_id]), "caption": p.caption, "place": p.place,
            "trip": {"destination": t.destination, "days": t.days_count, "share_token": t.share_token} if t else None,
            "media": media[p.id], "like_count": stats[p.id].likes, "liked_by_me": bool(stats[p.id].mine),
            "comment_count": stats[p.id].comments, "created_at": p.created_at, "status": p.status,
            "hidden": p.hidden_at is not None,  # only its author still sees a post a moderator took down
            "is_mine": p.author_id == viewer_id,
        })
    return out


def _page(db: Session, viewer_id, q, cursor: Optional[str], limit: int) -> dict:
    c = _cursor_decode(cursor)
    if c:
        q = q.filter(tuple_(Post.created_at, Post.id) < tuple_(c[0], c[1]))
    rows = q.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit + 1).all()
    more = len(rows) > limit
    rows = rows[:limit]
    return {"posts": _serialize(db, viewer_id, rows), "next_cursor": _cursor_encode(rows[-1].created_at, rows[-1].id) if more else None}


def profile_posts(db: Session, viewer_id, p: Profile, cursor: Optional[str], limit: int = 24) -> dict:
    if not can_view_posts(db, viewer_id, p):
        raise HTTPException(status_code=403, detail="This account is private. Follow to see their posts.")
    q = db.query(Post).filter(Post.author_id == p.user_id)
    if viewer_id != p.user_id:
        q = q.filter(Post.status == "ready", Post.hidden_at.is_(None))
    return _page(db, viewer_id, q, cursor, limit)


def feed(db: Session, viewer_id, cursor: Optional[str], limit: int = 12) -> dict:
    following = select(Follow.followee_id).where(Follow.follower_id == viewer_id, Follow.status == "accepted")
    q = db.query(Post).filter(or_(Post.author_id == viewer_id,
                                  and_(Post.author_id.in_(following), Post.status == "ready", Post.hidden_at.is_(None))))
    hidden = _blocked_ids(db, viewer_id)
    if hidden:
        q = q.filter(Post.author_id.notin_(hidden))
    return _page(db, viewer_id, q, cursor, limit)


def explore(db: Session, viewer_id, cursor: Optional[str], limit: int = 24) -> dict:
    public = select(Profile.user_id).where(Profile.is_private.is_(False))
    q = db.query(Post).filter(Post.status == "ready", Post.hidden_at.is_(None), Post.author_id.in_(public))
    hidden = _blocked_ids(db, viewer_id)
    if hidden:
        q = q.filter(Post.author_id.notin_(hidden))
    return _page(db, viewer_id, q, cursor, limit)


def visible_post(db: Session, viewer_id, post_id) -> Post:
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="This post isn't available.")
    author = db.get(Profile, post.author_id)
    if author is None or not can_view_posts(db, viewer_id, author) or (
            post.author_id != viewer_id and (post.status != "ready" or post.hidden_at is not None)):
        raise HTTPException(status_code=404, detail="This post isn't available.")
    return post


def get_post(db: Session, viewer_id, post_id) -> dict:
    return _serialize(db, viewer_id, [visible_post(db, viewer_id, post_id)])[0]


# --- creating posts

_video_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="video")


def run_in_background(fn, *args) -> None:
    """Videos are converted off the request thread. Tests replace this to run inline."""
    _video_pool.submit(fn, *args)


def _kind(upload: UploadFile) -> str:
    ct = (upload.content_type or "").lower()
    if ct.startswith("image/"):
        return "image"
    if ct.startswith("video/"):
        return "video"
    raise mp.MediaError("Only photos and videos can be posted.")


def create_post(db: Session, me: Profile, files: List[UploadFile], caption: Optional[str], place: Optional[str], trip_id: Optional[uuid.UUID]) -> dict:
    if not files:
        raise HTTPException(status_code=422, detail="Add at least one photo or video.")
    if len(files) > MAX_MEDIA_PER_POST:
        raise HTTPException(status_code=422, detail="A post can have up to {} photos or videos.".format(MAX_MEDIA_PER_POST))
    _limit(db, Post, Post.author_id, me.user_id, datetime.timedelta(days=1), LIMITS["posts_per_day"], "You've posted a lot today. Try again tomorrow.")
    if trip_id is not None:
        t = db.get(Trip, trip_id)
        if t is None or t.user_id != me.user_id:
            raise HTTPException(status_code=404, detail="That trip isn't yours.")
    store = get_store()
    saved_keys: List[str] = []
    videos: List[Tuple[uuid.UUID, str, int, Optional[str]]] = []
    post = Post(id=uuid.uuid4(), author_id=me.user_id, caption=(caption or "").strip()[:MAX_CAPTION] or None,
                place=(place or "").strip()[:120] or None, trip_id=trip_id, status="ready")
    db.add(post)
    try:
        for i, f in enumerate(files):
            kind = _kind(f)
            m = PostMedia(id=uuid.uuid4(), post_id=post.id, position=i, kind=kind)
            if kind == "image":
                img = mp.process_image(f.file.read(mp.MAX_IMAGE_BYTES + 1))
                m.key, m.thumb_key = new_key(me.user_id, "webp"), new_key(me.user_id, "webp")
                store.put(m.key, img.full, "image/webp")
                store.put(m.thumb_key, img.thumb, "image/webp")
                saved_keys += [m.key, m.thumb_key]
                m.width, m.height = img.width, img.height
            else:
                # keep the original on disk; it's converted in the background and the post goes live after
                fd, tmp = tempfile.mkstemp(suffix=os.path.splitext(f.filename or "")[1] or ".mp4")
                size = 0
                with os.fdopen(fd, "wb") as out:
                    while chunk := f.file.read(1024 * 1024):
                        size += len(chunk)
                        if size > mp.MAX_VIDEO_BYTES:
                            break
                        out.write(chunk)
                videos.append((m.id, tmp, size, f.content_type))
                post.status = "processing"
            db.add(m)
        db.flush()
    except mp.MediaError as e:
        db.rollback()  # nothing of a rejected post survives: no row, no files
        for k in saved_keys:
            store.delete(k)
        for _, tmp, _, _ in videos:
            os.unlink(tmp)
        raise HTTPException(status_code=422, detail=str(e))
    db.commit()
    for mid, tmp, size, ct in videos:
        run_in_background(_process_video, post.id, mid, me.user_id, tmp, size, ct)
    return get_post(db, me.user_id, post.id)


_post_locks: Dict[uuid.UUID, threading.Lock] = {}


def worker_session() -> Tuple[Session, bool]:
    """(session, whether the worker owns it). The background worker uses its own database session;
    tests swap this to share theirs, since their data lives in a transaction no other session can see."""
    return SessionLocal(), True


def _process_video(post_id, media_id, owner_id, tmp: str, size: int, content_type: Optional[str]) -> None:
    db, owned = worker_session()
    try:
        try:
            v = mp.process_video(tmp, size, content_type)
        except mp.MediaError as e:
            log.info("video rejected for post %s: %s", post_id, e)
            db.query(Post).filter(Post.id == post_id).update({"status": "failed"})
            db.commit()
            return
        store = get_store()
        key, thumb = new_key(owner_id, "mp4"), new_key(owner_id, "webp")
        store.put_file(key, v.path, "video/mp4")
        store.put(thumb, v.poster, "image/webp")
        db.query(PostMedia).filter(PostMedia.id == media_id).update(
            {"key": key, "thumb_key": thumb, "width": v.width, "height": v.height, "duration": v.duration})
        db.commit()
        # the post goes live when its last video is done (several videos may finish in any order)
        lock = _post_locks.setdefault(post_id, threading.Lock())
        with lock:
            pending = db.query(func.count(PostMedia.id)).filter(PostMedia.post_id == post_id, PostMedia.kind == "video",
                                                                PostMedia.key.is_(None)).scalar()
            if pending == 0:
                db.query(Post).filter(Post.id == post_id, Post.status == "processing").update({"status": "ready"})
                db.commit()
                _post_locks.pop(post_id, None)
    except Exception:
        log.exception("video processing failed for post %s", post_id)
        db.rollback()
        db.query(Post).filter(Post.id == post_id).update({"status": "failed"})
        db.commit()
    finally:
        if owned:
            db.close()
        if os.path.exists(tmp):
            os.unlink(tmp)


def delete_post(db: Session, me, post_id) -> None:
    post = db.get(Post, post_id)
    if post is None or post.author_id != me:
        raise HTTPException(status_code=404, detail="This post isn't available.")
    keys = [k for m in db.query(PostMedia).filter(PostMedia.post_id == post_id) for k in (m.key, m.thumb_key) if k]
    db.delete(post)
    db.commit()
    store = get_store()
    for k in keys:
        store.delete(k)


# --- likes and comments

def like(db: Session, me, post_id, on: bool) -> dict:
    from app.services import notifications
    post = visible_post(db, me, post_id)
    existing = db.get(PostLike, (post_id, me))
    if on and existing is None:
        db.add(PostLike(post_id=post_id, user_id=me))
        notifications.notify(db, post.author_id, me, "like", post_id=post_id)
    elif not on and existing is not None:
        db.delete(existing)
        notifications.retract(db, post.author_id, me, "like", post_id=post_id)
    db.flush()
    n = db.query(func.count()).select_from(PostLike).filter(PostLike.post_id == post_id).scalar()
    return {"liked_by_me": on, "like_count": n}


def comment_view(c: Comment, author: Profile, me, post_author) -> dict:
    return {"id": c.id, "author": profile_card(author), "body": c.body, "created_at": c.created_at,
            "can_delete": me in (c.author_id, post_author)}


def comments(db: Session, me, post_id, limit: int = 200) -> List[dict]:
    post = visible_post(db, me, post_id)
    hidden = _blocked_ids(db, me)
    rows = (db.query(Comment, Profile).join(Profile, Profile.user_id == Comment.author_id)
            .filter(Comment.post_id == post_id).order_by(Comment.created_at).limit(limit).all())
    return [comment_view(c, a, me, post.author_id) for c, a in rows if c.author_id not in hidden]


def add_comment(db: Session, me: Profile, post_id, body: str) -> dict:
    post = visible_post(db, me.user_id, post_id)
    body = (body or "").strip()
    if not body:
        raise HTTPException(status_code=422, detail="Write something first.")
    _limit(db, Comment, Comment.author_id, me.user_id, datetime.timedelta(hours=1), LIMITS["comments_per_hour"], "You're commenting very fast. Take a short break.")
    c = Comment(id=uuid.uuid4(), post_id=post_id, author_id=me.user_id, body=body[:1000])
    db.add(c)
    db.flush()
    db.refresh(c)
    from app.services import notifications
    notifications.notify(db, post.author_id, me.user_id, "comment", post_id=post_id, text=body[:120])
    return comment_view(c, me, me.user_id, post.author_id)


def delete_comment(db: Session, me, comment_id) -> None:
    c = db.get(Comment, comment_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Comment not found.")
    post = db.get(Post, c.post_id)
    if me not in (c.author_id, post.author_id if post else None):
        raise HTTPException(status_code=404, detail="Comment not found.")
    db.delete(c)
    db.flush()


# --- reports

def report(db: Session, me, target_type: str, target_id, reason: str, details: Optional[str]) -> None:
    if reason not in REPORT_REASONS:
        raise HTTPException(status_code=422, detail="Pick a reason.")
    _limit(db, Report, Report.reporter_id, me, datetime.timedelta(days=1), LIMITS["reports_per_day"], "You've sent a lot of reports today. Thank you - we'll review them.")
    db.add(Report(id=uuid.uuid4(), reporter_id=me, target_type=target_type, target_id=target_id, reason=reason,
                  details=(details or "").strip()[:1000] or None))
    db.flush()
