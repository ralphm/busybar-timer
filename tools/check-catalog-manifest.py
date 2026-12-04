#!/usr/bin/env python3
"""Check a BUSY Apps Catalog manifest.yml against the published requirements.

Mirrors the automated checks the catalog bot runs, so a submission fails here
before it fails in review:

    python3 tools/check-catalog-manifest.py <manifest.yml>

`commit_sha` and screenshot paths are validated against the local git checkout
(run from the app repository). Requires PyYAML.
"""

import re
import struct
import subprocess
import sys
from pathlib import Path

import yaml

CATEGORIES = {
    "productivity", "clocks", "info-feeds", "social", "dev-monitoring",
    "music", "art", "games", "smart-home", "utilities",
}

errors: list[str] = []
warnings: list[str] = []


def err(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


def git_blob(path, sha):
    """The committed bytes of `path` at `sha`, or None if it does not exist."""
    r = subprocess.run(
        ["git", "show", f"{sha}:{path}"],
        capture_output=True,
    )
    if r.returncode != 0:
        return None
    return r.stdout  # bytes; binary-safe


def png_size(data: bytes):
    """(width, height, bit_depth, colour_type) for a valid PNG, else None."""
    if len(data) < 26 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    if data[12:16] != b"IHDR":
        return None
    try:
        w, h, depth, ctype = struct.unpack(">IIBB", data[16:26])
    except struct.error:
        return None
    return w, h, depth, ctype


def check_manifest(path: Path):
    text = path.read_text()
    doc = yaml.safe_load(text)
    if not isinstance(doc, dict):
        err("manifest.yml is not a mapping")
        return doc

    # Forbidden: catalog takes these from the app package.
    for banned in ("name", "id", "version", "author", "icon"):
        if banned in doc:
            err(f"unexpected field '{banned}' (the catalog takes it from the app)")

    loc = doc.get("sourcecode", {}).get("location", {})
    if doc.get("sourcecode", {}).get("type") != "git":
        err("sourcecode.type must be 'git'")
    origin = loc.get("origin", "")
    if not re.match(r"^https://github\.com/[^/]+/[^/]+(\.git)?$", origin or ""):
        err(f"sourcecode.location.origin is not a GitHub repo URL: {origin!r}")
    sha = loc.get("commit_sha", "")
    if not re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        err(f"commit_sha must be a full 40-char hex SHA, got {sha!r}")

    category = doc.get("category")
    if category not in CATEGORIES:
        err(f"category {category!r} not in {sorted(CATEGORIES)}")

    def text_len(field, lo, hi, one_line=False):
        v = doc.get(field)
        if not isinstance(v, str) or not v.strip():
            err(f"{field} is required")
            return
        v = v.strip()
        if not (lo <= len(v) <= hi):
            err(f"{field} is {len(v)} chars, must be {lo}-{hi}")
        if one_line and "\n" in v:
            err(f"{field} must be one line")

    text_len("short_description", 10, 120, one_line=True)
    text_len("description", 50, 4000)
    text_len("changelog", 10, 4000)

    shots = doc.get("screenshots")
    if not isinstance(shots, list) or not (1 <= len(shots) <= 10):
        err("screenshots must be a list of 1-10 paths")
        shots = []
    for p in shots:
        _check_shot(p, loc, (72, 16))
    for p in doc.get("back_screenshots", []) or []:
        _check_shot(p, loc, (160, 80))
    if len(shots) > 1:
        warn(f"{len(shots)} front screenshots; the first is the card cover")
    return doc


def _check_shot(p, loc, want):
    # Paths are relative to the app folder and must not escape it.
    if p.startswith("/") or ".." in Path(p).parts:
        err(f"screenshot {p!r} must be relative to the app folder and cannot point outside it")
        return
    subdir = (loc.get("subdir") or "").strip("/")
    repo_path = f"{subdir}/{p}".lstrip("/") if subdir else p
    sha = loc.get("commit_sha", "")
    data = None
    if re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        data = git_blob(repo_path, sha)
        if data is None:
            err(f"screenshot {p!r} not found at commit {sha[:8]} as {repo_path}")
            return
    else:
        fp = Path(repo_path)
        if not fp.exists():
            err(f"screenshot {p!r} not readable")
            return
        data = fp.read_bytes()
        warn(f"screenshot {p!r} checked against the working tree (no valid commit_sha)")

    size = png_size(data)
    if size is None:
        err(f"screenshot {p!r} is not a valid PNG")
        return
    if len(data) > 2 * 1024 * 1024:
        err(f"screenshot {p!r} is {len(data)} bytes, must be <= 2 MB")
    w, h, depth, ctype = size
    if (w, h) != want:
        err(f"screenshot {p!r} is {w}x{h}, must be {want[0]}x{want[1]}")
    if depth != 8:
        warn(f"screenshot {p!r} bit depth {depth} (8 required by the catalog)")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    path = Path(sys.argv[1])
    if not path.exists():
        print(f"no such file: {path}")
        sys.exit(2)
    check_manifest(path)
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    if errors:
        print(f"\nFAIL: {len(errors)} error(s), {len(warnings)} warning(s)")
        sys.exit(1)
    print(f"\nOK: {len(warnings)} warning(s)")


if __name__ == "__main__":
    main()
