# Decision Log

Append-only architecture decision record (ADR) log for **zugliste.de**.

Baseline recorded 2026-12-11 for the initial commit. No earlier history is implied. Existing entries
are immutable: never edit, reorder, or delete them. Every change set must append a new entry at the
bottom. To revise a decision, append a new ADR and state which earlier ADR it supersedes.

Each entry has this shape:

- Heading: `## ADR-NNNN: Short title`
- `- Date: YYYY-MM-DD`
- `- Status: Accepted`
- `- Supersedes: none | ADR-NNNN`
- `**Context:**` why this decision was needed
- `**Decision:**` what was chosen
- `**Consequences:**` trade-offs and affected files or commands

---

## ADR-0001: Static single-file website with no runtime network

- Date: 2026-12-11
- Status: Accepted
- Supersedes: none

**Context:** The site must be cheap to host, deterministic, privacy-preserving, and resilient, while
displaying a small text dataset.

**Decision:** Build one self-contained `dist/index.html` with inlined CSS, JavaScript, data, and
changelog. Do not add a backend, database, CDN, web fonts, remote images, analytics, or runtime API
calls. Only user-clickable links to Wikipedia and the license may leave the page.

**Consequences:** `make check` must reject external subresources and network-capable JavaScript. All
rendering uses embedded data. Features that require runtime network access or a framework are out of
scope unless this ADR is superseded.

---

## ADR-0002: Wikipedia is the sole data source; parse rendered tables by header labels

- Date: 2026-12-11
- Status: Accepted
- Supersedes: none

**Context:** The dataset is the German Wikipedia article `Liste benannter IC/ICE-Fahrzeuge`, which
changes over time and cannot be maintained by hand.

**Decision:** Fetch that one article through the MediaWiki API (rendered HTML plus revision metadata,
at most two API calls). Parse `table.wikitable` by normalized header labels, not fixed column
indexes; expand rowspans; remove references, images, and styles before extracting text. Fail the run
if parsing yields too few records or an implausibly large diff. Keep rendered HTML and revision
metadata in `data/.cache/` (git-ignored).

**Consequences:** Parser changes require fixtures and regression tests. Network failure or parser
drift must leave committed data untouched and must not deploy. Do not crawl other pages or add
sources without a new ADR.

---

## ADR-0003: Canonical data model, status derivation, and former-name supplementation

- Date: 2026-12-11
- Status: Accepted
- Supersedes: none

**Context:** Names can be renamed, transferred, retired, or used internally; the source mixes tables
and a bullet list.

**Decision:** Store stable-ID records with `category` in `gemeinde`, `region`, `ice-td`, `ehemalig`
and `status` in `current`, `former`, `internal`. Derive status from dates per train number; ICE-TD
given names are `internal`. Add `Ehemalige Namen` bullet-list names only when no dated record exists
for that name. Keep historical records distinct and dedupe only exact semantic duplicates.

**Consequences:** `data/trains.json` is canonical and generated; do not hand-edit it. Stable IDs and
changelog history must survive unrelated parser changes. Ambiguous rows are skipped with warnings
rather than guessed.

---

## ADR-0004: Search and UI defaults

- Date: 2026-12-11
- Status: Accepted
- Supersedes: none

**Context:** Users search by place, region, train name, or train number on mobile and desktop.

**Decision:** German vanilla HTML/CSS/JS UI. Show all records by default with status badges; provide
a toggle to hide former and internal names. Search is case- and diacritic-insensitive, matches German
transliterations (`München`/`muenchen`), and ranks exact then prefix then substring matches. Match
against name, search terms, train number, type, series, location, cars, remark, and section. Support
`?q=` deep links and `alle=0` via `history.replaceState`. Include empty/no-result states and
`aria-live` result counts. Render scraped text with DOM APIs and `textContent`.

**Consequences:** No client-side framework. UI copy is German; sourced names remain unchanged. The
mobile layout must work at 320 px. CSP may not be loosened for UI features.

