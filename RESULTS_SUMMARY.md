# P090 RentFlip — RESULTS SUMMARY

Snapshot census of MobilityData `systems.csv` (1,291 systems),
two snapshots 17 minutes apart, 2026-12-24
(T0 2026-12-24T23:25:10Z, T1 2026-12-24T23:42:36Z UTC — late
Christmas Eve in the European core region; see Limitations in the paper).
T0 status {'ok': 849, 'error': 114, 'no_station_status': 328}; T1 status {'ok': 850, 'error': 113, 'no_station_status': 328}.
Systems fetched OK in both with advancing feed timestamp:
833; of those, 512
had strict-eligible stations in both snapshots
(517 eligible in both regardless of timestamp).

## Headline (strict, persistent)
**31,948 / 147,901 = 21.60%**
of eligible stations flipped the boolean rent/no-rent answer between the
headline total and the per-type sum in both snapshots. This is a census of
the frame, not a sample: no sampling confidence interval is claimed.
Descriptive dispersion across clusters: system-cluster SE
7.80%; operator-family-cluster SE
17.82% (the family figure is the honest one —
51 Dott cities share one backend pattern and are not independent).
Flip at T0 31,979, at T1 31,968;
arithmetic difference without boolean flip at T1: 536.
Direction: {'total0_type_pos': 31947, 'total_pos_type0': 1}. The single reverse-direction flip (total positive, type sum zero) is station `st_d0lkt9smemg60qg04jog` (Linars - 4 routes) in `velo_modalis_angouleme` (Fifteen), total 1 vs type sum 0 in both snapshots.
Form factors at flip stations: {'bicycle': 25418, 'car': 126, 'scooter': 12345}.

## Concentration (anti-inflation decomposition)
Largest family: Dott. Excluding it:
139 /
115,763 =
0.120%.
Excluding Dott and Clem as well:
13 /
115,278 =
0.011%
(Lyft 10, PBSC/bicimad 2, Fifteen 1).
Systems with >=1 persistent flip: 56 /
512 advancing eligible systems
(10.94%); families {'PBSC': 1, 'Clem': 2, 'Dott': 51, 'Lyft': 1, 'Fifteen': 1}.

| family | denom | persistent flip | rate |
|---|---:|---:|---:|
| Dott | 32,138 | 31,809 | 98.98% |
| Clem | 485 | 126 | 25.98% |
| Lyft | 5,139 | 10 | 0.19% |
| PBSC | 6,165 | 2 | 0.03% |
| Fifteen | 1,734 | 1 | 0.06% |
| abmitlara | 15 | 0 | 0.00% |
| ecovelo | 890 | 0 | 0.00% |
| donkey | 7,489 | 0 | 0.00% |

| station kind | denom | persistent flip | rate |
|---|---:|---:|---:|
| unknown | 31,856 | 136 | 0.43% |
| physical | 18,654 | 3 | 0.02% |
| virtual | 97,391 | 31,809 | 32.66% |

| GBFS version | denom | persistent flip | rate |
|---|---:|---:|---:|
| 2.1 | 14 | 0 | 0.00% |
| 2.2 | 12,115 | 0 | 0.00% |
| 2.3 | 107,069 | 31,819 | 29.72% |
| 3.0 | 28,569 | 129 | 0.45% |
| 3.1 | 134 | 0 | 0.00% |

## Sensitivities (orthogonal, one at a time, all advancing systems)
| variant | flips | denom | rate | delta vs headline | excl. Dott |
|---|---:|---:|---:|---:|---:|
| add_stale | 43,545 | 167,522 | 25.99% | +4.39 pp | 0.116% (144/123,763) |
| add_unresolved | 31,948 | 147,915 | 21.60% | -0.00 pp | 0.120% (139/115,777) |
| absent_flags_eligible | 31,948 | 147,901 | 21.60% | +0.00 pp | 0.120% (139/115,763) |

Add-stale is not a small move: +4.39 pp,
because stale stations flip at a high rate; excluding Dott
the same variant is 0.116%.
Exclusions at T1: {'stale': 19990, 'unresolved': 14}.

## Missing-data bounds
System-level Manski bounds for the share of potential systems with >=1
persistent flip: [5.81%, 19.40%]
(56 observed flip systems, 777
known non-flip advancing systems, 131 unknown of
964 potential systems; 327
systems known to publish no station_status in both snapshots are excluded
from the potential set, and all 114
systems with a fetch error in either snapshot are in the unknown mass).
Station-level fetch-failure bounds are not identified, because failed
systems' station counts are unknown. The narrower station interval
[21.01%,
23.75%] is only a
non-advancing-attrition bound: it treats the
4,159 eligible T0 stations in
non-advancing systems as unknown and says nothing about fetch failures.

## Manual audit
65 stratified cases (15 Dott flip / 15 other flip / 15 consistent / 10 arith-no-flip / 10 excluded, seed 9001) read per-case with independent notes in data/audit_notes.json; 65/65 agreed with classifier (Wilson 95% upper bound on disagreement 5.58%, single annotator). Audit notes: bicimad arith diffs reconcile exactly via non-spec geofenced_count; Divvy totals are bicycle-only; several Paris Dott stations report exactly 3 bicycles.

## Non-claims
SHOULD-level inconsistency only (GBFS v2.3/v3.0). No claim a rider was
misled or a vehicle was physically present/absent. The canonical validator
does not check the sum (MobilityData gbfs-validator issue #156, open since
2023-11-13); this census measures what passes through that gap.
