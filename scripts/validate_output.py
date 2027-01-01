#!/usr/bin/env python3
"""Validate the generated self-contained website and PWA assets."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
INDEX = DIST / "index.html"
CNAME = DIST / "CNAME"
MANIFEST = DIST / "manifest.webmanifest"
SW = DIST / "sw.js"
THEME_COLOR = "#0b0c11"
BACKGROUND_COLOR = "#fefefe"
PWA_ASSETS = (
    "apple-touch-icon.png",
    "favicon-16.png",
    "favicon-32.png",
    "favicon-48.png",
    "favicon.ico",
    "icon-192.png",
    "icon-512.png",
    "icon-maskable-512.png",
)
ALLOWED_LINK_RELS = frozenset({"manifest", "icon", "apple-touch-icon"})
SOURCE_URL = "https://de.wikipedia.org/wiki/Liste_benannter_IC/ICE-Fahrzeuge"
LICENSE_FRAGMENT = "creativecommons.org/licenses/by-sa/4.0"
REPOSITORY_URL = "https://github.com/ubergesundheit/zugliste.de"
COMMITS_URL = f"{REPOSITORY_URL}/commits/main"
FORBIDDEN_JS = (
    "XMLHttpRequest",
    "new WebSocket",
    "new EventSource",
    "sendBeacon",
    "fetch(",
)


class ValidationError(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def check_external_subresources(soup: BeautifulSoup, html: str) -> None:
    selectors = (
        "script[src]",
        "img[src]",
        "iframe[src]",
        "source[src]",
        "video[src]",
        "audio[src]",
        "embed[src]",
        "object[data]",
        "track[src]",
        "use[href]",
        "image[href]",
    )
    for selector in selectors:
        elements = soup.select(selector)
        require(not elements, f"external subresource element found: {selector}")

    for link in soup.find_all("link"):
        rel_value = link.get("rel") or ""
        if isinstance(rel_value, list):
            rels = {str(item).lower() for item in rel_value}
        else:
            rels = set(str(rel_value).lower().split())
        href = str(link.get("href") or "")
        require(bool(rels & ALLOWED_LINK_RELS), f"disallowed link element: {link}")
        require(
            href and not re.match(r"^(?:[a-z]+:|//)", href, re.IGNORECASE),
            f"remote or empty link href: {href}",
        )
        require((DIST / href).is_file(), f"missing local PWA asset: {href}")

    require(not re.search(r"@import\b", html, re.IGNORECASE), "CSS @import found")
    require(
        not re.search(r"url\(\s*['\"]?(?:https?:)?//", html, re.IGNORECASE),
        "remote CSS url() found",
    )
    for needle in FORBIDDEN_JS:
        require(needle not in html, f"network-capable JavaScript found: {needle}")


def check_pwa(soup: BeautifulSoup, html: str) -> None:
    theme = soup.find("meta", attrs={"name": "theme-color"})
    require(theme is not None, "missing theme-color meta tag")
    require(theme.get("content") == THEME_COLOR, "theme-color does not match the icon palette")

    manifest_link = soup.find("link", attrs={"rel": "manifest"})
    require(manifest_link is not None, "missing manifest link")
    require(manifest_link.get("href") == "manifest.webmanifest", "unexpected manifest href")
    require(
        soup.find("link", attrs={"rel": "icon", "href": "favicon.ico"}) is not None,
        "missing favicon link",
    )
    require(
        soup.find("link", attrs={"rel": "apple-touch-icon"}) is not None,
        "missing apple-touch-icon link",
    )
    require(
        'navigator.serviceWorker.register("sw.js")' in html,
        "missing service worker registration",
    )

    require(MANIFEST.exists(), "dist/manifest.webmanifest does not exist")
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValidationError(f"invalid manifest JSON: {error}") from error
    require(manifest.get("name") and manifest.get("short_name"), "manifest lacks names")
    require(manifest.get("lang") == "de", "manifest lang is not de")
    require(manifest.get("display") == "standalone", "manifest display is not standalone")
    require(manifest.get("start_url") == "./" and manifest.get("scope") == "./", "manifest scope/start_url invalid")
    require(manifest.get("theme_color") == THEME_COLOR, "manifest theme_color mismatch")
    require(manifest.get("background_color") == BACKGROUND_COLOR, "manifest background_color mismatch")
    icons = manifest.get("icons") or []
    require(
        all(
            icon.get("src") in ("icon-192.png", "icon-512.png", "icon-maskable-512.png")
            and icon.get("sizes") in ("192x192", "512x512")
            and icon.get("type") == "image/png"
            and icon.get("purpose") in ("any", "maskable")
            for icon in icons
        )
        and {"192x192", "512x512"}.issubset({icon.get("sizes") for icon in icons})
        and "maskable" in {icon.get("purpose") for icon in icons},
        "manifest icons are incomplete or invalid",
    )
    for icon in icons:
        require((DIST / icon["src"]).is_file(), f"manifest icon missing: {icon['src']}")

    require(SW.exists(), "dist/sw.js does not exist")
    sw = SW.read_text(encoding="utf-8")
    require(not re.search(r"\{\{[A-Z0-9_]+\}\}", sw), "unreplaced template placeholder in sw.js")
    require(
        re.search(r'CACHE_NAME = "zugliste-pwa-[0-9a-f]{12}";', sw) is not None,
        "service worker cache version is missing or invalid",
    )
    require('"./index.html"' in sw and '"./manifest.webmanifest"' in sw, "service worker precache is incomplete")
    require('url.origin !== self.location.origin' in sw, "service worker does not restrict requests to same-origin")
    for event in ("install", "activate", "fetch"):
        require(f'self.addEventListener("{event}"' in sw, f"service worker lacks {event} handler")
    for asset in PWA_ASSETS:
        path = DIST / asset
        require(path.is_file(), f"missing PWA asset: {asset}")
        head = path.read_bytes()[:4]
        expected = b"\x00\x00\x01\x00" if asset.endswith(".ico") else b"\x89PNG"
        require(head == expected, f"invalid PWA asset format: {asset}")


def main() -> int:
    try:
        require(INDEX.exists(), "dist/index.html does not exist; run make build")
        html = INDEX.read_text(encoding="utf-8")
        require(html.lstrip().lower().startswith("<!doctype html>"), "missing doctype")
        require(
            not re.search(r"\{\{[A-Z0-9_]+\}\}", html),
            "unreplaced template placeholder",
        )
        require(len(html.encode("utf-8")) < 5_000_000, "index.html is unexpectedly large")

        soup = BeautifulSoup(html, "lxml")
        require(soup.title is not None, "missing <title>")
        require("zugliste.de" in soup.title.get_text(), "title does not mention zugliste.de")

        check_external_subresources(soup, html)
        check_pwa(soup, html)

        csp = soup.find("meta", attrs={"http-equiv": "Content-Security-Policy"})
        require(csp is not None, "missing Content-Security-Policy meta tag")
        csp_content = csp.get("content") or ""
        require("default-src 'none'" in csp_content, "CSP does not default to none")
        require("connect-src 'none'" in csp_content, "CSP does not block page connections")
        require("manifest-src 'self'" in csp_content, "CSP does not allow the local manifest")
        require("worker-src 'self'" in csp_content, "CSP does not allow the local service worker")
        require("img-src 'self' data:" in csp_content, "CSP does not allow local icons")

        require(soup.find(id="search-form") is not None, "missing search form")
        require(soup.find("input", attrs={"id": "q"}) is not None, "missing search input")
        require(soup.find(id="results") is not None, "missing results container")
        require(soup.find(id="changelog") is not None, "missing changelog section")
        require(soup.find(id="train-data") is not None, "missing embedded dataset")

        data_tag = soup.find("script", attrs={"id": "train-data"})
        try:
            payload = json.loads(data_tag.string or "")
        except json.JSONDecodeError as error:
            raise ValidationError(f"embedded dataset is not valid JSON: {error}") from error
        records = payload.get("records") or []
        require(len(records) > 10, "embedded dataset has too few records")
        require(
            all(
                record.get("id")
                and (
                    record.get("name")
                    or (
                        record.get("train_number")
                        and record.get("category") == "unbenannt"
                    )
                )
                for record in records
            ),
            "embedded dataset contains records without name/train number/id",
        )
        require(
            all(record.get("source_page") and record.get("source_revision") for record in records),
            "embedded dataset contains records without source provenance",
        )
        require(
            all(
                record.get("subseries")
                for record in records
                if record.get("vehicle_type") == "ICE 4"
            ),
            "ICE 4 records are missing lang/kurz subseries labels",
        )
        series_links = payload.get("series_links") or {}
        require(
            all(
                record.get("series") in series_links
                or record.get("vehicle_type") in series_links
                for record in records
            ),
            "embedded dataset contains records without a Baureihe link",
        )
        series_details = payload.get("series_details") or {}
        require(
            all(
                key in series_details
                for key in (
                    "Baureihe 401",
                    "Baureihe 402",
                    "Baureihe 403",
                    "Baureihe 406",
                    "Baureihe 407",
                    "Baureihe 408",
                    "Baureihe 4011",
                    "Baureihe 411",
                    "Baureihe 411 1. Serie",
                    "Baureihe 411 2. Serie",
                    "Baureihe 412",
                    "Baureihe 412 lang",
                    "Baureihe 412 kurz",
                    "Baureihe 415",
                    "Baureihe 605",
                    "ICE TD",
                    "ICE L",
                    "IC2-Twindexx",
                    "IC2-KISS",
                )
            ),
            "embedded dataset lacks Baureihe specifications",
        )
        require(
            all(
                "km/h" in spec["vmax"]
                for spec in series_details.values()
                if spec.get("vmax")
            ),
            "Baureihe specification has an invalid vmax",
        )
        require(
            all(
                spec.get("vmax") and spec.get("hersteller")
                for spec in series_details.values()
                if spec.get("baureihe")
            ),
            "Baureihe specification is missing vmax or Hersteller",
        )
        require(
            'addFact(facts, "Baureihe"' in html
            and 'addFact(facts, "Hersteller"' in html
            and 'addFact(facts, "Fahrzeug"' not in html,
            "card facts do not show Baureihe and Hersteller",
        )
        require(
            "Twindexx" in html
            and "KISS" in html
            and "Baureihe 605" in html
            and 'if (status === "internal")' in html,
            "card metadata or internal-only Einordnung is missing",
        )
        sources = (payload.get("source") or {}).get("sources") or []
        require(bool(sources), "embedded dataset has no source list")

        changelog_items = soup.select("#changelog .changelog-list > li")
        require(bool(changelog_items), "changelog list is empty")

        require(SOURCE_URL in html, "missing Wikipedia source link")
        require(LICENSE_FRAGMENT in html, "missing CC BY-SA license link")
        require("Liste benannter IC/ICE-Fahrzeuge" in html, "missing source article title")
        require("Alle Quellseiten" in html, "missing source list")
        require("Keine Cookies" in html, "missing privacy/runtime note")
        require(REPOSITORY_URL in html, "missing GitHub repository link")
        require(COMMITS_URL in html, "missing GitHub commit-history link")
        ai_notice = soup.select_one(".ai-slop")
        require(ai_notice is not None, "missing AI-generated-project disclaimer")
        require("AI Slop" in ai_notice.get_text(), "AI disclaimer does not say AI Slop")
        require(
            ai_notice.find("a", href=REPOSITORY_URL) is not None,
            "AI disclaimer is missing the GitHub repository link",
        )

        require(CNAME.exists(), "dist/CNAME does not exist")
        require(CNAME.read_text(encoding="utf-8").strip() == "zugliste.de", "CNAME is incorrect")
        require((DIST / ".nojekyll").exists(), "dist/.nojekyll does not exist")
    except ValidationError as error:
        print(f"check failed: {error}", file=sys.stderr)
        return 1

    print(f"check passed: {INDEX} ({INDEX.stat().st_size:,} bytes)")
    print(f"embedded records: {len(records)}, changelog entries: {len(changelog_items)}")
    print(f"PWA assets: {MANIFEST.name}, {SW.name}, {len(PWA_ASSETS)} icons")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