---

## ADR-0005: Changelog is semantic, append-only, and fully embedded

- Date: 2026-12-11
- Status: Accepted
- Supersedes: none

**Context:** Users need provenance and a readable history; scheduled updates must not create noise.

**Decision:** Diff canonical records by stable ID and semantic fields only; ignore timestamps. Append
to `data/changelog.json` only on real changes. Embed and display the complete changelog in
`index.html`. Block suspicious bulk changes (added, removed, or changed) unless `FORCE=1` is
explicitly set after inspection.

**Consequences:** Unchanged runs do not create entries. `data/source.json` is updated with the source
revision and timestamp when data changes. Never fabricate or rewrite changelog history.

---

## ADR-0006: Deploy generated output to GitHub Pages via GitHub Actions

- Date: 2026-12-11
- Status: Accepted
- Supersedes: none

**Context:** The site must update on a schedule without a server.

**Decision:** Use `.github/workflows/update-and-deploy.yml` to test, fetch, build, validate, commit
semantic data changes back to `main`, upload `dist/`, and deploy to GitHub Pages. Use the built-in
`GITHUB_TOKEN` with `contents: write`, `pages: write`, and `id-token: write`. Use one `pages`
concurrency group without cancelling a deploy in progress. Production domain is `zugliste.de`; emit
`dist/CNAME` and `dist/.nojekyll`. Never commit `dist/`.

**Consequences:** DNS and GitHub Pages custom-domain/HTTPS settings remain external repository setup.
Bot data commits use `[skip ci]` and must not re-trigger the build loop. Never force-push.

---

## ADR-0007: Maintain this append-only decision log

- Date: 2026-12-11
- Status: Accepted
- Supersedes: none

**Context:** AI agents and contributors need durable context for non-obvious choices and must not
silently re-litigate them.

**Decision:** Keep this file as the single append-only ADR log. Every change set appends a new
numbered entry at the bottom. Never edit, reorder, or delete existing entries. To change a decision,
append a new ADR with `Supersedes: ADR-NNNN` and leave the old entry intact.

**Consequences:** `AGENTS.md` requires the log update as part of the definition of done. A change is
incomplete without its entry. The log records decisions, not a full diff or commit history.

---

## ADR-0008: Enrich from a fixed registry of per-Baureihe sources

- Date: 2026-12-12
- Status: Accepted
- Supersedes: ADR-0002

**Context:** The main list is authoritative but leaves `vehicle_type`/`series` empty for many region
records and can lag behind names documented on per-Baureihe articles. Users need richer cards without
losing a trustworthy primary source.

**Decision:** Fetch a fixed sequential `SOURCES` registry: the main list plus `Intercity 2`,
`ICE 4`, `DB-Baureihe 403`, `406`, `407`, `408`, `ICE L`, `ICE 1`, `ICE 2`, and `ICE T`. Each source
gets at most two MediaWiki API calls; no category crawling. The main article remains authoritative;
enrichment fills missing fields and adds only genuinely new records. Parse combined
`Triebzugnummer, Namensgebung`, separate train/name, and IC2 `Wagenpark`/`Namensgebung` columns by
header labels; split multiple names; handle year-only ranges; skip remark-only cells; use 406
`last_service` and section-based ICE-T/415 withdrawal. Deduplicate by dash/punctuation-insensitive
name plus train number with a guarded short-name match and equivalent 47xx/7xx train-number
spellings for the same series. Store per-record `source_page` and
`source_revision`; list every fetched source in `data/source.json`, dataset metadata, and the UI.
`DB-Baureihe 605` and `Intercity-Express` remain excluded (no usable train/name mapping).

**Consequences:** A full update now performs one polite sequential pass over 11 pages instead of one.
Any registered source failure aborts the run and preserves committed data. Parsers need per-shape
fixtures and tests. Additional sources increase provenance data and file size modestly; main fields
and names are never overwritten. Adding another page requires a registry entry, fixture/test, and
documentation update. Affected files: `scripts/fetch_wikipedia.py`, `scripts/build_html.py`,
`scripts/validate_output.py`, `templates/`, `data/*.json`, tests, `AGENTS.md`, `plan.md`, `README.md`.

