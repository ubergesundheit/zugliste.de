UV ?= uv
UV_RUN := $(UV) run --frozen

.PHONY: fetch build update test check git-check serve clean

fetch:
	$(UV_RUN) python scripts/fetch_wikipedia.py

build:
	$(UV_RUN) python scripts/build_html.py

update: fetch build

test:
	$(UV_RUN) pytest -q

check:
	$(UV_RUN) python scripts/validate_output.py

git-check:
	@test "$$(git rev-parse --show-object-format 2>/dev/null)" = "sha256" || \
		{ echo "error: expected a SHA-256 Git repository; create the GitHub repo with sha256" >&2; exit 1; }

serve:
	$(UV_RUN) python -m http.server 8000 --directory dist

clean:
	rm -rf dist data/.cache .pytest_cache scripts/__pycache__ tests/__pycache__
