# zugliste.de — Project Plan

A small, fully static website that lets users search IC/ICE trains by name, place, or
Triebzugnummer and see the matching vehicle information. The data is scraped from the German
Wikipedia list `Liste benannter IC/ICE-Fahrzeuge` plus a fixed per-Baureihe registry, normalized,
and embedded into **one self-contained `index.html`**. Unnamed trains with a train number are
included. The page is rebuilt and deployed to GitHub Pages by GitHub Actions on a schedule.

- Production domain: **https://zugliste.de**
- Primary source article: **https://de.wikipedia.org/wiki/Liste_benannter_IC/ICE-Fahrzeuge**
- Enrichment sources: fixed registry of per-Baureihe articles (see §3.2)
- Hosting: GitHub Pages (Actions deployment, custom domain)
- Build: Makefile + uv + Python 3.15 (code remains compatible with 3.12+)
- Git: SHA-256 repositories; Git 2.30+ and `actions/checkout` 6.0.3+
- Runtime: no backend, no database, no third-party subresources; installable PWA with offline app shell

---

## 1. Goals and non-goals

### Goals

- Search IC/ICE vehicles by name, place, train number, series, or type.
- Include unnamed trains by Triebzugnummer, with a clear “noch ohne Namen” state.
- Work well on phones (320 px and up) and on desktop.
- Ship a **single HTML app shell** containing markup, CSS, JavaScript, data, and changelog, plus
  same-origin PWA metadata/icons (`manifest.webmanifest`, `sw.js`, `assets/*`) so the site is
  installable and works offline after the first visit.
- Load **no external data after the page has loaded**: no CDNs, web fonts, remote images,
  analytics, APIs, or tracking; application JavaScript makes no network requests.
- Update automatically from Wikipedia on a schedule.
- Show data provenance, last update time, source revision, and a human-readable changelog.
- Link prominently to the original Wikipedia article (outbound link only; never fetched by the page).
- Keep the codebase small, understandable, and maintainable.

### Non-goals

- No live Wikipedia lookup from the browser.
- No user accounts, comments, cookies, or analytics.
- No admin UI or database.
- No real-time tracking of train positions.
- No images of trains (they would bloat the app shell); text-only result UI, with PWA icons only
  for installation/browser tabs.
- Not a general train database: scope is the vehicles with a usable train/name mapping on the
  registered source pages, including unnamed trains that have a Triebzugnummer.

### Interpretation of “single HTML app shell”

`index.html` is the whole application: all CSS, JS, data, and changelog are inline, and no
external script, stylesheet, image, font, or API is requested. The only additional browser-loaded
files are the same-origin PWA resources (`manifest.webmanifest`, `sw.js`, and the committed icon
files in `assets/`); deployment metadata (`CNAME`, `.nojekyll`) is never loaded by the browser.
Outbound links to Wikipedia, the license, and the repository are allowed; they are only followed
on user action and never cached by the service worker.

---

## 2. Architecture

```
                    daily schedule / push / manual
                                  │
                                  ▼
                 GitHub Actions (ubuntu-latest)
                                  │
              ┌───────────────────┴───────────────────┐
              ▼                                       ▼
   scripts/fetch_wikipedia.py                 scripts/build_html.py
   - MediaWiki API (registered sources)       - load data/trains.json
   - parse tables with BeautifulSoup          - inline CSS, JS, JSON
   - normalize + merge records                - embed changelog + attribution
   - diff against previous data               - write dist/index.html
   - update data/changelog.json               - generate manifest.webmanifest + sw.js
                                              - copy assets/*, CNAME, .nojekyll
              │                                       │
              └───────────────────┬───────────────────┘
                                  ▼
                         actions/upload-pages-artifact
                                  │
                                  ▼
                         actions/deploy-pages
                                  │
                                  ▼
                       GitHub Pages → zugliste.de
```

Supporting flow:

- `data/trains.json` — canonical normalized dataset, committed to the repository.
- `data/changelog.json` — append-only history of semantic data changes, committed.
- `data/source.json` — primary source revision/timestamp plus the full registered `sources` list,
  committed with data changes.
