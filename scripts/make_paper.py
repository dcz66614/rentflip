#!/usr/bin/env python3
"""Generate paper/paper.tex and figures/fig_family.pdf from summary.json."""
import json
import os

S = json.load(open('results/summary.json'))
A = json.load(open('results/audit_summary.json')) \
    if os.path.exists('results/audit_summary.json') else {}


def p(x, d=2):
    return f"{x:.{d}f}\\%" if x is not None else "n/a"


def n(x):
    return f"{x:,}"


def esc(text):
    return text.replace('%', r'\%').replace('_', r'\_').replace('#', r'\#')


# --- figure: flip rate by family (short labels, no truncation) ---
try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fam = [(k, v) for k, v in S['by_family'].items()
           if v['persistent_flip'] > 0]
    labels = [k for k, _ in fam][::-1]
    rates = [v['rate_pct'] for _, v in fam][::-1]
    fig, ax = plt.subplots(figsize=(6.2, 2.6))
    ax.barh(labels, rates, color='#4477aa')
    ax.set_xlabel('persistent flip rate (%)')
    for i, r in enumerate(rates):
        if r > 90:
            ax.text(r - 1.5, i, f"{r:.2f}%", va='center', ha='right',
                    fontsize=8, color='white')
        else:
            ax.text(r + 1.5, i, f"{r:.2f}%", va='center', fontsize=8)
    ax.set_xlim(0, 112)
    fig.tight_layout()
    fig.savefig('figures/fig_family.pdf')
    fig.savefig('figures/fig_family.png', dpi=150)
    plt.close(fig)
    print('figure written')
except Exception as e:  # keep existing figure if matplotlib unavailable
    print('figure skipped:', e)

fam = [kv for kv in S['by_family'].items() if kv[1]['persistent_flip'] > 0]
fam_rows = "\n".join(
    f"{k} & {n(v['denom'])} & {n(v['persistent_flip'])} & {p(v['rate_pct'])} \\\\"
    for k, v in fam)
virt_rows = "\n".join(
    f"{k} & {n(v['denom'])} & {n(v['persistent_flip'])} & {p(v['rate_pct'])} \\\\"
    for k, v in S['by_virtual'].items())
ver_rows = "\n".join(
    f"{k} & {n(v['denom'])} & {n(v['persistent_flip'])} & {p(v['rate_pct'])} \\\\"
    for k, v in S['by_version'].items())
sens = S['sensitivities']
M = S['system_manski']
rev = S['reverse_flip_examples'][0]
virt = S['by_virtual']
virt_share = 100 * virt['virtual']['denom'] / S['denom_stations']
virt_flip_share = 100 * virt['virtual']['persistent_flip'] / S['persistent_flip']

