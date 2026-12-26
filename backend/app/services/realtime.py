"""Live delivery of chat and notification events (new message, typing, seen, unsent...) over WebSockets.

Each server keeps the sockets of the browsers connected to it. `publish` is thread-safe (routes run on
worker threads) and hands sends to the event loop that owns the sockets.

Several servers: with REDIS_URL set, `publish` goes through a Redis channel and every server delivers it
to its own sockets, so someone connected to server B still gets a message sent through server A. Who's
online lives in Redis too (refreshed by the browser's pings). Without Redis everything stays in this
process. Clients fall back to polling if their socket drops, so a missed push only delays a few seconds.
"""
import asyncio
import json
import logging
import threading
from typing import Dict, Iterable, Set

from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder

log = logging.getLogger(__name__)
CHANNEL = "wander:events"
PRESENCE_TTL = 90  # seconds; the browser pings every 25


def _redis():
    from app.services import shared_state
    return shared_state.redis()


class Hub:
    def __init__(self) -> None:
        self._sockets: Dict[str, Set[WebSocket]] = {}
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop = None  # set when the first socket connects
        self._listener: threading.Thread = None

    # ---- this server's sockets
    def add(self, user_id, ws: WebSocket) -> None:
        self._loop = asyncio.get_running_loop()
        with self._lock:
            self._sockets.setdefault(str(user_id), set()).add(ws)
        self.touch(user_id)
        self._listen()

    def remove(self, user_id, ws: WebSocket) -> None:
        uid = str(user_id)
        with self._lock:
            socks = self._sockets.get(uid)
            if socks:
                socks.discard(ws)
                if not socks:
                    del self._sockets[uid]
            still_here = uid in self._sockets
        r = _redis()
        if r is not None and not still_here:
            try:
                r.srem("online:" + uid, self._server_id())
            except Exception:
                pass

    def touch(self, user_id) -> None:
        """Mark this person online (on this server) for the next PRESENCE_TTL seconds."""
        r = _redis()
        if r is None:
            return
        try:
            key = "online:" + str(user_id)
            r.sadd(key, self._server_id())
            r.expire(key, PRESENCE_TTL)
        except Exception as e:
            log.warning("presence update failed: %s", e.__class__.__name__)

    def online(self, user_id) -> bool:
        uid = str(user_id)
        with self._lock:
            if self._sockets.get(uid):
                return True
        r = _redis()
        if r is not None:
            try:
                return bool(r.exists("online:" + uid))
            except Exception:
                return False
        return False

    @staticmethod
    def _server_id() -> str:
        import os
        import socket as _s
        return "{}:{}".format(_s.gethostname(), os.getpid())

    # ---- delivery
    async def _send(self, ws: WebSocket, user_id: str, payload: dict) -> None:
        try:
            await ws.send_json(payload)
        except Exception:  # the browser went away; forget the socket
            self.remove(user_id, ws)

    def _deliver_local(self, user_ids: Iterable, payload: dict) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        with self._lock:
            targets = [(uid, ws) for uid in {str(u) for u in user_ids} for ws in self._sockets.get(uid, ())]
        for uid, ws in targets:
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is loop:
                loop.create_task(self._send(ws, uid, payload))
            else:
                asyncio.run_coroutine_threadsafe(self._send(ws, uid, payload), loop)

    def publish(self, user_ids: Iterable, event: dict) -> None:
        """Send `event` to every open socket of these users, on every server. Safe from any thread."""
        users = [str(u) for u in user_ids]
        if not users:
            return
        payload = jsonable_encoder(event)
        r = _redis()
        if r is not None:
            try:
                r.publish(CHANNEL, json.dumps({"users": users, "event": payload}))
                return
            except Exception as e:  # Redis down: at least reach the people on this server
                log.warning("event publish failed, delivering locally: %s", e.__class__.__name__)
        self._deliver_local(users, payload)

    def _listen(self) -> None:
        """One background thread per server forwards events from the shared channel to local sockets."""
        if self._listener is not None or _redis() is None:
            return

        def run():
            import time
            while True:
                try:
                    pubsub = _redis().pubsub(ignore_subscribe_messages=True)
                    pubsub.subscribe(CHANNEL)
                    for msg in pubsub.listen():
                        try:
                            data = json.loads(msg["data"])
                            self._deliver_local(data["users"], data["event"])
                        except (ValueError, KeyError, TypeError):
                            continue
                except Exception as e:
                    log.warning("event channel dropped (%s); reconnecting", e.__class__.__name__)
                    time.sleep(2)

        self._listener = threading.Thread(target=run, name="realtime-events", daemon=True)
        self._listener.start()


hub = Hub()
