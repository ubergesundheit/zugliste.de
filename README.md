# zugliste.de

Mobile-first single-page search for IC/ICE vehicles by name, place, or Triebzugnummer, generated
from the German Wikipedia article
[Liste benannter IC/ICE-Fahrzeuge](https://de.wikipedia.org/wiki/Liste_benannter_IC/ICE-Fahrzeuge)
and a small fixed registry of per-Baureihe articles. Trains that have no name yet are included when
their train number is known.

The deployed site has one self-contained `index.html` app shell: all CSS, JavaScript, data, and
the changelog are inlined. Alongside it, same-origin PWA files (`manifest.webmanifest`, `sw.js`,
and icons from `assets/`) make the site installable and usable offline after the first visit. No
third-party subresources are requested; Wikipedia, license, and repository links are only opened
when a user clicks them.

Source code and commit history are at
[github.com/ubergesundheit/zugliste.de](https://github.com/ubergesundheit/zugliste.de). The page
keeps its semantic data changelog and links to the repository commit history; it does not fetch git
history at runtime. A prominent header disclaimer identifies the site as a KI-generiertes
Hobbyprojekt (“AI Slop”), not an official DB service, and links the repository.

Architecture decisions are recorded in the append-only [`DECISIONS.md`](DECISIONS.md).

Dependencies are pinned in `pyproject.toml`/`uv.lock` and Python 3.15 is pinned in `.python-version`.
On a fresh checkout run `uv sync --frozen` once; all Make targets then use `uv run --frozen`. The repository uses Git's SHA-256 object format:
run `make git-check` and use Git 2.30+ (the GitHub repo must also be created with
`hash_algorithm=sha256`).

## Usage

```sh
make fetch    # fetch Wikipedia; write data/*.json only on semantic changes
make build    # generate dist/index.html from committed data (offline)
make update   # fetch + build
make test     # offline pytest suite
make check    # validate app shell, PWA files, and required links/content
make git-check # verify the SHA-256 Git object format
make serve    # preview dist/ on http://localhost:8000
make clean
```

## Data flow

1. `scripts/fetch_wikipedia.py` calls the MediaWiki API for each page in its fixed `SOURCES`
   registry (the main list plus per-Baureihe pages), parses rendered tables by header labels,
   includes unnamed train-number rows, enriches/merges records, derives
   current/former/internal status and ICE 4 lang/kurz subseries, and diffs the normalized records
   against the committed dataset.
2. New semantic changes are appended to `data/changelog.json`. Each record keeps the source page
   and revision it came from; `data/source.json` stores the full source list.
3. `scripts/build_html.py` embeds the data, changelog, CSS, and JS into `dist/index.html`, adds the
   Baureihe-link mapping, generates `dist/manifest.webmanifest` and a content-versioned `dist/sw.js`,
   copies the icons from `assets/`, and writes `dist/CNAME` (`zugliste.de`) and `dist/.nojekyll`.
4. GitHub Actions runs tests, fetches, builds, validates, commits data changes back to `main`, and
   deploys `dist/` to GitHub Pages.

If fetching or parsing fails, committed data is left untouched and no broken site is deployed. A
fetch with no semantic record changes also leaves all `data/*.json` files unchanged, so no
timestamp-only bot commits are created.

## Deployment

The workflow is `.github/workflows/update-and-deploy.yml`. It checks out with
`actions/checkout@v7` (SHA-256 support), verifies the object format, provisions uv, runs
`uv sync --frozen`, and then runs tests, fetch, build, and validation daily at 04:17 UTC, on manual
dispatch, and on pushes to `main` that do not only touch `data/` or `dist/`.

Pull requests run `.github/workflows/pr-dry-run.yml`: an offline test/build/check dry run with
read-only permissions. It does not fetch data, commit changes, or deploy.

One-time repository setup:

- Create the GitHub repository with **SHA-256** as its hash algorithm (GitHub cannot convert or
  mix SHA-1/SHA-256 histories).
- Settings → Pages → Source: **GitHub Actions**
- Custom domain: **zugliste.de**, Enforce HTTPS enabled
- DNS: point the apex domain at GitHub Pages (A/AAAA records); optional `www` CNAME to
  `<owner>.github.io`

After each deploy the workflow fetches the deployed root and fails if it is empty or lacks the app
markup. This catches a custom domain that is configured in Pages but has no DNS; remove the custom
domain or configure DNS before re-running. GitHub Actions ignores `dist/CNAME` for the Pages custom
domain setting.

## Attribution

Data derived from Wikipedia, licensed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The registered source pages,
their revisions, and the update time are shown on the site and stored in `data/source.json`.
