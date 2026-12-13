from pathlib import Path

from bs4 import BeautifulSoup

from scripts import fetch_wikipedia as fw

FIXTURE = Path(__file__).parent / "fixtures" / "vehicle_tables.html"


def make_soup():
    return BeautifulSoup(FIXTURE.read_text(encoding="utf-8"), "lxml")


def table_after(soup, heading_id):
    heading = soup.find(id=heading_id)
    assert heading is not None
    table = heading.find_next("table")
    assert table is not None
    return table


def parse_table(heading_id, source):
    soup = make_soup()
    warnings = []
    records = fw.parse_vehicle_table(
        table_after(soup, heading_id), source, set(), warnings, {}
    )
    assert warnings == []
    return {
        (record["name"] or f"Triebzug {record['train_number']}"): record
        for record in records
    }


def source(**overrides):
    values = {
        "slug": "test",
        "title": "Testquelle",
        "url": "https://example.invalid/test",
    }
    values.update(overrides)
    return fw.Source(**values)


def test_split_vehicle_cell_keeps_initial_letters_and_multiple_names():
    train, segments = fw.split_vehicle_cell(
        "Tz 102 Jever (seit 29. April 2017) Flensburg (von 25. August 2003 bis 8. Februar 2008)",
        extract_train=True,
    )

    assert train == "102"
    assert segments == [
        ("Jever", "seit 29. April 2017"),
        ("Flensburg", "von 25. August 2003 bis 8. Februar 2008"),
    ]

    assert fw.split_vehicle_cell("Tz 106 Itzehoe", extract_train=True) == (
        "106",
        [("Itzehoe", "")],
    )
    assert fw.split_vehicle_cell("Tz 1101 g Neustadt", extract_train=True) == (
        "1101",
        [("Neustadt", "")],
    )
    assert fw.split_vehicle_cell("Tz 701 I", extract_train=True) == ("701", [])


def test_parse_name_info_supports_year_only_ranges_and_month_year():
    assert fw.parse_name_info("31.07.2004 bis 2024") == ("2004-07-31", "2024-12-31")
    assert fw.parse_name_info("von 2009 bis 2025") == ("2009-01-01", "2025-12-31")
    assert fw.parse_name_info("Dezember 2025") == ("2025-12-01", None)


def test_combined_vehicle_table_parses_all_name_segments():
    names = parse_table(
        "Baureihe_401",
        source(vehicle_type="ICE 1", series="Baureihe 401"),
    )

    assert "Itzehoe" in names
    assert "tzehoe" not in names
    assert names["Itzehoe"]["train_number"] == "106"
    assert names["Jever"]["train_number"] == "102"
    assert names["Jever"]["valid_from"] == "2017-04-29"
    assert names["Flensburg"]["valid_to"] == "2008-02-08"
    assert names["Neustadt an der Weinstraße"]["train_number"] == "1101"
    assert names["Martin Luther"]["valid_from"] == "2016-11-07"
    assert names["Biosphärengebiet Schwäbische Alb"]["category"] == "region"
    assert names["Triebzug 701"]["category"] == "unbenannt"
    assert names["Triebzug 701"]["name"] is None
    assert names["Triebzug 701"]["train_number"] == "701"


def test_ic2_table_keeps_named_rows_and_unnamed_train_numbers():
    names = parse_table(
        "Twindexx",
        source(parser="ic2", vehicle_type="IC2"),
    )

    assert set(names) == {
        "Nationalpark Sächsische Schweiz",
        "Triebzug 2864",
        "Triebzug 4112",
        "Dresden Elbland",
        "Bodetal",
    }
    assert names["Nationalpark Sächsische Schweiz"]["train_number"] == "2853"
    assert names["Dresden Elbland"]["category"] == "region"
    assert names["Bodetal"]["category"] == "region"
    assert names["Bodetal"]["train_number"] == "4893"
    assert names["Triebzug 2864"]["name"] is None
    assert names["Triebzug 2864"]["category"] == "unbenannt"
    assert names["Triebzug 4112"]["category"] == "unbenannt"


def test_ice2_table_handles_year_only_ranges_and_ignored_names():
    names = parse_table(
        "Einzelübersicht",
        source(vehicle_type="ICE 2", series="Baureihe 402", use_last_service=True),
    )

    assert names["Zwickau"]["valid_to"] == "2024-12-31"
    assert names["Oldenburg (Oldb.)"]["train_number"] == "225"
    assert names["Oldenburg (Oldb.)"]["valid_from"] == "2009-06-27"
    assert "Reserve" not in names


