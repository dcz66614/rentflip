"""Fetch tests: discovery parsing, UA/timeout, URL guards (no network)."""

import io
import json
import urllib.request

import pytest

import fetch
from fetch import FetchError, extract_feeds, fetch_bundle, fetch_json


def test_extract_feeds_v3():
    feeds = extract_feeds({"data": {"feeds": [
        {"name": "station_status", "url": "https://x/ss.json"},
        {"name": "vehicle_types", "url": "https://x/vt.json"},
    ]}})
    assert feeds == {
        "station_status": "https://x/ss.json",
        "vehicle_types": "https://x/vt.json",
    }


def test_extract_feeds_v2_prefers_english():
    feeds = extract_feeds({"data": {
        "fr": {"feeds": [{"name": "station_status", "url": "https://x/fr.json"}]},
        "en": {"feeds": [{"name": "station_status", "url": "https://x/en.json"}]},
    }})
    assert feeds["station_status"] == "https://x/en.json"


@pytest.mark.parametrize("payload", [None, [], {}, {"data": []}])
def test_extract_feeds_malformed(payload):
    with pytest.raises(FetchError):
        extract_feeds(payload)


@pytest.mark.parametrize("url", [
    "", "ftp://x/feed.json", "https://x/<api_key>/gbfs.json", "example.com",
])
def test_fetch_json_rejects_bad_urls(url):
    with pytest.raises(FetchError):
        fetch_json(url)


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def test_fetch_json_user_agent_and_timeout(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["ua"] = request.get_header("User-agent")
        seen["timeout"] = timeout
        seen["url"] = request.full_url
        return _FakeResponse(json.dumps({"ok": True}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert fetch_json("https://x/feed.json", timeout=3.5) == {"ok": True}
    assert seen == {
        "ua": "rentflip-research/0.1",
        "timeout": 3.5,
        "url": "https://x/feed.json",
    }
    assert "@" not in seen["ua"]  # no personal contact details


def test_fetch_json_invalid_json(monkeypatch):
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda request, timeout: _FakeResponse(b"<html>nope"),
    )
    with pytest.raises(FetchError):
        fetch_json("https://x/feed.json")


def test_fetch_bundle_requires_station_status(monkeypatch):
    monkeypatch.setattr(
        fetch, "fetch_json",
        lambda url, timeout: {"data": {"feeds": [
            {"name": "system_information", "url": "https://x/si.json"}]}},
    )
    with pytest.raises(FetchError, match="no station_status"):
        fetch_bundle("https://x/gbfs.json")


def test_fetch_bundle_enrichment_failure_tolerated(monkeypatch):
    pages = {
        "https://x/gbfs.json": {"data": {"feeds": [
            {"name": "station_status", "url": "https://x/ss.json"},
            {"name": "vehicle_types", "url": "https://x/vt.json"},
        ]}},
        "https://x/ss.json": {"data": {"stations": []}},
    }

    def fake_fetch(url, timeout):
        if url == "https://x/vt.json":
            raise FetchError("boom")
        return pages[url]

    monkeypatch.setattr(fetch, "fetch_json", fake_fetch)
    bundle = fetch_bundle("https://x/gbfs.json")
    assert bundle.station_status == {"data": {"stations": []}}
    assert bundle.vehicle_types is None
    assert "vehicle_types" in bundle.enrichment_errors
