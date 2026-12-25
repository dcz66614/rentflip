#!/usr/bin/env python3
"""Single-source analysis: census_t0/t1 -> results/summary.json.

R2 revision (Gemini R1 REVISE): this script no longer re-implements
classification. Every station is classified by ``src/core.py``
(``classify_station`` / ``infer_operator_family``), the same code the
``rent-flip`` CLI ships, so census numbers and tool behaviour cannot
drift apart. Sensitivity analyses iterate over *all* systems fetched OK
in both snapshots with advancing feed timestamps -- not only systems
that already have strict-eligible stations -- so a system whose every
station is stale / unresolved / flag-absent can be added back.

Census records are a reduced form of the raw feeds (scripts/census.py):
absent and explicit-null flags both appear as ``None`` and are treated
as absent here; the headline total is the single value census.py kept
(``num_bikes_available`` preferred over ``num_vehicles_available`` when
both were published, so a both-present disagreement cannot be rechecked
from the reduced record); a vehicle type counts as resolved iff
census.py found a form_factor for it in the vehicle_types feed.
"""
import collections
import json
import math
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from core import classify_station, infer_operator_family  # noqa: E402

DISPLAY_FAMILY = {
    "dott": "Dott", "clem": "Clem", "lyft": "Lyft", "pbsc": "PBSC",
    "fifteen": "Fifteen", "bcycle": "BCycle", "nextbike": "nextbike",
    "pony": "Pony", "tier": "TIER", "voi": "Voi", "lime": "Lime",
    "bolt": "Bolt", "bird": "Bird",
}
DIRECTION_KEY = {
    "total_zero_type_positive": "total0_type_pos",
    "total_positive_type_zero": "total_pos_type0",
}


def family(sysrec):
    """Operator family via core.infer_operator_family (single source)."""
    fam = infer_operator_family(
        discovery_url_or_host=sysrec.get("host"),
        name=sysrec.get("name"),
        system_id=sysrec.get("system_id"),
    )["family"]
    return DISPLAY_FAMILY.get(fam, fam)


def known_type_ids(sysrec):
    """Vehicle-type ids census.py resolved, or None if feed not fetched."""
    if not sysrec.get("vehicle_types_fetched"):
        return None
    return {
        t["vehicle_type_id"]
        for rec in sysrec.get("stations") or []
        for t in rec.get("types") or []
        if t.get("form_factor") is not None
    }


def census_station_to_core(rec, sysrec):
    """Rebuild a GBFS-shaped station dict from a reduced census record."""
    station = {"station_id": rec.get("station_id")}
    for flag in ("is_installed", "is_renting"):
        if rec.get(flag) is not None:  # absent/null collapsed in census
            station[flag] = rec[flag]
    if rec.get("total") is not None:
        version = str(sysrec.get("gbfs_version") or "")
        field = "num_vehicles_available" if version.startswith("3") \
            else "num_bikes_available"
        station[field] = rec["total"]
    if rec.get("last_reported") is not None:
        station["last_reported"] = rec["last_reported"]
    if isinstance(rec.get("types"), list):
        station["vehicle_types_available"] = [
            {"vehicle_type_id": t.get("vehicle_type_id"), "count": t.get("count")}
            for t in rec["types"]
        ]
    return station


def classify_census_station(rec, sysrec, known_ids, include_absent_flags=False):
    return classify_station(
        census_station_to_core(rec, sysrec),
        feed_last_updated=sysrec.get("last_updated"),
        known_vehicle_type_ids=known_ids,
        include_absent_flags=include_absent_flags,
    )


def snapshot_map(data, add_stale=False, add_unresolved=False,
                 include_absent_flags=False):
    """system_id -> {station_id: (sysrec, rec, StationResult)}.

    Includes every OK system (possibly with an empty station map) so
    sensitivity variants can add back whole systems.
    """
    out = {}
    for s in data["systems"]:
        if s["status"] != "ok":
            continue
        known = known_type_ids(s)
        m = {}
        for rec in s.get("stations") or []:
            r = classify_census_station(rec, s, known, include_absent_flags)
            if not r.eligible:
                continue
            if r.stale and not add_stale:
                continue
            if r.unresolved and not add_unresolved:
                continue
            m[rec["station_id"]] = (s, rec, r)
        out[s["system_id"]] = m
    return out