def test_last_service_and_withdrawal_sections_mark_former_names():
    names = parse_table(
        "Übersicht_406",
        source(vehicle_type="ICE 3M", series="Baureihe 406", use_last_service=True),
    )
    assert names["Europa/Europe"]["valid_to"] == "2025-04-16"

    names = parse_table(
        "Baureihe_415",
        source(
            vehicle_type="ICE T",
            series_from_section=True,
            withdrawal_sections=("Baureihe 415",),
        ),
    )
    record = names["Darmstadt"]
    assert record["series"] == "Baureihe 415"
    assert record["valid_from"] == "2002-11-30"
    assert record["valid_to"] == "2025-06-11"


def test_ice4_sections_add_lang_and_kurz_subseries():
    ice4 = source(
        vehicle_type="ICE 4",
        series="Baureihe 412",
        subseries_by_section=(
            ("Baureihe 412.0", "Baureihe 412 lang"),
            ("Baureihe 412.2", "Baureihe 412 kurz"),
            ("Baureihe 412.4", "Baureihe 412 lang"),
        ),
    )

    long = parse_table("Baureihe_412.0", ice4)
    short = parse_table("Baureihe_412.2", ice4)

    assert long["Martin Luther"]["subseries"] == "Baureihe 412 lang"
    assert short["Biosphärengebiet Schwäbische Alb"]["subseries"] == "Baureihe 412 kurz"


def test_baureihe_408_uses_ice_3_neo_label():
    record = fw.make_record(
        name="Christmas Train",
        section="Übersicht und Zustand der Triebzüge",
        section_key="Übersicht_und_Zustand_der_Triebzüge",
        category="region",
        train_number="8026",
        vehicle_type="ICE 3",
        series_text="Baureihe 408",
        used_ids=set(),
    )

    assert record is not None
    assert record["series"] == "Baureihe 408"
    assert record["vehicle_type"] == "ICE 3 Neo"


def test_merge_source_records_enriches_variants_without_duplicates():
    used = set()
    main = fw.make_record(
        name="Oldenburg (Oldb)",
        section="Einzelübersicht",
        section_key="Einzelübersicht",
        category="gemeinde",
        train_number="225",
        explicit_valid_from="2009-06-27",
        used_ids=used,
    )
    candidate = fw.make_record(
        name="Oldenburg (Oldb.)",
        section="Einzelübersicht",
        section_key="Einzelübersicht",
        category="gemeinde",
        train_number="225",
        vehicle_type="ICE 2",
        series_text="Baureihe 402",
        explicit_valid_from="2009-06-27",
        used_ids=used,
    )
    assert main is not None and candidate is not None

    merged = fw.merge_source_records([main], [candidate])

    assert len(merged) == 1
    assert merged[0]["name"] == "Oldenburg (Oldb)"
    assert merged[0]["vehicle_type"] == "ICE 2"
    assert merged[0]["series"] == "Baureihe 402"


def test_merge_source_records_treats_short_names_as_variants_of_same_train():
    used = set()
    main = fw.make_record(
        name="Homburg/Saar",
        section="ICE 4",
        section_key="ICE_4",
        category="gemeinde",
        train_number="9224",
        used_ids=used,
    )
    candidate = fw.make_record(
        name="Homburg",
        section="Baureihe 412.2",
        section_key="Baureihe_412.2",
        category="gemeinde",
        train_number="9224",
        vehicle_type="ICE 4",
        subseries="Baureihe 412 kurz",
        used_ids=used,
    )
    assert main is not None and candidate is not None

    merged = fw.merge_source_records([main], [candidate])

    assert len(merged) == 1
    assert merged[0]["name"] == "Homburg/Saar"
    assert merged[0]["vehicle_type"] == "ICE 4"
    assert merged[0]["subseries"] == "Baureihe 412 kurz"


