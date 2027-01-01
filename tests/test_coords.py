"""Tests for coordinate parsing and Haversine calculation."""

from __future__ import annotations

import pytest

from occsift.geo.coords import haversine_km, iter_coordinate_pairs, parse_coordinate_pair


def test_parse_english_dms() -> None:
    res = parse_coordinate_pair("""30°20'12"N, 119°25'40"E""")
    assert res is not None
    assert res.latitude == pytest.approx(30.336667, abs=1e-4)
    assert res.longitude == pytest.approx(119.427778, abs=1e-4)


@pytest.mark.parametrize(("text", "lat", "lon"), [
    ("28°48'31'N, 110°15'43'E", 28.808611, 110.261944),
    ("28°39'43'N, 110°4'26''E", 28.661944, 110.073889),
    ("28°48′N, 110°15′E", 28.8, 110.25),
])
def test_single_prime_seconds_in_source_ledger(text, lat, lon):
    parsed = parse_coordinate_pair(text)
    assert (parsed.latitude, parsed.longitude) == pytest.approx((lat, lon), abs=1e-6)
    [(start, end, point)] = iter_coordinate_pairs("Site " + text + ".")
    assert (start, end, point.raw_text) == (5, 5 + len(text), text)
    assert point == parsed


def test_parse_unicode_primes_and_lon_first() -> None:
    res = parse_coordinate_pair("119°25′40″E; 30°20′12″N")
    assert res is not None
    assert res.latitude == pytest.approx(30.336667, abs=1e-4)
    assert res.longitude == pytest.approx(119.427778, abs=1e-4)


def test_parse_chinese_dms() -> None:
    res = parse_coordinate_pair("""北纬30°20'12"，东经119°25'40\"""")
    assert res is not None
    assert res.latitude == pytest.approx(30.336667, abs=1e-4)
    assert res.longitude == pytest.approx(119.427778, abs=1e-4)


def test_parse_chinese_south_west_decimal() -> None:
    res = parse_coordinate_pair("南纬23.5505°，西经46.6333°")
    assert res is not None
    assert res.latitude == pytest.approx(-23.5505, abs=1e-4)
    assert res.longitude == pytest.approx(-46.6333, abs=1e-4)


def test_parse_ddm_and_negative_dd() -> None:
    ddm = parse_coordinate_pair("30°15.5'N, 120°08.7'E")
    assert ddm is not None
    assert ddm.latitude == pytest.approx(30.258333, abs=1e-4)
    assert ddm.longitude == pytest.approx(120.145, abs=1e-4)

    dd = parse_coordinate_pair("-33.8688, 151.2093")
    assert dd is not None
    assert dd.latitude == pytest.approx(-33.8688, abs=1e-4)
    assert dd.longitude == pytest.approx(151.2093, abs=1e-4)


@pytest.mark.parametrize("minus", ["‐", "‑", "‒", "–", "—", "―", "−", "﹣", "－"])
def test_parse_unicode_minus_decimal_coordinates(minus: str) -> None:
    res = parse_coordinate_pair(f"({minus}22.99, 29.04)")
    assert res is not None
    assert res.latitude == pytest.approx(-22.99)
    assert res.longitude == pytest.approx(29.04)

    spaced = parse_coordinate_pair(f"({minus} 28.78, 32.10)")
    assert spaced is not None
    assert spaced.latitude == pytest.approx(-28.78)
    assert spaced.longitude == pytest.approx(32.10)


def test_parse_decimal_comma_coordinate() -> None:
    res = parse_coordinate_pair("(‐25.123, 32,237)")
    assert res is not None
    assert res.latitude == pytest.approx(-25.123)
    assert res.longitude == pytest.approx(32.237)


def test_parse_ordinal_degree_and_double_apostrophe_seconds() -> None:
    res = parse_coordinate_pair("31º34'42''S, 159º04'30''E")
    assert res is not None
    assert res.latitude == pytest.approx(-(31 + 34 / 60 + 42 / 3600), abs=1e-6)
    assert res.longitude == pytest.approx(159 + 4 / 60 + 30 / 3600, abs=1e-6)

    spaced = parse_coordinate_pair("37°43'12\"S 176°20'49\"E")
    assert spaced is not None
    assert spaced.latitude == pytest.approx(-(37 + 43 / 60 + 12 / 3600), abs=1e-6)
    assert spaced.longitude == pytest.approx(176 + 20 / 60 + 49 / 3600, abs=1e-6)

    ordinal = parse_coordinate_pair("41º06'S, 146º'E")
    assert ordinal is not None
    assert ordinal.latitude == pytest.approx(-41.1)
    assert ordinal.longitude == pytest.approx(146.0)


def test_parse_space_split_decimal_coordinates() -> None:
    res = parse_coordinate_pair("18.838 2°N, 110.441 9°E")
    assert res is not None
    assert res.latitude == pytest.approx(18.8382)
    assert res.longitude == pytest.approx(110.4419)

    high_precision = parse_coordinate_pair("19.959 858°N, 110.219 065°E")
    assert high_precision is not None
    assert high_precision.latitude == pytest.approx(19.959858)
    assert high_precision.longitude == pytest.approx(110.219065)

    chinese = parse_coordinate_pair("北纬18.838 2°，东经110.441 9°")
    assert chinese is not None
    assert chinese.latitude == pytest.approx(18.8382)
    assert chinese.longitude == pytest.approx(110.4419)