- `assets/` — committed PWA icon/favicon files extracted from `train-pwa-assets.zip`.
- `dist/` — generated output (`index.html`, `manifest.webmanifest`, `sw.js`, icons, `CNAME`,
  `.nojekyll`), git-ignored, uploaded as the Pages artifact.

There is no server-side runtime. The browser loads the inline app shell, the same-origin PWA
metadata/service worker/icons from `zugliste.de`, and no third-party resources.

---

## 3. Data acquisition

### 3.1 Source access

Use the MediaWiki API rather than HTML scraping of normal article URLs, so we get stable JSON and
revision metadata. The script owns a fixed `SOURCES` registry (see §3.2) and fetches each registered
page sequentially:

1. `action=parse&page=<registered page>&prop=text|revid&format=json&formatversion=2`
   returns rendered HTML and the page `revid`.
2. `action=query&prop=revisions&rvprop=ids|timestamp&rvslots=main&titles=<page>&format=json&formatversion=2`
   returns the revision timestamp.

Implementation notes:

- Set a descriptive `User-Agent`, e.g.
  `zugliste.de/1.0 (https://zugliste.de; data update bot)`.
- Use `requests.Session` with timeouts and retry/backoff (HTTP 429/5xx).
- At most two API calls per registered source. Fetch sources sequentially; do not crawl categories,
  links, or arbitrary pages discovered at runtime.
- The main list is authoritative. Additional sources enrich missing fields and add names only when
  no semantic record exists; they must not replace main-article names or non-empty fields.
- Fail closed: if any registered source cannot be fetched or parsed, keep the previous committed
  data and do **not** deploy a partially broken site. The workflow can still report failure.
- Save each rendered HTML and revision metadata to `data/.cache/<slug>.{html,json}` (git-ignored)
  for debugging.

### 3.2 Registered sources

| Slug / page | Parser / use | Notes |
| --- | --- | --- |
| `main` — `Liste benannter IC/ICE-Fahrzeuge` | main article | authoritative names, categories, statuses |
| `intercity-2` — `Intercity 2 (Deutsche Bahn)` | `ic2` | `Wagenpark (Nummer)` + `Namensgebung`; remark-only cells become unnamed train records |
| `ice-4` — `ICE 4` | combined train/name | Baureihe 412 tables |
| `br-403` — `DB-Baureihe 403 (1997)` | combined train/name | Baureihe 403 |
| `br-406` — `DB-Baureihe 406` | combined + `last_service` | retired fleet; do not hard-code dates |
| `br-407` — `DB-Baureihe 407` | combined train/name | Baureihe 407 |
| `br-408` — `DB-Baureihe 408` | combined train/name | Baureihe 408 |
| `ice-l` — `ICE L` | combined train/name | ICE L |
| `ice-1` — `ICE 1` | combined train/name | Baureihe 401; multiple names/dates per cell |
| `ice-2` — `ICE 2` | separate `Triebzug` + `Name` | year-only former ranges; retired/new tables |
| `ice-t` — `ICE T` | combined + section metadata | series from section; Baureihe 415 withdrawal |

Known excluded pages: `DB-Baureihe 605` has no name column; `Intercity-Express` is an overview by
Land/Baureihe without train numbers. Do not ingest either without redesigning the parser and adding
a fixture.

Adding another page requires a `Source` registry entry, a committed fixture + regression test, and
documentation in this plan/`AGENTS.md`. Do not add pages ad hoc at runtime.

### 3.3 Sections to parse in the main article

The article contains several relevant structures:

| Section | Contents | Use |
| --- | --- | --- |
| `Namensgebung IC/ICE-Züge nach Regionen` | table with date, location, train number/cars, name, remark | regions, states, landmarks, special names |
| `Ursprüngliche Zugtaufen` | 8-column table: sequence, date range, location, series, train number, cars, name, remark | main history |
| `Nachträgliche Änderungen von Anschriften` | 6-column table: date range, series, train number, cars, name, remark | renames |
| `Übertragung von Namen auf andere Triebzüge` | 6-column table | name transfers between trains |
| `Namensgebung ICE-TD` | train number, internal first name | ICE-TD internal names |
| `Ehemalige Namen` | bullet list grouped by type | names no longer in the active fleet |

