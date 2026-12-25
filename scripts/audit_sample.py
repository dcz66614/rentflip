#!/usr/bin/env python3
import json, random, sys
sys.path.insert(0,'scripts')
from analyze import snapshot_map, family, classify
t0=json.load(open('data/census_t0.json')); t1=json.load(open('data/census_t1.json'))
m0=snapshot_map(t0); m1=snapshot_map(t1)
lu0={s['system_id']:s.get('last_updated') for s in t0['systems']}
lu1={s['system_id']:s.get('last_updated') for s in t1['systems']}
pools={'persistent_flip_dott':[],'persistent_flip_other':[],'consistent':[],'arith_no_flip':[]}
for sid in set(m0)&set(m1):
    if not (lu0.get(sid) and lu1.get(sid) and lu1[sid]>lu0[sid]): continue
    for stid in set(m0[sid])&set(m1[sid]):
        s,rec,c1=m1[sid][stid]; c0=m0[sid][stid][2]; fam=family(s)
        case={'system_id':sid,'family':fam,'station_id':stid,'name':rec.get('name'),
              'is_virtual_station':rec.get('is_virtual_station'),'gbfs_version':s.get('gbfs_version'),
              'total_t0':c0['total'],'type_sum_t0':c0['type_sum'],'total_t1':c1['total'],'type_sum_t1':c1['type_sum'],
              'types_t1':rec['types'],'last_reported':rec.get('last_reported'),'feed_updated':s.get('last_updated')}
        if c0['flip'] and c1['flip']:
            pools['persistent_flip_dott' if fam=='Dott' else 'persistent_flip_other'].append(case)
        elif c1['arith']: pools['arith_no_flip'].append(case)
        else: pools['consistent'].append(case)
# excluded pool from t1 raw
excl=[]
for s in t1['systems']:
    if s['status']!='ok': continue
    for rec in s['stations']:
        cls=classify(rec,s.get('last_updated'),s.get('vehicle_types_fetched'))
        if cls and (cls['stale'] or cls['unresolved']):
            excl.append({'system_id':s['system_id'],'family':family(s),'station_id':rec['station_id'],
                'name':rec.get('name'),'is_virtual_station':rec.get('is_virtual_station'),
                'total_t1':cls['total'],'type_sum_t1':cls['type_sum'],'types_t1':rec['types'],
                'stale':cls['stale'],'unresolved':cls['unresolved'],'last_reported':rec.get('last_reported'),
                'feed_updated':s.get('last_updated')})
pools['excluded']=excl
rng=random.Random(9001)
want={'persistent_flip_dott':15,'persistent_flip_other':15,'consistent':15,'arith_no_flip':10,'excluded':10}
out=[]
for k,n in want.items():
    pool=pools[k]; rng.shuffle(pool)
    for c in pool[:n]: c['audit_class']=k; out.append(c)
    print(k,len(pool),'sampled',min(n,len(pool)))
json.dump(out,open('data/audit_cases.json','w'),indent=1)
print('total',len(out))
