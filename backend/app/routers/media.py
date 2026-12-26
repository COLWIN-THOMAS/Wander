"""Serves uploaded photos and videos when they're stored on this server (MEDIA_BACKEND=local).

Every file name is random and never reused (a changed avatar gets a new name), so browsers and CDNs
may cache each file for a year - repeat views cost nothing and load instantly. Videos support range
requests (FileResponse), so playback can start and seek before the whole file arrives.
"""
import mimetypes

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app import config
from app.services.media_store import LocalMediaStore, get_store

router = APIRouter(tags=["media"])
TYPES = {".webp": "image/webp", ".mp4": "video/mp4", ".jpg": "image/jpeg", ".png": "image/png"}


@router.get("/media/{key:path}")
def media(key: str):
    store = get_store()
    if config.MEDIA_BACKEND != "local" or not isinstance(store, LocalMediaStore):
        raise HTTPException(status_code=404)
    try:
        path = store._path(key)
    except ValueError:
        raise HTTPException(status_code=404)
    if not path.is_file() or path.suffix not in TYPES:
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type=TYPES.get(path.suffix) or mimetypes.guess_type(path.name)[0],
                        headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})
