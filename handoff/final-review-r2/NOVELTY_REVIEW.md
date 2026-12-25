# P090 RentFlip — Novelty / prior-work review

Read date for all web sources below: **2026-12-24**. Project definition
taken from `SPEC_FREEZE.md` in this directory (flip =
`(total>0) != (sum of vehicle_types_available[].count > 0)` at an
installed, renting station; persistent = flipping in both census
snapshots with `last_updated` advancing; census over the MobilityData
`systems.csv` frame).

**Bottom line.** The arithmetic rule itself is old and documented, and
the gap in the official validator is already on record as an open
issue. What I did not find in prior work is a measurement of the
*boolean* consequence — headline total and per-type sum giving
opposite answers to "is there a vehicle to rent here?" — let alone its
persistence across snapshots or its prevalence across the full
`systems.csv` catalogue. That combination (boolean flip + persistence
+ full-catalogue census, with operator-family decomposition) is the
project's defensible increment. It is a measurement increment, not a
new rule and not a new defect class in the abstract: anyone who read
the spec and issue #156 could have predicted mismatches exist.

## 1. The known rule: SHOULD in GBFS, must for Google partners

### GBFS v2.3 and v3.0 (SHOULD)

MobilityData's specification, read at the version tags:

- v2.3, `gbfs.md` line 688: `vehicle_types_available` is
  "Conditionally REQUIRED … REQUIRED if the vehicle_types.json file
  has been defined", and "The total number of vehicles from each of
  these objects SHOULD add up to match the value specified in the
  `num_bikes_available` field."
  https://raw.githubusercontent.com/MobilityData/gbfs/v2.3/gbfs.md
- v3.0, `gbfs.md` line 854: same wording with the renamed total,
  "SHOULD add up to match the value specified in the
  `num_vehicles_available` field."
  https://raw.githubusercontent.com/MobilityData/gbfs/v3.0/gbfs.md

So a flip is, at most, a SHOULD-level inconsistency in GBFS terms.
`SPEC_FREEZE.md` already states this correctly; nothing found here
upgrades it to a GBFS MUST violation. (The same SHOULD pattern covers
`vehicle_docks_available` vs `num_docks_available` and, in v3.0, the
capacity breakdowns — all four are listed in validator issue #156
below.)

### Google Micromobility (must, partner-scoped)

Google's partner documentation is stricter than the GBFS spec:

- General requirements: "Partners must provide a single GBFS V2.2
  feed set" and "must adhere to Google's structured data type
  definitions".
  https://developers.google.com/micromobility/reference/general-requirements
- GBFS definitions, `station_status.json` (docked): `num_bikes_available`
  is Required; `vehicle_types_available` is Optional, but its
  description says "The total number of vehicles from each of these
  objects **must add up to match** the value specified in the
  `num_bikes_available` field." The same table says that to determine
  whether a station currently rents bikes "you must inspect the
  station's `is_renting` field" — consistent with the project's
  eligibility condition.
  https://developers.google.com/micromobility/reference/gbfs-definitions

Caveats that must stay attached to this citation:

- This is a requirement on Google Micromobility *partners* feeding
  Google, pinned to GBFS V2.2. It is not a GBFS-wide MUST, and it
  does not convert a flip in an arbitrary public feed into a
  violation of anything.
- I found no public evidence of how (or whether) Google enforces the
  must — no rejection criteria, validator, or case report was located
  (未核实). Whether any specific operator in the pilot/census is a
  Google partner is also 未核实; do not claim it per-operator without
  separate evidence.
- The field is Optional in Google's table: a partner could omit
  `vehicle_types_available` entirely. The must binds only feeds that
  publish the breakdown — which is exactly the project's eligible
  population, but the paper should say so.

## 2. The official validator does not check the sum (already on record)

This is the most important prior-work fact, and it cuts both ways: it
supports the project's premise (flips can pass canonical validation)
but it means "the validator misses this" is not itself a discovery.

- MobilityData `gbfs-validator` issue #156, "Totals equal sums
  validation", opened 2023-11-13, still **open** at read date
  (last updated 2023-11-14, 0 comments): "Currently, the validator
  cannot validate whether the total value equals the sum of counts.
  This could lead to vehicle count mismatch in consuming
  applications." It quotes the SHOULD sentence for
  `vehicle_types_available`, proposes JSON-Schema patching, and says
  a failure "should" generate a WARNING "because this rule is a
  recommendation in the spec, not a requirement."
  https://github.com/MobilityData/gbfs-validator/issues/156