Ignore the large `Positionskarte` maps: they duplicate the tables and are noisy to parse.

### 3.4 Parsing rules

- Select `table.wikitable` elements, read the header row, and map header labels to fields
  (tolerate whitespace, `&shy;`, `<br>`, and minor label changes).
- Discover tables by normalized headers, not by index. Support combined
  `Triebzugnummer, Namensgebung` cells, separate `Triebzug`/`Fahrzeuggruppe`/`Wagenpark` plus
  `Name`/`Namensgebung` columns, and IC2 `Wagenpark (Nummer)`/`Namensgebung` tables.
- Handle `rowspan`/`colspan` by carrying cell values forward to the following rows.
- Remove before extracting text: `sup.reference`, `.reference`, `style`, `script`, `figure`, `img`.
- Unwrap wiki link text (rendered HTML already gives plain text; just trim).
- Normalize whitespace, non-breaking spaces, and dashes.
- Split multiple names in one cell and keep each name's parenthetical date/status information
  (e.g. `Jever (seit …) Flensburg (von … bis …)`). Handle full dates, month/year, and year-only
  ranges such as `bis 2024`.
- Parse date ranges such as `31.10.2002 bis 11.12.2004` into `valid_from` / `valid_to`.
  A missing `bis` date means the name is still assigned (verify against the current date at fetch
  time).
- Skip cells that contain only remarks (`Reserve`, `Testfahrzeug`, locomotive notes, etc.) unless
  the row has a train number; then keep it as an unnamed record so it stays searchable.
- Do not invent a name for an unnamed train. A record with no name is valid only when it has a
  normalized train number and category `unbenannt`.
- Link each card to a Baureihe article via a build-time mapping from `series`/`vehicle_type`; these
  links are rendered as normal outbound links and are not fetched at runtime.
- Use Baureihe 406 `Letzter Einsatz` as `valid_to` when a name has no end date. Use the
  `Baureihe 415` section's retirement date for ICE-T records. Do not hard-code those dates.
- Derive the ICE 4 `subseries` from the `Baureihe 412.0`/`412.2`/`412.4` section: 412.0 and 412.4
  are `Baureihe 412 lang`, 412.2 is `Baureihe 412 kurz`. Enrich matching main-list records; keep
  `series` as `Baureihe 412` for the Baureihe link.
- Derive `series` from the section heading only where the table does not carry it (ICE T).
- Strip footnote markers and calendar/date templates that render as extra text.
- Treat empty `–` locations as `null`.
- Handle cells that combine values with `<br>` (e.g. train number + car numbers).
- If a row has neither a usable name nor a train number, log a warning and skip it rather than
  emitting bad data. The build report must show skipped rows so parser drift is noticed.

### 3.5 Normalization

Each record gets:

```json
{
  "id": "Ursprüngliche_Zugtaufen-berlin-1111-2002-10-31-001",
  "name": "Berlin",
  "name_normalized": "berlin",
  "search_terms": ["berlin"],
  "category": "gemeinde",
  "vehicle_type": "ICE T",
  "series": "Baureihe 411",
  "train_number": "1111",
  "cars": "411 011 und 411 511",
  "location": "Berlin Ostbahnhof",
  "named_on": "2002-10-31",
  "valid_from": "2002-10-31",
  "valid_to": "2004-12-11",
  "status": "former",
  "remark": "",
  "section": "Ursprüngliche Zugtaufen",
  "source_anchor": "Ursprüngliche_Zugtaufen",
  "source_page": "Liste benannter IC/ICE-Fahrzeuge",
  "source_revision": 123456789,
  "source_timestamp": "2026-12-11T04:17:00Z"
}
```

Unnamed example:

```json
{
  "id": "Übersicht_und_Zustand_der_Triebzüge-triebzug-8012",
  "name": null,
  "name_normalized": "",
  "search_terms": ["8012"],
  "category": "unbenannt",
  "vehicle_type": "ICE 3 Neo",
  "series": "Baureihe 408",
  "train_number": "8012",
  "named_on": null,
  "valid_from": "2022-12-21",
  "valid_to": null,
  "status": "current",
  "remark": null
}
```

Normalization rules:

