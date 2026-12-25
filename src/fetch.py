"""RentFlip fetching: GBFS auto-discovery -> station_status (+ enrichment).

Network rules from SPEC_FREEZE.md / task brief: descriptive User-Agent
``rentflip-research/0.1`` with no personal contact details, bounded
timeout, JSON only — feed content is parsed as data, never executed.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Optional

USER_AGENT = "rentflip-research/0.1"
DEFAULT_TIMEOUT = 12.0
MAX_BYTES = 64 * 1024 * 1024  # generous ceiling; station_status feeds are MBs


class FetchError(Exception):
    """Any fetch/parse failure; the CLI maps this to exit code 2."""


def _check_url(url: Any) -> str:
    if not isinstance(url, str) or not url.strip():
        raise FetchError("empty URL")
    url = url.strip()
    if "<" in url or ">" in url:
        raise FetchError(f"placeholder URL not fetched: {url!r}")
    if not (url.startswith("http://") or url.startswith("https://")):
        raise FetchError(f"only http(s) URLs are fetched: {url!r}")
    return url


def fetch_json(url: str, timeout: float = DEFAULT_TIMEOUT) -> Any:
    """GET *url* and parse the body as JSON.  Raises FetchError."""
    url = _check_url(url)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(MAX_BYTES + 1)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise FetchError(f"fetch failed for {url}: {exc}") from exc
    if len(body) > MAX_BYTES:
        raise FetchError(f"response too large (>{MAX_BYTES} bytes): {url}")
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise FetchError(f"invalid JSON from {url}: {exc}") from exc


def extract_feeds(discovery: Any) -> dict:
    """Map feed name -> URL from a GBFS auto-discovery (gbfs.json) payload.

    Handles v3.0 (``data.feeds``) and v2.x (``data.<lang>.feeds``; English
    preferred when several languages are published).
    """
    if not isinstance(discovery, dict):
        raise FetchError("discovery payload is not a JSON object")
    data = discovery.get("data")
    if not isinstance(data, dict):
        raise FetchError("discovery payload has no 'data' object")

    feed_lists = []
    if isinstance(data.get("feeds"), list):
        feed_lists.append(data["feeds"])
    else:
        languages = [
            (lang, value["feeds"])
            for lang, value in data.items()
            if isinstance(value, dict) and isinstance(value.get("feeds"), list)
        ]
        languages.sort(key=lambda item: 0 if item[0].lower().startswith("en") else 1)
        feed_lists.extend(feeds for _lang, feeds in languages)

    out: dict = {}
    for feeds in feed_lists:
        for entry in feeds:
            if isinstance(entry, dict):
                name, url = entry.get("name"), entry.get("url")
                if isinstance(name, str) and isinstance(url, str):
                    out.setdefault(name, url)
    return out


@dataclass
class FetchBundle:
    discovery_url: str
    feeds: dict
    station_status: Any
    vehicle_types: Optional[Any] = None
    station_information: Optional[Any] = None
    enrichment_errors: dict = field(default_factory=dict)


def fetch_bundle(
    discovery_url: str, timeout: float = DEFAULT_TIMEOUT
) -> FetchBundle:
    """Discovery -> station_status, plus best-effort enrichment feeds.

    station_status is required: a missing feed or a failed fetch raises
    FetchError.  vehicle_types / station_information are optional; their
    failure is recorded in ``enrichment_errors`` and classification then
    proceeds without unresolved/virtual information (never guessed).
    """
    discovery = fetch_json(discovery_url, timeout=timeout)
    feeds = extract_feeds(discovery)
    if "station_status" not in feeds:
        raise FetchError(
            f"discovery at {discovery_url} lists no station_status feed "
            f"(feeds: {sorted(feeds)})"
        )
    station_status = fetch_json(feeds["station_status"], timeout=timeout)

    bundle = FetchBundle(
        discovery_url=discovery_url, feeds=feeds, station_status=station_status
    )
    for feed_name, attr in (
        ("vehicle_types", "vehicle_types"),
        ("station_information", "station_information"),
    ):
        if feed_name in feeds:
            try:
                setattr(bundle, attr, fetch_json(feeds[feed_name], timeout=timeout))
            except FetchError as exc:
                bundle.enrichment_errors[feed_name] = str(exc)
    return bundle
