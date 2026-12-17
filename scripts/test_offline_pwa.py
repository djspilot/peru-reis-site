#!/usr/bin/env python3
"""
Automated test suite for Peru Reisgids Offline-First PWA & privacy validation.
Runs with zero third-party dependencies using Python's built-in unittest module:
  python3 -m unittest scripts/test_offline_pwa.py
"""

from __future__ import annotations

import functools
import http.server
import json
import re
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_site  # noqa: E402


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        pass


class OfflinePwaTestSuite(unittest.TestCase):
    def test_all_site_checks_pass(self) -> None:
        self.assertEqual(check_site.check_privacy(), [])
        self.assertEqual(check_site.check_trip_json(), [])
        self.assertEqual(check_site.check_pwa(), [])
        self.assertEqual(check_site.check_html_scripts(), [])

    def test_subpath_and_root_url_resolution(self) -> None:
        sw_text = (ROOT / "sw.js").read_text(encoding="utf-8")
        precache = check_site.extract_sw_precache_paths(sw_text)
        self.assertIsNotNone(precache)
        assert precache is not None

        manifest = json.loads((ROOT / "manifest.webmanifest").read_text(encoding="utf-8"))

        for base_root in (
            "https://djspilot.github.io/peru-reis-site/",
            "http://localhost:8000/",
        ):
            # 1. Service Worker precache URLs resolved against self.registration.scope
            for rel in precache:
                resolved = urllib.parse.urljoin(base_root, rel)
                self.assertTrue(
                    resolved.startswith(base_root),
                    f"{rel} escaped scope {base_root} -> {resolved}",
                )

            # 2. Manifest URLs resolved against manifest.webmanifest location
            manifest_url = urllib.parse.urljoin(base_root, "./manifest.webmanifest")
            self.assertEqual(urllib.parse.urljoin(manifest_url, manifest["start_url"]), base_root)
            self.assertEqual(urllib.parse.urljoin(manifest_url, manifest["scope"]), base_root)
            for icon in manifest["icons"]:
                icon_url = urllib.parse.urljoin(manifest_url, icon["src"])
                self.assertTrue(icon_url.startswith(base_root + "assets/"))
            for sc in manifest.get("shortcuts", []):
                sc_url = urllib.parse.urljoin(manifest_url, sc["url"])
                self.assertTrue(sc_url.startswith(base_root))

            # 3. HTML page links resolved from each route URL (/ and /<subpage>/)
            page_routes = {
                "index.html": base_root,
                "hotels/index.html": base_root + "hotels/",
                "voorbereiding/index.html": base_root + "voorbereiding/",
                "kaart/index.html": base_root + "kaart/",
            }
            for rel_file, page_url in page_routes.items():
                html = (ROOT / rel_file).read_text(encoding="utf-8")

                m_man = re.search(r'<link\s+[^>]*rel="manifest"\s+href="([^"]+)"', html)
                self.assertIsNotNone(m_man, f"Missing manifest link in {rel_file}")
                assert m_man is not None
                self.assertEqual(
                    urllib.parse.urljoin(page_url, m_man.group(1)),
                    base_root + "manifest.webmanifest",
                )

                m_sw = re.search(r'<script\s+src="([^"]+)"\s+data-sw="([^"]+)"', html)
                self.assertIsNotNone(m_sw, f"Missing offline-pwa script in {rel_file}")
                assert m_sw is not None
                self.assertEqual(
                    urllib.parse.urljoin(page_url, m_sw.group(1)),
                    base_root + "assets/offline-pwa.js",
                )
                self.assertEqual(
                    urllib.parse.urljoin(page_url, m_sw.group(2)),
                    base_root + "sw.js",
                )

    def test_live_http_github_pages_subpath_serving(self) -> None:
        sw_text = (ROOT / "sw.js").read_text(encoding="utf-8")
        precache = check_site.extract_sw_precache_paths(sw_text)
        self.assertIsNotNone(precache)
        assert precache is not None

        with tempfile.TemporaryDirectory() as tmpdir:
            subpath_link = Path(tmpdir) / "peru-reis-site"
            subpath_link.symlink_to(ROOT, target_is_directory=True)

            handler = functools.partial(QuietHandler, directory=tmpdir)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                scope_url = f"http://127.0.0.1:{port}/peru-reis-site/"
                for rel in precache:
                    full_url = urllib.parse.urljoin(scope_url, rel)
                    with urllib.request.urlopen(full_url, timeout=5) as resp:
                        body = resp.read()
                        self.assertEqual(resp.status, 200, f"HTTP {resp.status} for {full_url}")
                        self.assertGreater(len(body), 0, f"Empty body for {full_url}")
            finally:
                server.shutdown()
                server.server_close()

    def test_privacy_patterns_catch_synthetic_leaks(self) -> None:
        samples = [
            "reiziger" + "@" + "voorbeeld.nl",
            "074" + "1234567890",
            "PNR: " + "ABC123",
            "MPT-" + "20261201-120000-1",
            "polisnummer: " + "98765432",
            "+" + "31 20 123 4567",
            "paspoortnummer: " + "N12345678",
        ]
        for sample in samples:
            matched = any(p.search(sample) for _, p in check_site.PRIVACY_PATTERNS)
            self.assertTrue(matched, f"Expected privacy pattern to catch synthetic sample: {sample}")

        # Ensure Leaflet CDN version specifier does not trigger email false positive
        safe_cdn = "https://unpkg.com/leaflet" + "@" + "1.9.4/dist/leaflet.js"
        for label, pattern in check_site.PRIVACY_PATTERNS:
            self.assertIsNone(pattern.search(safe_cdn), f"Unexpected false positive ({label}) on {safe_cdn}")


if __name__ == "__main__":
    unittest.main()
