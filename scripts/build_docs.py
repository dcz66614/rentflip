#!/usr/bin/env python3
"""Generate RESULTS_SUMMARY.md and README.md from results/summary.json."""
import json
import os

S = json.load(open('results/summary.json'))
A = json.load(open('results/audit_summary.json')) \
    if os.path.exists('results/audit_summary.json') else {}


def pct(x, d=2):
    return f"{x:.{d}f}%" if x is not None else "n/a"


def rows(table, limit=None):
    items = list(table.items())
    if limit:
        items = items[:limit]
    return "\n".join(
        f"| {k} | {v['denom']:,} | {v['persistent_flip']:,} | {pct(v['rate_pct'])} |"
        for k, v in items)


fam_rows = rows(S['by_family'], 8)
virt_rows = rows(S['by_virtual'])
ver_rows = rows(S['by_version'])
sens_rows = "\n".join(
    f"| {k} | {v['persistent_flip']:,} | {v['denom']:,} | {pct(v['rate_pct'])} "
    f"| {v['delta_pp_vs_headline']:+.2f} pp "
    f"| {pct(v['excluding_largest_family']['rate_pct'], 3)} "
    f"({v['excluding_largest_family']['persistent_flip']:,}/"
    f"{v['excluding_largest_family']['denom']:,}) |"
    for k, v in S['sensitivities'].items())
M = S['system_manski']
rev = S['reverse_flip_examples'][0] if S['reverse_flip_examples'] else None
rev_text = (f"The single reverse-direction flip (total positive, type sum "
            f"zero) is station `{rev['station_id']}` ({rev['name']}) in "
            f"`{rev['system_id']}` ({rev['family']}), total "
            f"{rev['total_t1']} vs type sum {rev['type_sum_t1']} in both "
            f"snapshots.") if rev else "No reverse-direction flips."