---

## ADR-0009: Label Baureihe 408 as ICE 3 Neo

- Date: 2026-12-12
- Status: Accepted
- Supersedes: none

**Context:** Baureihe 408 is marketed and documented as ICE 3 Neo, but the main table's type column
and the registered 408 source supplied the generic `ICE 3` label. Users saw the wrong fleet name on
eight records.

**Decision:** Normalize `vehicle_type` to **`ICE 3 Neo`** whenever `series == "Baureihe 408"`, in
both main-article and enrichment records. Keep the `series` value unchanged. Set the 408 `Source`
vehicle type to `ICE 3 Neo` and add a regression test for the normalization.

**Consequences:** The eight affected records change semantically and the changelog records
`8 geändert`. The change is display/data normalization only; search, status, provenance, and IDs are
unchanged. Affected files: `scripts/fetch_wikipedia.py`, `tests/test_vehicle_sources.py`,
`data/*.json`, `AGENTS.md`, `plan.md`, `DECISIONS.md`.

---

## ADR-0010: Use uv for pinned Python builds

- Date: 2026-12-12
- Status: Accepted
- Supersedes: none

**Context:** The build used a loose `requirements.txt`, a system `python3`, and pip in CI. Local and
CI dependency sets could drift, and the local Python version is newer than the CI target.

**Decision:** Use uv as the project runner. Keep dependencies in `pyproject.toml`, commit
`uv.lock`, and pin Python 3.12 in `.python-version`. Run Make targets through
`uv run --frozen`. CI uses `astral-sh/setup-uv` and `uv sync --frozen` instead of setup-python and
pip. Remove `requirements.txt`.

**Consequences:** Dependency changes require `uv lock` plus a committed `uv.lock`. `make test`,
`make fetch`, `make build`, `make check`, and `make serve` use the locked environment. The local
`.venv/` stays git-ignored. Affected files: `pyproject.toml`, `uv.lock`, `.python-version`,
`Makefile`, `.github/workflows/update-and-deploy.yml`, `AGENTS.md`, `plan.md`, `README.md`.

---

## ADR-0011: Include unnamed trains and link every result to its Baureihe

- Date: 2026-12-12
- Status: Accepted
- Supersedes: none

**Context:** Many registered source rows have a Triebzugnummer but no name (especially ICE 4, IC2,
Baureihe 407, and 408). The site omitted them, so a user searching for a known train number such as
`8012` got no result. Cards also linked only to the source table, not to the vehicle class article.
This extends ADR-0008: all other source, merge, and provenance rules remain in force.

**Decision:** Treat unnamed rows with a train number as first-class records: `name: null`,
`category: "unbenannt"`, empty `name_normalized`, no `named_on`, and search by `train_number`.
Render them as “Triebzug <Nummer>”. Merge an unnamed candidate into an existing named record when
train number and series/type agree; never add a duplicate unnamed card. Collapse duplicate unnamed
rows for the same train and series. Derive status by train number like named records. Add a
build-time `series_links` mapping and render a Baureihe Wikipedia link on every card; validation
fails if a record has no mapping. Remark-only rows without a train number remain skipped.

**Consequences:** The dataset grows from 386 to 636 records: 250 unnamed trains added and no
records removed or changed. The generated page grows to about 373 KB, so the size target is now
under ~500 KB. The one-time change exceeded the 50% bulk-change guard and was intentionally run with
`FORCE=1`; the changelog records `250 hinzugefügt`. New Baureihen or train types require a
`series_links` entry. Affected files: `scripts/fetch_wikipedia.py`, `scripts/build_html.py`,
`scripts/validate_output.py`, `templates/app.js`, `templates/index.html`,
`tests/test_vehicle_sources.py`, `tests/test_output.py`, `data/*.json`, `AGENTS.md`, `plan.md`,
`README.md`.

