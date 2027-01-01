#!/usr/bin/env python3
"""Fetch, parse, normalize and persist the named IC/ICE vehicle list.

The script talks to the MediaWiki API once per run, parses the rendered
``wikitable`` markup, derives status information, and writes:

* ``data/trains.json``    - canonical normalized dataset
* ``data/changelog.json`` - append-only semantic change history
* ``data/source.json``    - source revision metadata
* ``data/.cache/``        - last raw response (git-ignored)

If fetching or parsing fails the committed data is left untouched.
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup, Tag
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / ".cache"

PAGE_TITLE = "Liste benannter IC/ICE-Fahrzeuge"
PAGE_URL = "https://de.wikipedia.org/wiki/Liste_benannter_IC/ICE-Fahrzeuge"
API_URL = "https://de.wikipedia.org/w/api.php"
USER_AGENT = "zugliste.de/1.0 (https://zugliste.de; data update bot)"
LICENSE = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
MAX_CHANGE_RATIO = 0.5
MIN_RECORDS_FOR_GUARD = 50


@dataclass(frozen=True)
class Source:
    """A registered Wikipedia page that contributes named trains."""

    slug: str
    title: str
    url: str
    parser: str = "vehicle"
    vehicle_type: str | None = None
    series: str | None = None
    series_from_section: bool = False
    subseries_by_section: tuple[tuple[str, str], ...] = ()
    use_last_service: bool = False
    withdrawal_sections: tuple[str, ...] = ()


SOURCES: tuple[Source, ...] = (
    Source(
        "main",
        PAGE_TITLE,
        PAGE_URL,
        parser="main",
    ),
    Source(
        "intercity-2",
        "Intercity 2 (Deutsche Bahn)",
        "https://de.wikipedia.org/wiki/Intercity_2_(Deutsche_Bahn)",
        parser="ic2",
        vehicle_type="IC2",
    ),
    Source(
        "ice-4",
        "ICE 4",
        "https://de.wikipedia.org/wiki/ICE_4",
        vehicle_type="ICE 4",
        series="Baureihe 412",
        subseries_by_section=(
            ("Baureihe 412.0", "Baureihe 412 lang"),
            ("Baureihe 412.2", "Baureihe 412 kurz"),
            ("Baureihe 412.4", "Baureihe 412 lang"),
        ),
    ),
    Source(
        "br-403",
        "DB-Baureihe 403 (1997)",
        "https://de.wikipedia.org/wiki/DB-Baureihe_403_(1997)",
        vehicle_type="ICE 3",
        series="Baureihe 403",
    ),
    Source(
        "br-406",
        "DB-Baureihe 406",
        "https://de.wikipedia.org/wiki/DB-Baureihe_406",
        vehicle_type="ICE 3M",
        series="Baureihe 406",
        use_last_service=True,
    ),
    Source(
        "br-407",
        "DB-Baureihe 407",
        "https://de.wikipedia.org/wiki/DB-Baureihe_407",
        vehicle_type="ICE 3 Velaro D",
        series="Baureihe 407",
    ),
    Source(
        "br-408",
        "DB-Baureihe 408",
        "https://de.wikipedia.org/wiki/DB-Baureihe_408",
        vehicle_type="ICE 3 Neo",
        series="Baureihe 408",
        subseries_by_section=(
            ("Tz 8001 bis 8016 (1. Abruf 1. Teil)", "1. Abruf 1. Teil"),
            ("Tz 8017 bis 8030 (1. Abruf 2. Teil)", "1. Abruf 2. Teil"),
            ("Tz 8031 bis 8073 (2. Abruf)", "2. Abruf"),
            ("Tz 8074 bis 8090 (3. Abruf)", "3. Abruf"),
        ),
    ),
    Source(
        "ice-l",
        "ICE L",
        "https://de.wikipedia.org/wiki/ICE_L",
        vehicle_type="ICE L",
    ),
    Source(
        "ice-1",
        "ICE 1",
        "https://de.wikipedia.org/wiki/ICE_1",
        vehicle_type="ICE 1",
        series="Baureihe 401",
    ),
    Source(
        "ice-2",
        "ICE 2",
        "https://de.wikipedia.org/wiki/ICE_2",
        vehicle_type="ICE 2",
        series="Baureihe 402",
        use_last_service=True,
    ),
    Source(
        "ice-t",
        "ICE T",
        "https://de.wikipedia.org/wiki/ICE_T",
        vehicle_type="ICE T",
        series_from_section=True,
        withdrawal_sections=("Baureihe 415",),
    ),
)

SOURCE_BY_SLUG = {source.slug: source for source in SOURCES}

SERIES_VEHICLE_TYPES = {
    "Baureihe 408": "ICE 3 Neo",
}

ICE_T_411_FIRST = {f"11{i:02d}" for i in range(1, 33)}
ICE_T_411_SECOND = {f"11{i:02d}" for i in range(51, 85)} | {"1171", "1172", "1173", "1174", "1175", "1176", "1177", "1178", "1180", "1181", "1182", "1183", "1184"}
ICE_T_4011 = {"1190", "1191", "1192"}

SEMANTIC_FIELDS = (
    "name",
    "category",
    "vehicle_type",
    "series",
    "subseries",
    "train_number",
    "cars",
    "location",
    "named_on",
    "valid_from",
    "valid_to",
    "status",
    "remark",
    "section",
)

HEADER_PATTERNS: tuple[tuple[str, str], ...] = (
    ("nummer der namensgebung", "sequence"),
    ("interner zugvorname", "td_name"),
    ("datum der namensgebung", "date"),
    ("zeitraum der anschrift", "date_range"),
    ("veranstaltungsort", "location"),
    ("baureihe", "series"),
    ("beschriftete wagen", "cars"),
    ("triebzug", "train_number"),
    ("wagenpark", "train_number"),
    ("fahrzeuggruppe", "train_number"),
    ("namensgebung", "name"),
    ("indienststellung", "commissioned"),
    ("abnahme", "accepted"),
    ("außerbetriebsetzung", "withdrawn"),
    ("außerbetriebnahme", "withdrawn"),
    ("ausmusterung", "withdrawn"),
    ("letzter einsatz", "last_service"),
    ("bemerkung", "remark"),
    ("name", "name"),
)

DATE_RE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
GERMAN_DATE_RE = re.compile(
    r"(\d{1,2})\.\s*([A-Za-zÄÖÜäöüß]+)\.?\s+(\d{4})"
)
MONTHS = {
    "jan": 1,
    "januar": 1,
    "feb": 2,
    "februar": 2,
    "mär": 3,
    "märz": 3,
    "maerz": 3,
    "apr": 4,
    "april": 4,
    "mai": 5,
    "jun": 6,
    "juni": 6,
    "jul": 7,
    "juli": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "okt": 10,
    "oktober": 10,
    "nov": 11,
    "november": 11,
    "dez": 12,
    "dezember": 12,
}
GERMAN_TRANSLIT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


class ParseError(RuntimeError):
    """Raised when the source article no longer matches expectations."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso_now() -> str:
    return utc_now().isoformat().replace("+00:00", "Z")


