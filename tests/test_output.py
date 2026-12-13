import json
from pathlib import Path

from scripts import build_html, validate_output


def make_record(index: int):
    return {
        "id": f"test-{index}",
        "name": f"Testort {index}",
        "name_normalized": f"testort {index}",
        "search_terms": [f"testort {index}", str(1000 + index)],
        "category": "gemeinde",
        "vehicle_type": "ICE 4",
        "series": "Baureihe 412",
        "subseries": "Baureihe 412 lang",
        "train_number": str(9000 + index),
        "cars": f"6812 {index:03d}",
        "location": "Testbahnhof",
        "named_on": "2020-01-02",
        "valid_from": "2020-01-02",
        "valid_to": None,
        "status": "current",
        "remark": "Testbemerkung",
        "section": "Testtabelle",
        "source_anchor": "Testtabelle",
        "source_page": "Liste benannter IC/ICE-Fahrzeuge",
        "source_revision": 999,
        "source_timestamp": "2025-01-01T00:00:00Z",
    }


def test_build_and_validate_single_file(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    dist_dir = tmp_path / "dist"
    data_dir.mkdir()

    records = [make_record(index) for index in range(12)]
    unnamed = make_record(12)
    unnamed.update(
        {
            "name": None,
            "name_normalized": "",
            "search_terms": ["9012", "triebzug 9012"],
            "category": "unbenannt",
            "named_on": None,
        }
    )
    records.append(unnamed)
    (data_dir / "trains.json").write_text(
        json.dumps({"metadata": {"record_count": len(records)}, "records": records}),
        encoding="utf-8",
    )
    (data_dir / "changelog.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "changed_at": "2025-01-01T00:00:00Z",
                        "source_revision": 999,
                        "source_timestamp": "2024-12-31T00:00:00Z",
                        "initial": True,
                        "added": [],
                        "removed": [],
                        "changed": [],
                        "counts": {
                            "added": 13,
                            "removed": 0,
                            "changed": 0,
                            "total": 13,
                        },
                        "summary": "Initialdaten übernommen (13 Einträge).",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (data_dir / "source.json").write_text(
        json.dumps(
            {
                "page_title": "Liste benannter IC/ICE-Fahrzeuge",
                "page_url": "https://de.wikipedia.org/wiki/Liste_benannter_IC/ICE-Fahrzeuge",
                "revision": 999,
                "revision_timestamp": "2024-12-31T00:00:00Z",
                "fetched_at": "2025-01-01T00:00:00Z",
                "license": "CC BY-SA 4.0",
                "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                "sources": [
                    {
                        "slug": "main",
                        "title": "Liste benannter IC/ICE-Fahrzeuge",
                        "url": "https://de.wikipedia.org/wiki/Liste_benannter_IC/ICE-Fahrzeuge",
                        "revision": 999,
                        "revision_timestamp": "2024-12-31T00:00:00Z",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(build_html, "DATA_DIR", data_dir)
    monkeypatch.setattr(build_html, "DIST_DIR", dist_dir)

    assert build_html.main() == 0

    index = dist_dir / "index.html"
    html = index.read_text(encoding="utf-8")
    assert "<script src" not in html
    assert "<link" not in html
    assert "testort 11" in html
    assert "Daten abgeleitet aus" in html
    assert "Alle Quellseiten" in html
    assert "Liste benannter IC/ICE-Fahrzeuge (Hauptartikel)" in html
    assert '"category":"unbenannt"' in html
    assert "https://de.wikipedia.org/wiki/ICE_4" in html
    assert "https://github.com/ubergesundheit/zugliste.de" in html
    assert "https://github.com/ubergesundheit/zugliste.de/commits/main" in html
    assert "AI Slop" in html
    assert 'class="ai-slop"' in html
    assert '"subseries":"Baureihe 412 lang"' in html
    assert (dist_dir / "CNAME").read_text(encoding="utf-8").strip() == "zugliste.de"
    assert (dist_dir / ".nojekyll").exists()

    monkeypatch.setattr(validate_output, "DIST", dist_dir)
    monkeypatch.setattr(validate_output, "INDEX", index)
    monkeypatch.setattr(validate_output, "CNAME", dist_dir / "CNAME")

    assert validate_output.main() == 0


def test_json_for_script_escapes_markup_and_line_separators():
    value = {"name": "</script><script>alert(1)</script>&\u2028\u2029"}

    encoded = build_html.json_for_script(value)

    assert "</script>" not in encoded
    assert "<script>" not in encoded
    assert "\\u003c" in encoded
    assert "\\u0026" in encoded
    assert "\\u2028" in encoded
    assert "\\u2029" in encoded
    assert json.loads(encoded) == value