---

## ADR-0012: Keep the data changelog and link GitHub history

- Date: 2026-12-12
- Status: Accepted
- Supersedes: none

**Context:** The page has a semantic data changelog from `data/changelog.json`, while the code and
commit history live in GitHub. Users need a path from the page to the repository and from the data
history to the fuller commit history. Generating the page from live git history would add build-time
state and make offline builds fragile.

**Decision:** Keep the existing semantic data changelog as the embedded history. Link the GitHub
repository and its `main` commit history from the changelog intro and footer. Validate both links in
the generated output. Do not fetch commits at runtime or build time.

**Consequences:** The page remains deterministic and offline-buildable. The changelog describes data
changes, not every code commit; the GitHub link makes that distinction visible. A repository rename
or branch change requires updating the build constants. Affected files: `scripts/build_html.py`,
`scripts/validate_output.py`, `templates/index.html`, `tests/test_output.py`, `AGENTS.md`,
`plan.md`, `README.md`.

---

## ADR-0013: Use Git SHA-256 object format

- Date: 2026-12-12
- Status: Accepted
- Supersedes: none

**Context:** The repository was re-initialized with `git init --object-format=sha256`, so object IDs
are 64 hex characters. GitHub supports SHA-256 repositories in public preview, but older CI actions
and tools assume 40-character IDs. Git cannot mix SHA-1 and SHA-256 histories or convert a repository
in place.

**Decision:** Keep the project on Git's SHA-256 object format. Require Git 2.30+ and
`actions/checkout` 6.0.3+; the workflow uses `actions/checkout@v6`. Add `make git-check` to verify
`git rev-parse --show-object-format` reports `sha256`, and run it in CI after checkout. Do not add
fixed 40-character object-ID assumptions. The GitHub repository must be created with
`hash_algorithm=sha256`.

**Consequences:** The GitHub remote must be SHA-256 or pushes will fail. Existing SHA-1 remotes and
history cannot be reused. Tooling must handle 64-character IDs. The local build remains independent
of Git object IDs. Affected files: `.github/workflows/update-and-deploy.yml`, `Makefile`,
`AGENTS.md`, `plan.md`, `README.md`.

---

## ADR-0014: Skip no-op data writes and rebuild on rejected data pushes

- Date: 2026-12-12
- Status: Accepted
- Supersedes: none

**Context:** Every fetch rewrote `generated_at`/`fetched_at`, so scheduled runs always committed
timestamp-only changes. A push race then made `git pull --rebase` conflict in generated JSON and
failed the workflow, preventing deployment.

**Decision:** Skip all `data/*.json` writes when semantic record fields are unchanged. Keep the
existing committed timestamps and provenance in that case. In CI, if a data push is rejected, fetch
`origin/main`, reset to it, rerun `make update` and `make check`, and retry up to three times instead
of rebasing conflicting generated data.

**Consequences:** No-op runs leave the worktree clean and do not create bot commits. Data timestamps
describe the last semantic data change. Rejected pushes rebuild deterministically from the latest
remote data. Affected files: `scripts/fetch_wikipedia.py`, `tests/test_changelog.py`,
`.github/workflows/update-and-deploy.yml`, `AGENTS.md`, `plan.md`, `README.md`.

---

## ADR-0015: Label the site as AI-generated and link the repository in the header

- Date: 2026-12-13
- Status: Accepted
- Supersedes: none

**Context:** The page already linked the GitHub repository in the footer, but did not clearly state
that it is an AI-generated hobby project. The user asked for an explicit “AI Slop” disclosure and a
visible repository link.

**Decision:** Add a prominent header notice labeled “AI Slop” stating that this is a KI-generiertes
Hobbyprojekt, not an official Deutsche Bahn service, with a link to the GitHub repository. Validate
the notice, phrase, and link in `make check` and the output tests.

