"""CLI tests: exit codes 0/1/2 and --json output, file and URL modes."""

import json

import cli
from fetch import FetchBundle, FetchError

FEED_TS = 1_800_000_000


def payload(stations):
    return {"last_updated": FEED_TS, "ttl": 60, "data": {"stations": stations}}


def flip_station():
    return {
        "station_id": "flip-1",
        "is_installed": 1,
        "is_renting": 1,
        "num_bikes_available": 0,
        "vehicle_types_available": [{"vehicle_type_id": "scooter", "count": 5}],
        "last_reported": FEED_TS - 30,
    }


def ok_station():
    return {
        "station_id": "ok-1",
        "is_installed": True,
        "is_renting": True,
        "num_vehicles_available": 2,
        "vehicle_types_available": [{"vehicle_type_id": "bike", "count": 2}],
        "last_reported": FEED_TS - 30,
    }


def write(tmp_path, name, obj):
    path = tmp_path / name
    path.write_text(json.dumps(obj), encoding="utf-8")
    return str(path)


def test_cli_flip_exit_1_text(tmp_path, capsys):
    path = write(tmp_path, "station_status.json", payload([flip_station()]))
    assert cli.main(["--file", path]) == 1
    out = capsys.readouterr().out
    assert "FLIP flip-1" in out and "total_zero_type_positive" in out


def test_cli_no_flip_exit_0(tmp_path, capsys):
    path = write(tmp_path, "station_status.json", payload([ok_station()]))
    assert cli.main(["--file", path]) == 0
    assert "no flips" in capsys.readouterr().out


def test_cli_json_output(tmp_path, capsys):
    path = write(
        tmp_path, "station_status.json", payload([flip_station(), ok_station()])
    )
    assert cli.main(["--file", path, "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["counts"]["flips"] == 1
    assert report["counts"]["strict_eligible"] == 2
    assert report["flips"][0]["station_id"] == "flip-1"
    assert report["flips"][0]["direction"] == "total_zero_type_positive"
    assert report["strict"] is True


def test_cli_missing_file_exit_2(tmp_path, capsys):
    assert cli.main(["--file", str(tmp_path / "nope.json")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_cli_invalid_json_exit_2(tmp_path, capsys):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    assert cli.main(["--file", str(path), "--json"]) == 2
    err = json.loads(capsys.readouterr().err)
    assert "invalid JSON" in err["error"]


def test_cli_malformed_feed_exit_2(tmp_path):
    path = write(tmp_path, "station_status.json", {"data": {}})
    assert cli.main(["--file", path]) == 2


def test_cli_vehicle_types_file_unresolved(tmp_path, capsys):
    # flip station's type id is unknown -> excluded -> no strict flip
    status = write(tmp_path, "station_status.json", payload([flip_station()]))
    types = write(
        tmp_path, "vehicle_types.json",
        {"data": {"vehicle_types": [{"vehicle_type_id": "bike"}]}},
    )
    code = cli.main(
        ["--file", status, "--vehicle-types-file", types, "--json"]
    )
    report = json.loads(capsys.readouterr().out)
    assert code == 0
    assert report["counts"]["excluded_unresolved"] == 1
    assert report["unresolved_check"] is True


def test_cli_include_absent_flags(tmp_path, capsys):
    s = flip_station()
    del s["is_renting"]
    path = write(tmp_path, "station_status.json", payload([s]))
    assert cli.main(["--file", path]) == 0  # strict: ineligible
    capsys.readouterr()
    assert cli.main(["--file", path, "--include-absent-flags"]) == 1


def test_cli_url_mode(tmp_path, monkeypatch, capsys):
    def fake_bundle(url, timeout):
        assert url == "https://example.test/gbfs.json"
        return FetchBundle(
            discovery_url=url,
            feeds={"station_status": "https://example.test/ss.json"},
            station_status=payload([flip_station()]),
            vehicle_types={"data": {"vehicle_types": [
                {"vehicle_type_id": "scooter"}]}},
        )

    monkeypatch.setattr(cli, "fetch_bundle", fake_bundle)
    code = cli.main(["--url", "https://example.test/gbfs.json", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert code == 1 and report["counts"]["flips"] == 1
    assert report["unresolved_check"] is True


def test_cli_url_fetch_failure_exit_2(monkeypatch, capsys):
    def failing_bundle(url, timeout):
        raise FetchError("fetch failed")

    monkeypatch.setattr(cli, "fetch_bundle", failing_bundle)
    assert cli.main(["--url", "https://example.test/gbfs.json"]) == 2
    assert "fetch failed" in capsys.readouterr().err
