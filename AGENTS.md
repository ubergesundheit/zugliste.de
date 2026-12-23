# AGENTS.md

Instructions for AI agents and contributors working on **zugliste.de**.

Read `plan.md` first. It defines the architecture, data model, UI requirements, and deployment.
If a change contradicts `plan.md`, update `plan.md` in the same change set.

---

## Project summary

Static website at **https://zugliste.de**. Users type a train name, place, or Triebzugnummer and see
information scraped from the German Wikipedia article `Liste benannter IC/ICE-Fahrzeuge` plus a
small fixed registry of per-Baureihe articles. Unnamed trains with a train number are included too.
The deployed page is **one self-contained `index.html` app shell** built by a Python script,
orchestrated by a Makefile and uv, and deployed by GitHub Actions to GitHub Pages on a schedule.
Same-origin PWA files (`manifest.webmanifest`, `sw.js`, icons in `assets/`) make it installable and
usable offline after the first visit.

Runtime rule: **no external data after page load**. No CDNs, web fonts, remote images, APIs,
analytics, or tracking; page JavaScript makes no network requests. Only same-origin PWA files are
loaded automatically; the only outbound URLs are normal user-clickable links (source pages,
license, repository).

---

## Commands

Use these commands. Do not invent alternative build paths.

```sh
make fetch    # fetch Wikipedia and update data/trains.json, data/changelog.json, data/source.json
make build    # generate dist/index.html, PWA files (+ CNAME, .nojekyll); must work offline
make update   # fetch + build
make test     # pytest (offline, uses fixtures)
make check    # validate app shell, PWA files, and required content/links
make git-check # verify the repository uses the required SHA-256 object format
make serve    # preview dist/ on http://localhost:8000
make clean    # remove dist/ and caches
```

Before finishing any code change, run at minimum:

```sh
make test
make update   # only if network is available; otherwise `make build` from existing data
make check
```

If a command does not exist yet, create it in the Makefile according to `plan.md` rather than
running ad-hoc scripts.

---

## Repository layout

- `plan.md` — architecture and requirements; keep in sync.
- `README.md` — usage, data flow, and deployment overview.
- `DECISIONS.md` — append-only ADR/decision log; update it with every change.
- `Makefile` — single entry point for all dev/CI tasks.
- `pyproject.toml` — uv project metadata and pinned Python dependencies.
- `renovate.json` — Renovate configuration for dependency and action updates.
- `uv.lock` — resolved lockfile (commit it).
- `.python-version` — Python version used by uv (3.15).
- `scripts/fetch_wikipedia.py` — MediaWiki API client, table parsing, normalization, diffing, and data update.
- `scripts/build_html.py` — app-shell HTML generation, PWA output, and server-rendered changelog.
- `scripts/validate_output.py` — output guardrails used by `make check`.
- `templates/` — HTML template, source CSS, source JS, web app manifest, service worker.
- `assets/` — committed PWA icons/favicons copied to `dist/` at build time.
- `data/trains.json` — generated canonical dataset (commit it).
- `data/changelog.json` — append-only semantic change history (commit it).
- `data/source.json` — primary source revision/timestamp plus the full registered source list
  (commit with data changes).
- `tests/fixtures/` — small, manually trimmed HTML/JSON fixtures. Safe to commit.
- `dist/` — generated output; **never edit and never commit**.
- `.github/workflows/update-and-deploy.yml` — scheduled fetch, build, commit-back, deploy.
- `.github/workflows/pr-dry-run.yml` — offline test/build/check dry run for pull requests.

Do not add a backend, database, CDN, or client-side framework.

---

## Decision log (mandatory)

- Read `DECISIONS.md` before changing architecture, data, UI behavior, commands, or deployment.
- Every change set must append a new entry at the bottom using the next sequential `ADR-NNNN` and
  the current UTC date.
- Never edit, reorder, or delete existing entries. If a decision changes, append a new entry with
  `Supersedes: ADR-NNNN` and leave the old entry intact.
- Keep entries concise: context, decision, consequences, and affected files or commands.
- Include the `DECISIONS.md` change in the same commit as the change it describes.
- A change without a new decision-log entry is incomplete.

---

## Hard constraints