**Consequences:** The project’s origin and unofficial status are visible before search. The
repository remains linked in the footer and commit history. Affected files:
`templates/index.html`, `templates/styles.css`, `scripts/validate_output.py`, `tests/test_output.py`,
`AGENTS.md`, `plan.md`, `README.md`.

---

## ADR-0016: Show ICE 4 lang/kurz subseries

- Date: 2026-12-13
- Status: Accepted
- Supersedes: none

**Context:** Every ICE 4 card displayed only `Baureihe 412`, although the ICE 4 page separates the
12/13-car long variants (`412.0`, `412.4`) from the 7-car short variant (`412.2`). Users asked to
show these sub-Baureihen.

**Decision:** Add an optional `subseries` field. Derive `Baureihe 412 lang` from sections
`Baureihe 412.0`/`412.4` and `Baureihe 412 kurz` from `Baureihe 412.2`, then enrich matching
main-list records. Display `subseries` in place of the generic series label on ICE 4 cards and
include it in search. Keep `series` as `Baureihe 412` for the Baureihe Wikipedia link.

**Consequences:** All ICE 4 records carry a lang/kurz label and the first data update records them
in the changelog. Validation requires every ICE 4 record to have a subseries. Affected files:
`scripts/fetch_wikipedia.py`, `scripts/validate_output.py`, `templates/app.js`, tests, fixtures,
`AGENTS.md`, `plan.md`, `README.md`, `data/*.json`.

---

## ADR-0017: Add an offline PR dry-run workflow

- Date: 2026-12-13
- Status: Accepted
- Supersedes: none

**Context:** Pull requests had no GitHub Actions check. Running the update-and-deploy workflow for
PRs would fetch live data and require write/Pages permissions, which is unnecessary and unsafe for
fork contributions.

**Decision:** Add `.github/workflows/pr-dry-run.yml` with a `pull_request` trigger and
`contents: read` only. It uses `actions/checkout@v6`, verifies the SHA-256 repository, installs
frozen dependencies, and runs `make test`, `make build`, and `make check` from committed data. It
never fetches, commits, uploads an artifact, or deploys.

**Consequences:** PRs get fast, deterministic validation without network data or write access.
Deployment and data updates remain confined to the scheduled/manual workflow. Affected files:
`.github/workflows/pr-dry-run.yml`, `AGENTS.md`, `plan.md`, `README.md`.

---

## ADR-0018: Apply all open Renovate updates together

- Date: 2026-12-13
- Status: Accepted
- Supersedes: none

**Context:** Nine Renovate branches were open with stale bases: actions/checkout 7,
configure-pages 6, deploy-pages 5, upload-pages-artifact 5, Renovate config, lxml 6.2.1,
pytest 9.2.0, Python 3.15, and requests 2.34.2. Merging them individually would repeatedly rebuild
the same workflow and lockfile changes.

**Decision:** Create branch `renovate/all-updates`, merge every open Renovate branch, keep both
lxml 6.2.1 and requests 2.34.2 in the `pyproject.toml` conflict, and regenerate `uv.lock` from the
combined pins. Update documentation for the Python 3.15 pin, the new GitHub Action versions, and
`renovate.json`. Collapse the result into one conventional commit so the updates are applied at once.

**Consequences:** The branch contains all dependency and action updates with one lockfile resolution
and no stale branch deletions. CI uses Python 3.15 while the project remains compatible with 3.12+.
Affected files: `.github/workflows/*.yml`, `.python-version`, `pyproject.toml`, `uv.lock`,
`renovate.json`, `AGENTS.md`, `plan.md`, `README.md`, `DECISIONS.md`.

---

## ADR-0019: Verify the deployed root after Pages deployment

- Date: 2026-12-14
- Status: Accepted
- Supersedes: none

**Context:** The temporary project URL returned an empty `200` response while
`https://ubergesundheit.github.io/zugliste.de/index.html` served the complete app. The repository
still had `zugliste.de` configured as the Pages custom domain, but the domain returned NXDOMAIN.
The workflow reported a successful deploy, so the broken root went unnoticed.

