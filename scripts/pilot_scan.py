#!/usr/bin/env python3
import csv, json, sys, urllib.request, concurrent.futures, collections, time
UA={"User-Agent":"rentflip-research/0.1"}
def get(url,timeout=12):
    req=urllib.request.Request(url,headers=UA)
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8','replace'))
def feeds(disc):
    # gbfs.json structures
    data=disc.get('data') or {}
    out={}
    if isinstance(data,dict):
        # v3: data.feeds ; v2: data.<lang>.feeds
        if 'feeds' in data:
            for f in data['feeds']: out[f['name']]=f['url']
        else:
            for lang,v in data.items():
                if isinstance(v,dict) and 'feeds' in v:
                    for f in v['feeds']: out.setdefault(f['name'],f['url'])
                    break
    return out
def scan(row):
    sid=row['System ID']; url=row['Auto-Discovery URL']
    res={'system_id':sid,'name':row['Name'],'country':row['Country Code'],'versions':row['Supported Versions'],'status':'ok'}
    if not url or '<' in url: res['status']='no_url'; return res
    try:
        disc=get(url); f=feeds(disc)
        res['feeds']=sorted(f)
        if 'station_status' not in f: res['status']='no_station_status'; return res
        st=get(f['station_status'])
        stations=(st.get('data') or {}).get('stations') or []
        res['last_updated']=st.get('last_updated') or st.get('lastUpdated')
        res['ttl']=st.get('ttl')
        res['n_stations']=len(stations)
        info={}
        if 'station_information' in f:
            try:
                inf=get(f['station_information'])
                for s in (inf.get('data') or {}).get('stations') or []:
                    info[str(s.get('station_id'))]=s
            except Exception as e: res['info_error']=str(e)[:120]
        elig=flip=arith=0; examples=[]
        for s in stations:
            # eligibility
            installed=s.get('is_installed', True); renting=s.get('is_renting', True)
            # GBFS bool may be 1/0
            if installed in (False,0) or renting in (False,0): continue
            total=s.get('num_bikes_available', s.get('num_vehicles_available'))
            types=s.get('num_bikes_available_types') or s.get('vehicle_types_available') or s.get('num_vehicles_available_types')
            if total is None or not isinstance(types,list) or not types: continue
            # types entries count
            tsum=0; ok=True
            for t in types:
                c=t.get('count') if isinstance(t,dict) else None
                if c is None: ok=False; break
                tsum+=c
            if not ok: continue
            elig+=1
            if total!=tsum: arith+=1
            if (total>0)!=(tsum>0):
                flip+=1
                if len(examples)<3:
                    inf=info.get(str(s.get('station_id')),{})
                    examples.append({'station_id':s.get('station_id'),'name':inf.get('name'),'is_virtual_station':inf.get('is_virtual_station'),'total':total,'type_sum':tsum,'types':types,'last_reported':s.get('last_reported')})
        res.update(eligible=elig,arith_diff=arith,flip=flip,examples=examples)
        return res
    except Exception as e:
        res['status']='error'; res['error']=f"{type(e).__name__}: {e}"[:200]; return res

def main():
    rows=list(csv.DictReader(open('data/systems.csv')))
    mode=sys.argv[1] if len(sys.argv)>1 else 'sample'
    if mode=='named':
        ids=set(sys.argv[2].split(','))
        sel=[r for r in rows if r['System ID'] in ids]
    else:
        n=int(sys.argv[2]) if len(sys.argv)>2 else 300
        # deterministic stride sample across catalogue order
        step=max(1,len(rows)//n)
        sel=rows[::step][:n]
        # ensure dott-charleroi included
        if not any(r['System ID']=='dott-charleroi' for r in sel):
            sel+= [r for r in rows if r['System ID']=='dott-charleroi']
    print(f"scanning {len(sel)} systems",flush=True)
    out=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for i,r in enumerate(ex.map(scan,sel)):
            out.append(r)
            if r.get('flip'): print(r['system_id'],r['name'],'elig',r['eligible'],'flip',r['flip'],'arith',r['arith_diff'],flush=True)
    json.dump(out,open(sys.argv[3] if len(sys.argv)>3 else 'data/pilot_scan.json','w'),indent=1)
    c=collections.Counter(r['status'] for r in out)
    print(c)
    print('eligible systems',sum(1 for r in out if r.get('eligible')))
    print('flip systems',[(r['system_id'],r['flip'],r['eligible']) for r in out if r.get('flip')])
    print('total eligible stations',sum(r.get('eligible',0) for r in out),'flips',sum(r.get('flip',0) for r in out))
if __name__=='__main__': main()