tex = r"""\documentclass[11pt]{article}
\usepackage[margin=2.4cm]{geometry}\usepackage{booktabs}\usepackage{graphicx}
\usepackage{hyperref}\usepackage[T1]{fontenc}
\title{RentFlip: when a GBFS feed disagrees with itself\\about whether anything is available to rent}
\author{P090 RentFlip}\date{24 December 2026 (R2 revision 25 December 2026)}
\begin{document}\maketitle
\begin{abstract}
GBFS station\_status carries two counts of the same thing: a headline total
and a per-vehicle-type breakdown whose counts SHOULD sum to it. We ask the
boolean question a rider-facing app must answer---is there a vehicle here?---of
both fields, across a two-snapshot census of all @FRAME@ systems in
MobilityData's catalogue. Of @DENOM@ eligible stations in advancing systems,
@PERSIST@ (@RATE@) persistently gave opposite boolean answers in both
snapshots. The phenomenon is real but extremely concentrated: excluding the
largest operator family (Dott) the rate falls to @EXCL@, and excluding Dott
and Clem as well to @EXCLDC@ (@EXCLDCN@ stations). A further @ARITH@ stations
had an arithmetic difference that did not flip the boolean. This is a
SHOULD-level inconsistency that the canonical validator does not check; we
make no claim that any rider was misled.
\end{abstract}
\section{Introduction}
The General Bikeshare Feed Specification (GBFS) is the open standard through
which shared-mobility operators publish real-time availability
\cite{gbfs}. In \texttt{station\_status}, \texttt{num\_bikes\_available}
(v2.x) / \texttt{num\_vehicles\_available} (v3.0) counts functional vehicles
physically at the station, and \texttt{vehicle\_types\_available} breaks the
same quantity down by type; both v2.3 and v3.0 state the per-type counts
SHOULD add up to the total \cite{gbfs23,gbfs30}. Google's micromobility
partner definitions strengthen this to ``must add up'' for its partners
\cite{google}. The canonical MobilityData validator does not check the sum:
issue \#156, open since 13 November 2023, records that ``the validator cannot
validate whether the total value equals the sum of counts'' \cite{validator156}.
Prior feed-quality audits measure static capacity and geography defects
\cite{fosse,toolkit}; none we found measures this arithmetic relation, let
alone its boolean consequence. Our increment is measurement: the boolean
flip as the unit, persistence across two snapshots, and a full-catalogue
census with operator-family decomposition.
\section{Method}
Frame: MobilityData \texttt{systems.csv} (@FRAME@ systems, fetched
24 December 2026). We attempted every usable auto-discovery URL twice
(concurrency $\le$12, 12\,s timeout, one retry); snapshots completed at
@T0ISO@ and @T1ISO@ UTC, @GAP@ minutes apart---late Christmas Eve in the
European region where most flipping operators sit, which may depress
activity and is a stated limitation. T0 fetched OK for @OK0@ systems
(@NOST0@ had no \texttt{station\_status}, @ERR0@ errored); T1 for @OK1@.
A station is eligible when installed and renting, the total is a
non-negative integer, and the per-type list is present with non-negative
integer counts. A \emph{flip} is
$(\mathrm{total}>0)\ne(\mathrm{type\_sum}>0)$; a \emph{persistent flip}
flips in both snapshots in a system whose feed timestamp advanced. Strict
headline excludes stations whose \texttt{last\_reported} is at epoch or
$>$7 days stale, and stations with vehicle types unresolvable in the
system's \texttt{vehicle\_types} feed; each exclusion is added back
orthogonally as a sensitivity, evaluated over all advancing systems (not
only systems with strict-eligible stations). Census stations are classified
by the same \texttt{core.py} the shipped CLI uses. This is a census of the
frame, not a sample, so no sampling confidence interval is claimed;
cluster standard errors below are descriptive dispersion only. The
specification, pilot and gates were frozen before the census
(SPEC\_FREEZE.md): a 400-system stride pilot reproduced a 970/970-station
flip system and found flips in four operator families; the census would
have been archived NO-GO had fewer than three families shown persistent
flips.
\section{Results}
@ADV@ systems were fetched OK in both snapshots with advancing timestamps,
@ADVELIG@ of them with strict-eligible stations in both, covering @DENOM@
stations eligible in both. Headline persistent flip rate:
@PERSIST@/@DENOM@ = @RATE@. Descriptive dispersion: system-cluster SE
@SESYS@, operator-family-cluster SE @SEFAM@---the family figure is the
honest one, since 51 Dott cities share one backend pattern and are not
independent clusters. Flips numbered @FLIP0@ at T0 and @FLIP1@ at T1;
@ARITH@ stations at T1 differed arithmetically without flipping the
boolean---the distinction this study exists to draw. Direction was
overwhelmingly total-zero/type-positive (@DIR@); the single
reverse-direction flip is station \texttt{@REVSTATION@} (@REVNAME@) in
\texttt{@REVSYS@} (@REVFAM@), total @REVTOTAL@ against type sum @REVTYPESUM@
in both snapshots. @FLIPSYS@ of @ADVELIG@ advancing eligible systems
(@SYSRATE@) had at least one persistent flip, across families @FAMS@.
\begin{table}[h]\centering\small
\caption{Persistent flips by operator family (all five families with flips).}
\begin{tabular}{lrrr}\toprule family & denom & flips & rate\\\midrule
@FAMROWS@\bottomrule\end{tabular}\end{table}
\begin{table}[h]\centering\small
\caption{Persistent flips by station kind and by GBFS version.}
\begin{tabular}{lrrr}\toprule kind & denom & flips & rate\\\midrule
@VIRTROWS@\midrule version & denom & flips & rate\\\midrule
@VERROWS@\bottomrule\end{tabular}\end{table}
\begin{figure}[h]\centering\includegraphics[width=0.78\textwidth]{../figures/fig_family.pdf}
\caption{Flip rate by family; the headline is one operator's systematic
pattern plus a long tail.}\end{figure}
Concentration is the story. The largest family (Dott) contributes the
overwhelming majority of flips, at near-total rates within its own eligible
stations: its feeds report a headline total of zero while per-type counts
(bicycles and scooters) are positive---contrary to the specification's
``vehicles of any type''. Excluding it, @EXCLN@ flips remain among @EXCLD@
stations (@EXCL@); excluding Clem as well, @EXCLDCN@ flips remain among
@EXCLDCD@ stations (@EXCLDC@): Lyft 10, PBSC (bicimad) 2, Fifteen 1, the
last being the reverse-direction station above. Form factors at flip
stations: @FORMS@. Sensitivities (orthogonal, all advancing systems):
add stale @SENSSTALE@; add unresolved @SENSUNRES@; absent flags eligible
@SENSABSENT@. Add-stale is a large move, not a small one: stale stations
flip at a high rate, although excluding Dott the same variant is
@SENSSTALEEXCL@. Missing data: system-level Manski bounds for the share of
potential systems with at least one persistent flip are @MANSKI@, counting
all @ERRSYS@ fetch-error systems in the unknown mass (@UNKNOWNSYS@ unknown
of @POTSYS@ potential systems). Station-level fetch-failure bounds are not
identified, because failed systems' station counts are unknown; the
narrower station interval @ATTRITION@ is only a non-advancing-attrition
bound and says nothing about fetch failures. Manual audit: @AUDIT@
\section{Tool}
\texttt{rent-flip} checks one feed (discovery URL or local
\texttt{station\_status} JSON) and exits 1 iff a flip is present, 2 on
fetch/parse failure. It never executes feed content. @TESTS@ unit tests
cover v2/v3 fields, flag encodings, stale/unresolved exclusions, CLI exit
codes, and the census analysis itself (sensitivity add-back of whole
systems, Manski bounds, family unification).
\section{Limitations}
Two snapshots minutes apart establish persistence, not duration; a 48-hour
follow-up would measure lifetime. The snapshots were taken late on
Christmas Eve (23:25--23:42 UTC), when European systems---where Dott, Clem,
bicimad and Fifteen sit---are at low activity; empty-station rates and
feed-maintenance states may differ from a weekday. The frame is
MobilityData's catalogue, not all GBFS feeds; @ERR0@ systems errored at T0
and @NOST0@ publish no station feed, so the denominator is reachable
systems publishing \texttt{station\_status}---of whose eligible stations
@VIRTSHARE@ are virtual stations, contributing @VIRTFLIPSHARE@ of persistent
flips (confirmed physical stations flip @PHYSFLIPS@ times). Operator family
is inferred from name/host. Census records are a reduced form of the raw
feeds: absent and explicit-null flags are indistinguishable, the headline
total is the single value retained at collection, and a vehicle type counts
as resolved iff a form factor was found for it. We do not observe any app's
rendering choice, so rider impact is unmeasured. SHOULD is not MUST: except
for Google partners, no rule is violated. Single annotator for the audit.
\section{Conclusion}
A GBFS feed can simultaneously say ``nothing here'' and ``vehicles here'',
persistently, at catalogue scale---but almost entirely because one operator
family publishes a zero total against positive bicycle and scooter
breakdowns. Outside that family the boolean flip is rare (@EXCL@, and
@EXCLDC@ outside Dott and Clem) yet present in multiple independent
implementations, which is exactly the residue a sum check in the validator
(issue \#156) would catch.
{\small\begin{thebibliography}{9}
\bibitem{gbfs} MobilityData, General Bikeshare Feed Specification,
\url{https://github.com/MobilityData/gbfs} (read 2026-12-24).
\bibitem{gbfs23} GBFS v2.3 specification, station\_status,
\url{https://github.com/MobilityData/gbfs/blob/v2.3/gbfs.md} (read 2026-12-24).
\bibitem{gbfs30} GBFS v3.0 specification, station\_status,
\url{https://github.com/MobilityData/gbfs/blob/v3.0/gbfs.md} (read 2026-12-24).
\bibitem{google} Google, GBFS Definitions (Micromobility),
\url{https://developers.google.com/micromobility/reference/gbfs-definitions}
(read 2026-12-24).
\bibitem{validator156} MobilityData gbfs-validator issue \#156, Totals equal
sums validation, \url{https://github.com/MobilityData/gbfs-validator/issues/156}
(read 2026-12-24).
\bibitem{fosse} Foss\'e \& Pallares, gbfs-audit-catalogue,
\url{https://github.com/cycling-data-lab/gbfs-audit-catalogue} (see NOVELTY\_REVIEW.md; read 2026-12-24).
\bibitem{toolkit} gbfs-toolkit 2.1.0, \url{https://pypi.org/project/gbfs-toolkit/}
(read 2026-12-24).
\end{thebibliography}}
\end{document}
"""