**Decision:** Add a post-deploy step that fetches the `page_url` output, retries with a short
backoff, and fails unless the root returns a non-empty body containing the app's
`id="search-form"` marker. The failure message tells operators to configure DNS or remove the
custom domain.

**Consequences:** Empty or unreachable roots now fail the deployment workflow instead of silently
publishing a blank page. A custom domain without DNS must be fixed in GitHub Pages settings or DNS;
the repository cannot clear it because `GITHUB_TOKEN` cannot administer Pages settings. Affected
files: `.github/workflows/update-and-deploy.yml`, `scripts/validate_output.py`, `AGENTS.md`,
`plan.md`, `README.md`, `DECISIONS.md`.

---

## ADR-0020: Installable PWA with committed icon assets and offline service worker

- Date: 2026-12-23
- Status: Accepted
- Supersedes: ADR-0001

**Context:** The site should be installable on phones and work offline after the first visit. That
requires first-party PWA files (`manifest.webmanifest`, `sw.js`, icons), which the strict
single-file/no-subresource rule of ADR-0001 forbids. Committed icon assets are supplied in
`train-pwa-assets.zip` (16/32/48 px favicons, `favicon.ico`, `apple-touch-icon.png`,
`icon-192.png`, `icon-512.png`, `icon-maskable-512.png`), using `#0b0c11` and `#fefefe` as the
icon palette.

**Decision:** Keep the entire application markup, CSS, JS, dataset, and changelog inline in
`dist/index.html`, and emit a small fixed set of same-origin PWA files from `assets/` and
`templates/`: `manifest.webmanifest` (standalone display, German metadata, `any`/`maskable`
icons), `sw.js` (versioned cache derived from the built HTML and manifest, precaching the app
shell and icons, network-first navigation with offline fallback, cache-first assets, and a
same-origin guard), and the eight icon files. Add `<link rel="manifest">`, icon/`theme-color`
meta tags, `img-src 'self' data:`, `manifest-src 'self'`, `worker-src 'self'` to the CSP, and
service worker registration in `templates/app.js`. Keep `default-src 'none'` and
`connect-src 'none'` for the page so application JavaScript still makes no network calls and no
third-party/CDN resource is ever loaded. Only user-clickable Wikipedia/license/repository links
may leave the origin.

**Consequences:** `make check` allows only local `manifest`/`icon`/`apple-touch-icon` links and
validates the manifest, service worker, CSP, and all icon files; any other `<link>` or remote
subresource still fails. Builds remain deterministic via a content-derived cache version, so data
updates bust the service worker cache. `dist/` now contains the app shell plus PWA metadata and
assets, all uploaded to GitHub Pages. Only first-party static files are cached offline; external
links are never fetched automatically. Affected files: `assets/`, `templates/index.html`,
`templates/app.js`, `templates/manifest.webmanifest`, `templates/sw.js`, `scripts/build_html.py`,
`scripts/validate_output.py`, `tests/test_output.py`, `plan.md`, `README.md`,
`AGENTS.md`, `.github/workflows/*.yml`, `DECISIONS.md`.

---

## ADR-0021: Build-time Baureihe specifications for card facts

- Date: 2026-12-23
- Status: Accepted
- Supersedes: none

**Context:** Cards previously showed only the scraped `vehicle_type` and `series` under the label
“Fahrzeug”, leaving out the technical vmax and manufacturer, omitting the Baureihe for ICE TD
records without a `series` field, and not distinguishing the two IC2 vehicle variants
(Bombardier Twindexx Vario at 160 km/h vs. Stadler KISS at 200 km/h).