1. **Self-contained app shell + PWA files.** `dist/index.html` contains all CSS, JS, data, and
   changelog inline. Add only same-origin PWA files (`manifest.webmanifest`, `sw.js`, icons from
   `assets/`). No `<script src>`, `<link rel="stylesheet">`, remote font, or remote image. Verify
   with `make check`.
2. **No runtime network access in page JS.** No `fetch`, `XMLHttpRequest`, WebSocket, beacon, or
   third-party embed in `index.html`. Search and rendering use embedded data only; the service
   worker precaches first-party static files for offline use and ignores cross-origin requests.
3. **Attribution is mandatory.** Keep a visible link to the main Wikipedia article, the global
   source list, a CC BY-SA 4.0 notice/link, and the data revision/date. Each record carries a
   `source_page` and `source_revision` used for its card link.
4. **Failure must not publish bad data.** If fetching or parsing fails, leave committed data
   untouched and do not deploy a broken/partial dataset from that run.
5. **Deterministic build.** Sort records and JSON keys predictably. The same committed data must
   produce the same semantic output (build timestamps may vary).
6. **No secrets in the repo.** No tokens, credentials, or private URLs. Workflows use the built-in
   `GITHUB_TOKEN` only.
7. **Generated vs. source files.** Treat `data/*.json` as generated (except fixtures). Do not
   hand-edit production data; update the parser or fixtures instead.
8. **Preserve history.** Stable record IDs and changelog entries must survive unrelated parser
   changes.

---

## Python conventions

- Python 3.15 is pinned in `.python-version`; keep code compatible with 3.12+
  (`requires-python = ">=3.12"`). Standard library first.
- Allowed third-party packages: `requests`, `beautifulsoup4`, `lxml`. Add others only when clearly
  justified; update `pyproject.toml`, `uv.lock`, and `plan.md`.
- Type hints on public functions. Small, pure functions around parsing/normalization are preferred.
- Keep scripts importable and testable: wrap execution in `main()` / `if __name__ == "__main__"`.
- Fail loudly with actionable messages (section, header, row index) when parsing cannot map data.
- Log summary counts: rows found, records emitted, skipped rows with reasons.
- Network code: descriptive `User-Agent`, timeout, retry/backoff for 429/5xx, sequential requests.
  Fetch only pages registered in `SOURCES`; no category crawling or ad-hoc page discovery at
  runtime.
- No global mutable state. Pass parsed data into the builder explicitly.

### Testing

- Tests must run offline from committed fixtures. Never call Wikipedia in tests. Run them with
  `make test` (which uses `uv run --frozen`).
- Parser changes require a fixture that reproduces the markup shape and a regression test.
- Cover umlauts (`München` → `munchen` / `muenchen`), `ß`, punctuation, dates, missing fields,
  rowspans, duplicate names, unnamed train rows, and malformed rows.
- Changelog tests must cover added, removed, changed, no-op, and suspicious bulk changes.
- Output tests must assert: inline app shell, no external subresources, valid PWA
  manifest/service worker/CSP/icons, embedded data/changelog, source link, license link,
  repository/commit links, AI-Slop disclaimer, unnamed records, Baureihe links, and safely
  escaped JSON.

---

## Frontend conventions

- Vanilla HTML/CSS/JS. No framework, no bundler, no external assets; only committed same-origin
  PWA icons in `assets/`.
- German UI copy. Data names stay exactly as sourced.
- Mobile first; test at 320 px width. Desktop uses the same markup.
- Semantic HTML, labels, buttons, and `aria-live` for search result updates.
- Build result markup with DOM APIs and `textContent`; never inject scraped text via `innerHTML`.
- Search must be case- and diacritic-insensitive; rank exact/prefix name and train-number matches
  first.
- Include loading-free empty states and a “no results” state.
- Show all records with status badges by default; provide a toggle to hide former/internal entries.
- Render unnamed trains as “Triebzug <Nummer>” in the card heading and link every card to its
  Baureihe Wikipedia page.
- In the “Triebzug” fact show only the plain train number (or “nicht angegeben”), without
  repeating the “Triebzug ” prefix that the label already provides.
- Show the fact “Baureihe” (not “Fahrzeug”) including the vmax in km/h, plus a “Hersteller” fact,
  using the build-time `SERIES_DETAILS` map embedded as `series_details` in the payload; include
  those labels in search.
- Show the ICE 4 `subseries` (`Baureihe 412 lang`/`Baureihe 412 kurz`) in place of the generic
  `Baureihe 412` label when present; keep search covering both labels.
