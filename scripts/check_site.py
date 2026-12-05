#!/usr/bin/env python3
"""
Validates the public peru-reis-site repository before commit/push:
1. Privacy guard: blocks emails, PNR/booking refs, e-ticket numbers, policy numbers,
   phone numbers, and passport/BSN references (using generic patterns — no secrets stored here).
2. Data integrity: validates data/trip.json structure and verifies referenced image assets exist.
3. Optional JS syntax check for inline <script> blocks when `node` is installed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", ".github"}
TEXT_EXTS = {".html", ".json", ".md", ".js", ".css", ".txt", ".yml", ".yaml"}

# Generic privacy patterns (never embed actual private values in this public file!)
PRIVACY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "E-mailadres gedetecteerd",
        re.compile(r"\b[a-zA-Z0-9._%+-]+@(?!1\.\d)[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"),
    ),
    (
        "KLM/airline e-ticketnummer (13 cijfers) gedetecteerd",
        re.compile(r"\b074\d{10}\b"),
    ),
    (
        "PNR / boekingscode gedetecteerd",
        re.compile(r"\bPNR\b\s*[:`\"'=-]*\s*[A-Z0-9]{5,8}\b", re.IGNORECASE),
    ),
    (
        "Trek-boekingsreferentie (MPT-...) gedetecteerd",
        re.compile(r"\bMPT-\d{8}-\d{6}-\d+\b"),
    ),
    (
        "Polisnummer gedetecteerd",
        re.compile(r"\bpolis(?:nummer)?\b\s*[:`\"'=-]*\s*\d{6,}\b", re.IGNORECASE),
    ),
    (
        "Internationaal telefoonnummer gedetecteerd",
        re.compile(r"\+\d{2}[\s-]?\d{2,3}[\s-]?\d{3}[\s-]?\d{2,4}"),
    ),
    (
        "Paspoortnummer of BSN gedetecteerd",
        re.compile(r"\b(?:paspoortnummer|bsn)\b\s*[:`\"'=-]*\s*[A-Z0-9]{6,}\b", re.IGNORECASE),
    ),
]


def check_privacy() -> list[str]:
    errors: list[str] = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path == Path(__file__).resolve():
            continue
        if path.suffix.lower() not in TEXT_EXTS:
            continue

        rel = path.relative_to(ROOT)
        text = path.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pattern in PRIVACY_PATTERNS:
                if pattern.search(line):
                    errors.append(f"[PRIVACY] {rel}:{lineno}: {label}")
    return errors


def check_trip_json() -> list[str]:
    errors: list[str] = []
    trip_path = ROOT / "data" / "trip.json"
    if not trip_path.exists():
        return ["[DATA] data/trip.json ontbreekt!"]

    try:
        data = json.loads(trip_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"[DATA] data/trip.json is geen geldige JSON: {exc}"]

    for key in ("trip", "kpis", "altitudePoints", "places", "map", "hotels", "flights", "packing"):
        if key not in data:
            errors.append(f"[DATA] Verplichte top-level key ontbreekt in data/trip.json: '{key}'")

    if len(data.get("places", [])) < 4:
        errors.append("[DATA] data/trip.json: 'places' bevat te weinig stops")

    stops = data.get("map", {}).get("stops", [])
    if len(stops) < 4:
        errors.append("[DATA] data/trip.json: 'map.stops' bevat te weinig stops")
    for s in stops:
        for req in ("id", "name", "dateStart", "dateEnd", "lat", "lng"):
            if req not in s:
                errors.append(f"[DATA] map.stop mist veld '{req}': {s.get('id', '?')}")

    for h in data.get("hotels", {}).get("arequipa", {}).get("items", []):
        img = h.get("img", "")
        if img.startswith("./"):
            img_path = ROOT / "hotels" / img[2:]
            if not img_path.exists():
                errors.append(f"[ASSET] Hotelafbeelding ontbreekt: {img_path.relative_to(ROOT)}")

    pack_items = data.get("packing", {}).get("items", [])
    if not pack_items:
        errors.append("[DATA] data/trip.json: 'packing.items' is leeg")

    return errors


def check_html_scripts() -> list[str]:
    if not shutil.which("node"):
        return []
    errors: list[str] = []
    for html_path in sorted(ROOT.rglob("*.html")):
        if any(part in SKIP_DIRS for part in html_path.parts):
            continue
        text = html_path.read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", text, re.S)
        for idx, code in enumerate(scripts, start=1):
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as tmp:
                tmp.write(code)
                tmp_path = Path(tmp.name)
            try:
                res = subprocess.run(
                    ["node", "--check", str(tmp_path)],
                    capture_output=True,
                    text=True,
                )
                if res.returncode != 0:
                    errors.append(
                        f"[JS] {html_path.relative_to(ROOT)} script #{idx}: {res.stderr.strip()}"
                    )
            finally:
                tmp_path.unlink(missing_ok=True)
    return errors


def main() -> int:
    errors = check_privacy() + check_trip_json() + check_html_scripts()
    if errors:
        print("❌ Site-check mislukt:", file=sys.stderr)
        for err in errors:
            print("  -", err, file=sys.stderr)
        return 1
    print("✅ Privacy-check, data/trip.json en JS-validatie geslaagd!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
