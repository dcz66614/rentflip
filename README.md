# RentFlip

Does a GBFS feed's headline vehicle total ever disagree with its own
per-type counts about whether anything is available to rent?

Census of 1,291 MobilityData-listed GBFS systems, two
snapshots on 2026-12-24: **31,948 / 147,901
= 21.60%** of eligible stations persistently flipped
the boolean answer. The flips are highly concentrated: excluding the
largest operator family (Dott) the rate is
0.120%, and excluding Dott
and Clem it is 0.011%.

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
