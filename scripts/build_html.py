#!/usr/bin/env python3
"""Build the self-contained website plus PWA assets from committed data.

Input:
    data/trains.json
    data/changelog.json
    data/source.json
    templates/index.html
    templates/styles.css
    templates/app.js
    templates/manifest.webmanifest
    templates/sw.js
    assets/*

Output:
    dist/index.html
    dist/manifest.webmanifest
    dist/sw.js
    dist/<icon assets>
    dist/CNAME
    dist/.nojekyll
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
TEMPLATE_DIR = ROOT / "templates"
ASSETS_DIR = ROOT / "assets"
DIST_DIR = ROOT / "dist"
MANIFEST_NAME = "manifest.webmanifest"
SW_NAME = "sw.js"

CNAME = "zugliste.de"
DEFAULT_SOURCE_URL = "https://de.wikipedia.org/wiki/Liste_benannter_IC/ICE-Fahrzeuge"
DEFAULT_LICENSE = "CC BY-SA 4.0"
DEFAULT_LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
REPOSITORY_URL = "https://github.com/ubergesundheit/zugliste.de"
COMMITS_URL = f"{REPOSITORY_URL}/commits/main"

SERIES_LINKS = {
    "Baureihe 401": {"label": "ICE 1", "url": "https://de.wikipedia.org/wiki/ICE_1"},
    "Baureihe 402": {"label": "ICE 2", "url": "https://de.wikipedia.org/wiki/ICE_2"},
    "Baureihe 403": {
        "label": "ICE 3 (Baureihe 403)",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_403_(1997)",
    },
    "Baureihe 406": {
        "label": "ICE 3M/ICE 3MF (Baureihe 406)",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_406",
    },
    "Baureihe 407": {
        "label": "ICE 3 Velaro D (Baureihe 407)",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_407",
    },
    "Baureihe 408": {
        "label": "ICE 3 Neo (Baureihe 408)",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_408",
    },
    "Baureihe 4011": {"label": "ICE T (Baureihe 4011, ÖBB)", "url": "https://de.wikipedia.org/wiki/ICE_T"},
    "Baureihe 411": {"label": "ICE T (Baureihe 411)", "url": "https://de.wikipedia.org/wiki/ICE_T"},
    "Baureihe 412": {"label": "ICE 4 (Baureihe 412)", "url": "https://de.wikipedia.org/wiki/ICE_4"},
    "Baureihe 415": {"label": "ICE T (Baureihe 415)", "url": "https://de.wikipedia.org/wiki/ICE_T"},
    "Baureihe 605": {
        "label": "ICE TD (Baureihe 605)",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_605",
    },
    "ICE 1": {"label": "ICE 1", "url": "https://de.wikipedia.org/wiki/ICE_1"},
    "ICE 2": {"label": "ICE 2", "url": "https://de.wikipedia.org/wiki/ICE_2"},
    "ICE 3": {
        "label": "ICE 3",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_403_(1997)",
    },
    "ICE 3M": {
        "label": "ICE 3M",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_406",
    },
    "ICE 3MF": {
        "label": "ICE 3MF",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_406",
    },
    "ICE 3 Neo": {
        "label": "ICE 3 Neo",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_408",
    },
    "ICE 4": {"label": "ICE 4", "url": "https://de.wikipedia.org/wiki/ICE_4"},
    "ICE T": {"label": "ICE T", "url": "https://de.wikipedia.org/wiki/ICE_T"},
    "ICE TD": {
        "label": "ICE TD",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_605",
    },
    "ICE-TD": {
        "label": "ICE TD",
        "url": "https://de.wikipedia.org/wiki/DB-Baureihe_605",
    },
    "ICE L": {"label": "ICE L", "url": "https://de.wikipedia.org/wiki/ICE_L"},
    "IC2": {
        "label": "Intercity 2 (Twindexx / KISS)",
        "url": "https://de.wikipedia.org/wiki/Intercity_2_(Deutsche_Bahn)",
    },
}

_ICE_1 = {
    "baureihe": "Baureihe 401",
    "vmax": "280 km/h",
    "hersteller": "AEG, ABB, Henschel, Krauss-Maffei, Krupp, Siemens u. a.",
}
_ICE_2 = {
    "baureihe": "Baureihe 402",
    "vmax": "280 km/h",
    "hersteller": "Siemens, Adtranz u. a.",
}
_ICE_3 = {
    "baureihe": "Baureihe 403",
    "vmax": "330 km/h",
    "hersteller": "Siemens, Bombardier",
}
_ICE_3M = {
    "baureihe": "Baureihe 406",
    "vmax": "330 km/h (~) · 220 km/h (=)",
    "hersteller": "Siemens, Bombardier",
}
_ICE_3_VELARO_D = {
    "baureihe": "Baureihe 407",
    "vmax": "320 km/h (~) · 200 km/h (=)",
    "hersteller": "Siemens",
}
_ICE_3_NEO = {
    "baureihe": "Baureihe 408",
    "vmax": "320 km/h (~) · 200 km/h (=)",
    "hersteller": "Siemens",
}
_ICE_T = {
    "vmax": "230 km/h",
    "hersteller": "Siemens, Bombardier, Alstom",
}
_ICE_4 = {
    "baureihe": "Baureihe 412",
    "vmax": "265 km/h (412.0/412.4) · 250 km/h (412.2)",
    "hersteller": "Siemens Mobility, Bombardier",
}
_ICE_TD = {
    "baureihe": "Baureihe 605",
    "vmax": "200 km/h",
    "hersteller": "Siemens Verkehrstechnik, Bombardier",
}
_ICE_L = {
    "baureihe": "Baureihe 105",
    "vmax": "230 km/h",
    "hersteller": "Talgo",
}

SERIES_DETAILS: dict[str, dict[str, str]] = {
    "Baureihe 401": _ICE_1,
    "ICE 1": _ICE_1,
    "Baureihe 402": _ICE_2,
    "ICE 2": _ICE_2,
    "Baureihe 403": _ICE_3,
    "ICE 3": _ICE_3,
    "Baureihe 406": _ICE_3M,
    "ICE 3M": _ICE_3M,
    "ICE 3MF": _ICE_3M,
    "Baureihe 407": _ICE_3_VELARO_D,
    "ICE 3 Velaro D": _ICE_3_VELARO_D,
    "Baureihe 408": _ICE_3_NEO,
    "ICE 3 Neo": _ICE_3_NEO,
    "Baureihe 4011": {"baureihe": "Baureihe 4011", **_ICE_T},
    "Baureihe 411": {"baureihe": "Baureihe 411", **_ICE_T},
    "Baureihe 411 1. Serie": {"baureihe": "Baureihe 411 1. Serie", **_ICE_T},
    "Baureihe 411 2. Serie": {"baureihe": "Baureihe 411 2. Serie", **_ICE_T},
    "Baureihe 415": {"baureihe": "Baureihe 415", **_ICE_T},
    "ICE T": _ICE_T,
    "Baureihe 412": _ICE_4,
    "Baureihe 412 lang": {"vmax": "265 km/h"},
    "Baureihe 412 kurz": {"vmax": "250 km/h"},
    "ICE 4": _ICE_4,
    "Baureihe 605": _ICE_TD,
    "ICE TD": _ICE_TD,
    "ICE-TD": _ICE_TD,
    "ICE L": _ICE_L,
    "IC2-Twindexx": {
        "baureihe": "Bombardier Twindexx Vario",
        "vmax": "160 km/h",
        "hersteller": "Bombardier Transportation",
    },
    "IC2-KISS": {
        "baureihe": "Stadler KISS",
        "vmax": "200 km/h",
        "hersteller": "Stadler Rail",
    },
}


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def format_de(value: str | None) -> str:
    if not value:
        return "unbekannt"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    return parsed.strftime("%d.%m.%Y um %H:%M UTC")


def format_day_de(value: str | None) -> str:
    if not value:
        return "unbekannt"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    return parsed.strftime("%d.%m.%Y")


def json_for_script(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return (
        encoded.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def oldid_url(revision: int | None) -> str:
    if not revision:
        return DEFAULT_SOURCE_URL
    return f"https://de.wikipedia.org/w/index.php?oldid={int(revision)}"


def render_sources(sources: list[dict[str, Any]], main_title: str) -> str:
    if not sources:
        return ""
    items: list[str] = []
    for source in sources:
        title = str(source.get("title") or "").strip()
        url = str(source.get("url") or "").strip()
        revision = source.get("revision")
        if not title or not url:
            continue
        label = title + " (Hauptartikel)" if title == main_title else title
        href = oldid_url(revision) if revision else url
        timestamp = format_day_de(source.get("revision_timestamp"))
        revision_text = f"Revision {revision}" if revision else "ohne Revision"
        if timestamp != "unbekannt":
            revision_text += f" · {timestamp}"
        items.append(
            "<li>"
            f'<a href="{html.escape(href, quote=True)}" rel="noopener noreferrer">'
            f"{html.escape(label)}</a>"
            f' <span class="source-meta">{html.escape(revision_text)}</span>'
            "</li>"
        )
    if not items:
        return ""
    return (
        '<details class="source-list">'
        f"<summary>Alle Quellseiten ({len(items)})</summary>"
        f"<ul>{''.join(items)}</ul>"
        "</details>"
    )


def render_change_list(title: str, items: list[str]) -> str:
    if not items:
        return ""
    entries = "".join(f"<li>{html.escape(item)}</li>" for item in items)
    return (
        "<details>"
        f"<summary>{html.escape(title)} ({len(items)})</summary>"
        f"<ul>{entries}</ul>"
        "</details>"
    )


def render_changelog(entries: list[dict[str, Any]]) -> str:
    if not entries:
        return '<li class="changelog-empty">Noch keine Datenänderungen erfasst.</li>'

    parts: list[str] = []
    for entry in reversed(entries):
        counts = entry.get("counts") or {}
        summary = entry.get("summary") or "Daten aktualisiert."
        revision = entry.get("source_revision")
        revision_html = ""
        if revision:
            revision_html = (
                ' · <a href="'
                + html.escape(oldid_url(revision), quote=True)
                + '">Revision '
                + html.escape(str(revision))
                + "</a>"
            )
        details = "".join(
            (
                render_change_list("Hinzugefügt", entry.get("added") or []),
                render_change_list("Entfernt", entry.get("removed") or []),
                render_change_list("Geändert", entry.get("changed") or []),
            )
        )
        details_html = f'<div class="change-lists">{details}</div>' if details else ""
        parts.append(
            "<li>"
            f'<p class="change-summary"><time datetime="{html.escape(str(entry.get("changed_at", "")), quote=True)}">'
            f'{html.escape(format_de(entry.get("changed_at")))}</time> · '
            f"{html.escape(summary)}"
            f"{revision_html}</p>"
            f'<p class="change-counts">Bestand: {int(counts.get("total", 0))} Einträge'
            f' · {int(counts.get("added", 0))} hinzugefügt'
            f' · {int(counts.get("removed", 0))} entfernt'
            f' · {int(counts.get("changed", 0))} geändert</p>'
            f"{details_html}"
            "</li>"
        )
    return "".join(parts)


def main() -> int:
    try:
        dataset = load_json(DATA_DIR / "trains.json")
        changelog = load_json(DATA_DIR / "changelog.json")
        source = load_json(DATA_DIR / "source.json")
    except FileNotFoundError as error:
        print(f"error: missing data file: {error.filename}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as error:
        print(f"error: invalid JSON: {error}", file=sys.stderr)
        return 1

    records = dataset.get("records") or []
    if not records:
        print("error: trains.json contains no records", file=sys.stderr)
        return 1

    template = (TEMPLATE_DIR / "index.html").read_text(encoding="utf-8")
    styles = (TEMPLATE_DIR / "styles.css").read_text(encoding="utf-8")
    script = (TEMPLATE_DIR / "app.js").read_text(encoding="utf-8")

    source_url = source.get("page_url") or DEFAULT_SOURCE_URL
    license_name = source.get("license") or DEFAULT_LICENSE
    license_url = source.get("license_url") or DEFAULT_LICENSE_URL
    revision = source.get("revision")
    revision_timestamp = source.get("revision_timestamp")
    fetched_at = source.get("fetched_at") or dataset.get("metadata", {}).get("generated_at")
    entries = changelog.get("entries") or []

    sources = source.get("sources") or [
        {
            "title": source.get("page_title") or "Liste benannter IC/ICE-Fahrzeuge",
            "url": source_url,
            "revision": revision,
            "revision_timestamp": revision_timestamp,
        }
    ]
    embedded_sources = [
        {
            "title": item.get("title"),
            "url": item.get("url"),
            "revision": item.get("revision"),
        }
        for item in sources
        if item.get("title") and item.get("url")
    ]

    excluded = {"source_timestamp", "name_normalized"}
    embedded_records = [
        {key: value for key, value in record.items() if key not in excluded}
        for record in records
    ]
    payload = {
        "source": {
            "page_title": source.get("page_title") or "Liste benannter IC/ICE-Fahrzeuge",
            "page_url": source_url,
            "revision": revision,
            "license": license_name,
            "license_url": license_url,
            "sources": embedded_sources,
        },
        "records": embedded_records,
        "series_links": SERIES_LINKS,
        "series_details": SERIES_DETAILS,
    }

    changelog_html = render_changelog(entries)
    replacement = {
        "{{STYLES}}": styles,
        "{{SCRIPT}}": script,
        "{{DATA_JSON}}": json_for_script(payload),
        "{{CHANGELOG_ITEMS}}": changelog_html,
        "{{SOURCE_URL}}": html.escape(source_url, quote=True),
        "{{REPOSITORY_URL}}": html.escape(REPOSITORY_URL, quote=True),
        "{{COMMITS_URL}}": html.escape(COMMITS_URL, quote=True),
        "{{LICENSE_URL}}": html.escape(license_url, quote=True),
        "{{LICENSE}}": html.escape(license_name),
        "{{REVISION}}": html.escape(str(revision or "unbekannt")),
        "{{REVISION_URL}}": html.escape(oldid_url(revision), quote=True),
        "{{REVISION_DATE}}": html.escape(format_de(revision_timestamp)),
        "{{REVISION_DAY}}": html.escape(format_day_de(revision_timestamp)),
        "{{FETCHED_AT}}": html.escape(format_de(fetched_at)),
        "{{FETCHED_AT_ISO}}": html.escape(str(fetched_at or ""), quote=True),
        "{{RECORD_COUNT}}": str(len(records)),
        "{{CHANGELOG_COUNT}}": str(len(entries)),
        "{{SOURCE_TITLE}}": html.escape(source.get("page_title") or "Liste benannter IC/ICE-Fahrzeuge"),
        "{{SOURCE_LIST}}": render_sources(
            sources,
            source.get("page_title") or "Liste benannter IC/ICE-Fahrzeuge",
        ),
    }

    def replace_placeholder(match: re.Match[str]) -> str:
        key = match.group(0)
        return replacement.get(key, key)

    output = re.sub(r"\{\{[A-Z0-9_]+\}\}", replace_placeholder, template)

    if "{{" in output:
        leftovers = [part.split("}}", 1)[0] + "}}" for part in output.split("{{")[1:]]
        print(f"error: unreplaced template placeholders: {', '.join(leftovers[:5])}", file=sys.stderr)
        return 1

    manifest = (TEMPLATE_DIR / MANIFEST_NAME).read_text(encoding="utf-8")
    json.loads(manifest)
    sw_template = (TEMPLATE_DIR / SW_NAME).read_text(encoding="utf-8")
    asset_files = sorted(path for path in ASSETS_DIR.iterdir() if path.is_file())
    if not asset_files:
        print(f"error: no PWA assets found in {ASSETS_DIR}", file=sys.stderr)
        return 1

    cache_version = hashlib.sha256(
        (output + "\n" + manifest).encode("utf-8")
    ).hexdigest()[:12]
    sw = sw_template.replace("{{CACHE_VERSION}}", cache_version)
    if "{{" in sw:
        print("error: unreplaced placeholder in sw.js", file=sys.stderr)
        return 1

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    (DIST_DIR / "index.html").write_text(output, encoding="utf-8")
    (DIST_DIR / MANIFEST_NAME).write_text(manifest, encoding="utf-8")
    (DIST_DIR / SW_NAME).write_text(sw, encoding="utf-8")
    for asset in asset_files:
        shutil.copyfile(asset, DIST_DIR / asset.name)
    (DIST_DIR / "CNAME").write_text(CNAME + "\n", encoding="utf-8")
    (DIST_DIR / ".nojekyll").write_text("", encoding="utf-8")

    print(f"built: {DIST_DIR / 'index.html'}")
    print(f"pwa: {MANIFEST_NAME}, {SW_NAME}, {len(asset_files)} assets")
    print(f"records: {len(records)}, changelog entries: {len(entries)}")
    print(f"size: {(DIST_DIR / 'index.html').stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