**Decision:** Embed a small static, build-time `series_details` map in the HTML payload with
Wikipedia-sourced `baureihe`, `vmax` (km/h), and `hersteller` values per Baureihe, keyed by
`series`/`vehicle_type`; subseries keys refine ICE 4 vmax (265 km/h lang, 250 km/h kurz), and
IC2 records resolve to Twindexx or KISS by train number (`41xx` = KISS, `28xx`/`48xx`/`49xx` =
Twindexx). Rename the card fact “Fahrzeug” to “Baureihe”, show its vmax alongside it, add a
“Hersteller” fact, display `Baureihe 605` for ICE TD/ICE-TD, and show “Einordnung” only for
internal names (`status === "internal"`). Include the specification labels in client-side search.

**Consequences:** All 637 current records resolve to a Baureihe, vmax, and manufacturer without
runtime network requests or changes to `data/trains.json`; concrete spec values come from the
registered Wikipedia vehicle articles and are maintained alongside `SERIES_LINKS` in
`scripts/build_html.py` rather than scraped daily. `make check` validates the embedded
specifications and card labels. Affected files: `scripts/build_html.py`,
`scripts/validate_output.py`, `templates/app.js`, `tests/test_output.py`, `plan.md`,
`AGENTS.md`, `DECISIONS.md`.

---

## ADR-0022: Plain train number in the “Triebzug” card fact

- Date: 2026-12-23
- Status: Accepted
- Supersedes: none

**Context:** A human edit to `templates/app.js` removed the redundant “Triebzug ” prefix from the
“Triebzug” card fact value (`addFact(facts, "Triebzug", record.train_number ? record.train_number : "nicht angegeben")`).
The dt label already reads “Triebzug”, and only unnamed card headings use “Triebzug <Nummer>”.

**Decision:** Keep the “Triebzug” fact value as the bare train number (or “nicht angegeben”)
instead of “Triebzug <Nummer>”, and document this in `AGENTS.md` and `plan.md` so future agents do
not reintroduce the prefix.

**Consequences:** Card facts avoid duplicated wording; the unnamed-card heading convention from
ADR-0003 is unchanged. Affected files: `templates/app.js`, `AGENTS.md`, `plan.md`, `DECISIONS.md`.

---

## ADR-0023: Distinguish ICE T Baureihe 411 series and ÖBB 4011

- Date: 2026-12-23
- Status: Accepted
- Supersedes: none

**Context:** Baureihe 411 (ICE T) exists as first and second series, and three trains were operated as ÖBB class 4011 (1190–1192). The dataset exposed all of them only as `Baureihe 411`, so users could not distinguish the series/variant.

**Decision:** Derive ICE T 411 variants at normalization time from the train number: 1101–1132 → `series: Baureihe 411`, `subseries: Baureihe 411 1. Serie`; 1151–1184 (including 1171–1178, 1180–1184) → `series: Baureihe 411`, `subseries: Baureihe 411 2. Serie`; 1190–1192 → `series: Baureihe 4011` (ÖBB). Add the corresponding Baureihe link/specification entries and include the variant in search/display through the existing `subseries` field.

**Consequences:** Affected ICE T records now carry the series/variant distinction in committed data and future fetches; IDs and provenance are unchanged. `make check` validates the new series-detail keys. Affected files: `scripts/fetch_wikipedia.py`, `scripts/build_html.py`, `scripts/validate_output.py`, `data/trains.json`, `tests/test_parse.py`, `DECISIONS.md`.

---

## ADR-0024: Show ICE 3neo (Baureihe 408) delivery Abruf

- Date: 2026-12-23
- Status: Accepted
- Supersedes: none

**Context:** Baureihe 408 deliveries are grouped into Abrufe (1. Abruf 1./2. Teil, 2. Abruf, 3. Abruf) on the source page, but records only showed the generic Baureihe 408.

**Decision:** Map 408 source sections to `subseries` labels (`1. Abruf 1. Teil`, `1. Abruf 2. Teil`, `2. Abruf`, `3. Abruf`) and backfill committed 408 records by train-number range.

**Consequences:** 408 cards/search now expose the Abruf via the existing `subseries` field; no schema or ID changes. Affected files: `scripts/fetch_wikipedia.py`, `data/trains.json`, `DECISIONS.md`.