def advancing_system_ids(t0, t1):
    """Systems fetched OK in both snapshots with advancing last_updated.

    Deliberately independent of station eligibility: this is the
    population every sensitivity variant is evaluated over.
    """
    by0 = {s["system_id"]: s for s in t0["systems"]}
    out = []
    for s1 in t1["systems"]:
        s0 = by0.get(s1["system_id"])
        if not s0 or s0["status"] != "ok" or s1["status"] != "ok":
            continue
        lu0, lu1 = s0.get("last_updated"), s1.get("last_updated")
        if lu0 and lu1 and lu1 > lu0:
            out.append(s1["system_id"])
    return sorted(out)


def persistent_counts(m0, m1, system_ids, exclude_family=None):
    """(denom, persistent_flip) over common stations of system_ids."""
    denom = persist = 0
    for sid in system_ids:
        a, b = m0.get(sid) or {}, m1.get(sid) or {}
        if not a or not b:
            continue
        if exclude_family and family(next(iter(b.values()))[0]) == exclude_family:
            continue
        for stid in set(a) & set(b):
            denom += 1
            persist += bool(a[stid][2].is_flip and b[stid][2].is_flip)
    return denom, persist


def cluster_se(clusters, denom, rate):
    """CR0 cluster-robust SE of a ratio, descriptive dispersion only.

    clusters: iterable of (denom_i, persist_i). This census has no
    sampling design, so the SE is reported as a dispersion measure
    across clusters, never as a sampling confidence interval.
    """
    if not denom:
        return 0.0
    var = sum((p - rate * d) ** 2 for d, p in clusters) / denom ** 2
    return math.sqrt(var)


def system_manski_bounds(frame_systems, known_no_station, flip_systems,
                         known_nonflip_systems):
    """Manski bounds for the share of potential systems with >=1 flip.

    Potential systems = frame minus systems known to publish no
    station_status in both snapshots. Every other system whose flip
    status is unobserved (fetch error in either snapshot, non-advancing
    timestamp, ...) is unknown mass -- including all fetch failures.
    Station-level bounds are not identified (failed systems' station
    counts are unknown) and are not claimed.
    """
    potential = frame_systems - known_no_station
    unknown = potential - flip_systems - known_nonflip_systems
    return {
        "potential_systems": potential,
        "known_no_station_systems": known_no_station,
        "flip_systems": flip_systems,
        "known_nonflip_systems": known_nonflip_systems,
        "unknown_systems": unknown,
        "bounds_pct": [
            round(100 * flip_systems / potential, 4) if potential else None,
            round(100 * (flip_systems + unknown) / potential, 4) if potential else None,
        ],
    }


def _rate(persist, denom):
    return round(100 * persist / denom, 4) if denom else None