- `name_normalized`: lowercase, Unicode/ASCII folded, collapsed whitespace. Unnamed records use an
  empty string. Search variants handle punctuation; merge-dedupe also uses a
  dash/punctuation-insensitive key plus train number.
- `search_terms`: normalized name variants, including umlaut transliterations
  (`München` → `munchen`, `muenchen`), `ß` → `ss`, and train number.
- Stable `id`: prefer source sequence number + train number + date; hash if needed.
  IDs must not change when unrelated rows are added.
- `category`: `gemeinde`, `region`, `ice-td`, `ehemalig`, or `unbenannt`. Preserve a known
  main-article category by name; new enrichment names use explicit region markers and otherwise
  default to `gemeinde`. `name: null` requires `category: "unbenannt"` and a train number.
- Display names follow fleet branding: `Baureihe 408` records use `vehicle_type` **`ICE 3 Neo`**
  (not `ICE 3`); the `series` stays `Baureihe 408`.
- `status`: `current`, `former`, or `internal` (ICE-TD given names). It is derived per train
  number, including `unbenannt` records: the newest record without `valid_to` (or with a future
  `valid_to`) is current; older records are former.
- Every record keeps `source_page`, `source_revision`, `source_timestamp`, and `source_anchor`.
  Merged records keep the primary/main provenance; `data/source.json` and dataset metadata list all
  fetched sources with revision and timestamp.

Deduplicate:

- A name may appear in multiple tables (original naming, rename, transfer). Keep distinct history
  records, but dedupe exact duplicates produced by parsing overlapping sections.
- Across enrichment sources, match by dash/punctuation-insensitive name plus train number, with a
  guarded short-name/prefix match (e.g. `Homburg` vs `Homburg/Saar`) and equivalent Baureihe
  spellings (e.g. `710` vs `4710` when the series agree). Never overwrite non-empty main fields.
- Match an unnamed enrichment row to an existing named record when train number and series/type
  agree; do not add a duplicate unnamed card. Collapse duplicate unnamed rows for the same train
  and series (some Baureihe pages list a train twice).
- The `Ehemalige Namen` bullet list supplements the dated rows: names without a dated record are
  added as `former`; names already covered by a dated record are skipped.

---

## 4. Website (self-contained UI and PWA)

### 4.1 Layout

**Mobile first**

- Header with title `zugliste.de` and a short subtitle.
- Large search input (`type="search"`, `inputmode="search"`, `autocomplete="off"`).
- Compact data date in the header links to the full `Datenstand` section.
- Live result list below the input; filters remain reachable with one hand.
- Result cards show the name (or “Triebzug <Nummer>”) first, then “Baureihe” (type, Baureihe or
  ICE 4 subseries, and vmax in km/h), “Hersteller”, “Triebzug” with the plain train number (no
  repeated “Triebzug ” prefix), cars, location, date range, “Einordnung” only for internal names,
  status, remark, and links to the source and Baureihe article. Build-time `SERIES_DETAILS`
  (`series_details` in the payload) provides Wikipedia-sourced
  Baureihe/vmax/manufacturer values, distinguishing IC2 Twindexx (160 km/h) from KISS (200 km/h)
  by train number and supplying `Baureihe 605` for ICE TD/ICE-TD records.
- “Datenstand” and “Änderungsverlauf” sections at the end.
- Footer with source link and license attribution.

**Desktop**

- Centered content, max width around 960 px.
- Two-column result grid where space allows; same markup and accessible structure.
- Search and data status visible without scrolling.

### 4.2 Search behavior

- Filter as the user types (debounced ~80–120 ms), no network requests.
- Case-insensitive, diacritic-insensitive matching.
- Match name, normalized name variants, train number, series, type, Baureihe/variant labels,
  vmax, and Hersteller.
- Prefix matches rank above substring matches; exact name and exact train-number matches rank first.
- Show a result count and an empty state with suggestions.
- Default: all records are shown with status badges. A toggle hides former and internal entries.
- Deep link: read `?q=` on load and update it with `history.replaceState` so searches are
  shareable. No server needed.
- Keyboard accessible: `/` focuses search, `Escape` clears, results announced via `aria-live`.
- Render data with `textContent` (never `innerHTML` from scraped text).

