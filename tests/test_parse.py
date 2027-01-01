from pathlib import Path

from bs4 import BeautifulSoup

from scripts import fetch_wikipedia as fw

FIXTURE = Path(__file__).parent / "fixtures" / "wiki_tables.html"


def parse_fixture():
    soup = BeautifulSoup(FIXTURE.read_text(encoding="utf-8"), "lxml")
    return fw.parse_article(soup, 123456, "2025-01-02T03:04:05Z")


def by_name(records):
    return {record["name"]: record for record in records}


def test_parse_article_collects_all_sections():
    records, warnings = parse_fixture()
    names = by_name(records)

    assert warnings == []
    assert len(records) == 9
    assert len({record["id"] for record in records}) == len(records)
    assert all(record["source_revision"] == 123456 for record in records)
    assert all(record["source_timestamp"] == "2025-01-02T03:04:05Z" for record in records)
    assert {
        "Berlin",
        "Frankfurt am Main",
        "Bitterfeld-Wolfen",
        "Altenbeken",
        "Leipziger Neuseenland",
        "FRITZ",
        "HERMANN",
        "Brandenburg an der Havel",
        "Aarhus",
    } == set(names)


def test_original_table_includes_dates_rowspan_and_clean_text():
    records, _ = parse_fixture()
    record = by_name(records)["Berlin"]

    assert record["category"] == "gemeinde"
    assert record["status"] == "former"
    assert record["train_number"] == "1111"
    assert record["series"] == "Baureihe 411"
    assert record["subseries"] == "Baureihe 411 1. Serie"
    assert record["vehicle_type"] == "ICE T"
    assert record["valid_from"] == "2002-10-31"
    assert record["valid_to"] == "2004-12-11"
    assert record["remark"] == "Gemeinsame Bemerkung"
    assert "reference" not in record["name"]
    assert "[" not in record["name"]


def test_region_table_parses_german_month_and_combined_train_cell():
    records, _ = parse_fixture()
    record = by_name(records)["Leipziger Neuseenland"]

    assert record["category"] == "region"
    assert record["valid_from"] == "2015-10-24"
    assert record["valid_to"] is None
    assert record["train_number"] == "2871"
    assert record["cars"] == "86-81 571"
    assert record["status"] == "current"


def test_changes_and_transfer_tables_are_parsed():
    records, _ = parse_fixture()
    names = by_name(records)

    assert names["Bitterfeld-Wolfen"]["valid_to"] == "2020-01-01"
    assert names["Bitterfeld-Wolfen"]["status"] == "former"
    assert names["Altenbeken"]["vehicle_type"] == "ICE 4"
    assert names["Altenbeken"]["status"] == "current"
    assert names["Altenbeken"]["remark"] == "Übertragung des Namens"


def test_ice_td_names_are_separate_and_internal():
    records, _ = parse_fixture()
    names = by_name(records)

    for name in ("FRITZ", "HERMANN"):
        assert names[name]["category"] == "ice-td"
        assert names[name]["status"] == "internal"
        assert names[name]["vehicle_type"] == "ICE TD"
        assert names[name]["train_number"] in {"5501", "5502"}


def test_former_name_bullets_supplement_but_do_not_duplicate():
    records, _ = parse_fixture()
    names = by_name(records)

    assert sum(1 for record in records if record["name"] == "Berlin") == 1
    assert names["Brandenburg an der Havel"]["category"] == "ehemalig"
    assert names["Brandenburg an der Havel"]["vehicle_type"] == "ICE 2"
    assert names["Brandenburg an der Havel"]["status"] == "former"
    assert names["Aarhus"]["category"] == "ehemalig"
    assert names["Aarhus"]["vehicle_type"] == "ICE-TD"


def test_search_terms_cover_punctuation_and_train_number():
    records, _ = parse_fixture()
    names = by_name(records)

    assert "bitterfeld wolfen" in names["Bitterfeld-Wolfen"]["search_terms"]
    assert "frankfurt am main" in names["Frankfurt am Main"]["search_terms"]
    assert "4610" in names["Frankfurt am Main"]["search_terms"]