- Source check (cloned 2026-12-24, JS validator HEAD `5ac0556`): the
  only `vehicle_types_available` logic in the validation core is the
  per-version partial `required_vehicle_types_available.js`, which
  (a) adds `vehicle_types_available` to the required properties when
  vehicle types exist and (b) constrains each `vehicle_type_id` to an
  enum of defined types. No code sums `count` or compares against
  the headline total; a grep for the field across the repo returns
  only presence/enum logic, fixtures, and website display code.
  `RULES.md` likewise lists only the conditionally-required presence
  of `stations.vehicle_types_available.vehicle_type_id`, `.count`,
  and `vehicle_types_available` itself.
  https://raw.githubusercontent.com/MobilityData/gbfs-validator/master/RULES.md
- The Java validator (HEAD `63416d3` at read date) is the same: its
  custom-rule directory contains
  `NoMissingVehicleTypesAvailableWhenVehicleTypesExists` and
  `NoInvalidReferenceToVehicleTypesInStationStatus` (presence and
  reference validity) and no totals-vs-sum rule.
  https://github.com/MobilityData/gbfs-validator-java

Implication for framing: cite issue #156 as the known gap; the
project's contribution is quantifying what flows through that gap at
the boolean level, not discovering the gap. A natural upstream
deliverable (a warning rule, as #156 proposes) can be mentioned as
future work, but the census does not depend on it.

## 3. Prior population-level measurement and tools

### Fossé & Pallares, gbfs-audit-catalogue (population audit, different defect space)

Read in the original repository and dataset card:

- "A reproducible audit of 1,509 GBFS bike-sharing feeds across 48
  countries", releasing a "46-column reference dataset for 46,307
  certified stations" across 123 French operators. The seven-class
  A1–A7 taxonomy (five structural errors + two semantic warnings)
  removes 30.9% of raw French stations and relabels a further 61%.
  Citation block: Fossé & Pallares, "Auditing GBFS bike-sharing feeds
  at country and global scale", *Computer Standards & Interfaces*,
  2026, "Manuscript in preparation"; dataset DOI
  10.5281/zenodo.20125460.
  https://github.com/cycling-data-lab/gbfs-audit-catalogue
  https://huggingface.co/datasets/rohanfosse/gbfs-audit-catalogue
- Scope check: the catalogue schema (46 columns on the dataset card:
  capacity, coordinates, `flag_A1`…`flag_A7`, operator, audit
  confidence, catchment features, …) is built from static
  station information — capacity and geography. A grep of the cloned
  repository (HEAD `f71cdc2`) for `vehicle_types_available` returns
  **no matches**. The dynamic side is a stated follow-up: a
  "Shannon-entropy zombie detector for `station_status`" shipped as a
  ready-to-run protocol (XP1, requiring 14-day collection), not a
  released measurement of count consistency.
- So: population-scale GBFS semantic auditing exists and is the
  closest prior art in spirit and scale, but its defect space
  (placeholder capacity, phantom docks, transposed coordinates,
  out-of-perimeter, …) does not include headline-vs-breakdown
  arithmetic, boolean flips, or persistence. The paper should cite
  it as the methodological neighbour and state the disjoint defect
  class explicitly, rather than implying GBFS data quality is
  unmeasured.

### gbfs-toolkit (semantic-audit tool; parses the breakdown, does not audit the sum)

- PyPI 2.1.0: "Research-grade ingestion and *semantic* quality audit
  for GBFS bike-share feeds", explicitly positioned against the
  syntactic validator, implementing the Fossé & Pallares A1–A7
  taxonomy (A1 out-of-domain inclusion … A7 null capacity field —
  all capacity/geography, none arithmetic) and normalising 1.x/2.x/3.x
  into a canonical model. Its canonical `StationStatus` frame carries
  `num_bikes_available` but not the per-type breakdown.
  https://pypi.org/project/gbfs-toolkit/2.1.0/
- Source check (cloned 2026-12-24, HEAD `339aead`):
  `vehicle_types_available` appears in exactly one functional place —
  `to_canonical_station_vehicle_counts` in
  `src/gbfs_toolkit/io/normalize.py`, which melts the breakdown into a
  long station×type frame ("where are the e-bikes?"). It does not
  compare the melted counts against the headline total. The dynamic
  audit (`audit/dynamic.py`) has three flags only: `D1_negative`,
  `D2_over_capacity` (bikes+docks vs capacity), `D3_stale`. Its
  fleet-reconciliation feature addresses a different double-counting
  problem (aggregate `station_status` vs individual `vehicle_status`
  units), not within-record arithmetic.
  https://github.com/cycling-data-lab/gbfs-toolkit

So the nearest tool already ingests both numbers this project
compares, and still does not check them against each other — good
evidence the specific check is unoccupied, and a fair baseline to
cite. (Version caveat: toolkit is actively developed, 2.1 modules
marked experimental; re-check at submission time.)

### Anything measuring flips directly? Not found (bounded claim)

Searches run 2026-12-24 included: the exact SHOULD phrase;
`"vehicle_types_available" "num_bikes_available" mismatch
inconsistency GBFS study`; Dott-specific zero-total queries; GBFS
data-quality/population-measurement queries; validator issue search
via the GitHub API (6 hits for `vehicle_types_available`, #156 the
only totals-vs-sum item). Results were the spec, issue #156, the
audit catalogue/toolkit above, consumer code that *uses* the
breakdown (e.g. deriving e-bike counts), and general feed-quality
writing. No study, tool, or issue found measures
`(total>0) != (type_sum>0)`, its persistence, or its prevalence.

This is a "not found in these searches" claim, not proof of absence:
non-English literature, operator-internal QA, and consumer-side
private checks are 未核实. The paper should phrase novelty as "we
found no prior measurement of …" with the search scope stated, not
"first ever" unqualified.

## 4. Known vs increment

| Element | Status before P090 |
|---|---|
| Per-type counts SHOULD sum to headline total (v2.3/v3.0) | Known rule, spec text |
| Google partners: breakdown must sum to `num_bikes_available` | Known rule, partner docs (V2.2, optional field) |
| Official validator cannot check totals vs sums; warning proposed | Known, issue #156 open since 2023-11-13 |
| Population-scale semantic GBFS audit (A1–A7, 1,509 feeds) | Done, Fossé & Pallares; static capacity/geography defects |
| Tool ingesting both total and breakdown | Exists (gbfs-toolkit); no cross-check |
| Boolean flip as the unit of analysis (opposite rent/no-rent answers) | **Not found — project increment** |
| Persistence of flips across advancing snapshots | **Not found — project increment** |
| Full `systems.csv` catalogue census with operator-family / virtual / version / direction decomposition, arithmetic-diff-but-no-flip reported separately | **Not found — project increment** |
| `rent-flip` CLI reporting flips for a feed/local file | Increment as a packaged check (the underlying comparison is trivial; value is in the frozen eligibility/persistence definitions) |

## 5. Framing risks this review surfaces

1. **Do not oversell the rule.** SHOULD in GBFS; must only inside
   Google's partner programme. Any sentence implying operators
   "violate GBFS" by flipping is wrong; `SPEC_FREEZE.md`'s non-claims
   already handle this — keep them.
2. **Do not claim the validator gap as a finding.** It is issue #156,
   open and unimplemented. Cite it; the finding is the measured
   prevalence/persistence of what passes through it.
3. **Do not imply GBFS quality is unmeasured.** Fossé & Pallares
   audited 1,509 feeds; gbfs-toolkit operationalises A1–A7. The
   defensible sentence is that their defect taxonomy does not cover
   within-record count arithmetic — verified above by schema and
   source, not assumed.
4. **Google must ≠ rider harm.** No evidence found that Google (or
   any named consumer) displays the breakdown in a way a flip would
   mislead, nor that pilot operators are Google partners （未核实）.
   Google's must is evidence the sum is *expected* to hold by a major
   consumer, nothing more.
5. **Novelty is measurement-shaped.** If the census finds persistent
   flips concentrated in one operator family, the increment shrinks
   to "documented, persistent, boolean-level instance + census
   method"; the frozen NO-GO condition (<3 families persistent →
   archive) is the right guard and should be reported either way.