### 4.3 Content and provenance

- Header/footer link: “Quelle: Wikipedia – Liste benannter IC/ICE-Fahrzeuge”.
- Show `Stand` (data revision date), `Zuletzt geprüft` (fetch time), primary source revision ID with
  a link to the specific old revision when possible.
- Show a global source list with every registered page and its revision/date. Each result card
  links to its own `source_page` at `source_revision` (`oldid`) and to the matching Baureihe
  Wikipedia page. Explain that revision links are the last checked Wikipedia revision per source and
  may lag behind the live page until the next check; revision-only changes do not add changelog
  entries.
- Attribution: Wikipedia content is licensed CC BY-SA 4.0; link to the license and articles.
- Changelog section shows all recorded entries with:
  - date/time of change,
  - Wikipedia revision,
  - added / removed / changed counts,
  - affected names (complete lists).
- The header states prominently that the page is a KI-generiertes Hobbyprojekt (“AI Slop”), not an
  official DB service, and links the GitHub repository.
- The changelog remains the semantic data history. Link its intro to the repository's GitHub commit
  history, and repeat repository plus commit-history links in the footer. Do not fetch git history
  at runtime or build time.
- Include a short note that the site loads no external data.

### 4.4 Visual design

- System font stack; no web fonts.
- CSS custom properties for colors, spacing, radii.
- Light theme by default; optional `prefers-color-scheme: dark` support.
- No images of trains, no icon font; PWA icons live in `assets/` and are not inline in the app shell.
- WCAG AA contrast, visible focus rings, min 44 px touch targets, `prefers-reduced-motion`.

### 4.5 App-shell and PWA constraints

- Inline `<style>` and `<script>` only; no external script, stylesheet, or font.
- Allowed same-origin `<link>` elements: `manifest.webmanifest`, `favicon.ico`, PNG favicons,
  and `apple-touch-icon.png`, all copied from `assets/`. Any other `<link>` or remote asset fails
  `make check`.
- Embed data as JSON in `<script type="application/json" id="train-data">`, escaping `<`, `>`,
  `&`, and `</script>` sequences.
- Render the complete changelog server-side into the HTML; no changelog request is needed.
- `manifest.webmanifest`: German `name`/`short_name`, `id`/`start_url`/`scope` `"./"`,
  `display: "standalone"`, `theme_color: "#0b0c11"`, `background_color: "#fefefe"`, and
  `any`/`maskable` PNG icons (`icon-192.png`, `icon-512.png`, `icon-maskable-512.png`).
- `sw.js`: cache name derived from the SHA-256 of the built HTML and manifest (deterministic
  cache busting), precaches the app shell, manifest, and icons on install, deletes stale caches
  on activate, uses network-first with `./index.html` offline fallback for navigations and
  cache-first for same-origin assets, and ignores cross-origin requests.
- Register the service worker from `templates/app.js` only over HTTP(S), never on `file:`.
- Add a restrictive CSP meta tag:
  `default-src 'none'; style-src 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; manifest-src 'self'; worker-src 'self'; connect-src 'none'; form-action 'none'; base-uri 'none'`.
  Page JavaScript still cannot use `fetch`, XHR, WebSocket, or beacons; outbound navigation links
  still work (CSP does not prevent normal link clicks).
- Keep the generated `index.html` under ~500 KB after including unnamed trains. The current dataset
  with all train-numbered vehicles is about 388 KB, including per-record provenance.
- Minify CSS/JS only if it does not hurt readability of the template sources.

---

## 5. Changelog

### 5.1 Data model

`data/changelog.json`:

```json
{
  "entries": [
    {
      "changed_at": "2026-12-11T04:17:00Z",
      "source_revision": 123456789,
      "source_timestamp": "2026-12-10T22:11:00Z",
      "added": ["Biosphärengebiet Schwäbische Alb · 9205"],
      "removed": [],
      "changed": ["Waldecker Land · 8022 · ICE 4"],
      "counts": {"added": 1, "removed": 0, "changed": 1, "total": 385},
      "summary": "1 hinzugefügt, 1 geändert."
    }
  ]
}
```

### 5.2 Rules

