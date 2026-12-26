"""Optional Redis connection. Unset REDIS_URL = everything stays in this server's memory (fine for one
server and for tests); set it (e.g. a free Upstash database) and limits, plan progress and live chat
are shared by every server."""
import logging
from typing import Optional

from app import config

log = logging.getLogger(__name__)
_client = None
_tried = False


def redis():
    """The Redis client, or None when REDIS_URL isn't set."""
    global _client, _tried
    if _client is not None or _tried:
        return _client
    _tried = True
    if not config.REDIS_URL:
        return None
    import redis as redis_lib
    _client = redis_lib.Redis.from_url(config.REDIS_URL, decode_responses=True, socket_timeout=3, health_check_interval=30)
    return _client


def reset_for_tests(client=None) -> None:
    global _client, _tried
    _client, _tried = client, client is not None