def sens_text(v):
    return f"{p(v['rate_pct'])} ({n(v['persistent_flip'])}/{n(v['denom'])})"


repl = {
    '@FRAME@': n(S['frame_systems']), '@DENOM@': n(S['denom_stations']),
    '@PERSIST@': n(S['persistent_flip']), '@RATE@': p(S['headline_rate_pct']),
    '@SESYS@': p(S['cluster_se_system_pct']),
    '@SEFAM@': p(S['cluster_se_family_pct']),
    '@EXCL@': p(S['excluding_largest_family']['rate_pct'], 3),
    '@EXCLDC@': p(S['excluding_dott_and_clem']['rate_pct'], 3),
    '@EXCLDCN@': n(S['excluding_dott_and_clem']['persistent_flip']),
    '@EXCLDCD@': n(S['excluding_dott_and_clem']['denom']),
    '@ARITH@': n(S['arith_no_flip_t1']), '@GAP@': str(S['gap_seconds'] // 60),
    '@T0ISO@': S['t0_fetched_iso_utc'], '@T1ISO@': S['t1_fetched_iso_utc'],
    '@OK0@': n(S['status_t0'].get('ok', 0)),
    '@NOST0@': n(S['status_t0'].get('no_station_status', 0)),
    '@ERR0@': n(S['status_t0'].get('error', 0)),
    '@OK1@': n(S['status_t1'].get('ok', 0)),
    '@ADV@': n(S['advancing_systems']),
    '@ADVELIG@': n(S['advancing_eligible_systems']),
    '@FLIP0@': n(S['flip_t0']), '@FLIP1@': n(S['flip_t1']),
    '@DIR@': (f"{n(S['by_direction'].get('total0_type_pos', 0))} vs "
              f"{n(S['by_direction'].get('total_pos_type0', 0))}"),
    '@REVSTATION@': esc(rev['station_id']), '@REVNAME@': esc(rev['name'] or ''),
    '@REVSYS@': esc(rev['system_id']), '@REVFAM@': rev['family'],
    '@REVTOTAL@': n(rev['total_t1']), '@REVTYPESUM@': n(rev['type_sum_t1']),
    '@FLIPSYS@': n(S['flip_system_count']),
    '@SYSRATE@': p(S['system_level_rate_pct']),
    '@FAMS@': ', '.join(f"{k} ({v})" for k, v in S['flip_families'].items()),
    '@FAMROWS@': fam_rows, '@VIRTROWS@': virt_rows, '@VERROWS@': ver_rows,
    '@EXCLN@': n(S['excluding_largest_family']['persistent_flip']),
    '@EXCLD@': n(S['excluding_largest_family']['denom']),
    '@FORMS@': ', '.join(f"{k} {n(v)}" for k, v in
                         S['by_form_factor_flip_stations'].items()),
    '@SENSSTALE@': sens_text(sens['add_stale']),
    '@SENSUNRES@': sens_text(sens['add_unresolved']),
    '@SENSABSENT@': sens_text(sens['absent_flags_eligible']),
    '@SENSSTALEEXCL@': p(sens['add_stale']['excluding_largest_family']['rate_pct'], 3),
    '@MANSKI@': f"{p(M['bounds_pct'][0])}--{p(M['bounds_pct'][1])}",
    '@ERRSYS@': n(M['fetch_error_systems_either_snapshot']),
    '@UNKNOWNSYS@': n(M['unknown_systems']),
    '@POTSYS@': n(M['potential_systems']),
    '@ATTRITION@': (f"{p(S['nonadvancing_attrition_bound_pct'][0])}--"
                   f"{p(S['nonadvancing_attrition_bound_pct'][1])}"),
    '@VIRTSHARE@': p(virt_share, 1), '@VIRTFLIPSHARE@': p(virt_flip_share, 1),
    '@PHYSFLIPS@': n(virt['physical']['persistent_flip']),
    '@AUDIT@': esc(A.get('text', 'pending')),
    '@TESTS@': str(A.get('tests', '98')),
}
for k, v in repl.items():
    tex = tex.replace(k, v)
assert '@' not in tex.replace(r'\@', ''), [l for l in tex.splitlines() if '@' in l]
open('paper/paper.tex', 'w').write(tex)
print('paper written', len(tex))