## Sources (all read 2026-12-24)

- GBFS v2.3 spec: https://raw.githubusercontent.com/MobilityData/gbfs/v2.3/gbfs.md (line 688)
- GBFS v3.0 spec: https://raw.githubusercontent.com/MobilityData/gbfs/v3.0/gbfs.md (line 854)
- Validator issue #156: https://github.com/MobilityData/gbfs-validator/issues/156
- Validator rules: https://raw.githubusercontent.com/MobilityData/gbfs-validator/master/RULES.md
- Validator source (HEAD `5ac0556`): https://github.com/MobilityData/gbfs-validator
- Java validator source (HEAD `63416d3`): https://github.com/MobilityData/gbfs-validator-java
- Fossé & Pallares catalogue: https://github.com/cycling-data-lab/gbfs-audit-catalogue (HEAD `f71cdc2`)
- Catalogue dataset card: https://huggingface.co/datasets/rohanfosse/gbfs-audit-catalogue
- gbfs-toolkit 2.1.0: https://pypi.org/project/gbfs-toolkit/2.1.0/
- gbfs-toolkit source (HEAD `339aead`): https://github.com/cycling-data-lab/gbfs-toolkit
- Google general requirements: https://developers.google.com/micromobility/reference/general-requirements
- Google GBFS definitions: https://developers.google.com/micromobility/reference/gbfs-definitions
