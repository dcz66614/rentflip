#!/usr/bin/env python3
"""Cross-document consistency checks against results/summary.json."""
import json
import re
import sys

S = json.load(open('results/summary.json'))
ok = True


def check(name, cond):
    global ok
    print(('PASS' if cond else 'FAIL'), name)
    ok = ok and bool(cond)


check('headline arithmetic',
      abs(100 * S['persistent_flip'] / S['denom_stations']
          - S['headline_rate_pct']) < 0.001)
check('family flips sum',
      sum(v['persistent_flip'] for v in S['by_family'].values())
      == S['persistent_flip'])
check('family denom sum',
      sum(v['denom'] for v in S['by_family'].values()) == S['denom_stations'])
check('virtual sum',
      sum(v['persistent_flip'] for v in S['by_virtual'].values())
      == S['persistent_flip'])
check('version sum',
      sum(v['persistent_flip'] for v in S['by_version'].values())
      == S['persistent_flip']
      and sum(v['denom'] for v in S['by_version'].values())
      == S['denom_stations'])
check('direction sum',
      sum(S['by_direction'].values()) == S['persistent_flip'])
check('excl arithmetic',
      S['excluding_largest_family']['persistent_flip']
      == S['persistent_flip'] - S['by_family'][S['largest_family']]['persistent_flip'])
check('excl dott+clem arithmetic',
      S['excluding_dott_and_clem']['persistent_flip']
      == S['persistent_flip'] - S['by_family']['Dott']['persistent_flip']
      - S['by_family']['Clem']['persistent_flip'])
check('no sampling CI in summary', 'cluster_ci95_pct' not in S)
check('no mislabelled manski key', 'manski_rate_pct' not in S)
M = S['system_manski']
check('manski unknown includes fetch errors',
      M['unknown_systems'] >= M['fetch_error_systems_either_snapshot']
      and M['potential_systems'] + M['known_no_station_systems']
      == S['frame_systems']
      and M['flip_systems'] + M['known_nonflip_systems']
      + M['unknown_systems'] == M['potential_systems'])
for label, v in S['sensitivities'].items():
    check(f'sensitivity {label} arithmetic',
          abs(100 * v['persistent_flip'] / v['denom'] - v['rate_pct']) < 0.001
          and 'excluding_largest_family' in v)
check('reverse flip identified',
      len(S['reverse_flip_examples'])
      == S['by_direction'].get('total_pos_type0', 0))

for f in ['README.md', 'RESULTS_SUMMARY.md', 'paper/paper.tex']:
    txt = open(f).read()
    check(f'{f} headline present',
          f"{S['persistent_flip']:,}" in txt or str(S['persistent_flip']) in txt)
    check(f'{f} no placeholder', '@' not in txt or f == 'README.md')
    check(f'{f} no sampling CI claim', '95% CI' not in txt
          and r'95\% CI' not in txt)
    check(f'{f} no fetch-failure Manski mislabel',
          'Fetch-failure Manski' not in txt)
tex = open('paper/paper.tex').read()
# Every % in the .tex must be escaped (R1 truncation bug guard).
check('paper.tex all % escaped', not re.search(r'(?<!\\)%', tex))
check('paper.tex audit sentence complete',
      'geofenced' in tex and 'Wilson 95' in tex)
check('paper.tex table caption five families', 'all five families' in tex)
check('paper.tex virtual limitation', 'virtual stations' in tex)
check('paper.tex christmas eve limitation', 'Christmas Eve' in tex)

audit = json.load(open('data/audit_notes.json'))
check('audit 65 unique notes',
      len(audit) == 65 and len({a['manual_note'] for a in audit}) == 65)
check('audit all agree', all(a['agree'] for a in audit))
print('ALL PASS' if ok else 'FAILURES')
sys.exit(0 if ok else 1)
