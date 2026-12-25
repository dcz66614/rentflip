# P090 RentFlip R2 — final review brief
Independent thinking required; do not flatter. If this is packaging of known
work, FAIL it. Cover all 10 attachments. End with literal
FINAL_VERDICT: PASS/REVISE/FAIL.

R1 REVISE blockers fixed:
1. % escaped; full audit paragraph restored in PDF (verify_all guards
   every % in paper.tex). Table 1 caption five families; figure labels
   untruncated; references no longer orphaned.
2. Manski: system-level bounds [5.81%, 19.40%] over 964 potential systems
   with all 114 fetch-error systems in the 131 unknown mass; station
   fetch-failure bounds stated not identified; old interval renamed
   non-advancing attrition bound [21.01%, 23.75%].
3. Sensitivities over all 833 advancing systems (not only strict-eligible):
   add_stale 25.99% (43,545/167,522, +4.39pp, excl. Dott 0.116%),
   add_unresolved 21.60% (31,948/147,915, excl. Dott 0.120%),
   absent_flags 21.60% (unchanged; census records contain no absent/null
   flags), each with excluding-Dott figure; "move little" removed.
4. analyze.py imports classify_station/infer_operator_family from
   src/core.py (one implementation); family unified (fifteen.eu hosts ->
   Fifteen denom 1,734; capitalbikeshare -> Lyft denom 5,139;
   publicbikesystem -> PBSC). 98 tests incl. test_analyze.py whole-system
   sensitivity add-back regressions. census.py attached; audit_notes.json
   (65 per-case notes) in Drive/release (10-attachment cap).
5. Sampling CI removed per SPEC_FREEZE; descriptive SEs only
   (system 7.80%, family 17.82%). Limitations: denominator is reachable
   station_status systems, 65.8% virtual, 99.6% of flips virtual,
   physical flips 3. by_version and form_factor reported; excluding
   Dott+Clem 13/115,278 = 0.011%; single reverse flip identified
   (velo_modalis_angouleme st_d0lkt9smemg60qg04jog). Christmas Eve
   23:25-23:42 UTC window disclosed.
Headline unchanged: 31,948/147,901 = 21.60%; excl. Dott 0.120%.
Raw census JSON (77+74 MB) not attached; SHA256 in data/SHA256SUMS.txt.
