"""Core classification tests: frozen eligibility / flip / exclusion rules."""

import pytest

from core import (
    CATEGORY_ARITH_DIFF,
    CATEGORY_CONSISTENT,
    CATEGORY_EXCLUDED_STALE,
    CATEGORY_EXCLUDED_UNRESOLVED,
    CATEGORY_FLIP,
    CATEGORY_INELIGIBLE,
    DIRECTION_TOTAL_ZERO,
    DIRECTION_TYPE_ZERO,
    classify_feed,
    classify_station,
    infer_operator_family,
    is_stale,
    parse_station_status,
    parse_vehicle_type_ids,
    summarize,
)

FEED_TS = 1_800_000_000
DAY = 24 * 60 * 60


def station(**overrides):
    base = {
        "station_id": "s1",
        "is_installed": True,
        "is_renting": True,
        "num_bikes_available": 3,
        "vehicle_types_available": [{"vehicle_type_id": "bike", "count": 3}],
        "last_reported": FEED_TS - 60,
    }
    base.update(overrides)
    return base


# --- headline total field: v2 vs v3 ---------------------------------------

def test_v2_total_field():
    r = classify_station(station(), feed_last_updated=FEED_TS)
    assert r.category == CATEGORY_CONSISTENT
    assert r.total == 3 and r.total_field == "num_bikes_available"


def test_v3_total_field():
    s = station(num_vehicles_available=0)
    del s["num_bikes_available"]
    r = classify_station(s, feed_last_updated=FEED_TS)
    assert r.total == 0 and r.total_field == "num_vehicles_available"
    assert r.is_flip and r.direction == DIRECTION_TOTAL_ZERO


def test_v3_field_preferred_when_both_present():
    r = classify_station(
        station(num_bikes_available=5, num_vehicles_available=0),
        feed_last_updated=FEED_TS,
    )
    assert r.total_field == "num_vehicles_available" and r.total == 0


def test_total_absent_ineligible():
    s = station()
    del s["num_bikes_available"]
    r = classify_station(s, feed_last_updated=FEED_TS)
    assert r.category == CATEGORY_INELIGIBLE and "total_absent" in r.reasons


# --- boolean flags: true/false and 1/0 -------------------------------------

@pytest.mark.parametrize("value", [True, 1])
def test_flag_true_forms(value):
    r = classify_station(
        station(is_installed=value, is_renting=value),
        feed_last_updated=FEED_TS,
    )
    assert r.eligible


@pytest.mark.parametrize("value", [False, 0, "true", 2, None])
def test_flag_false_forms(value):
    r = classify_station(station(is_renting=value), feed_last_updated=FEED_TS)
    assert r.category == CATEGORY_INELIGIBLE
    assert "is_renting_not_true" in r.reasons


def test_absent_is_renting_strict_ineligible():
    s = station()
    del s["is_renting"]
    r = classify_station(s, feed_last_updated=FEED_TS)
    assert r.category == CATEGORY_INELIGIBLE
    assert "is_renting_absent" in r.reasons


def test_absent_flags_sensitivity_mode():
    s = station()
    del s["is_renting"]
    del s["is_installed"]
    r = classify_station(
        s, feed_last_updated=FEED_TS, include_absent_flags=True
    )
    assert r.eligible and r.category == CATEGORY_CONSISTENT


# --- numeric validation -----------------------------------------------------

@pytest.mark.parametrize("bad", [-1, 1.5, 3.0, "3", True, None])
def test_total_negative_or_nonint_ineligible(bad):
    r = classify_station(
        station(num_bikes_available=bad), feed_last_updated=FEED_TS
    )
    assert r.category == CATEGORY_INELIGIBLE


@pytest.mark.parametrize("bad", [-2, 0.5, "1", False, None])
def test_count_negative_or_nonint_ineligible(bad):
    r = classify_station(
        station(vehicle_types_available=[{"vehicle_type_id": "b", "count": bad}]),
        feed_last_updated=FEED_TS,
    )
    assert r.category == CATEGORY_INELIGIBLE and r.type_sum is None


