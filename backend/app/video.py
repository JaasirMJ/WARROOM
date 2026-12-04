"""Video scout input (added after the MVP spec; DECISIONS D-16).

A screen recording of an enemy base is sampled into frames; near-duplicate frames are
skipped (dHash), and the sharpest frame (variance of the Laplacian) is sent to the Scout.
Only ONE frame is analysed, so a video costs the same as one screenshot.
Advisory only: this reads a video file the user uploads; it never captures the game screen.
OpenCV is imported lazily so the rest of the app runs without it.
"""
from __future__ import annotations

import os
import tempfile
import time
from dataclasses import dataclass, field
from typing import Iterable, Optional

from . import config
from .images import ImageError, ProcessedImage, process_bytes


@dataclass
class FrameCandidate:
    t_s: float
    sharpness: float


@dataclass
class VideoResult:
    image: ProcessedImage
    frame_t_s: float
    duration_s: float
    frames_sampled: int
    frames_distinct: int
    sharpness: float
    candidates: list[FrameCandidate] = field(default_factory=list)


def _looks_like_video(head: bytes) -> bool:
    return (head[4:8] == b"ftyp"                       # mp4 / mov / m4v
            or head[:4] == b"\x1a\x45\xdf\xa3"         # webm / mkv
            or (head[:4] == b"RIFF" and head[8:12] == b"AVI "))


def _cv2():
    try:
        import cv2  # noqa: WPS433
        import numpy  # noqa: F401
    except ImportError:
        raise ImageError(503, "Video scouting needs opencv-python-headless; install backend/requirements.txt")
    return cv2


def dhash(gray, size: int = 8) -> int:
    cv2 = _cv2()
    small = cv2.resize(gray, (size + 1, size), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def sharpness(gray) -> float:
    cv2 = _cv2()
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _stream_to_temp(chunks: Iterable[bytes], content_length: Optional[int], limit_mb: int) -> str:
    """Write the upload straight to a temp file (never held whole in memory); stop past the size limit."""
    limit = limit_mb * 1024 * 1024
    if content_length is not None and content_length > limit:
        raise ImageError(413, f"File too large (max {limit_mb} MB)")
    fd, path = tempfile.mkstemp(suffix=".video")      # client filename is never used
    total, head = 0, b""
    try:
        with os.fdopen(fd, "wb") as fh:
            for chunk in chunks:
                total += len(chunk)
                if total > limit:
                    raise ImageError(413, f"File too large (max {limit_mb} MB)")
                if len(head) < 16:
                    head = (head + chunk)[:16]
                fh.write(chunk)
        if total == 0:
            raise ImageError(415, "Empty upload; please choose a video file")
        if not _looks_like_video(head):
            raise ImageError(415, "Not a supported video (use MP4, MOV, WEBM, MKV or AVI)")
        return path
    except BaseException:
        _unlink(path)
        raise


def _unlink(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def process_video(chunks: Iterable[bytes], content_length: Optional[int] = None) -> VideoResult:
    s = config.settings()
    cv2 = _cv2()
    path = _stream_to_temp(chunks, content_length, s.max_video_mb)
    deadline = time.monotonic() + s.video_decode_timeout_s
    try:
        cap = cv2.VideoCapture(path)
        try:
            if not cap.isOpened():
                raise ImageError(422, "The video could not be decoded; try another file")
            fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
            n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            if fps <= 0 or n <= 0:
                raise ImageError(422, "The video has no readable frames")
            if w * h > s.max_image_pixels:
                raise ImageError(413, "Video frame dimensions too large")
            duration = n / fps
            if duration > s.max_video_seconds:
                raise ImageError(413, f"Video too long ({duration:.0f}s; max {s.max_video_seconds}s). Trim it to the base scan.")
            step = max(1, int(round(fps * s.video_sample_every_s)))
            best = None          # (sharpness, t, frame)
            hashes: list[int] = []
            candidates: list[FrameCandidate] = []
            sampled = 0
            for idx in range(0, n, step):
                if sampled >= s.video_max_frames:
                    break
                if time.monotonic() > deadline:
                    raise ImageError(422, f"Decoding took longer than {s.video_decode_timeout_s:.0f}s; trim or re-encode the video")
                cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                sampled += 1
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                fh = dhash(gray)
                if any(hamming(fh, o) <= 5 for o in hashes):
                    continue                     # near-duplicate of a frame already considered
                hashes.append(fh)
                sh = sharpness(gray)
                t = idx / fps
                candidates.append(FrameCandidate(t_s=round(t, 2), sharpness=round(sh, 2)))
                if best is None or sh > best[0]:
                    best = (sh, t, frame)
        finally:
            cap.release()
    finally:
        _unlink(path)
    if best is None:
        raise ImageError(422, "No readable frames were found in the video")
    ok, png = cv2.imencode(".png", best[2])
    if not ok:
        raise ImageError(422, "Could not extract a frame from the video")
    image = process_bytes(png.tobytes())     # same validation, EXIF-free re-encode and downscale as screenshots
    candidates.sort(key=lambda c: -c.sharpness)
    return VideoResult(image=image, frame_t_s=round(best[1], 2), duration_s=round(duration, 2),
                       frames_sampled=sampled, frames_distinct=len(hashes), sharpness=round(best[0], 2),
                       candidates=candidates[:5])
