# P090 RentFlip — RESULTS SUMMARY

Snapshot census of MobilityData `systems.csv` (1,291 systems),
two snapshots 17 minutes apart (fetched_at gap), 2026-12-24.
T0 status {'ok': 849, 'error': 114, 'no_station_status': 328}; T1 status {'ok': 850, 'error': 113, 'no_station_status': 328}.
Eligible systems in both: 517; with advancing
feed timestamp: 512.

## Headline (strict, persistent)
**31,948 / 147,901 = 21.60%**
of eligible stations flipped the boolean rent/no-rent answer between the
headline total and the per-type sum in both snapshots
(cluster-robust 95% CI 6.31%--36.90%,
systems as clusters). Flip at T0 31,979, at T1 31,968;
arithmetic difference without boolean flip at T1: 536.
Direction: {'total0_type_pos': 31947, 'total_pos_type0': 1}. Form factors at flip stations:
{'bicycle': 25418, 'car': 126, 'scooter': 12345}.

## Concentration (anti-inflation decomposition)
Largest family: Dott. Excluding it:
139 /
115,763 =
0.12%.
Systems with >=1 persistent flip: 56 /
512 advancing eligible systems
(10.94%); families {'PBSC': 1, 'Clem': 2, 'Dott': 51, 'Lyft': 1, 'gbfs.partners.fifteen.eu': 1}.

| family | denom | persistent flip | rate |
|---|---:|---:|---:|
| Dott | 32,138 | 31,809 | 98.98% |
| Clem | 485 | 126 | 25.98% |
| Lyft | 4,267 | 10 | 0.23% |
| PBSC | 6,165 | 2 | 0.03% |
| gbfs.partners.fifteen.eu | 1,165 | 1 | 0.09% |
| abmitlara.de | 15 | 0 | 0.00% |
| api.gbfs.v3.0.ecovelo.mobi | 890 | 0 | 0.00% |
| stables.donkey.bike | 7,489 | 0 | 0.00% |

| station kind | denom | persistent flip | rate |
|---|---:|---:|---:|
| unknown | 31,856 | 136 | 0.43% |
| physical | 18,654 | 3 | 0.02% |
| virtual | 97,391 | 31,809 | 32.66% |

## Sensitivities (orthogonal, one at a time)
{
 "add_stale": {
  "denom": 163123,
  "persistent_flip": 43537,
  "rate_pct": 26.6897
 },
 "add_unresolved": {
  "denom": 147914,
  "persistent_flip": 31948,
  "rate_pct": 21.599
 },
 "absent_flags_eligible": {
  "denom": 147901,
  "persistent_flip": 31948,
  "rate_pct": 21.6009
 }
}
Exclusions at T1: {'stale': 19990, 'unresolved': 14}.
Fetch-failure Manski bounds on headline: [21.0101, 23.7452] (%),
using 4,159 eligible T0 stations in
non-advancing systems as the unknown mass.

## Manual audit
65 stratified cases (15 Dott flip / 15 other flip / 15 consistent / 10 arith-no-flip / 10 excluded, seed 9001) read per-case with independent notes in data/audit_notes.json; 65/65 agreed with classifier (Wilson 95% upper bound on disagreement 5.58%, single annotator). Audit notes: bicimad arith diffs reconcile exactly via non-spec geofenced_count; Divvy totals are bicycle-only; several Paris Dott stations report exactly 3 bicycles.

## Non-claims
SHOULD-level inconsistency only (GBFS v2.3/v3.0). No claim a rider was
misled or a vehicle was physically present/absent. The canonical validator
does not check the sum (MobilityData gbfs-validator issue #156, open since
2023-11-13); this census measures what passes through that gap.