@pytest.mark.parametrize("types", [[], None, "bike", [42]])
def test_empty_or_malformed_types_ineligible(types):
    r = classify_station(
        station(vehicle_types_available=types), feed_last_updated=FEED_TS
    )
    assert r.category == CATEGORY_INELIGIBLE


def test_types_absent_ineligible():
    s = station()
    del s["vehicle_types_available"]
    r = classify_station(s, feed_last_updated=FEED_TS)
    assert r.category == CATEGORY_INELIGIBLE


# --- flip / arith classification and direction ------------------------------

def test_flip_total_zero_type_positive():
    r = classify_station(
        station(
            num_bikes_available=0,
            vehicle_types_available=[{"vehicle_type_id": "scooter", "count": 5}],
        ),
        feed_last_updated=FEED_TS,
    )
    assert r.category == CATEGORY_FLIP
    assert r.direction == DIRECTION_TOTAL_ZERO and r.type_sum == 5


def test_flip_total_positive_type_zero():
    r = classify_station(
        station(
            num_bikes_available=4,
            vehicle_types_available=[
                {"vehicle_type_id": "a", "count": 0},
                {"vehicle_type_id": "b", "count": 0},
            ],
        ),
        feed_last_updated=FEED_TS,
    )
    assert r.category == CATEGORY_FLIP
    assert r.direction == DIRECTION_TYPE_ZERO and r.type_sum == 0


def test_arith_diff_without_flip():
    r = classify_station(
        station(
            num_bikes_available=3,
            vehicle_types_available=[{"vehicle_type_id": "a", "count": 2}],
        ),
        feed_last_updated=FEED_TS,
    )
    assert r.category == CATEGORY_ARITH_DIFF
    assert r.is_arith_diff and not r.is_flip and r.direction is None


def test_both_zero_consistent():
    r = classify_station(
        station(
            num_bikes_available=0,
            vehicle_types_available=[{"vehicle_type_id": "a", "count": 0}],
        ),
        feed_last_updated=FEED_TS,
    )
    assert r.category == CATEGORY_CONSISTENT and not r.is_flip


def test_type_sum_sums_all_entries():
    r = classify_station(
        station(
            num_bikes_available=6,
            vehicle_types_available=[
                {"vehicle_type_id": "a", "count": 2},
                {"vehicle_type_id": "b", "count": 4},
            ],
        ),
        feed_last_updated=FEED_TS,
    )
    assert r.type_sum == 6 and r.category == CATEGORY_CONSISTENT


# --- stale exclusion ----------------------------------------------------------

def test_stale_epoch_last_reported():
    r = classify_station(station(last_reported=0), feed_last_updated=FEED_TS)
    assert r.category == CATEGORY_EXCLUDED_STALE and not r.strict_eligible


def test_stale_older_than_seven_days():
    r = classify_station(
        station(last_reported=FEED_TS - 7 * DAY - 1),
        feed_last_updated=FEED_TS,
    )
    assert r.stale and r.category == CATEGORY_EXCLUDED_STALE


def test_exactly_seven_days_not_stale():
    assert not is_stale(FEED_TS - 7 * DAY, FEED_TS)


def test_missing_or_future_last_reported_not_stale():
    s = station()
    del s["last_reported"]
    assert not classify_station(s, feed_last_updated=FEED_TS).stale
    assert not is_stale(FEED_TS + DAY, FEED_TS)
    assert not is_stale(None, FEED_TS)


def test_stale_flip_counted_raw_not_strict():
    payload = {
        "last_updated": FEED_TS,
        "data": {"stations": [
            station(
                num_bikes_available=0,
                vehicle_types_available=[{"vehicle_type_id": "x", "count": 2}],
                last_reported=0,
            )
        ]},
    }
    _feed, results = classify_feed(payload)
    counts = summarize(results)
    assert counts["flips"] == 0 and counts["flips_raw"] == 1
    assert counts["excluded_stale"] == 1 and counts["strict_eligible"] == 0