- Diff canonical `trains.json` against the previously committed version.
- Compare by stable ID and relevant fields; ignore volatile fields such as fetch time.
- Append an entry only when semantic content changes. A source revision change with no data
  change is recorded in `source.json`/logs but does not create a changelog entry.
- Keep the full changelog in the repository and embed all entries in the HTML.
- If the diff is unexpectedly huge (e.g. parser layout changed), fail the fetch/update run instead
  of publishing a misleading changelog. Allow a documented `FORCE=1` escape hatch for maintainers.
- Show the last check time on the site; runs without semantic changes do not add entries.

---

## 6. Repository layout

```
.
├── AGENTS.md
├── DECISIONS.md
├── Makefile
├── README.md
├── plan.md
├── pyproject.toml
├── uv.lock
├── .python-version
├── .gitignore
├── renovate.json
├── .github/
│   └── workflows/
│       ├── update-and-deploy.yml
│       └── pr-dry-run.yml
├── data/
│   ├── trains.json
│   ├── changelog.json
│   └── source.json
├── scripts/
│   ├── fetch_wikipedia.py        # fetch + parse + normalize + changelog
│   ├── build_html.py
│   └── validate_output.py
├── assets/                       # committed PWA icons/favicons
│   ├── apple-touch-icon.png
│   ├── favicon-16.png
│   ├── favicon-32.png
│   ├── favicon-48.png
│   ├── favicon.ico
│   ├── icon-192.png
│   ├── icon-512.png
│   └── icon-maskable-512.png
├── templates/
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   ├── manifest.webmanifest
│   └── sw.js
├── tests/
│   ├── fixtures/
│   │   ├── wiki_tables.html
│   │   └── vehicle_tables.html
│   ├── test_parse.py
│   ├── test_normalize.py
│   ├── test_vehicle_sources.py
│   ├── test_changelog.py
│   └── test_output.py
└── dist/                         # generated, git-ignored
    ├── index.html
    ├── manifest.webmanifest
    ├── sw.js
    ├── <icon assets from assets/>
    ├── CNAME
    └── .nojekyll
```

The build uses simple `{{PLACEHOLDER}}` replacement in `templates/index.html`; no templating
dependency is needed. The generated HTML is deterministic and validated.

`DECISIONS.md` is an append-only ADR log. Every change set must append an entry; see `AGENTS.md`
for the required process.

---

## 7. Make targets

```make
.PHONY: fetch build update test check serve clean

fetch:      ## uv run Python fetch script; update data/*.json + changelog
build:      ## uv run Python builder; generate dist/index.html + PWA files
update:     ## fetch + build
test:       ## uv run --frozen pytest
check:      ## validate output: inline app shell, PWA files, no external subresources, links present
serve:      ## preview dist/ at http://localhost:8000
clean:      ## remove dist/ and caches
```

Expected usage:

- First run: `uv sync --frozen && make git-check`
- Local development: `make update && make serve`
- CI update/deploy: `uv sync --frozen && make test && make update && make check`
- CI PR dry run: `uv sync --frozen && make test && make build && make check`
- `make fetch` must be network-only; all other targets must work offline from committed data.
- `make build` must work without network access.
- `make check` fails if the output contains external subresources, missing data, or missing
  attribution/source link.

---

## 8. GitHub Actions and deployment

### 8.1 Workflow triggers

- `schedule`: daily, e.g. `17 4 * * *` (UTC) — low-traffic time, one polite source fetch.
- `workflow_dispatch`: manual refresh.
- `push` to `main`, ignoring `data/**` and `dist/**` to avoid loops from bot commits.
- `pull_request` runs the separate dry-run workflow only; it does not fetch, commit, or deploy.

### 8.2 Permissions and concurrency

```yaml
permissions:
  contents: write
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: false
```

### 8.3 Steps

1. Checkout with `actions/checkout@v7` (SHA-256 support).
2. Verify `git rev-parse --show-object-format` reports `sha256`.
3. Set up uv with `astral-sh/setup-uv` and caching.
4. Run `uv sync --frozen` with Python 3.15 (`.python-version`).
5. Run `make test` (which uses `uv run --frozen`).
6. Run `make fetch` (network) and `make build`.
7. Run `make check`.
8. If `data/` changed, commit it as `github-actions[bot]` with a message like
   `chore(data): update train data (rev 123456789) [skip ci]` and push.
   - On a rejected push, `git fetch origin main`, reset to `origin/main`, rerun `make update` and
     `make check`, and retry up to three times; never force-push or rebase conflicting generated data.
   - Commit only `data/` files, never `dist/`.
