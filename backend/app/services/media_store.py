"""Where uploaded photos and videos live.

Everything above this layer only knows storage *keys* ("u/<user>/<random>.webp"), never paths or URLs,
so moving from the local disk (development) to a cloud bucket (MEDIA_BACKEND=s3: Cloudflare R2, AWS S3,
Backblaze...) is only configuration - no changes to posts, profiles or the database.
Keys contain a random 128-bit part, so files can't be guessed or listed.
"""
import os
import shutil
import uuid
from pathlib import Path
from typing import Protocol

from app import config


class MediaStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def put_file(self, key: str, path: str, content_type: str) -> None: ...
    def url(self, key: str) -> str: ...
    def delete(self, key: str) -> None: ...


class LocalMediaStore:
    """Files on this server's disk, served by the API at /media/<key>. For development and single-server setups."""

    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:  # never write outside the media folder, whatever the key
            raise ValueError("bad media key")
        return p

    def put(self, key: str, data: bytes, content_type: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, p)  # atomic: a reader never sees half a file

    def put_file(self, key: str, path: str, content_type: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(path, p)  # moves (or copies across disks) the processed file into place

    def url(self, key: str) -> str:
        return "/media/" + key

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink()
        except FileNotFoundError:
            pass


class S3MediaStore:
    """Any S3-compatible bucket: Cloudflare R2 (free tier, no download fees), AWS S3, Backblaze B2...
    Files are served straight from the bucket's public address (MEDIA_PUBLIC_BASE_URL, e.g. an R2 custom
    domain), so photos and videos never pass through - or slow down - the API server."""

    def __init__(self, bucket: str, public_base: str, endpoint_url=None, region=None, key_id=None, secret=None):
        import boto3
        from botocore.config import Config
        self.bucket = bucket
        self.public_base = public_base.rstrip("/")
        self.client = boto3.client(
            "s3", endpoint_url=endpoint_url or None, region_name=region or "auto",
            aws_access_key_id=key_id, aws_secret_access_key=secret,
            config=Config(retries={"max_attempts": 3, "mode": "standard"}, connect_timeout=5, read_timeout=60),
        )

    @staticmethod
    def _check(key: str) -> str:
        if not key or key.startswith("/") or ".." in key.split("/"):
            raise ValueError("bad media key")
        return key

    def put(self, key: str, data: bytes, content_type: str) -> None:
        # keys are random and never reused, so browsers and CDNs may cache them forever
        self.client.put_object(Bucket=self.bucket, Key=self._check(key), Body=data, ContentType=content_type,
                               CacheControl="public, max-age=31536000, immutable")

    def put_file(self, key: str, path: str, content_type: str) -> None:
        self.client.upload_file(path, self.bucket, self._check(key), ExtraArgs={
            "ContentType": content_type, "CacheControl": "public, max-age=31536000, immutable"})
        try:
            os.remove(path)
        except OSError:
            pass

    def url(self, key: str) -> str:
        return "{}/{}".format(self.public_base, key)

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._check(key))


_store = None


def get_store() -> MediaStore:
    global _store
    if _store is None:
        if config.MEDIA_BACKEND == "s3":
            missing = [n for n, v in (("S3_BUCKET", config.S3_BUCKET), ("MEDIA_PUBLIC_BASE_URL", config.MEDIA_PUBLIC_BASE_URL)) if not v]
            if missing:
                raise RuntimeError("MEDIA_BACKEND=s3 needs " + ", ".join(missing))
            _store = S3MediaStore(config.S3_BUCKET, config.MEDIA_PUBLIC_BASE_URL, config.S3_ENDPOINT_URL,
                                  config.S3_REGION, config.S3_ACCESS_KEY_ID, config.S3_SECRET_ACCESS_KEY)
        elif config.MEDIA_BACKEND == "local":
            _store = LocalMediaStore(config.MEDIA_ROOT)
        else:
            raise RuntimeError("MEDIA_BACKEND must be 'local' or 's3', not {!r}".format(config.MEDIA_BACKEND))
    return _store


def reset_store() -> None:
    global _store
    _store = None


def new_key(owner_id, ext: str) -> str:
    return "u/{}/{}.{}".format(owner_id, uuid.uuid4().hex, ext.lstrip("."))


def url_for(key):
    return get_store().url(key) if key else None
