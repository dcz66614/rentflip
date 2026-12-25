"""RentFlip core: pure classification of GBFS station_status snapshots.

Implements the frozen definitions in SPEC_FREEZE.md (2026-12-24):

* Eligible station (strict): ``is_installed`` and ``is_renting`` true
  (``True``/``1``; absent counts as not eligible in strict mode, the
  sensitivity mode ``include_absent_flags=True`` treats absent as true),
  headline total present as a non-negative int, ``vehicle_types_available``
  a present non-empty list whose every ``count`` is a non-negative int.
* Headline total: ``num_vehicles_available`` (GBFS v3.0) when present,
  otherwise ``num_bikes_available`` (GBFS v2.x).
* Flip: ``(total > 0) != (type_sum > 0)``.  Arithmetic difference without a
  flip is recorded separately.
* Strict exclusions: stale stations (``last_reported`` at epoch, or more
  than 7 days before the feed ``last_updated``) and stations whose
  ``vehicle_type_id`` is unresolved against a fetched vehicle_types feed.

Everything here is a pure function over already-parsed dicts: no I/O, no
network, and feed content is never executed.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable, Mapping, Optional
from urllib.parse import urlparse

STALE_WINDOW_SECONDS = 7 * 24 * 60 * 60

TOTAL_FIELDS = ("num_vehicles_available", "num_bikes_available")

DIRECTION_TOTAL_ZERO = "total_zero_type_positive"
DIRECTION_TYPE_ZERO = "total_positive_type_zero"

# Category labels assigned by classify_station().
CATEGORY_FLIP = "flip"
CATEGORY_ARITH_DIFF = "arith_diff"
CATEGORY_CONSISTENT = "consistent"
CATEGORY_INELIGIBLE = "ineligible"
CATEGORY_EXCLUDED_STALE = "excluded_stale"
CATEGORY_EXCLUDED_UNRESOLVED = "excluded_unresolved"


# --------------------------------------------------------------------------
# Primitive predicates
# --------------------------------------------------------------------------

def is_true_flag(value: Any) -> bool:
    """GBFS boolean flag: only ``True`` and int ``1`` count as true.

    GBFS v2.x serialises these flags as 0/1, v3.0 as true/false.  Strings
    such as ``"true"`` and other ints are not accepted.
    """
    if value is True:
        return True
    return type(value) is int and value == 1


def is_nonnegative_int(value: Any) -> bool:
    """True iff *value* is an int (not bool) and >= 0.

    Floats (even ``3.0``), numeric strings and booleans are rejected: the
    frozen eligibility rule requires a non-negative int as published.
    """
    return type(value) is int and value >= 0


def _is_number(value: Any) -> bool:
    return type(value) in (int, float)


# --------------------------------------------------------------------------
# Feed parsing
# --------------------------------------------------------------------------

@dataclass
class ParsedFeed:
    """A station_status feed reduced to what classification needs."""

    last_updated: Optional[float]
    version: Optional[str]
    stations: list


def parse_station_status(payload: Any) -> ParsedFeed:
    """Validate and unpack a station_status JSON payload.

    Raises ``ValueError`` with a plain message on any structural problem;
    callers turn that into exit code 2.
    """
    if not isinstance(payload, dict):
        raise ValueError("station_status payload is not a JSON object")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("station_status payload has no 'data' object")
    stations = data.get("stations")
    if not isinstance(stations, list):
        raise ValueError("station_status 'data.stations' is not a list")

    last_updated = payload.get("last_updated")
    if last_updated is None:
        last_updated = payload.get("lastUpdated")  # tolerate camelCase feeds
    if last_updated is not None and not _is_number(last_updated):
        last_updated = None

    version = payload.get("version")
    if version is not None and not isinstance(version, str):
        version = str(version)

    return ParsedFeed(
        last_updated=last_updated, version=version, stations=stations
    )


def parse_vehicle_type_ids(payload: Any) -> set:
    """Extract the set of vehicle_type_id strings from a vehicle_types feed.

    Raises ``ValueError`` if the payload is not shaped like a vehicle_types
    feed.  Entries without a usable id are skipped.
    """
    if not isinstance(payload, dict):
        raise ValueError("vehicle_types payload is not a JSON object")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("vehicle_types payload has no 'data' object")
    types = data.get("vehicle_types")
    if not isinstance(types, list):
        raise ValueError("vehicle_types 'data.vehicle_types' is not a list")
    ids = set()
    for entry in types:
        if isinstance(entry, dict):
            vid = entry.get("vehicle_type_id")
            if isinstance(vid, str) and vid:
                ids.add(vid)
    return ids


def station_virtual_map(payload: Any) -> dict:
    """Map station_id -> True/False/None (virtual/physical/unknown).

    From a station_information feed's ``is_virtual_station`` flag.  Returns
    an empty dict for a malformed payload rather than raising: this feed is
    enrichment, never a reason to fail classification.
    """
    out: dict = {}
    if not isinstance(payload, dict):
        return out
    data = payload.get("data")
    if not isinstance(data, dict):
        return out
    stations = data.get("stations")
    if not isinstance(stations, list):
        return out
    for entry in stations:
        if not isinstance(entry, dict):
            continue
        sid = entry.get("station_id")
        if sid is None:
            continue
        if "is_virtual_station" not in entry:
            out[str(sid)] = None
        else:
            out[str(sid)] = is_true_flag(entry.get("is_virtual_station"))
    return out


# --------------------------------------------------------------------------
# Station classification
# --------------------------------------------------------------------------

@dataclass
class StationResult:
    station_id: Optional[str]
    category: str
    eligible: bool  # raw eligibility, before stale/unresolved exclusions
    strict_eligible: bool  # eligible and not excluded
    total: Optional[int] = None
    total_field: Optional[str] = None
    type_sum: Optional[int] = None
    is_flip: bool = False
    is_arith_diff: bool = False
    direction: Optional[str] = None
    stale: bool = False
    unresolved: bool = False
    unresolved_type_ids: list = field(default_factory=list)
    reasons: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _flag_ok(station: Mapping, name: str, include_absent: bool,
             reasons: list) -> bool:
    if name not in station:
        if include_absent:
            return True
        reasons.append(f"{name}_absent")
        return False
    if is_true_flag(station.get(name)):
        return True
    reasons.append(f"{name}_not_true")
    return False


def is_stale(last_reported: Any, feed_last_updated: Any) -> bool:
    """Stale iff last_reported is at epoch or >7 days before last_updated.

    A missing/non-numeric ``last_reported`` is not stale by this rule (the
    frozen spec excludes only the two named cases); a future
    ``last_reported`` is not stale either.
    """
    if not _is_number(last_reported):
        return False
    if last_reported <= 0:
        return True
    if _is_number(feed_last_updated):
        return (feed_last_updated - last_reported) > STALE_WINDOW_SECONDS
    return False


def classify_station(
    station: Any,
    feed_last_updated: Any = None,
    known_vehicle_type_ids: Optional[Iterable] = None,
    include_absent_flags: bool = False,
) -> StationResult:
    """Classify one station dict from a station_status feed.

    ``known_vehicle_type_ids=None`` means the vehicle_types feed was not
    fetched, so no station is excluded as unresolved.  When a set is given
    (even an empty one), any ``vehicle_type_id`` outside it — or missing —
    makes the station unresolved.
    """
    if not isinstance(station, dict):
        return StationResult(
            station_id=None,
            category=CATEGORY_INELIGIBLE,
            eligible=False,
            strict_eligible=False,
            reasons=["station_not_object"],
        )

    sid = station.get("station_id")
    station_id = None if sid is None else str(sid)
    reasons: list = []

    installed_ok = _flag_ok(station, "is_installed", include_absent_flags, reasons)
    renting_ok = _flag_ok(station, "is_renting", include_absent_flags, reasons)

    total: Optional[int] = None
    total_field: Optional[str] = None
    for name in TOTAL_FIELDS:
        if name in station:
            total_field = name
            if is_nonnegative_int(station.get(name)):
                total = station[name]
            else:
                reasons.append(f"{name}_not_nonnegative_int")
            break
    else:
        reasons.append("total_absent")

    type_sum: Optional[int] = None
    type_ids: list = []
    types = station.get("vehicle_types_available")
    if not isinstance(types, list) or not types:
        reasons.append("vehicle_types_available_absent_or_empty")
    else:
        counts_ok = True
        running = 0
        for entry in types:
            if not isinstance(entry, dict):
                counts_ok = False
                reasons.append("vehicle_type_entry_not_object")
                continue
            type_ids.append(entry.get("vehicle_type_id"))
            count = entry.get("count")
            if is_nonnegative_int(count):
                running += count
            else:
                counts_ok = False
                reasons.append("count_not_nonnegative_int")
        if counts_ok:
            type_sum = running

    eligible = bool(
        installed_ok and renting_ok and total is not None and type_sum is not None
    )
    if not eligible:
        return StationResult(
            station_id=station_id,
            category=CATEGORY_INELIGIBLE,
            eligible=False,
            strict_eligible=False,
            total=total,
            total_field=total_field,
            type_sum=type_sum,
            reasons=reasons,
        )

    assert total is not None and type_sum is not None  # for type checkers
    flip = (total > 0) != (type_sum > 0)
    arith = total != type_sum
    direction = None
    if flip:
        direction = (
            DIRECTION_TOTAL_ZERO if total == 0 else DIRECTION_TYPE_ZERO
        )

    stale = is_stale(station.get("last_reported"), feed_last_updated)

    unresolved_ids: list = []
    if known_vehicle_type_ids is not None:
        known = set(known_vehicle_type_ids)
        for vid in type_ids:
            if not (isinstance(vid, str) and vid in known):
                unresolved_ids.append(vid)
    unresolved = bool(unresolved_ids)

    if stale:
        category = CATEGORY_EXCLUDED_STALE
        reasons.append("stale")
    elif unresolved:
        category = CATEGORY_EXCLUDED_UNRESOLVED
        reasons.append("unresolved_vehicle_type_id")
    elif flip:
        category = CATEGORY_FLIP
    elif arith:
        category = CATEGORY_ARITH_DIFF
    else:
        category = CATEGORY_CONSISTENT

    return StationResult(
        station_id=station_id,
        category=category,
        eligible=True,
        strict_eligible=not (stale or unresolved),
        total=total,
        total_field=total_field,
        type_sum=type_sum,
        is_flip=flip,
        is_arith_diff=arith,
        direction=direction,
        stale=stale,
        unresolved=unresolved,
        unresolved_type_ids=unresolved_ids,
        reasons=reasons,
    )


def classify_feed(
    payload: Any,
    known_vehicle_type_ids: Optional[Iterable] = None,
    include_absent_flags: bool = False,
) -> tuple:
    """Parse + classify a whole station_status payload.

    Returns ``(ParsedFeed, [StationResult, ...])``.
    """
    feed = parse_station_status(payload)
    results = [
        classify_station(
            station,
            feed_last_updated=feed.last_updated,
            known_vehicle_type_ids=known_vehicle_type_ids,
            include_absent_flags=include_absent_flags,
        )
        for station in feed.stations
    ]
    return feed, results


def summarize(results: Iterable[StationResult]) -> dict:
    """Aggregate counts over StationResults (strict headline + raw)."""
    results = list(results)
    strict = [r for r in results if r.strict_eligible]
    return {
        "stations": len(results),
        "eligible": sum(1 for r in results if r.eligible),
        "strict_eligible": len(strict),
        "ineligible": sum(1 for r in results if not r.eligible),
        "excluded_stale": sum(1 for r in results if r.eligible and r.stale),
        "excluded_unresolved": sum(
            1 for r in results if r.eligible and not r.stale and r.unresolved
        ),
        "flips": sum(1 for r in strict if r.is_flip),
        "flips_raw": sum(1 for r in results if r.eligible and r.is_flip),
        "arith_diff_no_flip": sum(
            1 for r in strict if r.is_arith_diff and not r.is_flip
        ),
        "consistent": sum(1 for r in strict if r.category == CATEGORY_CONSISTENT),
        "flips_by_direction": {
            DIRECTION_TOTAL_ZERO: sum(
                1 for r in strict if r.direction == DIRECTION_TOTAL_ZERO
            ),
            DIRECTION_TYPE_ZERO: sum(
                1 for r in strict if r.direction == DIRECTION_TYPE_ZERO
            ),
        },
    }


# --------------------------------------------------------------------------
# Operator family inference
# --------------------------------------------------------------------------

# Substring -> family, checked against host, system id and display name.
# Only families named in the frozen spec / pilot plus a few unambiguous
# GBFS operators; everything else falls back to a host/name heuristic and
# is labelled as inferred, never as fact.
_KNOWN_FAMILIES = (
    ("dott", "dott"),
    ("capitalbikeshare", "lyft"),
    ("lyft", "lyft"),
    ("divvy", "lyft"),
    ("clem", "clem"),
    ("fifteen", "fifteen"),
    ("publicbikesystem", "pbsc"),
    ("bicimad", "pbsc"),
    ("pbsc", "pbsc"),
    ("bcycle", "bcycle"),
    ("nextbike", "nextbike"),
    ("getapony", "pony"),
    ("pony", "pony"),
    ("tier", "tier"),
    ("voi", "voi"),
    ("lime", "lime"),
    ("bolt", "bolt"),
    ("bird", "bird"),
)

_HOST_PREFIXES = {"www", "gbfs", "api", "feeds", "feed", "open-data",
                  "opendata", "data", "public"}


def _host_of(value: Optional[str]) -> str:
    if not value:
        return ""
    text = str(value).strip().lower()
    if "://" in text:
        text = urlparse(text).netloc
    text = text.split("/")[0].split(":")[0].split("@")[-1]
    return text


def infer_operator_family(
    discovery_url_or_host: Optional[str] = None,
    name: Optional[str] = None,
    system_id: Optional[str] = None,
) -> dict:
    """Infer an operator family label from host / system id / name.

    Returns ``{"family": str, "basis": "known"|"host"|"name"|"unknown"}``.
    This is a grouping heuristic for decomposition, not an attribution
    claim about who operates a system.
    """
    host = _host_of(discovery_url_or_host)
    haystacks = [host, (system_id or "").lower(), (name or "").lower()]
    for needle, family in _KNOWN_FAMILIES:
        if any(needle in h for h in haystacks if h):
            return {"family": family, "basis": "known"}

    if host:
        labels = [p for p in host.split(".") if p]
        while len(labels) > 2 and labels[0] in _HOST_PREFIXES:
            labels.pop(0)
        if len(labels) >= 2:
            return {"family": labels[-2], "basis": "host"}
        if labels:
            return {"family": labels[0], "basis": "host"}

    if name:
        tokens = re.findall(r"[a-z0-9]+", name.lower())
        if tokens:
            return {"family": tokens[0], "basis": "name"}

    if system_id:
        tokens = re.findall(r"[a-z0-9]+", system_id.lower())
        if tokens:
            return {"family": tokens[0], "basis": "name"}

    return {"family": "unknown", "basis": "unknown"}