9. Upload `dist/` with `actions/upload-pages-artifact`.
10. Deploy with `actions/deploy-pages` in a `github-pages` environment.

If any step before deployment fails, nothing is published; the previous site stays live.

### 8.3.1 Pull-request dry run

`.github/workflows/pr-dry-run.yml` runs on every pull request with `contents: read`. It checks out
with `actions/checkout@v7`, verifies the SHA-256 object format, installs frozen dependencies, then
runs `make test`, `make build`, and `make check` from committed data. It never calls `make fetch`,
writes back data, or deploys.

### 8.4 GitHub Pages configuration (one-time, manual)

- Create the GitHub repository with **SHA-256** as its hash algorithm. The choice is permanent;
  SHA-1 and SHA-256 histories cannot be mixed or converted in place.
- Repository → Settings → Pages → Source: **GitHub Actions**.
- Custom domain: `zugliste.de`; enable **Enforce HTTPS**.
- DNS at the domain registrar:
  - Apex `zugliste.de`: A records to GitHub Pages IPs
    `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`;
    AAAA records `2606:50c0:8000::153`, `2606:50c0:8001::153`,
    `2606:50c0:8002::153`, `2606:50c0:8003::153`.
  - Optional `www.zugliste.de`: CNAME to `<owner>.github.io`.
- `dist/CNAME` contains `zugliste.de`; `dist/.nojekyll` is empty.
- The deploy job fetches the deployed root and fails if it returns an empty response or lacks the
  app markup. With Actions deployment, `dist/CNAME` does not configure the custom domain; set it in
  Pages and configure DNS, or leave it unset.
- Verify after first deploy: HTTPS, canonical URL, no mixed content, DNS propagation.

---

## 9. Testing and quality gates

### Automated

- Parser tests against committed HTML fixtures covering all table shapes, rowspans, footnotes,
  dates, umlauts, malformed rows, combined/separate name cells, IC2 remark cells, unnamed train
  rows, year-only ranges, `last_service`, and section-based withdrawal.
- Normalization tests: umlauts, `ß`, punctuation, parentheses, train numbers, unnamed records,
  duplicate names, and unnamed-to-named merging.
- Changelog tests: added / removed / changed / no change / suspicious bulk change.
- Build tests: inline HTML app shell; no external subresources; valid manifest, service worker,
  CSP, and icon assets; disallowed `<link>` and loose CSP are rejected; data and changelog present;
  source, license, repository, commit-history, unnamed-record, and Baureihe links present; the
  search-form marker used by the post-deploy root check is present; JSON embedding is safely
  escaped.
- Python formatting/linting (e.g. `ruff`) and type hints where practical.
- Optional HTML validation (`html5validator` or a lightweight checker) in CI.

### Manual

- Responsive check at 320, 375, 768, 1024, 1440 px.
- Keyboard-only navigation, screen-reader labels, focus visibility, contrast.
- Search: exact, partial, umlaut-free, case variants, train number, no results.
- Lighthouse mobile: Performance/Accessibility/Best Practices/SEO ≥ 95 (no external resources
  should make this easy).
- Confirm via DevTools Network tab: only same-origin PWA resource requests (document first, then
  manifest/icons/service worker), no XHR/fetch, no third-party requests.
- Install as a standalone PWA on a phone, reload offline, and verify search still works from the
  precached app shell.
- Test with JavaScript disabled: the static header/footer/source/attribution/changelog are still
  readable (search can be progressive enhancement).

---

## 10. Milestones

1. **Scaffold** — repo layout, Makefile, uv project/lockfile, workflow skeleton, CNAME handling.
2. **Fetch and parse** — MediaWiki client, table parser, fixture tests, normalized `trains.json`.
3. **History and changelog** — stable IDs, status derivation, diffing, `changelog.json`.
4. **Single-file UI** — responsive layout, search, result cards, provenance, empty states.
5. **CI/CD** — scheduled build, commit-back on changes, Pages artifact deploy, custom domain.
6. **Hardening** — validation gate, accessibility pass, performance check, docs.