def test_space_split_decimal_rule_does_not_change_dms() -> None:
    res = parse_coordinate_pair("18° 2'N, 110° 3'E")
    assert res is not None
    assert res.latitude == pytest.approx(18 + 2 / 60)
    assert res.longitude == pytest.approx(110 + 3 / 60)


def test_reject_invalid_and_single_number() -> None:
    assert parse_coordinate_pair("elevation 1450 m") is None
    assert parse_coordinate_pair("95.0°N, 120.0°E") is None
    assert parse_coordinate_pair("") is None


def test_haversine_known_distance() -> None:
    # Hangzhou (~30.2741, 120.1551) to Shanghai (~31.2304, 121.4737) ~ 165 km
    dist = haversine_km(30.2741, 120.1551, 31.2304, 121.4737)
    assert 155.0 < dist < 175.0


def test_parse_and_scan_symbol_free_dms_and_ddm() -> None:
    from occsift.geo.coords import iter_coordinate_pairs

    p1 = parse_coordinate_pair("48 13 55.9 N, 19 06 00.2 E")
    assert p1 is not None
    assert p1.latitude == pytest.approx(48 + 13 / 60 + 55.9 / 3600, abs=1e-5)
    assert p1.longitude == pytest.approx(19 + 6 / 60 + 0.2 / 3600, abs=1e-5)

    p2 = parse_coordinate_pair("48 48 50.9N, 18 50 43.8E")
    assert p2 is not None
    assert p2.latitude == pytest.approx(48 + 48 / 60 + 50.9 / 3600, abs=1e-5)
    assert p2.longitude == pytest.approx(18 + 50 / 60 + 43.8 / 3600, abs=1e-5)

    p3 = parse_coordinate_pair("N 48 13 55.9, E 19 06 00.2")
    assert p3 is not None
    assert p3.latitude == pytest.approx(p1.latitude, abs=1e-5)
    assert p3.longitude == pytest.approx(p1.longitude, abs=1e-5)

    p4 = parse_coordinate_pair("30 15.5 N, 120 08.7 E")
    assert p4 is not None
    assert p4.latitude == pytest.approx(30 + 15.5 / 60, abs=1e-5)
    assert p4.longitude == pytest.approx(120 + 8.7 / 60, abs=1e-5)

    text = "verbatimLatitude: 48 13 55.9 N; verbatimLongitude: 19 06 00.2 E; Event: 2024"
    matches = list(iter_coordinate_pairs(text))
    assert len(matches) == 1
    assert matches[0][2].latitude == pytest.approx(p1.latitude, abs=1e-5)
    assert matches[0][2].longitude == pytest.approx(p1.longitude, abs=1e-5)

    dd_labeled = "decimalLatitude: -17.6155; decimalLongitude: 168.4743."
    m_dd = list(iter_coordinate_pairs(dd_labeled))
    assert len(m_dd) == 1
    assert m_dd[0][2].latitude == pytest.approx(-17.6155, abs=1e-5)
    assert m_dd[0][2].longitude == pytest.approx(168.4743, abs=1e-5)

    # Space-split decimal degrees must remain unaffected
    ss = parse_coordinate_pair("18.838 2°N, 110.441 9°E")
    assert ss is not None
    assert ss.latitude == pytest.approx(18.8382, abs=1e-5)
    assert ss.longitude == pytest.approx(110.4419, abs=1e-5)

    # Non-coordinate numbers must not match
    assert list(iter_coordinate_pairs("Specimen 12 34 56 in table 2024, depth 5 10 20 m.")) == []


def test_chinese_enumeration_comma_separator() -> None:
    zh = list(iter_coordinate_pairs("采集地：重庆金佛山（北纬29°05′、东经107°10′）"))
    assert len(zh) == 1
    assert zh[0][2].latitude == pytest.approx(29 + 5 / 60, abs=1e-5)
    assert zh[0][2].longitude == pytest.approx(107 + 10 / 60, abs=1e-5)

    en = list(iter_coordinate_pairs("Site A (29°05′N、107°10′E)"))
    assert len(en) == 1
    assert en[0][2].latitude == pytest.approx(29 + 5 / 60, abs=1e-5)
    assert en[0][2].longitude == pytest.approx(107 + 10 / 60, abs=1e-5)


def test_chinese_labeled_coordinates_and_ranges() -> None:
    m1 = list(iter_coordinate_pairs("样点坐标：纬度：29.0833，经度：107.1667"))
    assert len(m1) == 1
    assert m1[0][2].latitude == pytest.approx(29.0833, abs=1e-5)
    assert m1[0][2].longitude == pytest.approx(107.1667, abs=1e-5)
    assert m1[0][2].raw_text == "纬度：29.0833，经度：107.1667"

    m2 = list(iter_coordinate_pairs("采集于经度107.17°，纬度29.08°附近"))
    assert len(m2) == 1
    assert m2[0][2].latitude == pytest.approx(29.08, abs=1e-5)
    assert m2[0][2].longitude == pytest.approx(107.17, abs=1e-5)

    m3 = list(iter_coordinate_pairs("经度：107°10′，纬度：29°05′"))
    assert len(m3) == 1
    assert m3[0][2].latitude == pytest.approx(29 + 5 / 60, abs=1e-5)
    assert m3[0][2].longitude == pytest.approx(107 + 10 / 60, abs=1e-5)

    # Coordinate ranges must remain excluded
    assert list(iter_coordinate_pairs("地理坐标为北纬29°05′～29°20′，东经107°00′～107°20′")) == []
