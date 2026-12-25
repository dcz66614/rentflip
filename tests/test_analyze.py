"""Tests for scripts/analyze.py (R2: census numbers reuse src/core.py)."""
import importlib.util
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
_spec = importlib.util.spec_from_file_location(
    "p090_analyze", os.path.join(ROOT, "scripts", "analyze.py"))
analyze = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analyze)


def station(sid="s1", total=0, count=3, installed=True, renting=True,
            last_reported=1_000_000, form="bicycle", tid="bike"):
    return {"station_id": sid, "is_installed": installed,
            "is_renting": renting, "total": total,
            "last_reported": last_reported, "name": sid,
            "is_virtual_station": True,
            "types": [{"vehicle_type_id": tid, "count": count,
                       "form_factor": form}]}


def system(sid, stations, lu=1_000_100, host="example.org", name=None,
           status="ok", vt=True):
    return {"system_id": sid, "name": name or sid, "host": host,
            "status": status, "stations": stations, "last_updated": lu,
            "gbfs_version": "2.3", "vehicle_types_fetched": vt}


def census(*systems):
    return {"fetched_at": 0, "systems": list(systems)}


def test_family_unification():
    assert analyze.family(system("a", [], host="gbfs.kappa.fifteen.eu")) == "Fifteen"
    assert analyze.family(system("b", [], host="gbfs.partners.fifteen.eu")) == "Fifteen"
    assert analyze.family(system("c", [], host="gbfs.capitalbikeshare.com")) == "Lyft"
    assert analyze.family(system("d", [], host="toronto.publicbikesystem.net")) == "PBSC"
    assert analyze.family(system("e", [], host="x.bcycle.com")) == "BCycle"


def test_classification_uses_core_flag_rules():
    # Float 1.0 flag: core rejects (analyze R1 accepted via x == 1).
    rec = station(installed=1.0)
    r = analyze.classify_census_station(rec, system("a", [rec]), {"bike"})
    assert not r.eligible
    # Explicit None flag collapses to absent in census records: strict
    # ineligible, eligible only in the absent-flags sensitivity.
    rec = station(renting=None)
    s = system("a", [rec])
    assert not analyze.classify_census_station(rec, s, {"bike"}).eligible
    r = analyze.classify_census_station(rec, s, {"bike"},
                                        include_absent_flags=True)
    assert r.eligible and r.is_flip


def test_unresolved_via_known_ids():
    rec = station(form=None, tid="mystery")
    s = system("a", [rec])
    r = analyze.classify_census_station(rec, s, analyze.known_type_ids(s))
    assert r.eligible and r.unresolved and not r.strict_eligible
    # vehicle_types not fetched -> no unresolved exclusion.
    s2 = system("a", [rec], vt=False)
    r2 = analyze.classify_census_station(rec, s2, analyze.known_type_ids(s2))
    assert r2.strict_eligible


def _pair(sys0, sys1):
    return census(sys0), census(sys1)


def test_sensitivity_adds_back_whole_stale_system():
    # Every station stale: system has no strict-eligible station, so R1's
    # loop over strict-advancing systems could never add it back.
    stale = station(last_reported=0)
    t0, t1 = _pair(system("stale-sys", [stale], lu=100),
                   system("stale-sys", [dict(stale)], lu=200))
    adv = analyze.advancing_system_ids(t0, t1)
    assert adv == ["stale-sys"]
    strict = analyze.persistent_counts(
        analyze.snapshot_map(t0), analyze.snapshot_map(t1), adv)
    assert strict == (0, 0)
    added = analyze.persistent_counts(
        analyze.snapshot_map(t0, add_stale=True),
        analyze.snapshot_map(t1, add_stale=True), adv)
    assert added == (1, 1)


def test_sensitivity_adds_back_whole_absent_flag_system():
    rec = station(installed=None, renting=None)
    t0, t1 = _pair(system("noflags", [rec], lu=100),
                   system("noflags", [dict(rec)], lu=200))
    adv = analyze.advancing_system_ids(t0, t1)
    assert analyze.persistent_counts(
        analyze.snapshot_map(t0), analyze.snapshot_map(t1), adv) == (0, 0)
    assert analyze.persistent_counts(
        analyze.snapshot_map(t0, include_absent_flags=True),
        analyze.snapshot_map(t1, include_absent_flags=True), adv) == (1, 1)


def test_sensitivity_adds_back_whole_unresolved_system():
    rec = station(form=None, tid="mystery")
    t0, t1 = _pair(system("unres", [rec], lu=100),
                   system("unres", [dict(rec)], lu=200))
    adv = analyze.advancing_system_ids(t0, t1)
    assert analyze.persistent_counts(
        analyze.snapshot_map(t0), analyze.snapshot_map(t1), adv) == (0, 0)
    assert analyze.persistent_counts(
        analyze.snapshot_map(t0, add_unresolved=True),
        analyze.snapshot_map(t1, add_unresolved=True), adv) == (1, 1)


def test_advancing_ignores_eligibility_but_requires_ok_and_time():
    t0 = census(system("a", [], lu=100), system("b", [], lu=100),
                system("c", [], lu=100, status="error"))
    t1 = census(system("a", [], lu=200), system("b", [], lu=100),
                system("c", [], lu=200))
    assert analyze.advancing_system_ids(t0, t1) == ["a"]


def test_persistent_counts_exclude_family():
    dott = station("d1")
    other = station("o1")
    t0 = census(system("dott-x", [dott], lu=100, host="ridedott.com"),
                system("clem-x", [other], lu=100, host="clem.example"))
    t1 = census(system("dott-x", [dict(dott)], lu=200, host="ridedott.com"),
                system("clem-x", [dict(other)], lu=200, host="clem.example"))
    adv = analyze.advancing_system_ids(t0, t1)
    m0, m1 = analyze.snapshot_map(t0), analyze.snapshot_map(t1)
    assert analyze.persistent_counts(m0, m1, adv) == (2, 2)
    assert analyze.persistent_counts(m0, m1, adv, exclude_family="Dott") == (1, 1)


def test_system_manski_includes_fetch_failures():
    # 100 frame, 30 known no-station, 10 flip, 40 known non-flip:
    # unknown mass is 20 (fetch failures etc.), bounds [10/70, 30/70].
    out = analyze.system_manski_bounds(100, 30, 10, 40)
    assert out["potential_systems"] == 70
    assert out["unknown_systems"] == 20
    assert out["bounds_pct"] == [round(100 * 10 / 70, 4),
                                 round(100 * 30 / 70, 4)]


def test_cluster_se_descriptive():
    # Single cluster: SE is 0 by construction; two opposite clusters widen.
    assert analyze.cluster_se([(10, 5)], 10, 0.5) == 0.0
    se = analyze.cluster_se([(10, 10), (10, 0)], 20, 0.5)
    assert abs(se - (50 ** 0.5) / 20) < 1e-12
