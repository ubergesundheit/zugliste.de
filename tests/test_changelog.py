import json

import pytest

from scripts import fetch_wikipedia as fw


def record(identifier: str, name: str = "Berlin", **overrides):
    value = {
        "id": identifier,
        "name": name,
        "name_normalized": name.casefold(),
        "search_terms": [name.casefold()],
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
        "remark": None,
        "section": "Ursprüngliche Zugtaufen",
        "source_anchor": "Ursprüngliche_Zugtaufen",
        "source_revision": 1,
        "source_timestamp": "2025-01-01T00:00:00Z",
    }
    value.update(overrides)
    return value


def test_diff_detects_added_removed_and_changed():
    old = [record("a", "Berlin"), record("b", "Bremen")]
    new = [record("b", "Bremen", remark="neu"), record("c", "Cottbus")]

    added, removed, changed = fw.diff_records(old, new)

    assert added == ["Cottbus · 1111 · ICE T"]
    assert removed == ["Berlin · 1111 · ICE T"]
    assert changed == ["Bremen · 1111 · ICE T"]


def test_provenance_only_changes_are_not_semantic():
    old = [record("a", source_revision=1)]
    new = [record("a", source_revision=2, source_timestamp="2026-01-01T00:00:00Z")]

    assert fw.has_semantic_changes(old, new) is False


def test_initial_entry_is_created_once(tmp_path, monkeypatch):
    monkeypatch.setattr(fw, "DATA_DIR", tmp_path)
    records = [record("a"), record("b", "Bremen")]

    changelog = fw.update_changelog([], records, 42, "2025-01-01T00:00:00Z")

    assert len(changelog["entries"]) == 1
    entry = changelog["entries"][0]
    assert entry["initial"] is True
    assert entry["source_revision"] == 42
    assert entry["counts"]["added"] == 2
    assert entry["counts"]["total"] == 2
    assert "Initialdaten" in entry["summary"]


def test_no_change_does_not_append(tmp_path, monkeypatch):
    monkeypatch.setattr(fw, "DATA_DIR", tmp_path)
    existing = {"entries": [{"changed_at": "2025-01-01T00:00:00Z", "summary": "alt"}]}
    (tmp_path / "changelog.json").write_text(json.dumps(existing), encoding="utf-8")
    records = [record("a")]

    changelog = fw.update_changelog(records, records, 42, "2025-01-01T00:00:00Z")

    assert len(changelog["entries"]) == 1
    assert changelog["entries"][0]["summary"] == "alt"


def test_semantic_change_appends_entry(tmp_path, monkeypatch):
    monkeypatch.setattr(fw, "DATA_DIR", tmp_path)
    old = [record("a")]
    new = [record("a", remark="Bemerkung geändert")]

    changelog = fw.update_changelog(old, new, 43, "2025-01-02T00:00:00Z")

    assert len(changelog["entries"]) == 1
    entry = changelog["entries"][0]
    assert entry["changed"] == ["Berlin · 1111 · ICE T"]
    assert entry["counts"]["changed"] == 1
    assert "1 geändert" in entry["summary"]


def test_suspicious_bulk_change_is_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(fw, "DATA_DIR", tmp_path)
    monkeypatch.delenv("FORCE", raising=False)
    old = [record(f"id-{index}", f"Ort {index}") for index in range(60)]
    new = [
        record(f"id-{index}", f"Ort {index}", remark="alle geändert")
        for index in range(60)
    ]

    with pytest.raises(fw.ParseError, match="suspiciously large change"):
        fw.update_changelog(old, new, 44, "2025-01-03T00:00:00Z")


def test_force_allows_bulk_change(tmp_path, monkeypatch):
    monkeypatch.setattr(fw, "DATA_DIR", tmp_path)
    monkeypatch.setenv("FORCE", "1")
    old = [record(f"id-{index}", f"Ort {index}") for index in range(60)]
    new = [
        record(f"id-{index}", f"Ort {index}", remark="alle geändert")
        for index in range(60)
    ]

    changelog = fw.update_changelog(old, new, 45, "2025-01-04T00:00:00Z")

    assert len(changelog["entries"]) == 1
    assert changelog["entries"][0]["counts"]["changed"] == 60


def test_suspicious_bulk_additions_are_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(fw, "DATA_DIR", tmp_path)
    monkeypatch.delenv("FORCE", raising=False)
    old = [record(f"id-{index}", f"Ort {index}") for index in range(60)]
    new = old + [record(f"new-{index}", f"Neu {index}") for index in range(60)]

    with pytest.raises(fw.ParseError, match="suspiciously large change"):
        fw.update_changelog(old, new, 46, "2025-01-05T00:00:00Z")