def build_session() -> requests.Session:
    retry = Retry(
        total=4,
        connect=4,
        read=4,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def api_get(session: requests.Session, params: dict[str, str]) -> dict[str, Any]:
    response = session.get(
        API_URL,
        params={**params, "format": "json", "formatversion": "2"},
        timeout=(10, 60),
    )
    response.raise_for_status()
    payload = response.json()
    if "error" in payload:
        raise ParseError(f"MediaWiki API error: {payload['error']}")
    return payload


def fetch_source(
    session: requests.Session, source: Source | None = None
) -> tuple[str, int, str]:
    source = source or SOURCES[0]
    parsed = api_get(
        session,
        {
            "action": "parse",
            "page": source.title,
            "prop": "text|revid",
        },
    )["parse"]
    html = parsed.get("text")
    revid = parsed.get("revid")
    if not html or not revid:
        raise ParseError("MediaWiki parse response did not contain text and revid")

    query = api_get(
        session,
        {
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids|timestamp",
            "rvslots": "main",
            "titles": source.title,
            "rvstartid": str(revid),
            "rvlimit": "1",
        },
    )
    pages = query.get("query", {}).get("pages", [])
    revisions = pages[0].get("revisions", []) if pages else []
    if not revisions:
        raise ParseError("MediaWiki query response did not contain revision metadata")
    timestamp = revisions[0]["timestamp"]

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / f"{source.slug}.html").write_text(html, encoding="utf-8")
    (CACHE_DIR / f"{source.slug}.json").write_text(
        json.dumps(
            {
                "page_title": source.title,
                "page_url": source.url,
                "revid": revid,
                "timestamp": timestamp,
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return html, int(revid), timestamp

def clean_text(value: str) -> str:
    value = value.replace("\xa0", " ").replace("\u00ad", "").replace("\u200b", "")
    value = value.replace("\ufeff", "")
    value = re.sub(r"\s+", " ", value)
    value = re.sub(r"\s+([,.;:!?])", r"\1", value)
    value = re.sub(r"\s*\/\s*", "/", value)
    value = re.sub(r"\s+\)", ")", value)
    value = value.replace("„ ", "„").replace(" “", "“")
    return value.strip()


def extract_text(cell: Tag) -> str:
    for selector in (
        "sup.reference",
        "sup",
        ".reference",
        "style",
        "script",
        "figure",
        "img",
        ".thumb",
        ".mw-editsection",
        "noscript",
        ".noprint",
        ".sortkey",
        ".metadata",
    ):
        for element in cell.select(selector):
            element.decompose()
    return clean_text(cell.get_text(" ", strip=True))


def normalize_header(text: str) -> str:
    text = re.sub(r"\[[^\]]*\]", " ", text)
    return clean_text(text).casefold()


def map_header(label: str) -> str | None:
    label = normalize_header(label)
    has_name = "namensgebung" in label or re.search(r"\bname\b", label) is not None
    has_vehicle = any(
        marker in label for marker in ("triebzug", "fahrzeuggruppe", "wagenpark")
    )
    if "beschriftete wagen" in label and "triebzug" in label:
        return "train_and_cars"
    if "beschriftete wagen" in label:
        return "cars"
    if has_name and has_vehicle:
        return "train_name"
    if "wagenpark" in label:
        return "train_number"
    if "triebzug" in label and "nummer" in label:
        return "train_number"
    if label in {"triebzug", "fahrzeuggruppe"}:
        return "train_number"
    for needle, key in HEADER_PATTERNS:
        if needle in label:
            return key
    return None


def read_table(table: Tag) -> tuple[list[str], list[dict[str, str]]]:
    """Return canonical headers and rows, expanding rowspans."""
    trs = table.find_all("tr")
    if not trs:
        return [], []

    span: dict[tuple[int, int], str] = {}
    grid: list[list[str]] = []

    for row_index, tr in enumerate(trs):
        cells: list[str] = []
        column = 0
        for cell in tr.find_all(["td", "th"], recursive=False):
            while (row_index, column) in span:
                cells.append(span[(row_index, column)])
                column += 1
            text = extract_text(cell)
            try:
                rowspan = max(1, int(cell.get("rowspan", 1)))
            except (TypeError, ValueError):
                rowspan = 1
            try:
                colspan = max(1, int(cell.get("colspan", 1)))
            except (TypeError, ValueError):
                colspan = 1
            for dr in range(rowspan):
                for dc in range(colspan):
                    if dr == 0 and dc == 0:
                        continue
                    span[(row_index + dr, column + dc)] = text
            for _ in range(colspan):
                cells.append(text)
            column += colspan
        while (row_index, column) in span:
            cells.append(span[(row_index, column)])
            column += 1
        grid.append(cells)

    raw_headers = grid[0]
    mapped: list[str | None] = [map_header(header) for header in raw_headers]

    rows: list[dict[str, str]] = []
    for raw_row in grid[1:]:
        row: dict[str, str] = {}
        for index, key in enumerate(mapped):
            if key is None:
                continue
            value = raw_row[index] if index < len(raw_row) else ""
            row[key] = clean_text(value)
        rows.append(row)
    headers = [key for key in mapped if key]
    return headers, rows


def date_matches(value: str) -> list[tuple[int, date]]:
    found: list[tuple[int, date]] = []
    for match in DATE_RE.finditer(value):
        day, month, year = (int(part) for part in match.groups())
        try:
            found.append((match.start(), date(year, month, day)))
        except ValueError:
            continue
    if found:
        return sorted(found)
    for match in GERMAN_DATE_RE.finditer(value):
        day = int(match.group(1))
        month_name = match.group(2).casefold().rstrip(".")
        month = MONTHS.get(month_name)
        year = int(match.group(3))
        if month is None:
            continue
        try:
            found.append((match.start(), date(year, month, day)))
        except ValueError:
            continue
    return sorted(found)


def parse_date_range(value: str) -> tuple[str | None, str | None]:
    matches = date_matches(value or "")
    if not matches:
        return None, None
    dates = [item[1] for item in matches]
    if len(dates) == 1:
        lower = (value or "").casefold()
        before = lower[: matches[0][0]]
        if "bis" in before and not any(word in before for word in ("von", "ab", "seit")):
            return None, dates[0].isoformat()
        return dates[0].isoformat(), None
    return dates[0].isoformat(), dates[1].isoformat()


def clean_train_number(value: str) -> str | None:
    value = clean_text(value)
    value = re.sub(r"^(triebzug|tz)\s*", "", value, flags=re.IGNORECASE)
    return value or None


def split_train_and_cars(value: str) -> tuple[str | None, str | None]:
    value = clean_text(value)
    if not value or value == "–":
        return None, None
    parts = value.split(" ", 1)
    train_number = clean_train_number(parts[0])
    cars = parts[1].strip() if len(parts) > 1 else None
    return train_number, cars or None


def split_series(value: str) -> tuple[str | None, str | None]:
    value = clean_text(value)
    if not value:
        return None, None
    match = re.search(r"\(([^()]+)\)\s*$", value)
    vehicle_type = clean_text(match.group(1)) if match else None
    series = clean_text(value[: match.start()]) if match else value
    return series or None, vehicle_type or None


TRAIN_CELL_RE = re.compile(
    r"^\s*(?i:Tz|Triebzug(?:nummer)?|Fahrzeuggruppe)?\s*(\d{3,4})"
    r"(?:\s+(g|I|II|III)(?=\s|$|[,;–-]))?\s*"
)
PAREN_RE = re.compile(r"\s*\(([^()]*)\)")
NAME_INFO_RE = re.compile(
    r"(?:seit|von|vom|bis|ab|aktiv|inaktiv|ausgemustert|Redesign|Name von|\b(?:19|20)\d{2}\b)",
    re.IGNORECASE,
)
YEAR_RANGE_RE = re.compile(r"(?:von|vom|ab)?\s*((?:19|20)\d{2})\s*(?:bis|–|-)\s*((?:19|20)\d{2})")
SINCE_YEAR_RE = re.compile(r"(?:seit|ab)\s+((?:19|20)\d{2})", re.IGNORECASE)
UNTIL_YEAR_RE = re.compile(r"bis\s+((?:19|20)\d{2})", re.IGNORECASE)
MONTH_YEAR_RE = re.compile(r"([A-Za-zÄÖÜäöüß]+)\.?\s+((?:19|20)\d{2})")

IC2_REMARK_RE = re.compile(
    r"\s+(?:Von|Die|Der|Das|War|Bespannt|bespannt|Erster|erster|Verbleib|Am|Im|Seit|Ab)\b"
)
IC2_REJECT_RE = re.compile(
    r"^(?:Die|Der|Das|War|Bespannt|bespannt|Erster|erster|Verbleib|Von|Am|Im|Seit|Ab)\b"
)

REGION_MARKERS = (
    "nationalpark",
    "naturpark",
    "biospharengebiet",
    "region",
    "metropole",
    "freistaat",
    "rheinland",
    "ruhr",
    "sachsen",
    "bayern",
    "schleswig",
    "holstein",
    "baden",
    "wurttemberg",
    "allgau",
    "europa",
    "deutschland",
    "schwabische alb",
    "wattenmeer",
    "schonbuch",
    "sachsische schweiz",
    "steiermark",
    "matterhorn",
    "zurichsee",
    "chiemsee",
    "bodensee",
    "euregio",
    "maas-rhein",
    "oberer neckar",
    "lahntal",
    "wetterau",
    "hegau",
    "bodetal",
    "remstal",
    "magdeburger borde",
    "leipziger neuseenland",
    "christmas train",
    "knuffingen",
    "elbland",
    "ostseekuste",
)

REGION_EXACT = {"alb", "gau", "spree"}

IGNORED_NAME_KEYS = {"reserve", "ohne namen", "unbenannt", "testfahrzeug"}


def first_date(value: str) -> str | None:
    matches = date_matches(value or "")
    return matches[0][1].isoformat() if matches else None


def last_date(value: str) -> str | None:
    matches = date_matches(value or "")
    return matches[-1][1].isoformat() if matches else None


def parse_name_info(value: str) -> tuple[str | None, str | None]:
    """Parse the parenthetical name date/status of a vehicle table cell."""
    if not value:
        return None, None

    dates = date_matches(value)
    if dates:
        valid_from, valid_to = parse_date_range(value)
        if valid_to is None:
            until_year = UNTIL_YEAR_RE.search(value)
            if until_year:
                valid_to = f"{until_year.group(1)}-12-31"
        return valid_from, valid_to

    year_range = YEAR_RANGE_RE.search(value)
    if year_range:
        return f"{year_range.group(1)}-01-01", f"{year_range.group(2)}-12-31"

    since_year = SINCE_YEAR_RE.search(value)
    if since_year:
        return f"{since_year.group(1)}-01-01", None

    until_year = UNTIL_YEAR_RE.search(value)
    if until_year:
        return None, f"{until_year.group(1)}-12-31"

    month_year = MONTH_YEAR_RE.search(value)
    if month_year:
        month = MONTHS.get(month_year.group(1).casefold().rstrip("."))
        if month:
            return f"{month_year.group(2)}-{month:02d}-01", None

    return None, None


def split_vehicle_cell(
    value: str, *, extract_train: bool
) -> tuple[str | None, list[tuple[str, str]]]:
    """Split a combined train/name cell into name segments and their date info."""
    text = clean_text(value)
    train_number: str | None = None
    if extract_train:
        match = TRAIN_CELL_RE.match(text)
        if match:
            train_number = match.group(1)
            text = text[match.end() :].strip()
    if not text:
        return train_number, []

    segments: list[tuple[str, str]] = []
    position = 0
    found_info = False
    for match in PAREN_RE.finditer(text):
        info = match.group(1)
        if not NAME_INFO_RE.search(info):
            continue
        found_info = True
        name = clean_text(text[position : match.start()]).strip(" ,;–-")
        if name:
            segments.append((name, info))
        position = match.end()

    tail = clean_text(text[position:]).strip(" ,;–-")
    if tail:
        segments.append((tail, ""))
    elif not segments and not found_info:
        whole = clean_text(text).strip(" ,;–-")
        if whole:
            segments.append((whole, ""))
    return train_number, segments


def clean_ic2_name(value: str) -> str | None:
    """Extract the name from an Intercity-2 cell that also contains remarks."""
    text = clean_text(value)
    if not text:
        return None
    name = clean_text(IC2_REMARK_RE.split(text, maxsplit=1)[0]).strip(" ,;–-")
    if not name or not name[0].isupper() or IC2_REJECT_RE.match(name):
        return None
    return name


def name_key(name: str) -> str:
    value = re.sub(r"[‐‑‒–—―−]", " ", clean_text(name).casefold())
    value = ascii_fold(value)
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def infer_category(name: str, known_categories: dict[str, str]) -> str:
    key = name_key(name)
    if key in known_categories:
        return known_categories[key]
    if key in REGION_EXACT or any(marker in key for marker in REGION_MARKERS):
        return "region"
    return "gemeinde"


def is_ignored_name(name: str) -> bool:
    key = name_key(name)
    return key in IGNORED_NAME_KEYS or key.startswith("testfahrzeug")


def related_name_keys(left: str, right: str) -> bool:
    left_words = left.split()
    right_words = right.split()
    if not left_words or not right_words:
        return False
    shorter, longer = (
        (left_words, right_words)
        if len(left_words) <= len(right_words)
        else (right_words, left_words)
    )
    return longer[: len(shorter)] == shorter


def compatible_vehicle(
    candidate: dict[str, Any], existing: dict[str, Any]
) -> bool:
    candidate_series = candidate.get("series")
    existing_series = existing.get("series")
    if candidate_series and existing_series:
        return candidate_series == existing_series
    candidate_type = candidate.get("vehicle_type")
    existing_type = existing.get("vehicle_type")
    if candidate_type and existing_type:
        return candidate_type == existing_type
    return True


def train_number_variants(train_number: str | None) -> set[str]:
    """Return equivalent Baureihe train-number spellings (e.g. 710 and 4710)."""
    value = clean_train_number(train_number or "")
    if not value:
        return set()
    variants = {value}
    if re.fullmatch(r"4\d{3}", value):
        variants.add(value[1:])
    elif re.fullmatch(r"\d{3}", value):
        variants.add("4" + value)
    return variants


def ranges_overlap(
    left_from: str | None,
    left_to: str | None,
    right_from: str | None,
    right_to: str | None,
) -> bool:
    if not left_from and not left_to:
        return True
    if not right_from and not right_to:
        return True
    left_end = left_to or "9999-12-31"
    right_end = right_to or "9999-12-31"
    left_start = left_from or "0000-01-01"
    right_start = right_from or "0000-01-01"
    return left_start <= right_end and right_start <= left_end


def merge_source_records(
    records: list[dict[str, Any]], candidates: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Merge source-specific candidates into the canonical records."""
    by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_train: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        key = name_key(record.get("name") or "")
        train_number = record.get("train_number") or ""
        by_key[(key, train_number)].append(record)
        if key:
            by_name[key].append(record)
        for variant in train_number_variants(train_number):
            by_train[variant].append(record)

    enrich_fields = (
        "vehicle_type",
        "series",
        "subseries",
        "cars",
        "location",
        "named_on",
        "valid_from",
        "valid_to",
        "remark",
    )

    for candidate in candidates:
        train_number = candidate.get("train_number") or ""
        key = name_key(candidate.get("name") or "")
        matches: list[dict[str, Any]] = []
        if not key and train_number:
            for variant in train_number_variants(train_number):
                for existing in by_train.get(variant, []):
                    if compatible_vehicle(candidate, existing):
                        matches.append(existing)
        elif key:
            matches = by_key.get((key, train_number), [])
            if not matches and train_number:
                for variant in train_number_variants(train_number):
                    for existing in by_train.get(variant, []):
                        if not related_name_keys(
                            key,
                            name_key(existing.get("name") or ""),
                        ):
                            continue
                        same_spelling = existing.get("train_number") == train_number
                        same_series = (
                            candidate.get("series")
                            and existing.get("series")
                            and candidate["series"] == existing["series"]
                        )
                        if same_spelling or same_series:
                            matches.append(existing)
            if not matches and not train_number:
                matches = by_name.get(key, [])
        match = next(
            (
                existing
                for existing in matches
                if ranges_overlap(
                    existing.get("valid_from"),
                    existing.get("valid_to"),
                    candidate.get("valid_from"),
                    candidate.get("valid_to"),
                )
            ),
            None,
        )
        if match is not None:
            for field in enrich_fields:
                if not match.get(field) and candidate.get(field):
                    match[field] = candidate[field]
            continue

        records.append(candidate)
        by_key[(key, train_number)].append(candidate)
        if key:
            by_name[key].append(candidate)
        for variant in train_number_variants(train_number):
            by_train[variant].append(candidate)

    return records


def ascii_fold(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    return value.encode("ascii", "ignore").decode("ascii")


def search_variants(name: str) -> list[str]:
    base = clean_text(name).casefold().replace("ß", "ss")
    variants = {base}
    variants.add(ascii_fold(base))
    variants.add(ascii_fold(base.translate(GERMAN_TRANSLIT)))
    for variant in list(variants):
        variants.add(re.sub(r"[^a-z0-9]+", " ", variant).strip())
    return sorted(variant for variant in variants if variant)


def name_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_fold(name).casefold()).strip("-")
    return slug[:48] or "name"


def stable_id(
    section_key: str,
    name: str,
    train_number: str | None,
    valid_from: str | None,
    sequence: str | None,
    used: set[str],
) -> str:
    parts = [section_key, name_slug(name)]
    if train_number:
        parts.append(re.sub(r"[^A-Za-z0-9]+", "", train_number))
    if valid_from:
        parts.append(valid_from)
    if sequence:
        parts.append(sequence)
    base = "-".join(parts)
    identifier = base
    counter = 2
    while identifier in used:
        identifier = f"{base}-{counter}"
        counter += 1
    used.add(identifier)
    return identifier


def ice_t_subseries(series: str | None, train_number: str | None) -> tuple[str | None, str | None]:
    if series != "Baureihe 411":
        return series, None
    number = clean_train_number(train_number or "")
    if number in ICE_T_4011:
        return "Baureihe 4011", None
    if number in ICE_T_411_FIRST:
        return "Baureihe 411", "Baureihe 411 1. Serie"
    if number in ICE_T_411_SECOND:
        return "Baureihe 411", "Baureihe 411 2. Serie"
    return series, None


def make_record(
    *,
    name: str | None,
    section: str,
    section_key: str,
    category: str,
    status: str = "current",
    sequence: str | None = None,
    date_value: str | None = None,
    date_range: str | None = None,
    location: str | None = None,
    series_text: str | None = None,
    subseries: str | None = None,
    train_number: str | None = None,
    train_and_cars: str | None = None,
    cars: str | None = None,
    remark: str | None = None,
    vehicle_type: str | None = None,
    explicit_valid_from: str | None = None,
    explicit_valid_to: str | None = None,
    used_ids: set[str] | None = None,
    allow_unnamed: bool = False,
) -> dict[str, Any] | None:
    name = clean_text(name or "").strip("|").strip() or None

    if train_and_cars:
        train_number, cars = split_train_and_cars(train_and_cars)

    normalized_train = clean_train_number(train_number or "")
    train_digits = re.sub(r"\D", "", normalized_train or "") or None
    if not name and not (allow_unnamed and train_digits):
        return None

    if sequence:
        sequence = re.sub(r"\D", "", sequence) or None

    if date_range:
        valid_from, valid_to = parse_date_range(date_range)
    else:
        valid_from, valid_to = parse_date_range(date_value or "")

    if explicit_valid_from is not None:
        valid_from = explicit_valid_from
    if explicit_valid_to is not None:
        valid_to = explicit_valid_to

    series, detected_type = split_series(series_text or "")
    vehicle_type = vehicle_type or detected_type
    if series in SERIES_VEHICLE_TYPES:
        vehicle_type = SERIES_VEHICLE_TYPES[series]
    series, derived_subseries = ice_t_subseries(series, normalized_train)
    if subseries is None:
        subseries = derived_subseries

    if not name:
        category = "unbenannt"
        named_on = None
    else:
        named_on = valid_from

    if category == "ice-td":
        status = "internal"
        vehicle_type = vehicle_type or "ICE TD"

    if category == "ehemalig":
        status = "former"
        remark = remark or "Nicht mehr im aktiven Fahrzeugbestand."

    used_ids = used_ids if used_ids is not None else set()
    id_name = name or "triebzug"
    id_train = train_number if name else normalized_train
    id_from = valid_from if name else None
    record = {
        "id": stable_id(
            section_key,
            id_name,
            id_train,
            id_from,
            sequence,
            used_ids,
        ),
        "name": name,
        "name_normalized": ascii_fold(clean_text(name or "").casefold()),
        "search_terms": search_variants(name or ""),
        "category": category,
        "vehicle_type": vehicle_type,
        "series": series,
        "subseries": subseries,
        "train_number": normalized_train or None,
        "cars": clean_text(cars or "") or None,
        "location": clean_text(location or "") or None,
        "named_on": named_on,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "status": status,
        "remark": clean_text(remark or "") or None,
        "section": section,
        "source_anchor": section_key,
        "source_page": None,
        "source_revision": None,
        "source_timestamp": None,
    }
    if not record["subseries"]:
        record.pop("subseries")
    return record


def find_section(table: Tag) -> tuple[str, str]:
    heading = table.find_previous(["h2", "h3"])
    if heading is None:
        return "Unbekannt", "Unbekannt"
    text = clean_text(heading.get_text(" ", strip=True))
    anchor = heading.get("id") or name_slug(text)
    return text, anchor


def table_kind(headers: list[str]) -> str | None:
    keys = set(headers)
    if "td_name" in keys:
        return "ice_td"
    if "sequence" in keys:
        return "original"
    if "date" in keys:
        return "region"
    if "date_range" in keys and "name" in keys and "series" in keys:
        return "changes"
    return None


def parse_table(table: Tag, used_ids: set[str], warnings: list[str]) -> list[dict[str, Any]]:
    headers, rows = read_table(table)
    kind = table_kind(headers)
    if kind is None:
        return []

    section, anchor = find_section(table)
    section_key = anchor
    records: list[dict[str, Any]] = []

    for row_index, row in enumerate(rows, start=2):
        name = row.get("name") or row.get("td_name") or ""
        if not name:
            warnings.append(f"{section}: row {row_index} has no name; skipped")
            continue

        if kind == "region":
            record = make_record(
                name=name,
                section=section,
                section_key=section_key,
                category="region",
                date_value=row.get("date"),
                location=row.get("location"),
                train_and_cars=row.get("train_and_cars"),
                remark=row.get("remark"),
                used_ids=used_ids,
            )
        elif kind == "original":
            record = make_record(
                name=name,
                section=section,
                section_key=section_key,
                category="gemeinde",
                sequence=row.get("sequence"),
                date_range=row.get("date_range"),
                location=row.get("location"),
                series_text=row.get("series"),
                train_number=row.get("train_number"),
                cars=row.get("cars"),
                remark=row.get("remark"),
                used_ids=used_ids,
            )
        elif kind == "changes":
            record = make_record(
                name=name,
                section=section,
                section_key=section_key,
                category="gemeinde",
                date_range=row.get("date_range"),
                series_text=row.get("series"),
                train_number=row.get("train_number"),
                cars=row.get("cars"),
                remark=row.get("remark"),
                used_ids=used_ids,
            )
        else:  # ice_td
            record = make_record(
                name=name,
                section=section,
                section_key="Namensgebung_ICE-TD",
                category="ice-td",
                train_number=row.get("train_number"),
                remark="Interner Zugvorname; teilweise nur im Führerstand angebracht.",
                used_ids=used_ids,
            )

        if record:
            records.append(record)
        else:
            warnings.append(f"{section}: row {row_index} could not be normalized; skipped")

    return records


def parse_vehicle_table(
    table: Tag,
    source: Source,
    used_ids: set[str],
    warnings: list[str],
    known_categories: dict[str, str],
) -> list[dict[str, Any]]:
    headers, rows = read_table(table)
    if "train_name" not in headers and "name" not in headers:
        return []

    section, anchor = find_section(table)
    series = source.series
    if source.series_from_section:
        section_series = re.search(r"Baureihe\s+\d+", section)
        if section_series:
            series = clean_text(section_series.group(0))
    subseries = next(
        (
            label
            for prefix, label in source.subseries_by_section
            if section.startswith(prefix)
        ),
        None,
    )

    records: list[dict[str, Any]] = []
    for row_index, row in enumerate(rows, start=2):
        if source.parser == "ic2":
            train_number = clean_train_number(row.get("train_number") or "")
            name = clean_ic2_name(row.get("name") or "")
            segments = [(name, "")] if name else []
        elif row.get("train_name"):
            train_number, segments = split_vehicle_cell(
                row["train_name"], extract_train=True
            )
        else:
            train_number = clean_train_number(row.get("train_number") or "")
            _, segments = split_vehicle_cell(row.get("name") or "", extract_train=False)

        train_number = re.sub(r"\D", "", train_number or "") or None
        if not segments and train_number:
            segments = [(None, "")]
        for name, info in segments:
            if name and is_ignored_name(name):
                name = None
                info = ""
            unnamed = not name
            if unnamed and not train_number:
                continue

            if unnamed:
                valid_from = first_date(
                    row.get("commissioned") or row.get("accepted") or ""
                )
                valid_to = None
                category = "unbenannt"
                remark = None
            else:
                valid_from, valid_to = parse_name_info(info)
                category = infer_category(name, known_categories)
                remark = None

            if valid_to is None and source.use_last_service:
                valid_to = first_date(row.get("last_service") or "")
            if valid_to is None and row.get("withdrawn"):
                valid_to = first_date(row.get("withdrawn") or "")
            if (
                valid_to is None
                and source.withdrawal_sections
                and any(section.startswith(prefix) for prefix in source.withdrawal_sections)
            ):
                valid_to = last_date(row.get("commissioned") or row.get("accepted") or "")

            record = make_record(
                name=name,
                section=section,
                section_key=anchor,
                category=category,
                train_number=train_number,
                vehicle_type=source.vehicle_type,
                series_text=series,
                subseries=subseries,
                explicit_valid_from=valid_from,
                explicit_valid_to=valid_to,
                remark=remark,
                used_ids=used_ids,
                allow_unnamed=True,
            )
            if record:
                record["source_page"] = source.title
                records.append(record)
            else:
                warnings.append(
                    f"{source.title} / {section}: row {row_index} could not be normalized"
                )

    return records


def parse_vehicle_article(
    soup: BeautifulSoup,
    source: Source,
    used_ids: set[str],
    warnings: list[str],
    known_categories: dict[str, str],
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for table in soup.select("table.wikitable"):
        records.extend(
            parse_vehicle_table(table, source, used_ids, warnings, known_categories)
        )
    if not records:
        raise ParseError(
            f"{source.title}: no vehicle rows matched; the table layout may have changed"
        )
    return records

def parse_former_names(soup: BeautifulSoup, used_ids: set[str]) -> list[dict[str, Any]]:
    heading = soup.find(id="Ehemalige_Namen")
    if heading is None:
        return []

    parent_classes = heading.parent.get("class") if heading.parent else []
    start = heading.parent if parent_classes and "mw-heading" in parent_classes else heading
    items: list[str] = []
    for sibling in start.next_siblings if start else []:
        if not isinstance(sibling, Tag):
            continue
        classes = sibling.get("class") or []
        if sibling.name in ("h2",) or "mw-heading2" in classes:
            break
        for item in sibling.find_all("li"):
            text = clean_text(item.get_text(" ", strip=True))
            if text:
                items.append(text)

    records: list[dict[str, Any]] = []
    for text in items:
        match = re.match(r"\s*([^:]+):\s*(.*)", text)
        if not match:
            continue
        vehicle_type = clean_text(match.group(1))
        names = re.findall(r"„([^“]+)“", match.group(2))
        if not names:
            names = re.findall(r'"([^"]+)"', match.group(2))
        for name in names:
            record = make_record(
                name=name,
                section="Ehemalige Namen",
                section_key="Ehemalige_Namen",
                category="ehemalig",
                vehicle_type=vehicle_type,
                remark="Nicht mehr im aktiven Fahrzeugbestand.",
                used_ids=used_ids,
            )
            if record:
                records.append(record)
    return records


def semantic_key(record: dict[str, Any]) -> tuple[str, str, str, str]:
    key = name_key(record.get("name") or "")
    if not key:
        return (
            "",
            record.get("train_number") or "",
            record.get("series") or "",
            "",
        )
    return (
        key,
        record.get("train_number") or "",
        record.get("valid_from") or "",
        record.get("valid_to") or "",
    )


def merge_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    order: list[tuple[str, str, str, str]] = []
    for record in records:
        key = semantic_key(record)
        if key not in merged:
            merged[key] = record
            order.append(key)
            continue
        existing = merged[key]
        for field in (
            "vehicle_type",
            "series",
            "subseries",
            "train_number",
            "cars",
            "location",
            "named_on",
            "valid_from",
            "valid_to",
            "remark",
        ):
            if not existing.get(field) and record.get(field):
                existing[field] = record[field]
    return [merged[key] for key in order]


def derive_statuses(records: list[dict[str, Any]], today: str) -> None:
    by_train: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        if record["category"] not in {"gemeinde", "region", "unbenannt"}:
            continue
        if record.get("train_number"):
            by_train[record["train_number"]].append(record)
        else:
            valid_to = record.get("valid_to")
            record["status"] = "former" if valid_to and valid_to <= today else "current"

    for group in by_train.values():
        group.sort(key=lambda item: (item.get("valid_from") or "", item["id"]))
        latest = group[-1]
        for record in group:
            valid_to = record.get("valid_to")
            if valid_to:
                record["status"] = "former" if valid_to <= today else "current"
            elif record is latest:
                record["status"] = "current"
            else:
                record["status"] = "former"

    for record in records:
        if record["category"] == "ice-td":
            record["status"] = "internal"
        elif record["category"] == "ehemalig":
            record["status"] = "former"


def sort_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rank = {"current": 0, "internal": 1, "former": 2}
    return sorted(
        records,
        key=lambda item: (
            rank.get(item["status"], 9),
            item.get("name_normalized")
            or f"~{item.get('train_number') or 'unbekannt'}",
            item.get("valid_from") or "9999-99-99",
            item.get("train_number") or "",
            item["id"],
        ),
    )


def finalize_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = merge_records(records)
    derive_statuses(records, utc_now().date().isoformat())
    records = sort_records(records)
    for record in records:
        record["search_terms"] = sorted(
            set(
                record["search_terms"]
                + ([record["name_normalized"]] if record.get("name_normalized") else [])
                + ([record["train_number"].casefold()] if record.get("train_number") else [])
            )
        )
    return records


def parse_article(
    soup: BeautifulSoup,
    revision: int,
    revision_timestamp: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    used_ids: set[str] = set()
    records: list[dict[str, Any]] = []

    for table in soup.select("table.wikitable"):
        records.extend(parse_table(table, used_ids, warnings))

    if not records:
        raise ParseError("No data tables matched; the page layout may have changed")

    dated_names = {
        record["name_normalized"]
        for record in records
        if record.get("valid_from") or record.get("valid_to")
    }
    for record in parse_former_names(soup, used_ids):
        if record["name_normalized"] not in dated_names:
            records.append(record)

    records = finalize_records(records)
    for record in records:
        record["source_page"] = PAGE_TITLE
        record["source_revision"] = revision
        record["source_timestamp"] = revision_timestamp

    return records, warnings


def display_label(record: dict[str, Any]) -> str:
    parts = [
        record.get("name")
        or f"Triebzug {record.get('train_number') or 'unbekannt'}"
    ]
    if record.get("train_number"):
        parts.append(record["train_number"])
    if record.get("vehicle_type"):
        parts.append(record["vehicle_type"])
    return " · ".join(parts)


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    temporary.replace(path)


def diff_records(
    previous: list[dict[str, Any]],
    current: list[dict[str, Any]],
) -> tuple[list[str], list[str], list[str]]:
    previous_by_id = {record["id"]: record for record in previous}
    current_by_id = {record["id"]: record for record in current}

    added = [
        display_label(current_by_id[key])
        for key in sorted(current_by_id.keys() - previous_by_id.keys())
    ]
    removed = [
        display_label(previous_by_id[key])
        for key in sorted(previous_by_id.keys() - current_by_id.keys())
    ]
    changed = []
    for key in sorted(previous_by_id.keys() & current_by_id.keys()):
        old = previous_by_id[key]
        new = current_by_id[key]
        if any(old.get(field) != new.get(field) for field in SEMANTIC_FIELDS):
            changed.append(display_label(new))
    return added, removed, changed


def has_semantic_changes(
    previous: list[dict[str, Any]],
    current: list[dict[str, Any]],
) -> bool:
    added, removed, changed = diff_records(previous, current)
    return bool(added or removed or changed)


def update_changelog(
    previous_records: list[dict[str, Any]],
    records: list[dict[str, Any]],
    revision: int,
    revision_timestamp: str,
) -> dict[str, Any]:
    changelog = load_json(DATA_DIR / "changelog.json", {"entries": []})
    entries = changelog.setdefault("entries", [])
    now = iso_now()

    if not previous_records:
        entries.append(
            {
                "changed_at": now,
                "source_revision": revision,
                "source_timestamp": revision_timestamp,
                "initial": True,
                "added": [],
                "removed": [],
                "changed": [],
                "counts": {
                    "added": len(records),
                    "removed": 0,
                    "changed": 0,
                    "total": len(records),
                },
                "summary": f"Initialdaten übernommen ({len(records)} Einträge).",
            }
        )
        return changelog

    added, removed, changed = diff_records(previous_records, records)
    if not (added or removed or changed):
        return changelog

    ratio = (len(added) + len(removed) + len(changed)) / max(len(previous_records), 1)
    if (
        ratio > MAX_CHANGE_RATIO
        and len(previous_records) >= MIN_RECORDS_FOR_GUARD
        and os.environ.get("FORCE") != "1"
    ):
        raise ParseError(
            "Refusing to publish a suspiciously large change "
            f"({len(removed)} removed, {len(changed)} changed of {len(previous_records)}). "
            "Re-run with FORCE=1 after inspecting the diff."
        )

    parts = []
    if added:
        parts.append(f"{len(added)} hinzugefügt")
    if removed:
        parts.append(f"{len(removed)} entfernt")
    if changed:
        parts.append(f"{len(changed)} geändert")
    entries.append(
        {
            "changed_at": now,
            "source_revision": revision,
            "source_timestamp": revision_timestamp,
            "initial": False,
            "added": added,
            "removed": removed,
            "changed": changed,
            "counts": {
                "added": len(added),
                "removed": len(removed),
                "changed": len(changed),
                "total": len(records),
            },
            "summary": ", ".join(parts) + ".",
        }
    )
    return changelog


def main() -> int:
    session = build_session()
    sources_meta: list[dict[str, Any]] = []
    source_counts: dict[str, int] = {}
    try:
        html, revision, revision_timestamp = fetch_source(session)
        soup = BeautifulSoup(html, "lxml")
        records, warnings = parse_article(soup, revision, revision_timestamp)
        used_ids = {record["id"] for record in records}
        known_categories = {
            name_key(record["name"]): record["category"]
            for record in records
            if record.get("name")
        }
        source_counts[PAGE_TITLE] = len(records)
        sources_meta.append(
            {
                "slug": SOURCES[0].slug,
                "title": PAGE_TITLE,
                "url": PAGE_URL,
                "revision": revision,
                "revision_timestamp": revision_timestamp,
            }
        )

        for source_config in SOURCES[1:]:
            html, source_revision, source_timestamp = fetch_source(
                session, source_config
            )
            soup = BeautifulSoup(html, "lxml")
            candidates = parse_vehicle_article(
                soup,
                source_config,
                used_ids,
                warnings,
                known_categories,
            )
            for candidate in candidates:
                candidate["source_revision"] = source_revision
                candidate["source_timestamp"] = source_timestamp
            records = merge_source_records(records, candidates)
            source_counts[source_config.title] = len(candidates)
            sources_meta.append(
                {
                    "slug": source_config.slug,
                    "title": source_config.title,
                    "url": source_config.url,
                    "revision": source_revision,
                    "revision_timestamp": source_timestamp,
                }
            )

        records = finalize_records(records)
        for record in records:
            if not record.get("source_page"):
                record["source_page"] = PAGE_TITLE
                record["source_revision"] = revision
                record["source_timestamp"] = revision_timestamp
    except (requests.RequestException, ParseError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    if len(records) < 10:
        print(
            f"error: only {len(records)} records parsed; refusing to overwrite data",
            file=sys.stderr,
        )
        return 1

    previous = load_json(DATA_DIR / "trains.json", {}).get("records", [])
    data_changed = has_semantic_changes(previous, records)
    changelog = update_changelog(previous, records, revision, revision_timestamp)

    if data_changed:
        dataset = {
            "metadata": {
                "generated_at": iso_now(),
                "source_page": PAGE_TITLE,
                "source_url": PAGE_URL,
                "source_revision": revision,
                "source_timestamp": revision_timestamp,
                "record_count": len(records),
                "generator": "scripts/fetch_wikipedia.py",
                "sources": sources_meta,
            },
            "records": records,
        }
        source = {
            "page_title": PAGE_TITLE,
            "page_url": PAGE_URL,
            "revision": revision,
            "revision_timestamp": revision_timestamp,
            "fetched_at": iso_now(),
            "license": LICENSE,
            "license_url": LICENSE_URL,
            "sources": sources_meta,
        }

        write_json(DATA_DIR / "trains.json", dataset)
        write_json(DATA_DIR / "changelog.json", changelog)
        write_json(DATA_DIR / "source.json", source)
    else:
        print("no semantic data changes; leaving committed data untouched")

    status_counts: dict[str, int] = defaultdict(int)
    for record in records:
        status_counts[record["status"]] += 1

    print(f"source revision: {revision} ({revision_timestamp})")
    print("sources:")
    for title, count in source_counts.items():
        print(f"  - {title}: {count} candidate records")
    print(f"records: {len(records)}")
    print("status: " + ", ".join(f"{key}={value}" for key, value in sorted(status_counts.items())))
    if warnings:
        print(f"warnings: {len(warnings)}")
        for warning in warnings[:20]:
            print(f"  - {warning}")
    print(f"changelog entries: {len(changelog.get('entries', []))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