results = f"""# P090 RentFlip — RESULTS SUMMARY

Snapshot census of MobilityData `systems.csv` ({S['frame_systems']:,} systems),
two snapshots {S['gap_seconds']//60} minutes apart, 2026-12-24
(T0 {S['t0_fetched_iso_utc']}, T1 {S['t1_fetched_iso_utc']} UTC — late
Christmas Eve in the European core region; see Limitations in the paper).
T0 status {S['status_t0']}; T1 status {S['status_t1']}.
Systems fetched OK in both with advancing feed timestamp:
{S['advancing_systems']:,}; of those, {S['advancing_eligible_systems']:,}
had strict-eligible stations in both snapshots
({S['eligible_systems_both']:,} eligible in both regardless of timestamp).

## Headline (strict, persistent)
**{S['persistent_flip']:,} / {S['denom_stations']:,} = {pct(S['headline_rate_pct'])}**
of eligible stations flipped the boolean rent/no-rent answer between the
headline total and the per-type sum in both snapshots. This is a census of
the frame, not a sample: no sampling confidence interval is claimed.
Descriptive dispersion across clusters: system-cluster SE
{pct(S['cluster_se_system_pct'])}; operator-family-cluster SE
{pct(S['cluster_se_family_pct'])} (the family figure is the honest one —
51 Dott cities share one backend pattern and are not independent).
Flip at T0 {S['flip_t0']:,}, at T1 {S['flip_t1']:,};
arithmetic difference without boolean flip at T1: {S['arith_no_flip_t1']:,}.
Direction: {S['by_direction']}. {rev_text}
Form factors at flip stations: {S['by_form_factor_flip_stations']}.

## Concentration (anti-inflation decomposition)
Largest family: {S['largest_family']}. Excluding it:
{S['excluding_largest_family']['persistent_flip']:,} /
{S['excluding_largest_family']['denom']:,} =
{pct(S['excluding_largest_family']['rate_pct'], 3)}.
Excluding Dott and Clem as well:
{S['excluding_dott_and_clem']['persistent_flip']:,} /
{S['excluding_dott_and_clem']['denom']:,} =
{pct(S['excluding_dott_and_clem']['rate_pct'], 3)}
(Lyft 10, PBSC/bicimad 2, Fifteen 1).
Systems with >=1 persistent flip: {S['flip_system_count']} /
{S['advancing_eligible_systems']} advancing eligible systems
({pct(S['system_level_rate_pct'])}); families {S['flip_families']}.

| family | denom | persistent flip | rate |
|---|---:|---:|---:|
{fam_rows}

| station kind | denom | persistent flip | rate |
|---|---:|---:|---:|
{virt_rows}

| GBFS version | denom | persistent flip | rate |
|---|---:|---:|---:|
{ver_rows}

## Sensitivities (orthogonal, one at a time, all advancing systems)
| variant | flips | denom | rate | delta vs headline | excl. {S['largest_family']} |
|---|---:|---:|---:|---:|---:|
{sens_rows}

Add-stale is not a small move: +{S['sensitivities']['add_stale']['delta_pp_vs_headline']:.2f} pp,
because stale stations flip at a high rate; excluding {S['largest_family']}
the same variant is {pct(S['sensitivities']['add_stale']['excluding_largest_family']['rate_pct'], 3)}.
Exclusions at T1: {S['exclusions_t1']}.

## Missing-data bounds
System-level Manski bounds for the share of potential systems with >=1
persistent flip: [{pct(M['bounds_pct'][0])}, {pct(M['bounds_pct'][1])}]
({M['flip_systems']} observed flip systems, {M['known_nonflip_systems']}
known non-flip advancing systems, {M['unknown_systems']} unknown of
{M['potential_systems']} potential systems; {M['known_no_station_systems']}
systems known to publish no station_status in both snapshots are excluded
from the potential set, and all {M['fetch_error_systems_either_snapshot']}
systems with a fetch error in either snapshot are in the unknown mass).
Station-level fetch-failure bounds are not identified, because failed
systems' station counts are unknown. The narrower station interval
[{pct(S['nonadvancing_attrition_bound_pct'][0])},
{pct(S['nonadvancing_attrition_bound_pct'][1])}] is only a
non-advancing-attrition bound: it treats the
{S['nonadvancing_eligible_stations_t0']:,} eligible T0 stations in
non-advancing systems as unknown and says nothing about fetch failures.

## Manual audit
{A.get('text', 'pending')}

## Non-claims
SHOULD-level inconsistency only (GBFS v2.3/v3.0). No claim a rider was
misled or a vehicle was physically present/absent. The canonical validator
does not check the sum (MobilityData gbfs-validator issue #156, open since
2023-11-13); this census measures what passes through that gap.
"""
open('RESULTS_SUMMARY.md', 'w').write(results)

readme = f"""# RentFlip

Does a GBFS feed's headline vehicle total ever disagree with its own
per-type counts about whether anything is available to rent?

Census of {S['frame_systems']:,} MobilityData-listed GBFS systems, two
snapshots on 2026-12-24: **{S['persistent_flip']:,} / {S['denom_stations']:,}
= {pct(S['headline_rate_pct'])}** of eligible stations persistently flipped
the boolean answer. The flips are highly concentrated: excluding the
largest operator family ({S['largest_family']}) the rate is
{pct(S['excluding_largest_family']['rate_pct'], 3)}, and excluding Dott
and Clem it is {pct(S['excluding_dott_and_clem']['rate_pct'], 3)}.

## CLI
```
python3 src/cli.py --url https://example.org/gbfs.json
python3 src/cli.py --file station_status.json --json
```
Exit 1 iff at least one flip, 2 on fetch/parse failure, else 0.

## Reproduce
```
python3 scripts/census.py data/census_t0.json   # live feeds, ~20 min
python3 scripts/census.py data/census_t1.json
python3 scripts/analyze.py                      # -> results/summary.json
python3 scripts/build_docs.py
python3 scripts/make_paper.py
python3 scripts/verify_all.py
```
`scripts/analyze.py` classifies every census station with `src/core.py`,
the same code the CLI ships. `results/summary.json` is the single source
for all reported numbers. See SPEC_FREEZE.md (frozen before census, with
an R2 revision addendum), NOVELTY_REVIEW.md, RESULTS_SUMMARY.md and
paper/paper.pdf.

MIT licence. No claim any rider was misled; GBFS defines the sum rule at
SHOULD level.
"""
open('README.md', 'w').write(readme)
print('docs written')
