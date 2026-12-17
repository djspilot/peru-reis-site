#!/usr/bin/env python3
"""
Validates the public peru-reis-site repository before commit/push:
1. Privacy guard: blocks emails, PNR/booking refs, e-ticket numbers, policy numbers,
   phone numbers, and passport/BSN references (using generic patterns — no secrets stored here).
2. Data integrity: validates data/trip.json structure and verifies referenced image assets exist.
3. Offline PWA integrity: validates sw.js precache paths, manifest.webmanifest & icons,
   relative manifest/SW references + iOS PWA tags across all 4 HTML pages, and kaart offline safety.
4. Optional JS syntax check for inline <script> blocks and standalone .js files when `node` is installed.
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

SKIP_DIRS = {".git", ".github", "__pycache__"}
TEXT_EXTS = {".html", ".json", ".md", ".js", ".css", ".txt", ".yml", ".yaml", ".webmanifest", ".svg"}

EXPECTED_HTML_PAGES = (
    "index.html",
    "hotels/index.html",
    "voorbereiding/index.html",
    "kaart/index.html",
)

REQUIRED_PRECACHE_ENTRIES = {
    "./",
    "./index.html",
    "./hotels/",
    "./hotels/index.html",
    "./voorbereiding/",
    "./voorbereiding/index.html",
    "./kaart/",
    "./kaart/index.html",
    "./data/trip.json",
    "./assets/readable.css",
    "./assets/offline-pwa.js",
    "./manifest.webmanifest",
}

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


def extract_sw_precache_paths(sw_text: str) -> list[str] | None:
    match = re.search(r"const\s+PRECACHE_PATHS\s*=\s*(\[[\s\S]*?\]);", sw_text)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, list) or not all(isinstance(x, str) for x in parsed):
        return None
    return parsed


def resolve_root_rel_to_file(rel_url: str) -> Path:
    stripped = rel_url[2:] if rel_url.startswith("./") else rel_url
    if stripped == "" or stripped.endswith("/"):
        return (ROOT / stripped / "index.html").resolve()
    return (ROOT / stripped).resolve()


def check_pwa() -> list[str]:
    errors: list[str] = []

    # 1. Validate sw.js & PRECACHE_PATHS
    sw_path = ROOT / "sw.js"
    if not sw_path.is_file():
        errors.append("[PWA] sw.js ontbreekt in repo-root!")
    else:
        sw_text = sw_path.read_text(encoding="utf-8")
        if "self.registration.scope" not in sw_text:
            errors.append("[PWA] sw.js moet self.registration.scope gebruiken voor GitHub Pages subpath-veiligheid")

        precache = extract_sw_precache_paths(sw_text)
        if precache is None:
            errors.append("[PWA] Kon PRECACHE_PATHS niet als geldige JSON-lijst parsen uit sw.js")
        else:
            missing_core = sorted(REQUIRED_PRECACHE_ENTRIES - set(precache))
            for item in missing_core:
                errors.append(f"[PWA] Verplicht kernbestand ontbreekt in sw.js PRECACHE_PATHS: {item}")

            for entry in precache:
                if not entry.startswith("./"):
                    errors.append(f"[PWA] sw.js precache-pad moet relatief zijn ('./...'): {entry}")
                    continue
                disk_target = resolve_root_rel_to_file(entry)
                if not disk_target.is_file():
                    errors.append(f"[PWA] sw.js precache-pad bestaat niet op schijf: {entry}")

            hotel_img_dir = ROOT / "hotels" / "img"
            if hotel_img_dir.is_dir():
                for img_file in sorted(hotel_img_dir.iterdir()):
                    if img_file.is_file() and img_file.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                        expected_rel = f"./hotels/img/{img_file.name}"
                        if expected_rel not in precache:
                            errors.append(f"[PWA] Hotelfoto ontbreekt in sw.js PRECACHE_PATHS: {expected_rel}")

    # 2. Validate manifest.webmanifest & icon paths
    manifest_path = ROOT / "manifest.webmanifest"
    if not manifest_path.is_file():
        errors.append("[PWA] manifest.webmanifest ontbreekt in repo-root!")
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"[PWA] manifest.webmanifest is geen geldige JSON: {exc}")
            manifest = None

        if isinstance(manifest, dict):
            for req_key in ("name", "short_name", "start_url", "scope", "display", "background_color", "theme_color", "icons"):
                if req_key not in manifest:
                    errors.append(f"[PWA] manifest.webmanifest mist veld '{req_key}'")

            for url_key in ("start_url", "scope"):
                val = manifest.get(url_key, "")
                if not isinstance(val, str) or not val.startswith("./"):
                    errors.append(f"[PWA] manifest.webmanifest '{url_key}' moet relatief zijn ('./...'), kreeg: {val!r}")

            icons = manifest.get("icons", [])
            if not isinstance(icons, list) or not icons:
                errors.append("[PWA] manifest.webmanifest moet minstens 1 icoon bevatten")
            else:
                for idx, icon in enumerate(icons, start=1):
                    src = icon.get("src", "") if isinstance(icon, dict) else ""
                    if not src.startswith("./"):
                        errors.append(f"[PWA] manifest icon #{idx} src moet relatief zijn ('./...'): {src!r}")
                        continue
                    icon_file = (ROOT / src[2:]).resolve()
                    if not icon_file.is_file() or icon_file.stat().st_size == 0:
                        errors.append(f"[PWA] manifest icon #{idx} bestaat niet of is leeg: {src}")

            for s_idx, shortcut in enumerate(manifest.get("shortcuts", []), start=1):
                if not isinstance(shortcut, dict):
                    continue
                s_url = shortcut.get("url", "")
                if not s_url.startswith("./") or not resolve_root_rel_to_file(s_url).is_file():
                    errors.append(f"[PWA] manifest shortcut #{s_idx} url ongeldig of doel ontbreekt: {s_url!r}")
                for ic in shortcut.get("icons", []):
                    ic_src = ic.get("src", "") if isinstance(ic, dict) else ""
                    if not ic_src.startswith("./") or not (ROOT / ic_src[2:]).is_file():
                        errors.append(f"[PWA] manifest shortcut #{s_idx} icoon ontbreekt: {ic_src!r}")

    # 3. Validate PWA client helper & all 4 HTML pages
    pwa_js_path = ROOT / "assets" / "offline-pwa.js"
    if not pwa_js_path.is_file():
        errors.append("[PWA] assets/offline-pwa.js ontbreekt!")
    else:
        pwa_js_text = pwa_js_path.read_text(encoding="utf-8")
        if "serviceWorker.register" not in pwa_js_text:
            errors.append("[PWA] assets/offline-pwa.js bevat geen serviceWorker.register aanroep")

    for rel_html in EXPECTED_HTML_PAGES:
        html_path = ROOT / rel_html
        if not html_path.is_file():
            errors.append(f"[PWA] Verwachte HTML-pagina ontbreekt: {rel_html}")
            continue
        html = html_path.read_text(encoding="utf-8")
        parent = html_path.parent

        # Manifest link
        m_manifest = re.search(r'<link\s+[^>]*rel=["\']manifest["\'][^>]*>', html)
        if not m_manifest:
            errors.append(f"[PWA] {rel_html}: <link rel=\"manifest\"> ontbreekt")
        else:
            m_href = re.search(r'href=["\']([^"\']+)["\']', m_manifest.group(0))
            href = m_href.group(1) if m_href else ""
            if not (href.startswith("./") or href.startswith("../")):
                errors.append(f"[PWA] {rel_html}: manifest href moet relatief zijn, kreeg: {href!r}")
            elif (parent / href).resolve() != manifest_path.resolve():
                errors.append(f"[PWA] {rel_html}: manifest href ({href}) verwijst niet naar repo-root manifest.webmanifest")

        # Apple touch icon & iOS meta tags
        m_touch = re.search(r'<link\s+[^>]*rel=["\']apple-touch-icon["\'][^>]*>', html)
        if not m_touch:
            errors.append(f"[PWA] {rel_html}: <link rel=\"apple-touch-icon\"> ontbreekt")
        else:
            m_href = re.search(r'href=["\']([^"\']+)["\']', m_touch.group(0))
            href = m_href.group(1) if m_href else ""
            if not (href.startswith("./") or href.startswith("../")) or not (parent / href).resolve().is_file():
                errors.append(f"[PWA] {rel_html}: apple-touch-icon href ongeldig of bestand ontbreekt: {href!r}")

        if 'name="apple-mobile-web-app-capable"' not in html:
            errors.append(f"[PWA] {rel_html}: meta apple-mobile-web-app-capable ontbreekt")
        if 'name="theme-color"' not in html:
            errors.append(f"[PWA] {rel_html}: meta theme-color ontbreekt")
        if 'id="pwaStatusBtn"' not in html:
            errors.append(f"[PWA] {rel_html}: offline status-indicator (#pwaStatusBtn) ontbreekt")

        # Service Worker script & relative data-sw reference
        m_sw_script = re.search(r'<script\s+[^>]*data-sw=["\']([^"\']+)["\'][^>]*>', html)
        if not m_sw_script:
            errors.append(f"[PWA] {rel_html}: <script ... data-sw=\"...\"> voor Service Worker registratie ontbreekt")
        else:
            sw_rel = m_sw_script.group(1)
            m_src = re.search(r'src=["\']([^"\']+)["\']', m_sw_script.group(0))
            src_rel = m_src.group(1) if m_src else ""
            if not (sw_rel.startswith("./") or sw_rel.startswith("../")) or (parent / sw_rel).resolve() != sw_path.resolve():
                errors.append(f"[PWA] {rel_html}: data-sw ({sw_rel!r}) verwijst niet relatief naar repo-root sw.js")
            if not (src_rel.startswith("./") or src_rel.startswith("../")) or (parent / src_rel).resolve() != pwa_js_path.resolve():
                errors.append(f"[PWA] {rel_html}: offline-pwa script src ({src_rel!r}) verwijst niet naar assets/offline-pwa.js")

    # 4. Kaart offline resilience check
    kaart_path = ROOT / "kaart" / "index.html"
    if kaart_path.is_file():
        kaart_html = kaart_path.read_text(encoding="utf-8")
        if 'typeof window.L !== "undefined"' not in kaart_html:
            errors.append("[PWA] kaart/index.html mist guard voor ontbrekende Leaflet CDN (typeof window.L)")
        if "geo:" not in kaart_html or "data-copy-gps" not in kaart_html:
            errors.append("[PWA] kaart/index.html mist offline geo:-links of GPS-kopieerknop")

    return errors


def check_html_scripts() -> list[str]:
    if not shutil.which("node"):
        return []
    errors: list[str] = []

    # Check standalone .js files (sw.js, assets/offline-pwa.js, etc.)
    for js_path in sorted(ROOT.rglob("*.js")):
        if any(part in SKIP_DIRS for part in js_path.parts):
            continue
        res = subprocess.run(
            ["node", "--check", str(js_path)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            errors.append(f"[JS] {js_path.relative_to(ROOT)}: {res.stderr.strip()}")

    # Check inline <script> blocks in HTML files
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
    errors = check_privacy() + check_trip_json() + check_pwa() + check_html_scripts()
    if errors:
        print("❌ Site-check mislukt:", file=sys.stderr)
        for err in errors:
            print("  -", err, file=sys.stderr)
        return 1
    print("✅ Privacy-check, data/trip.json, Offline PWA & JS-validatie geslaagd!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
