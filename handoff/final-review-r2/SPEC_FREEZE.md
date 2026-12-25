# P090 RentFlip — SPEC FREEZE (2026-12-24, before census)

## Question
In a GBFS station_status snapshot, do the headline total
(`num_bikes_available` v2.x / `num_vehicles_available` v3.0) and the sum of
`vehicle_types_available[].count` ever give opposite boolean answers to
"is there a vehicle to rent here?" at an installed, renting station —
and does that flip persist across two snapshots?

GBFS v2.3 and v3.0 both define the total as functional vehicles of any type
physically at the station and state the per-type counts SHOULD add up to it
(MobilityData gbfs.md v2.3 line 687-688; v3.0 line 853-854, read 2026-12-24).
A flip is therefore a SHOULD-level inconsistency with a boolean consequence,
not a MUST violation and not proof any named app misled a rider.

## Pilot (independent reproduction, 2026-12-24 ~23:00 GMT)
Frame: MobilityData systems.csv, 1,291 data rows, fetched 2026-12-24.
Deterministic stride sample of 400 systems + dott-charleroi.
268 fetched OK, 99 no station_status, 33 errors. 187 systems had >=1 eligible
station; 52,897 eligible stations; 6,936 flips in 20 systems.
dott-charleroi reproduced exactly: 970/970 eligible stations flip
(total 0, type sum >0, all virtual, dott_scooter).
Non-Dott flip systems in pilot: bicimad_madrid 2/670, clem-france 114/425,
lyft_chi (Divvy) 11/2,083. Dott: 17 systems.
Pilot gate (from ideation): >=3 independent operator families with flips.
Pilot meets it in one snapshot (Dott / Clem / Lyft / PBSC-bicimad).
GO to census conditional on persistence: if <3 families show persistent
flips across the two census snapshots, archive NO-GO instead of PASS-seeking.

## Census design (frozen)
- Attempt every systems.csv row with a usable auto-discovery URL
  (no placeholder/auth URLs). Two snapshots T0, T1 >=10 minutes apart.
  Concurrency <=12, timeout 12 s, one retry on transient error.
- Eligible station (per snapshot): is_installed and is_renting true
  (1/true; absent counts as not eligible in strict, sensitivity includes),
  total present as non-negative int, vehicle_types_available present
  non-empty list, every count a non-negative int.
- Flip: (total>0) != (type_sum>0). Direction recorded.
- Persistent flip: same system+station eligible and flipping in both
  snapshots, with feed last_updated advancing between snapshots.
- Strict headline: persistent flips / stations eligible in both snapshots
  in systems fetched OK in both. Also system-level rate.
- Decomposition (mandatory, anti-inflation): by operator family
  (discovery host / name), virtual vs physical vs unknown, GBFS version,
  direction, form_factor of contributing types (vehicle_types feed),
  arithmetic-diff-but-no-flip separately. Dott share stated explicitly;
  headline also reported excluding the largest family.
- Exclusions from strict: station last_reported at epoch or >7 days before
  feed last_updated (stale), unresolved vehicle_type_id when vehicle_types
  feed fetched. Each exclusion counted; sensitivity adds them back
  orthogonally (one at a time).
- Cluster uncertainty: systems are clusters; report cluster-robust SE
  (CR0 by system) for station rate; census of frame, no sampling CI claim
  beyond fetch-failure Manski bounds.
- Manual audit: stratified per-case reading of >=60 stations across
  flip/non-flip/arith-diff/excluded classes, independent notes, single
  annotator disclosed. No template notes.
- CLI `rent-flip`: given discovery URL or local station_status JSON,
  reports flips; exit 1 iff >=1 flip, 2 on fetch/parse failure, else 0.
  Never installs/executes feed content.
- summary.json is single source for every number in paper/README.

## Non-claims
No claim a rider was misled, a vehicle was physically present/absent,
or an operator violated a MUST. SHOULD-level inconsistency only.

## R2 revision addendum (2026-12-25, after Gemini R1 REVISE)
Frozen definitions above are unchanged. R1 execution deviated in four
ways, all fixed in R2 without changing the headline definition:
1. `scripts/analyze.py` re-implemented classification instead of using
   `src/core.py`, with divergent family grouping (fifteen.eu split into
   five host families; capitalbikeshare not grouped with Lyft;
   publicbikesystem not grouped with PBSC), unresolved and flag rules.
   R2 analyze.py classifies every census station via core.py; family
   mapping unified in core (fifteen, publicbikesystem->pbsc,
   capitalbikeshare->lyft, bcycle, pony, bird).
2. Sensitivity variants iterated only over systems with strict-eligible
   stations, so whole-system stale/unresolved/absent-flag populations
   could never be added back. R2 evaluates sensitivities over all
   systems fetched OK in both snapshots with advancing timestamps
   (833 systems), each also excluding the largest family. Add-stale
   moves from 26.69% to 25.99% (+4.39 pp vs headline; the R1 text
   calling sensitivities small was wrong for add-stale).
3. The interval labelled "fetch-failure Manski bounds" ignored the 114
   fetch-error systems. R2 reports system-level Manski bounds including
   every fetch failure, states station-level fetch-failure bounds are
   not identified, and renames the old interval a non-advancing
   attrition bound.
4. A sampling-style cluster CI was reported despite the frozen
   "census, no sampling CI" rule. R2 reports system- and family-cluster
   SEs as descriptive dispersion only.
Census-record reductions (disclosed, not fixable from reduced data):
absent vs explicit-null flags are indistinguishable; the retained total
preferred num_bikes_available when both totals were published; a type
counts as resolved iff a form_factor was found for it.