- Resolve IC2 records to `Bombardier Twindexx Vario` (160 km/h) or `Stadler KISS` (200 km/h) by
  train number (`41xx` = KISS, `28xx`/`48xx`/`49xx` = Twindexx), and display `Baureihe 605` for
  ICE TD/ICE-TD records even when `series` is null.
- Show “Einordnung” only for internal names (`status === "internal"`).
- Show a prominent header disclaimer that this is a KI-generiertes Hobbyprojekt (“AI Slop”), not an
  official DB service, with a GitHub repository link.
- Show the semantic data changelog; link the GitHub repository and its commit history from the
  changelog intro and footer. Do not fetch commits at runtime.
- Support `?q=` deep links via `history.replaceState`.
- Respect `prefers-color-scheme` and `prefers-reduced-motion`.
- Keep CSS/JS source readable in `templates/`; inline them at build time.
- Maintain the restrictive CSP from `plan.md` (`default-src 'none'`, `connect-src 'none'`,
  `manifest-src 'self'`, `worker-src 'self'`, `img-src 'self' data:`). If a feature would require
  loosening it, stop and update the plan/decision first.
- Keep the service worker's cache name derived from the build content so data updates refresh
  offline caches; never precache cross-origin URLs.

---

## Data and changelog rules

- Source exactly the fixed registry in `SOURCES`: the main list plus the documented per-Baureihe
  pages. Each source gets at most two API calls (rendered HTML and revision metadata). Do not crawl
  categories or fetch arbitrary pages.
- The main article is authoritative. Additional sources enrich missing fields and add names only
  when no semantic record exists; do not overwrite non-empty main fields or replace its names.
- Parse rendered `wikitable` HTML by header labels, not fixed column positions. Support combined
  `Triebzugnummer, Namensgebung` cells, separate `Triebzug`/`Name` columns, and IC2
  `Wagenpark (Nummer)`/`Namensgebung` tables.
- Remove references, images, styles, and footnote markers before extracting text. Skip cells that
  contain only remarks (`Reserve`, `Testfahrzeug`, locomotive notes, etc.).
- Split multiple names in one cell and preserve their parenthetical date/status information. Handle
  full dates, month/year, and year-only ranges such as `bis 2024`.
- Use `last_service` for retired Baureihe 406 records and section-based withdrawal for `Baureihe 415`;
  do not hard-code retirement dates.
- Deduplicate by normalized name (punctuation/dash-insensitive) plus train number, with a guarded
  short-name/prefix match and equivalent Baureihe train-number spellings (e.g. `710`/`4710`
  with matching series) for the same train. Keep genuinely distinct history records.
- Per-record provenance is mandatory: `source_page`, `source_revision`, `source_timestamp`, and
  `source_anchor`. Merged records keep the primary/main provenance.
- Use `ICE 3 Neo` as `vehicle_type` for `Baureihe 408`; keep the series as `Baureihe 408`.
- ICE 4 records carry `subseries`: `Baureihe 412 lang` for 412.0/412.4 and `Baureihe 412 kurz`
  for 412.2, derived from the ICE 4 section and enriched into main-list records.
- Categories: `gemeinde`, `region`, `ice-td`, `ehemalig`, `unbenannt`. Status: `current`, `former`,
  `internal`.
- Unnamed rows are first-class records: `name: null`, category `unbenannt`, searchable by
  `train_number`; merge them into an existing named record when train number and series agree.
  Do not emit a separate unnamed record for a train that already has a name.
- Derive `status` per train number from dated records; do not guess. ICE-TD given names are `internal`.
- Supplement names from the main article's `Ehemalige Namen` bullet list only when no dated record
  exists for that name.
- Diff by stable ID and semantic fields only. Ignore fetch/build timestamps.
- If a fetch produces no semantic record changes, leave `data/*.json` untouched so timestamp-only
  updates are not committed.
- Append to `data/changelog.json` only on real data changes. Never fabricate entries.
- On a large unexpected diff, fail the run instead of publishing; document any force override.
- Embed and show the complete changelog in HTML; keep the full history in the repository.
- Write every fetched source's revision/timestamp to `data/source.json` (`sources` array) and the
  dataset metadata when data changes.

### Adding or changing a source

Before adding a page, fetch it once manually and inspect its rendered `table.wikitable` elements.
Discover tables by headers, not by index:

- Combined name tables use headers such as `Triebzugnummer, Namensgebung`.
- Separate tables use `Triebzug`/`Fahrzeuggruppe`/`Wagenpark` plus `Name`/`Namensgebung`.
- Ice-TD tables use `Interner Zugvorname` and must stay `internal`.
- Tables without a train/name mapping (for example pure fleet-status or overview tables) are not
  candidates.

Add a `Source` entry with the correct parser, vehicle type, series, and optional
`series_from_section`, `use_last_service`, or `withdrawal_sections`. Add a committed fixture and
regression test for the new markup shape. Update `data/source.json` through the fetch script only.
If a page has no usable name/train mapping, document it as excluded rather than guessing.

Known excluded pages: `DB-Baureihe 605` (no name column) and `Intercity-Express` (overview by
Land/Baureihe without train numbers). Do not ingest them without redesigning the parser.

---

## GitHub Actions and deployment

Workflow: `.github/workflows/update-and-deploy.yml`

- `update-and-deploy.yml` triggers: daily schedule (UTC), `workflow_dispatch`, push to `main`
  ignoring `data/**` and `dist/**`.
- `pr-dry-run.yml` triggers: every `pull_request`; read-only permissions; no fetch, commit, upload,
  or deploy. It checks out with `actions/checkout@v7`, verifies SHA-256, then runs `make test`,
  `make build`, and `make check` from committed data.
- Permissions: `contents: write`, `pages: write`, `id-token: write`.
- Use a single Pages concurrency group; do not cancel a deploy in progress.
- Steps: `actions/checkout@v7` → verify SHA-256 format → `astral-sh/setup-uv` →
  `uv sync --frozen` → `make test` → `make update` → `make check` →
  commit `data/` only if changed (`[skip ci]`, bot identity, no force-push) →
  upload `dist/` artifact → deploy Pages → verify the deployed root serves the app.
- Never commit `dist/`. Never force-push. On a rejected data push, reset to `origin/main`, rerun
  `make update` and `make check`, and retry up to three times. Do not rebase conflicting generated
  data.
- Do not let bot data commits re-trigger the build loop.
- Custom domain: `zugliste.de`; `dist/CNAME` contains the domain; `dist/.nojekyll` exists.
- GitHub Pages source is **GitHub Actions** with Enforce HTTPS. DNS is managed outside the repo.
- If the custom domain is configured without DNS, GitHub serves an empty root at the project URL.
  Remove the custom domain in Settings → Pages until DNS exists, or configure the A/AAAA records.
  The deploy job verifies the root and fails with this guidance; Actions ignores `dist/CNAME` for
  the custom-domain setting.
- The repository uses Git's SHA-256 object format. Use Git 2.30+ and `actions/checkout` 6.0.3+
  (SHA-256 support). Never assume 40-character object IDs. The GitHub repository must be created
  with `hash_algorithm=sha256`; SHA-1 and SHA-256 histories cannot be mixed or converted in place.

---

## Definition of done

A change is complete when:

- [ ] `make git-check` passes.
- [ ] `make test` passes.
- [ ] `make build` works offline from committed data.
- [ ] `make check` passes (inline app shell, PWA files, no external subresources, required
  links/content, repository/commit links, unnamed records, and Baureihe links).
- [ ] Search and responsive behavior were manually sanity-checked.
- [ ] `plan.md` / this file are updated if behavior or commands changed.
- [ ] `DECISIONS.md` has a new appended entry for this change.
- [ ] No generated files (`dist/`, caches) or secrets are staged.
- [ ] Changelog/source metadata reflect real data changes, if any.

---

## Commit and review hygiene

- Conventional commit style, e.g. `feat(search): ...`, `fix(parser): ...`, `chore(data): ...`,
  `docs: ...`.
- Keep commits focused. Separate data updates from code changes when practical.
- Include the matching `DECISIONS.md` entry in the same focused commit.
- Describe parser/behavior changes and include the commands you ran.
- Do not amend, force-push, or rewrite history unless explicitly asked.

---

## When in doubt

Prefer the simpler solution that preserves the self-contained app shell and no-external-loads
guarantee. Read
`DECISIONS.md` and append a new ADR before changing a recorded decision. Ask before adding
dependencies, changing the domain/deployment model, or relaxing CSP/attribution.
