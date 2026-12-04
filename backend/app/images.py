"""Streamed upload validation and re-encoding (spec 8.1, R16).

Framework-free: takes an iterable of byte chunks so it can be tested without a web server.
The client filename, extension and Content-Type are never used.
"""
from __future__ import annotations

import io
import warnings
from dataclasses import dataclass
from typing import Iterable, Optional

from PIL import Image, ImageFile, ImageOps

from . import config

MAX_SIDE = 1568
CHUNK = 1024 * 1024
ALLOWED = {"PNG", "JPEG", "WEBP"}
ImageFile.LOAD_TRUNCATED_IMAGES = False


class ImageError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class ProcessedImage:
    png_bytes: bytes
    width: int
    height: int


def _looks_like_image(head: bytes) -> bool:
    return (head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff")
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))


def read_limited(chunks: Iterable[bytes], content_length: Optional[int] = None,
                 limit_mb: Optional[int] = None) -> bytes:
    mb = config.settings().max_upload_mb if limit_mb is None else limit_mb
    limit = mb * 1024 * 1024
    too_big = f"File too large (max {mb} MB)"
    if content_length is not None and content_length > limit:
        raise ImageError(413, too_big)
    buf = bytearray()
    for chunk in chunks:
        buf.extend(chunk)
        if len(buf) > limit:
            raise ImageError(413, too_big)   # stop reading immediately
    return bytes(buf)


def process_bytes(data: bytes) -> ProcessedImage:
    if not data:
        raise ImageError(415, "Empty upload; please choose an image file")
    Image.MAX_IMAGE_PIXELS = config.settings().max_image_pixels
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            img: Image.Image = Image.open(io.BytesIO(data))
        except (Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise ImageError(413, "Image dimensions too large")
        except Exception:
            if _looks_like_image(data[:16]):
                raise ImageError(422, "The image is corrupt or unreadable; please upload it again")
            raise ImageError(415, "Not a supported image (use PNG, JPEG or WEBP)")
        if img.format not in ALLOWED:
            raise ImageError(415, "Not a supported image (use PNG, JPEG or WEBP)")
        try:
            img.verify()
            img = Image.open(io.BytesIO(data))
            img.load()
        except (Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise ImageError(413, "Image dimensions too large")
        except Exception:
            raise ImageError(422, "The image is truncated or invalid; please upload it again")
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGB")
        if max(img.size) > MAX_SIDE:
            scale = MAX_SIDE / max(img.size)
            img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                             Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="PNG")   # re-encode strips EXIF
        return ProcessedImage(out.getvalue(), img.width, img.height)


def process_upload(chunks: Iterable[bytes], content_length: Optional[int] = None) -> ProcessedImage:
    return process_bytes(read_limited(chunks, content_length))