Each milestone should leave `make test` and `make build` green.

---

## 11. Acceptance criteria

- [ ] Opening `index.html` (or https://zugliste.de) makes no third-party subresource requests.
- [ ] Typing a train name or Triebzugnummer shows matching vehicles and their details.
- [ ] Search is diacritic-insensitive and works for partial names and train numbers.
- [ ] Unnamed trains appear as “Triebzug <Nummer>” and every card links to its Baureihe page.
- [ ] The page is usable at 320 px width and on desktop.
- [ ] The source Wikipedia article is linked, with attribution and license notice.
- [ ] The page shows last check time, data revision, and a changelog of changes.
- [ ] GitHub Actions rebuilds on schedule and deploys to GitHub Pages.
- [ ] Data changes are committed back with a readable changelog entry; unchanged runs do not
      create empty commits.
- [ ] The custom domain serves over HTTPS.
- [ ] A parser failure does not replace the live site with broken data.
- [ ] `make update`, `make test`, `make check`, and `make serve` work as documented.

---

## 12. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Wikipedia table markup changes | Parse rendered HTML by header labels, not brittle regexes; fixture tests per source; skip+warn; fail closed |
| Wikipedia rate limiting / 429 | Fixed small source registry, sequential fetches, descriptive User-Agent, retries with backoff |
| Page grows too large | Text-only, embed compact JSON, omit images/raw wikitext, enforce size check |
| Ambiguous names / duplicates | Use stable IDs, keep history records, dedupe only exact duplicates, show status |
| Changelog noise | Diff semantic normalized data by stable ID; ignore timestamps; fail on implausible bulk changes |
| Workflow commit loops | Ignore `data/**` on push trigger, `[skip ci]`, single concurrency group |
| Custom domain/DNS issues | Document A/AAAA records, verify in Pages settings, enforce HTTPS after propagation |
| Licensing | Prominent attribution, source link, CC BY-SA 4.0 notice, do not imply Wikipedia endorsement |
| Accessibility regressions | Semantic HTML, labels, `aria-live`, keyboard checks, automated checks where possible |

---

## 13. Legal and attribution

- Source: Wikipedia article `Liste benannter IC/ICE-Fahrzeuge` plus the registered per-Baureihe
  articles, licensed under **CC BY-SA 4.0**.
- Include in the footer: main article link, license link, and a note that the dataset is derived
  from Wikipedia and may lag behind the sources. The Datenstand section lists every source page and
  revision.
- Add `rel="noopener noreferrer"` to external links opened in a new tab.
- Do not copy Wikipedia images; the site is text-only.
- Keep the source revision ID and timestamp for traceability.

---

## 14. Resolved decisions

- All records are shown by default with status badges; a toggle hides former and internal names.
- ICE-TD internal given names are a separate, searchable category with the status `internal`.
- The `Ehemalige Namen` bullet list supplements the dated rows and is deduplicated by name.
- The complete changelog is embedded and displayed in the HTML.
- Fetching, parsing, normalization, merging, and changelog diffing live in one script
  (`scripts/fetch_wikipedia.py`).
- Enrichment uses a fixed `SOURCES` registry; the main article stays authoritative. Additional
  pages only fill missing fields and add genuinely new records.
- Each record exposes its own source page/revision; the Datenstand section lists all sources.
- Trains without a name are first-class records when a Triebzugnummer exists. They are merged into
  a matching named record rather than duplicated.
- Every card links to the matching Baureihe Wikipedia page using a build-time mapping. Missing
  mappings fail `make check`.
- Builds use uv with a locked dependency set; commands run through `uv run --frozen`.
- The HTML changelog stays the semantic Wikipedia data history; the page links the GitHub
  repository and commit history rather than embedding git commits.
- The repository uses SHA-256 object IDs. Tooling must accept 64-character IDs and use Git 2.30+ /
  `actions/checkout` 6.0.3+; `make git-check` guards the format.
- Pages without a usable train-number/name mapping stay excluded and documented.