def test_merge_source_records_matches_4710_and_710_same_name_and_series():
    used = set()
    main = fw.make_record(
        name="Ansbach",
        section="Ursprüngliche Zugtaufen",
        section_key="Ursprüngliche_Zugtaufen",
        category="gemeinde",
        train_number="4710",
        series_text="Baureihe 407",
        explicit_valid_from="2022-12-05",
        used_ids=used,
    )
    candidate = fw.make_record(
        name="Ansbach",
        section="Übersicht und Zustand der Triebzüge",
        section_key="Übersicht_und_Zustand_der_Triebzüge",
        category="gemeinde",
        train_number="710",
        series_text="Baureihe 407",
        explicit_valid_from="2022-12-05",
        used_ids=used,
    )
    assert main is not None and candidate is not None

    merged = fw.merge_source_records([main], [candidate])

    assert len(merged) == 1
    assert merged[0]["train_number"] == "4710"
    assert merged[0]["series"] == "Baureihe 407"


def test_merge_source_records_keeps_variant_train_number_without_series():
    used = set()
    main = fw.make_record(
        name="Ansbach",
        section="Ursprüngliche Zugtaufen",
        section_key="Ursprüngliche_Zugtaufen",
        category="gemeinde",
        train_number="4710",
        series_text="Baureihe 407",
        explicit_valid_from="2022-12-05",
        used_ids=used,
    )
    candidate = fw.make_record(
        name="Ansbach",
        section="Übersicht und Zustand der Triebzüge",
        section_key="Übersicht_und_Zustand_der_Triebzüge",
        category="gemeinde",
        train_number="710",
        explicit_valid_from="2022-12-05",
        used_ids=used,
    )
    assert main is not None and candidate is not None

    merged = fw.merge_source_records([main], [candidate])

    assert len(merged) == 2

    candidate["series"] = "Baureihe 406"
    merged = fw.merge_source_records([dict(main)], [candidate])

    assert len(merged) == 2


def test_unnamed_record_is_searchable_by_train_number_and_not_a_name():
    record = fw.make_record(
        name=None,
        section="Übersicht und Zustand der Triebzüge",
        section_key="Übersicht_und_Zustand_der_Triebzüge",
        category="gemeinde",
        train_number="8012",
        vehicle_type="ICE 3",
        series_text="Baureihe 408",
        explicit_valid_from="2022-12-21",
        used_ids=set(),
        allow_unnamed=True,
    )

    assert record is not None
    assert record["name"] is None
    assert record["name_normalized"] == ""
    assert record["category"] == "unbenannt"
    assert record["train_number"] == "8012"
    assert record["named_on"] is None
    assert record["valid_from"] == "2022-12-21"
    assert record["vehicle_type"] == "ICE 3 Neo"
    assert record["id"].endswith("triebzug-8012")


def test_unnamed_candidate_enriches_existing_named_record():
    used = set()
    main = fw.make_record(
        name="Amsterdam",
        section="Übersicht und Zustand der Triebzüge",
        section_key="Übersicht_und_Zustand_der_Triebzüge",
        category="gemeinde",
        train_number="8020",
        series_text="Baureihe 408",
        explicit_valid_from="2022-12-21",
        used_ids=used,
    )
    candidate = fw.make_record(
        name=None,
        section="Übersicht und Zustand der Triebzüge",
        section_key="Übersicht_und_Zustand_der_Triebzüge",
        category="unbenannt",
        train_number="8020",
        series_text="Baureihe 408",
        explicit_valid_from="2022-12-21",
        used_ids=used,
        allow_unnamed=True,
    )
    assert main is not None and candidate is not None

    merged = fw.merge_source_records([main], [candidate])

    assert len(merged) == 1
    assert merged[0]["name"] == "Amsterdam"
    assert merged[0]["category"] == "gemeinde"


def test_duplicate_unnamed_rows_for_same_train_are_collapsed():
    used = set()
    first = fw.make_record(
        name=None,
        section="Übersicht und Zustand der Triebzüge",
        section_key="Übersicht_und_Zustand_der_Triebzüge",
        category="unbenannt",
        train_number="701",
        series_text="Baureihe 407",
        used_ids=used,
        allow_unnamed=True,
    )
    second = fw.make_record(
        name=None,
        section="Übersicht und Zustand der Triebzüge",
        section_key="Übersicht_und_Zustand_der_Triebzüge",
        category="unbenannt",
        train_number="701",
        series_text="Baureihe 407",
        explicit_valid_from="2016-01-01",
        used_ids=used,
        allow_unnamed=True,
    )
    assert first is not None and second is not None

    merged = fw.merge_records([first, second])

    assert len(merged) == 1
    assert merged[0]["train_number"] == "701"
    assert merged[0]["valid_from"] == "2016-01-01"
