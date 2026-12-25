#!/usr/bin/env python3
"""Single-source analysis: census_t0/t1 -> summary.json"""
import json, collections, math, re

def family(sysrec):
    name=(sysrec.get('name') or '').lower(); host=(sysrec.get('host') or '').lower(); sid=sysrec['system_id'].lower()
    if 'dott' in name or 'ridedott' in host or sid.startswith('dott'): return 'Dott'
    if 'clem' in host or sid.startswith('clem'): return 'Clem'
    if 'lyft' in host or sid.startswith('lyft'): return 'Lyft'
    if 'publicbikesystem' in host: return 'PBSC'
    if 'bcycle' in host: return 'BCycle'
    if 'nextbike' in host or 'nextbike' in name: return 'nextbike'
    if 'getapony' in host or 'pony' in name: return 'Pony'
    if 'tier' in host or 'tier' in name: return 'TIER'
    if 'voi' in host: return 'Voi'
    if 'lime' in host: return 'Lime'
    if 'bird' in host: return 'Bird'
    return host or 'unknown'

def truthy(x): return x is True or x==1
def classify(rec, feed_updated, vt_fetched, strict=True):
    """return dict or None if ineligible; flags for exclusions"""
    if strict:
        if not (truthy(rec.get('is_installed')) and truthy(rec.get('is_renting'))): return None
    else:
        if rec.get('is_installed') in (False,0) or rec.get('is_renting') in (False,0): return None
    total=rec.get('total'); types=rec.get('types')
    if not isinstance(total,int) or isinstance(total,bool) or total<0: return None
    if not isinstance(types,list) or not types: return None
    tsum=0
    for t in types:
        c=t.get('count')
        if not isinstance(c,int) or isinstance(c,bool) or c<0: return None
        tsum+=c
    stale=False
    lr=rec.get('last_reported')
    if lr is not None and feed_updated is not None and (lr<=0 or feed_updated-lr>7*86400): stale=True
    unresolved=vt_fetched and any(t.get('form_factor') is None for t in types)
    return {'total':total,'type_sum':tsum,'flip':(total>0)!=(tsum>0),
            'arith':total!=tsum,'direction':('total0_type_pos' if total==0 and tsum>0 else
            'total_pos_type0' if total>0 and tsum==0 else None),
            'stale':stale,'unresolved':bool(unresolved)}

def snapshot_map(data, strict=True, add_stale=False, add_unresolved=False):
    """system_id -> {station_id: (sysrec, rec, cls)} eligible"""
    out={}
    for s in data['systems']:
        if s['status']!='ok': continue
        m={}
        for rec in s['stations']:
            cls=classify(rec,s.get('last_updated'),s.get('vehicle_types_fetched'),strict=strict)
            if cls is None: continue
            if cls['stale'] and not add_stale: continue
            if cls['unresolved'] and not add_unresolved: continue
            m[rec['station_id']]=(s,rec,cls)
        if m: out[s['system_id']]=m
    return out

