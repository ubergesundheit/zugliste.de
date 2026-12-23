#!/usr/bin/env python3
"""Validate the generated single-file website."""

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
        "link[href]",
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

    require(not re.search(r"@import\b", html, re.IGNORECASE), "CSS @import found")
    require(
        not re.search(r"url\(\s*['\"]?(?:https?:)?//", html, re.IGNORECASE),
        "remote CSS url() found",
    )
    require(
        not re.search(r"<link\b", html, re.IGNORECASE),
        "link element found; the page must be self-contained",
    )
    for needle in FORBIDDEN_JS:
        require(needle not in html, f"network-capable JavaScript found: {needle}")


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

        csp = soup.find("meta", attrs={"http-equiv": "Content-Security-Policy"})
        require(csp is not None, "missing Content-Security-Policy meta tag")
        require("connect-src 'none'" in (csp.get("content") or ""), "CSP does not block connections")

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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
