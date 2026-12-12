from scripts import fetch_wikipedia as fw


def test_parse_date_range_numeric():
    assert fw.parse_date_range("31.10.2002 bis 11.12.2004") == ("2002-10-31", "2004-12-11")
    assert fw.parse_date_range("04.11.2002") == ("2002-11-04", None)
    assert fw.parse_date_range("–") == (None, None)


def test_parse_date_range_german_months():
    assert fw.parse_date_range("24. Okt. 2015") == ("2015-10-24", None)
    assert fw.parse_date_range("7. Nov. 2016") == ("2016-11-07", None)
    assert fw.parse_date_range("1. März 2020") == ("2020-03-01", None)
    assert fw.parse_date_range("13. Dezember 2025") == ("2025-12-13", None)


def test_search_variants_cover_umlauts_and_sharp_s():
    munich = set(fw.search_variants("München"))
    assert "münchen" in munich
    assert "munchen" in munich
    assert "muenchen" in munich

    street = set(fw.search_variants("Straße"))
    assert "strasse" in street

    assert "frankfurt oder" in set(fw.search_variants("Frankfurt (Oder)"))


def test_split_series_and_train_numbers():
    assert fw.split_series("Baureihe 406 (ICE 3M)") == ("Baureihe 406", "ICE 3M")
    assert fw.split_series("Baureihe 411") == ("Baureihe 411", None)
    assert fw.clean_train_number("Tz 5501") == "5501"
    assert fw.split_train_and_cars("2871 86-81 571") == ("2871", "86-81 571")
    assert fw.split_train_and_cars("–") == (None, None)


def test_record_id_normalizes_sequence_and_is_stable():
    used: set[str] = set()
    first = fw.make_record(
        name="Berlin",
        section="Ursprüngliche Zugtaufen",
        section_key="Ursprüngliche_Zugtaufen",
        category="gemeinde",
        sequence="0 0 1",
        date_range="31.10.2002 bis 11.12.2004",
        train_number="1111",
        used_ids=used,
    )
    second = fw.make_record(
        name="Berlin",
        section="Ursprüngliche Zugtaufen",
        section_key="Ursprüngliche_Zugtaufen",
        category="gemeinde",
        sequence="0 0 1",
        date_range="31.10.2002 bis 11.12.2004",
        train_number="1111",
        used_ids=used,
    )

    assert first is not None and second is not None
    assert first["id"] == "Ursprüngliche_Zugtaufen-berlin-1111-2002-10-31-001"
    assert second["id"] == first["id"] + "-2"
    assert first["name_normalized"] == "berlin"


def test_statuses_use_dates_without_train_number():
    used: set[str] = set()
    expired = fw.make_record(
        name="Alter Regionsname",
        section="Namensgebung IC/ICE-Züge nach Regionen",
        section_key="Namensgebung_IC/ICE-Züge_nach_Regionen",
        category="region",
        date_range="01.01.2000 bis 01.01.2001",
        used_ids=used,
    )
    ongoing = fw.make_record(
        name="Aktueller Regionsname",
        section="Namensgebung IC/ICE-Züge nach Regionen",
        section_key="Namensgebung_IC/ICE-Züge_nach_Regionen",
        category="region",
        date_range="01.01.2020",
        used_ids=used,
    )

    fw.derive_statuses([expired, ongoing], "2026-12-11")

    assert expired is not None and expired["status"] == "former"
    assert ongoing is not None and ongoing["status"] == "current"
