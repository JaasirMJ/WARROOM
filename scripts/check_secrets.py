#!/usr/bin/env python3
"""Scan tracked files for secrets and forbidden artifacts (spec 5.5).

Prints file:line for each finding and NEVER prints the matched value.
Exit code 1 if anything is found.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ANTHROPIC_KEY = re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")
GENERIC_SECRET = re.compile(
    r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-/+]{24,}"
)
FORBIDDEN_EXT = {".pt", ".onnx", ".mp4", ".mov", ".mkv"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
SKIP_NAMES = {".env.example", "package-lock.json", "poetry.lock", "yarn.lock", "pnpm-lock.yaml"}


def scan_text(text: str, path: str) -> list[str]:
    """Return findings as 'path:line: reason' strings. Never includes the secret value."""
    findings: list[str] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if ANTHROPIC_KEY.search(line):
            findings.append(f"{path}:{lineno}: possible Anthropic API key")
        elif GENERIC_SECRET.search(line):
            findings.append(f"{path}:{lineno}: possible secret assignment")
    return findings


def check_path(path: str) -> list[str]:
    """Path-based checks (no file content needed)."""
    p = Path(path)
    findings: list[str] = []
    if p.name == ".env" or (p.name.startswith(".env.") and p.name != ".env.example"):
        findings.append(f"{path}: tracked .env file")
    if p.suffix.lower() in FORBIDDEN_EXT:
        findings.append(f"{path}: tracked model weights or video")
    parts = p.as_posix().split("/")
    if "backend" in parts and "demo_cache" in parts and p.suffix.lower() in IMAGE_EXT:
        findings.append(f"{path}: tracked image under backend/demo_cache/")
    return findings


def _is_binary(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True)
    return [f for f in out.stdout.decode("utf-8", "replace").split("\0") if f]


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    try:
        files = tracked_files(root)
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"check_secrets: cannot list tracked files ({exc.__class__.__name__})")
        return 1
    findings: list[str] = []
    for rel in files:
        findings.extend(check_path(rel))
        if Path(rel).name in SKIP_NAMES:
            continue
        full = root / rel
        if not full.is_file():
            continue
        data = full.read_bytes()
        if _is_binary(data):
            continue
        findings.extend(scan_text(data.decode("utf-8", "replace"), rel))
    for f in findings:
        print(f)
    if findings:
        print(f"check_secrets: {len(findings)} problem(s) found")
        return 1
    print(f"check_secrets: OK ({len(files)} tracked files scanned)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