# --- unresolved vehicle_type_id ----------------------------------------------

def test_unresolved_type_id_excluded():
    r = classify_station(
        station(),
        feed_last_updated=FEED_TS,
        known_vehicle_type_ids={"other"},
    )
    assert r.category == CATEGORY_EXCLUDED_UNRESOLVED
    assert r.unresolved_type_ids == ["bike"]


def test_resolved_type_id_not_excluded():
    r = classify_station(
        station(), feed_last_updated=FEED_TS, known_vehicle_type_ids={"bike"}
    )
    assert r.strict_eligible and not r.unresolved


def test_no_vehicle_types_feed_no_unresolved_exclusion():
    r = classify_station(
        station(), feed_last_updated=FEED_TS, known_vehicle_type_ids=None
    )
    assert r.strict_eligible and not r.unresolved


def test_missing_type_id_unresolved_when_feed_fetched():
    r = classify_station(
        station(vehicle_types_available=[{"count": 3}]),
        feed_last_updated=FEED_TS,
        known_vehicle_type_ids={"bike"},
    )
    assert r.unresolved and r.category == CATEGORY_EXCLUDED_UNRESOLVED


# --- feed parsing ---------------------------------------------------------------

@pytest.mark.parametrize("payload", [
    None, [], {}, {"data": {}}, {"data": {"stations": {}}},
])
def test_parse_station_status_rejects_malformed(payload):
    with pytest.raises(ValueError):
        parse_station_status(payload)


def test_parse_station_status_version_and_timestamp():
    feed = parse_station_status(
        {"version": "3.0", "last_updated": FEED_TS, "data": {"stations": []}}
    )
    assert feed.version == "3.0" and feed.last_updated == FEED_TS
    assert feed.stations == []


def test_parse_vehicle_type_ids():
    ids = parse_vehicle_type_ids({"data": {"vehicle_types": [
        {"vehicle_type_id": "a"}, {"vehicle_type_id": "b"}, {"form_factor": "x"},
    ]}})
    assert ids == {"a", "b"}
    with pytest.raises(ValueError):
        parse_vehicle_type_ids({"data": {}})


def test_non_object_station_ineligible():
    r = classify_station("nope", feed_last_updated=FEED_TS)
    assert r.category == CATEGORY_INELIGIBLE and r.station_id is None


# --- operator family inference --------------------------------------------------

@pytest.mark.parametrize("kwargs,family", [
    ({"discovery_url_or_host": "https://gbfs.dott.example/x/gbfs.json"}, "dott"),
    ({"system_id": "dott-charleroi", "name": "Dott Charleroi"}, "dott"),
    ({"system_id": "lyft_chi", "name": "Divvy"}, "lyft"),
    ({"name": "Divvy Bikes"}, "lyft"),
    ({"system_id": "bicimad_madrid"}, "pbsc"),
    ({"name": "Clem France"}, "clem"),
    ({"discovery_url_or_host": "https://gbfs.example-city.com/gbfs.json"},
     "example-city"),
    ({"name": "SomeCity Bikes"}, "somecity"),
    ({"discovery_url_or_host": "gbfs.kappa.fifteen.eu"}, "fifteen"),
    ({"discovery_url_or_host": "gbfs.partners.fifteen.eu"}, "fifteen"),
    ({"discovery_url_or_host": "gbfs.capitalbikeshare.com"}, "lyft"),
    ({"discovery_url_or_host": "toronto.publicbikesystem.net"}, "pbsc"),
    ({}, "unknown"),
])
def test_infer_operator_family(kwargs, family):
    assert infer_operator_family(**kwargs)["family"] == family
