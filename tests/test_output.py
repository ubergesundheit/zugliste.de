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


def write_sample_data(data_dir: Path) -> None:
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


def patch_validator_paths(monkeypatch, dist_dir: Path) -> None:
    monkeypatch.setattr(validate_output, "DIST", dist_dir)
    monkeypatch.setattr(validate_output, "INDEX", dist_dir / "index.html")
    monkeypatch.setattr(validate_output, "CNAME", dist_dir / "CNAME")
    monkeypatch.setattr(validate_output, "MANIFEST", dist_dir / "manifest.webmanifest")
    monkeypatch.setattr(validate_output, "SW", dist_dir / "sw.js")


def test_build_and_validate_single_file(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    dist_dir = tmp_path / "dist"
    write_sample_data(data_dir)

    monkeypatch.setattr(build_html, "DATA_DIR", data_dir)
    monkeypatch.setattr(build_html, "DIST_DIR", dist_dir)

    assert build_html.main() == 0

    index = dist_dir / "index.html"
    html = index.read_text(encoding="utf-8")
    assert "<script src" not in html
    assert '<link rel="manifest" href="manifest.webmanifest">' in html
    assert "manifest-src 'self'" in html
    assert "worker-src 'self'" in html
    assert "connect-src 'none'" in html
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
    assert 'addFact(facts, "Baureihe"' in html
    assert 'addFact(facts, "Hersteller"' in html
    assert 'addFact(facts, "Fahrzeug"' not in html
    assert 'if (status === "internal")' in html
    assert (dist_dir / "CNAME").read_text(encoding="utf-8").strip() == "zugliste.de"
    assert (dist_dir / ".nojekyll").exists()

    manifest = json.loads((dist_dir / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["name"] == "zugliste.de – IC/ICE-Fahrzeuge"
    assert manifest["display"] == "standalone"
    assert manifest["theme_color"] == "#0b0c11"
    assert {icon["purpose"] for icon in manifest["icons"]} == {"any", "maskable"}
    details = json.loads(
        (index.read_text(encoding="utf-8").split('id="train-data">', 1)[1].split("</script>", 1)[0])
    )["series_details"]
    assert details["Baureihe 401"]["vmax"] == "280 km/h"
    assert details["Baureihe 605"]["baureihe"] == "Baureihe 605"
    assert "Twindexx" in details["IC2-Twindexx"]["baureihe"]
    assert "KISS" in details["IC2-KISS"]["baureihe"]
    assert details["IC2-Twindexx"]["vmax"] == "160 km/h"
    assert details["IC2-KISS"]["vmax"] == "200 km/h"
    assert details["Baureihe 412 lang"]["vmax"] == "265 km/h"
    assert details["Baureihe 412 kurz"]["vmax"] == "250 km/h"
    sw = (dist_dir / "sw.js").read_text(encoding="utf-8")
    assert 'CACHE_NAME = "zugliste-pwa-' in sw
    assert '"./index.html"' in sw
    for asset in validate_output.PWA_ASSETS:
        assert (dist_dir / asset).read_bytes() == (build_html.ASSETS_DIR / asset).read_bytes()

    patch_validator_paths(monkeypatch, dist_dir)

    assert validate_output.main() == 0

    (dist_dir / "sw.js").unlink()
    assert validate_output.main() == 1
    (dist_dir / "sw.js").write_text(sw, encoding="utf-8")
    (dist_dir / "icon-192.png").write_bytes(b"not a png")
    assert validate_output.main() == 1
    (dist_dir / "icon-192.png").write_bytes(
        (build_html.ASSETS_DIR / "icon-192.png").read_bytes()
    )
    assert validate_output.main() == 0


def test_validator_rejects_external_link_and_loose_csp(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    dist_dir = tmp_path / "dist"
    write_sample_data(data_dir)
    monkeypatch.setattr(build_html, "DATA_DIR", data_dir)
    monkeypatch.setattr(build_html, "DIST_DIR", dist_dir)
    assert build_html.main() == 0
    patch_validator_paths(monkeypatch, dist_dir)

    index = dist_dir / "index.html"
    original = index.read_text(encoding="utf-8")
    assert validate_output.main() == 0

    index.write_text(
        original.replace(
            "</head>",
            '<link rel="stylesheet" href="https://example.com/x.css"></head>',
        ),
        encoding="utf-8",
    )
    assert validate_output.main() == 1

    index.write_text(
        original.replace(
            "</head>",
            '<link rel="stylesheet" href="styles.css"></head>',
        ),
        encoding="utf-8",
    )
    assert validate_output.main() == 1

    index.write_text(
        original.replace("connect-src 'none'", "connect-src 'self'"),
        encoding="utf-8",
    )
    assert validate_output.main() == 1

    index.write_text(original, encoding="utf-8")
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