def main():
    t0=json.load(open('data/census_t0.json')); t1=json.load(open('data/census_t1.json'))
    rows=len(t0['systems'])
    status0=collections.Counter(s['status'] for s in t0['systems'])
    status1=collections.Counter(s['status'] for s in t1['systems'])
    m0=snapshot_map(t0); m1=snapshot_map(t1)
    # advancing systems
    lu0={s['system_id']:s.get('last_updated') for s in t0['systems']}
    lu1={s['system_id']:s.get('last_updated') for s in t1['systems']}
    both_systems=sorted(set(m0)&set(m1))
    advancing=[sid for sid in both_systems if lu0.get(sid) and lu1.get(sid) and lu1[sid]>lu0[sid]]
    denom=0; persist=0; flip_t0=0; flip_t1=0; arith=0
    by_family=collections.defaultdict(lambda:[0,0]); by_virtual=collections.defaultdict(lambda:[0,0])
    by_version=collections.defaultdict(lambda:[0,0]); by_direction=collections.Counter()
    by_form=collections.Counter(); flip_systems=[]; examples=[]
    # cluster robust: per system (persist_i, denom_i)
    clusters=[]
    for sid in advancing:
        common=set(m0[sid])&set(m1[sid])
        if not common: continue
        s_rec=m1[sid][next(iter(common))][0]; fam=family(s_rec)
        d_i=p_i=0
        for stid in common:
            _,rec0,c0=m0[sid][stid]; _,rec1,c1=m1[sid][stid]
            denom+=1; d_i+=1
            flip_t0+=c0['flip']; flip_t1+=c1['flip']; arith+=c1['arith'] and not c1['flip']
            v=rec1.get('is_virtual_station')
            vk='virtual' if v is True else 'physical' if v is False else 'unknown'
            ver=str(s_rec.get('gbfs_version') or s_rec.get('versions'))
            for bucket,key in [(by_family,fam),(by_virtual,vk),(by_version,ver)]:
                bucket[key][0]+=1
            if c0['flip'] and c1['flip']:
                persist+=1; p_i+=1
                by_family[fam][1]+=1; by_virtual[vk][1]+=1; by_version[ver][1]+=1
                by_direction[c1['direction']]+=1
                forms={t.get('form_factor') or 'unresolved' for t in rec1['types'] if t['count']>0}
                for fo in forms: by_form[fo]+=1
                if len(examples)<40 and fam!='Dott':
                    examples.append({'system_id':sid,'family':fam,'station_id':stid,'name':rec1.get('name'),
                        'is_virtual_station':v,'total_t0':c0['total'],'type_sum_t0':c0['type_sum'],
                        'total_t1':c1['total'],'type_sum_t1':c1['type_sum'],'types':rec1['types']})
        clusters.append((sid,fam,d_i,p_i))
        if p_i: flip_systems.append({'system_id':sid,'family':fam,'denom':d_i,'persistent_flip':p_i})
    rate=persist/denom if denom else 0
    # CR0 cluster SE for ratio
    if denom:
        var=sum((p_i-rate*d_i)**2 for _,_,d_i,p_i in clusters)/denom**2
        se=math.sqrt(var)
    else: se=0
    fam_flip=collections.Counter(f['family'] for f in flip_systems)
    largest=max(by_family.items(),key=lambda kv:kv[1][1]) if by_family else (None,[0,0])
    excl_denom=denom-largest[1][0]; excl_persist=persist-largest[1][1]
    # sensitivities orthogonal
    sens={}
    for label,kw in [('add_stale',{'add_stale':True}),('add_unresolved',{'add_unresolved':True}),
                     ('absent_flags_eligible',{'strict':False})]:
        a=snapshot_map(t0,**kw); b=snapshot_map(t1,**kw)
        dd=pp=0
        for sid in advancing:
            if sid not in a or sid not in b: continue
            for stid in set(a[sid])&set(b[sid]):
                dd+=1; pp+=a[sid][stid][2]['flip'] and b[sid][stid][2]['flip']
        sens[label]={'denom':dd,'persistent_flip':pp,'rate_pct':round(100*pp/dd,4) if dd else None}
    # exclusions counted at t1
    excl=collections.Counter()
    for s in t1['systems']:
        if s['status']!='ok': continue
        for rec in s['stations']:
            cls=classify(rec,s.get('last_updated'),s.get('vehicle_types_fetched'))
            if cls:
                if cls['stale']: excl['stale']+=1
                if cls['unresolved']: excl['unresolved']+=1
    # Manski: systems ok t0 not advancing / errors - station bound crude: eligible t0 stations in non-advancing systems
    nonadv_denom=0
    for sid,m in m0.items():
        if sid not in advancing: nonadv_denom+=len(m)
    summary={
      'frame_systems':rows,'t0_fetched_at':t0['fetched_at'],'t1_fetched_at':t1['fetched_at'],
      'gap_seconds':t1['fetched_at']-t0['fetched_at'],
      'status_t0':dict(status0),'status_t1':dict(status1),
      'eligible_systems_both':len(both_systems),'advancing_systems':len(advancing),
      'denom_stations':denom,'persistent_flip':persist,
      'headline_rate_pct':round(100*rate,4),'cluster_se_pct':round(100*se,4),
      'cluster_ci95_pct':[round(100*max(0,rate-1.959964*se),4),round(100*(rate+1.959964*se),4)],
      'flip_t0':flip_t0,'flip_t1':flip_t1,'arith_no_flip_t1':arith,
      'flip_systems':sorted(flip_systems,key=lambda x:-x['persistent_flip']),
      'flip_system_count':len(flip_systems),'flip_families':dict(fam_flip),
      'by_family':{k:{'denom':v[0],'persistent_flip':v[1],'rate_pct':round(100*v[1]/v[0],4) if v[0] else None} for k,v in sorted(by_family.items(),key=lambda kv:-kv[1][1])},
      'by_virtual':{k:{'denom':v[0],'persistent_flip':v[1],'rate_pct':round(100*v[1]/v[0],4) if v[0] else None} for k,v in by_virtual.items()},
      'by_version':{k:{'denom':v[0],'persistent_flip':v[1]} for k,v in by_version.items()},
      'by_direction':dict(by_direction),'by_form_factor_flip_stations':dict(by_form),
      'largest_family':largest[0],
      'excluding_largest_family':{'denom':excl_denom,'persistent_flip':excl_persist,
        'rate_pct':round(100*excl_persist/excl_denom,4) if excl_denom else None},
      'system_level_rate_pct':round(100*len(flip_systems)/len(advancing),4) if advancing else None,
      'exclusions_t1':dict(excl),'sensitivities':sens,
      'nonadvancing_eligible_stations_t0':nonadv_denom,
      'manski_rate_pct':[round(100*persist/(denom+nonadv_denom),4) if denom+nonadv_denom else None,
                         round(100*(persist+nonadv_denom)/(denom+nonadv_denom),4) if denom+nonadv_denom else None],
      'examples_non_dott':examples,
    }
    json.dump(summary,open('results/summary.json','w'),indent=1)
    print(json.dumps({k:v for k,v in summary.items() if k not in ('flip_systems','examples_non_dott')},indent=1))
if __name__=='__main__': main()
