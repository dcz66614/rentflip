# P090 RentFlip — unit test report

Date: 2026-12-24. Scope: `src/core.py`, `src/fetch.py`, `src/cli.py`
against the frozen definitions in `SPEC_FREEZE.md` (not modified).
No census was run and nothing was pushed.

## Result

```
84 passed in 0.41s   (tests/test_core.py 60, tests/test_cli.py 10,
                      tests/test_fetch.py 14)
```

Run with: `python3 -m pytest tests/ -q` from the project root
(`tests/conftest.py` puts `src/` on `sys.path`). Note: this VM has no
system pytest; the run above used pytest 9.2.0 installed into a scratch
directory (`pip install --target /tmp/p090-pytest pytest`, then
`PYTHONPATH=/tmp/p090-pytest`). The code itself is stdlib-only
(Python 3.12), so the census runner needs no third-party packages —
only pytest if it wants to re-run the suite.

Script-entry smoke test (synthetic 2-station file, one Dott-style flip):
text mode printed the flip and exited 1; `--json` emitted the full
report; a missing file exited 2.

## What is implemented

- **core.py** (pure functions, no I/O): `parse_station_status`,
  `parse_vehicle_type_ids`, `station_virtual_map`, `classify_station`,
  `classify_feed`, `summarize`, `is_stale`, `infer_operator_family`.
  Categories: `flip` / `arith_diff` / `consistent` / `ineligible` /
  `excluded_stale` / `excluded_unresolved`, with raw flip/arith flags
  kept on excluded stations so sensitivity analyses can add them back.
- **fetch.py**: discovery → feeds (v3 `data.feeds`, v2 `data.<lang>.feeds`,
  English preferred) → `station_status`, with best-effort
  `vehicle_types` / `station_information` enrichment. User-Agent
  `rentflip-research/0.1` (no personal contact details), default timeout
  12 s, http(s) only, placeholder URLs refused, 64 MiB response cap,
  JSON parsed as data only.
- **cli.py** (`rent-flip`): `--url <discovery>` or `--file
  <station_status.json>`, `--json`, `--timeout`,
  `--vehicle-types-file` (offline unresolved check),
  `--include-absent-flags` (sensitivity mode). Exit 1 iff ≥1 strict
  flip, 2 on fetch/parse failure, else 0.

## Frozen-rule decisions (where the spec needed a reading)

- Headline total: `num_vehicles_available` (v3.0) when present, else
  `num_bikes_available` (v2.x); the field used is recorded per station.
- Flags: only `True` / int `1` are true (`"true"`, `2`, `None` are not).
  Absent `is_installed`/`is_renting` = ineligible in strict mode;
  `--include-absent-flags` is the sensitivity variant.
- Totals and counts must be non-negative ints as published: negatives,
  floats (including `3.0`), numeric strings and booleans are ineligible.
- Stale: `last_reported` ≤ epoch, or >7 days before feed `last_updated`
  (exactly 7 days is not stale). Missing/future `last_reported` is not
  stale — the spec excludes only the two named cases.
- Unresolved: only when a vehicle_types feed was actually fetched; a
  missing `vehicle_type_id` then counts as unresolved. Enrichment-feed
  fetch failure is recorded (`enrichment_errors`) and classification
  proceeds without the exclusion rather than guessing.
- Operator family: known-name mapping for the pilot families
  (dott / lyft incl. divvy / clem / pbsc incl. bicimad, plus
  nextbike/tier/voi/lime/bolt), else a host-label heuristic, else the
  first name token; every result carries its `basis`
  (`known`/`host`/`name`/`unknown`) — it is a grouping heuristic, not
  an attribution claim.

## Coverage of the brief's checklist

| Requirement | Where |
|---|---|
| v2 / v3 total fields, both-present priority | test_core: v2, v3, preferred, absent |
| bool `1`/`0` and `true`/`false` flags | parametrized flag forms (incl. `"true"`, `2`, `None`) |
| absent `is_renting` (strict + sensitivity) | test_core + CLI `--include-absent-flags` |
| negative / non-int total and count | parametrized (`-1`, `1.5`, `3.0`, `"3"`, `True`, `None`) |
| empty / malformed `vehicle_types_available` | `[]`, `None`, string, `[42]`, absent |
| stale (epoch, >7 d, exactly 7 d, missing, future) | test_core stale block + raw-vs-strict counts |
| flip direction, both ways; arith-diff-no-flip; both-zero | test_core classification block |
| unresolved vehicle_type_id | known/unknown/missing id, no-feed case, CLI file mode |
| CLI exit 1 / 0 / 2 and `--json` | test_cli: flip, no-flip, missing file, bad JSON, malformed feed, URL mode + fetch failure (mocked) |
| discovery parsing v2/v3, UA, timeout, URL guards | test_fetch (mocked `urlopen`, no network) |
| operator family inference | parametrized host/id/name cases |
