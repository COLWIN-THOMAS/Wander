"""Turning an upload into safe, web-ready media.

Photos
- Opened and fully decoded with Pillow, so a file that only *claims* to be an image is rejected.
- Rotated upright from the camera's orientation tag, then re-encoded. Re-encoding drops every bit of
  metadata (EXIF), including the GPS position phones embed - often someone's home.
- Saved twice as WebP (about 30% smaller than JPEG): 1440 px for viewing, 640 px for grids.

Videos
- Length-checked (MAX_VIDEO_SECONDS), then converted with ffmpeg to H.264/AAC MP4 (plays everywhere),
  at most 1280 px on the long side, metadata stripped (-map_metadata -1, which removes location too),
  "fast start" so playback begins before the file has fully downloaded. A poster frame is saved too.
"""
import io
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Optional

import imageio_ffmpeg
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_VIDEO_BYTES = 150 * 1024 * 1024
MAX_VIDEO_SECONDS = 90
FULL_PX = 1440
THUMB_PX = 640
IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "MPO"}
VIDEO_TYPES = {"video/mp4", "video/quicktime", "video/webm", "video/x-m4v"}

# a decompression bomb (a tiny file that expands to billions of pixels) is refused before decoding
Image.MAX_IMAGE_PIXELS = 60_000_000


class MediaError(ValueError):
    """The upload can't be used; the message is safe to show to the traveller."""


@dataclass
class ProcessedImage:
    full: bytes
    thumb: bytes
    width: int
    height: int


@dataclass
class ProcessedVideo:
    path: str  # the converted MP4 on disk (caller moves it to storage)
    poster: bytes  # WebP
    width: int
    height: int
    duration: float


def _webp(im: Image.Image, px: int, quality: int) -> bytes:
    im = im.copy()
    im.thumbnail((px, px), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, "WEBP", quality=quality, method=5)  # no exif= argument: nothing carried over
    return out.getvalue()


def process_image(data: bytes) -> ProcessedImage:
    if len(data) > MAX_IMAGE_BYTES:
        raise MediaError("That photo is over 20 MB. Please choose a smaller one.")
    try:
        im = Image.open(io.BytesIO(data))
        if im.format not in IMAGE_FORMATS:
            raise MediaError("Photos can be JPEG, PNG, WebP or GIF.")
        im.load()  # full decode: catches truncated or fake files
    except Image.DecompressionBombError:
        raise MediaError("That photo is too large to process.")
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise MediaError("That file isn't a photo we can read.")
    im = ImageOps.exif_transpose(im)  # upright, as the camera saw it
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
    full = _webp(im, FULL_PX, 82)
    w, h = im.size
    scale = min(1.0, FULL_PX / max(w, h))
    return ProcessedImage(full=full, thumb=_webp(im, THUMB_PX, 76), width=round(w * scale), height=round(h * scale))


_FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def _probe(path: str) -> tuple:
    """(duration seconds, width, height) by asking ffmpeg to read the header."""
    r = subprocess.run([_FFMPEG, "-hide_banner", "-i", path], capture_output=True, text=True, timeout=60)
    err = r.stderr
    d = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", err)
    s = re.search(r"Video: .*?, (\d{2,5})x(\d{2,5})", err)
    if not d or not s:
        raise MediaError("That file isn't a video we can read.")
    secs = int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3))
    rot = re.search(r"rotate\s*:\s*(-?\d+)|rotation of (-?\d+)", err)
    w, h = int(s.group(1)), int(s.group(2))
    if rot and abs(int(next(g for g in rot.groups() if g))) % 180 == 90:
        w, h = h, w  # phone portrait videos are stored sideways with a rotation flag
    return secs, w, h


def process_video(src_path: str, size_bytes: int, content_type: Optional[str]) -> ProcessedVideo:
    if size_bytes > MAX_VIDEO_BYTES:
        raise MediaError("That video is over 150 MB. Please trim it or choose a shorter one.")
    if content_type and content_type not in VIDEO_TYPES:
        raise MediaError("Videos can be MP4, MOV or WebM.")
    duration, w, h = _probe(src_path)
    if duration > MAX_VIDEO_SECONDS + 0.5:
        raise MediaError("Videos can be up to {} seconds long.".format(MAX_VIDEO_SECONDS))
    scale = min(1.0, 1280 / max(w, h))
    tw, th = int(w * scale) // 2 * 2, int(h * scale) // 2 * 2  # H.264 needs even sizes
    fd, out = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    cmd = [_FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", src_path,
           "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
           "-vf", "scale={}:{}".format(tw, th), "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not os.path.getsize(out):
        os.unlink(out)
        raise MediaError("We couldn't process that video. Please try a different file.")
    poster = subprocess.run([_FFMPEG, "-hide_banner", "-loglevel", "error", "-ss", str(min(0.5, duration / 2)), "-i", out,
                             "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, timeout=60).stdout
    try:
        poster_webp = _webp(Image.open(io.BytesIO(poster)).convert("RGB"), THUMB_PX, 76)
    except Exception:
        os.unlink(out)
        raise MediaError("We couldn't read a frame from that video.")
    return ProcessedVideo(path=out, poster=poster_webp, width=tw, height=th, duration=round(duration, 2))