def main():
    t0 = json.load(open("data/census_t0.json"))
    t1 = json.load(open("data/census_t1.json"))
    rows = len(t0["systems"])
    status0 = collections.Counter(s["status"] for s in t0["systems"])
    status1 = collections.Counter(s["status"] for s in t1["systems"])
    by0 = {s["system_id"]: s for s in t0["systems"]}
    by1 = {s["system_id"]: s for s in t1["systems"]}

    m0, m1 = snapshot_map(t0), snapshot_map(t1)
    advancing = advancing_system_ids(t0, t1)
    eligible_both = sorted(sid for sid in advancing if m0.get(sid) and m1.get(sid))
    eligible_both_any = sorted(sid for sid in m0 if m0.get(sid) and m1.get(sid))

    denom = persist = flip_t0 = flip_t1 = arith = 0
    by_family = collections.defaultdict(lambda: [0, 0])
    by_virtual = collections.defaultdict(lambda: [0, 0])
    by_version = collections.defaultdict(lambda: [0, 0])
    by_direction = collections.Counter()
    by_form = collections.Counter()
    flip_systems, examples, reverse_examples = [], [], []
    examples_per_family = collections.Counter()
    clusters = []  # (sid, family, denom_i, persist_i)
    for sid in advancing:
        a, b = m0.get(sid) or {}, m1.get(sid) or {}
        common = set(a) & set(b)
        if not common:
            continue
        s_rec = by1[sid]
        fam = family(s_rec)
        d_i = p_i = 0
        for stid in common:
            _, rec0, r0 = a[stid]
            _, rec1, r1 = b[stid]
            denom += 1
            d_i += 1
            flip_t0 += r0.is_flip
            flip_t1 += r1.is_flip
            arith += bool(r1.is_arith_diff and not r1.is_flip)
            v = rec1.get("is_virtual_station")
            vk = "virtual" if v is True else "physical" if v is False else "unknown"
            ver = str(s_rec.get("gbfs_version") or s_rec.get("versions"))
            for bucket, key in [(by_family, fam), (by_virtual, vk), (by_version, ver)]:
                bucket[key][0] += 1
            if r0.is_flip and r1.is_flip:
                persist += 1
                p_i += 1
                by_family[fam][1] += 1
                by_virtual[vk][1] += 1
                by_version[ver][1] += 1
                by_direction[DIRECTION_KEY.get(r1.direction, r1.direction)] += 1
                forms = {t.get("form_factor") or "unresolved"
                         for t in rec1["types"] if t["count"] > 0}
                for fo in forms:
                    by_form[fo] += 1
                ex = {"system_id": sid, "family": fam, "station_id": stid,
                      "name": rec1.get("name"), "is_virtual_station": v,
                      "direction": DIRECTION_KEY.get(r1.direction, r1.direction),
                      "total_t0": r0.total, "type_sum_t0": r0.type_sum,
                      "total_t1": r1.total, "type_sum_t1": r1.type_sum,
                      "types": rec1["types"]}
                if r1.direction == "total_positive_type_zero":
                    reverse_examples.append(ex)
                if fam != "Dott" and examples_per_family[fam] < 5:
                    examples.append(ex)
                    examples_per_family[fam] += 1
        clusters.append((sid, fam, d_i, p_i))
        if p_i:
            flip_systems.append({"system_id": sid, "family": fam,
                                 "denom": d_i, "persistent_flip": p_i})

    rate = persist / denom if denom else 0
    se_system = cluster_se([(d, p) for _, _, d, p in clusters], denom, rate)
    fam_clusters = collections.defaultdict(lambda: [0, 0])
    for _, fam, d, p in clusters:
        fam_clusters[fam][0] += d
        fam_clusters[fam][1] += p
    se_family = cluster_se([tuple(v) for v in fam_clusters.values()], denom, rate)

    fam_flip = collections.Counter(f["family"] for f in flip_systems)
    largest = max(by_family.items(), key=lambda kv: kv[1][1]) if by_family else (None, [0, 0])
    excl_denom, excl_persist = denom - largest[1][0], persist - largest[1][1]
    # Excluding Dott and Clem: the residual long tail.
    dc_denom = denom - sum(by_family[f][0] for f in ("Dott", "Clem") if f in by_family)
    dc_persist = persist - sum(by_family[f][1] for f in ("Dott", "Clem") if f in by_family)

    # Sensitivities: orthogonal, over ALL advancing systems (R1 bug fix),
    # each also reported excluding the largest family.
    sens = {}
    for label, kw in [("add_stale", {"add_stale": True}),
                      ("add_unresolved", {"add_unresolved": True}),
                      ("absent_flags_eligible", {"include_absent_flags": True})]:
        a, b = snapshot_map(t0, **kw), snapshot_map(t1, **kw)
        dd, pp = persistent_counts(a, b, advancing)
        ed, ep = persistent_counts(a, b, advancing, exclude_family=largest[0])
        sens[label] = {
            "denom": dd, "persistent_flip": pp, "rate_pct": _rate(pp, dd),
            "delta_pp_vs_headline": round(100 * pp / dd - 100 * rate, 4) if dd else None,
            "excluding_largest_family": {
                "denom": ed, "persistent_flip": ep, "rate_pct": _rate(ep, ed)},
        }

    # Exclusions counted at T1 (raw-eligible stations, via core).
    excl = collections.Counter()
    for s in t1["systems"]:
        if s["status"] != "ok":
            continue
        known = known_type_ids(s)
        for rec in s.get("stations") or []:
            r = classify_census_station(rec, s, known)
            if r.eligible:
                if r.stale:
                    excl["stale"] += 1
                if r.unresolved:
                    excl["unresolved"] += 1

    # Station-level attrition bound (NOT a fetch-failure Manski bound):
    # eligible T0 stations in systems that did not advance.
    nonadv_denom = sum(len(m) for sid, m in m0.items() if sid not in set(advancing))

    # System-level Manski bounds including every fetch failure.
    known_no_station = sum(
        1 for sid in by0
        if by0[sid]["status"] == "no_station_status"
        and by1.get(sid, {}).get("status") == "no_station_status")
    # Known non-flip: advancing systems with no persistent flip (including
    # zero-common-eligible systems, where a strict flip is impossible on
    # the observed feeds).
    known_nonflip = len(advancing) - len(flip_systems)
    manski = system_manski_bounds(rows, known_no_station,
                                  len(flip_systems), known_nonflip)
    manski["fetch_error_systems_either_snapshot"] = sum(
        1 for sid in by0
        if by0[sid]["status"] == "error" or by1.get(sid, {}).get("status") == "error")

    def iso(ts):
        return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    summary = {
        "frame_systems": rows,
        "t0_fetched_at": t0["fetched_at"], "t1_fetched_at": t1["fetched_at"],
        "t0_fetched_iso_utc": iso(t0["fetched_at"]),
        "t1_fetched_iso_utc": iso(t1["fetched_at"]),
        "gap_seconds": t1["fetched_at"] - t0["fetched_at"],
        "status_t0": dict(status0), "status_t1": dict(status1),
        "advancing_systems": len(advancing),
        "eligible_systems_both": len(eligible_both_any),
        "advancing_eligible_systems": len(eligible_both),
        "denom_stations": denom, "persistent_flip": persist,
        "headline_rate_pct": round(100 * rate, 4),
        # Descriptive dispersion across clusters; census, no sampling CI.
        "cluster_se_system_pct": round(100 * se_system, 4),
        "cluster_se_family_pct": round(100 * se_family, 4),
        "flip_t0": flip_t0, "flip_t1": flip_t1, "arith_no_flip_t1": arith,
        "flip_systems": sorted(flip_systems, key=lambda x: -x["persistent_flip"]),
        "flip_system_count": len(flip_systems), "flip_families": dict(fam_flip),
        "by_family": {k: {"denom": v[0], "persistent_flip": v[1],
                          "rate_pct": _rate(v[1], v[0])}
                      for k, v in sorted(by_family.items(), key=lambda kv: -kv[1][1])},
        "by_virtual": {k: {"denom": v[0], "persistent_flip": v[1],
                           "rate_pct": _rate(v[1], v[0])}
                       for k, v in by_virtual.items()},
        "by_version": {k: {"denom": v[0], "persistent_flip": v[1],
                           "rate_pct": _rate(v[1], v[0])}
                       for k, v in sorted(by_version.items())},
        "by_direction": dict(by_direction),
        "by_form_factor_flip_stations": dict(by_form),
        "largest_family": largest[0],
        "excluding_largest_family": {
            "denom": excl_denom, "persistent_flip": excl_persist,
            "rate_pct": _rate(excl_persist, excl_denom)},
        "excluding_dott_and_clem": {
            "denom": dc_denom, "persistent_flip": dc_persist,
            "rate_pct": _rate(dc_persist, dc_denom)},
        "system_level_rate_pct": _rate(len(flip_systems), len(eligible_both)),
        "exclusions_t1": dict(excl), "sensitivities": sens,
        "nonadvancing_eligible_stations_t0": nonadv_denom,
        "nonadvancing_attrition_bound_pct": [
            _rate(persist, denom + nonadv_denom),
            _rate(persist + nonadv_denom, denom + nonadv_denom)],
        "system_manski": manski,
        "examples_non_dott": examples,
        "reverse_flip_examples": reverse_examples,
    }
    json.dump(summary, open("results/summary.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in summary.items()
                      if k not in ("flip_systems", "examples_non_dott",
                                   "reverse_flip_examples")}, indent=1))


if __name__ == "__main__":
    main()
