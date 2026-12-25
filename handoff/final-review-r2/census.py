#!/usr/bin/env python3
import csv, json, sys, urllib.request, concurrent.futures, collections, time, urllib.parse
UA={"User-Agent":"rentflip-research/0.1"}
def get(url,timeout=12):
    req=urllib.request.Request(url,headers=UA)
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8','replace'))
def feeds(disc):
    data=disc.get('data') or {}; out={}
    if isinstance(data,dict):
        if 'feeds' in data:
            for f in data['feeds']: out[f['name']]=f['url']
        else:
            for lang,v in data.items():
                if isinstance(v,dict) and 'feeds' in v:
                    for f in v['feeds']: out.setdefault(f['name'],f['url'])
                    break
    return out
def parse_ts(x):
    if x is None: return None
    if isinstance(x,(int,float)): return int(x)
    try:
        from datetime import datetime
        return int(datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp())
    except Exception: return None
def scan(row):
    sid=row['System ID']; url=row['Auto-Discovery URL']
    res={'system_id':sid,'name':row['Name'],'country':row['Country Code'],'versions':row['Supported Versions'],
         'host':urllib.parse.urlparse(url).netloc if url else None,'status':'ok','stations':[]}
    if not url or '<' in url: res['status']='no_url'; return res
    last=None
    for attempt in range(2):
        try:
            disc=get(url); f=feeds(disc); res['feeds']=sorted(f)
            res['gbfs_version']=disc.get('version')
            if 'station_status' not in f: res['status']='no_station_status'; return res
            st=get(f['station_status'])
            res['last_updated']=parse_ts(st.get('last_updated'))
            res['ttl']=st.get('ttl')
            stations=(st.get('data') or {}).get('stations') or []
            res['n_stations']=len(stations)
            info={}
            if 'station_information' in f:
                try:
                    inf=get(f['station_information'])
                    for s in (inf.get('data') or {}).get('stations') or []:
                        nm=s.get('name')
                        if isinstance(nm,list) and nm: nm=nm[0].get('text')
                        info[str(s.get('station_id'))]={'name':nm,'is_virtual_station':s.get('is_virtual_station')}
                except Exception as e: res['info_error']=str(e)[:120]
            vtypes={}
            if 'vehicle_types' in f:
                try:
                    vt=get(f['vehicle_types'])
                    for v in (vt.get('data') or {}).get('vehicle_types') or []:
                        vtypes[str(v.get('vehicle_type_id'))]=v.get('form_factor')
                    res['vehicle_types_fetched']=True
                except Exception as e:
                    res['vehicle_types_fetched']=False; res['vt_error']=str(e)[:120]
            else: res['vehicle_types_fetched']=False
            for s in stations:
                total=s.get('num_bikes_available', s.get('num_vehicles_available'))
                types=s.get('vehicle_types_available') or s.get('num_bikes_available_types')
                rec={'station_id':str(s.get('station_id')),
                     'is_installed':s.get('is_installed'),'is_renting':s.get('is_renting'),
                     'total':total,'last_reported':parse_ts(s.get('last_reported'))}
                inf=info.get(rec['station_id'],{})
                rec['name']=inf.get('name'); rec['is_virtual_station']=inf.get('is_virtual_station')
                if isinstance(types,list):
                    rec['types']=[{'vehicle_type_id':str(t.get('vehicle_type_id')),'count':t.get('count'),
                                   'form_factor':vtypes.get(str(t.get('vehicle_type_id'))),
                                   **({'geofenced_count':t['geofenced_count']} if 'geofenced_count' in t else {})}
                                  for t in types if isinstance(t,dict)]
                else: rec['types']=None
                res['stations'].append(rec)
            return res
        except Exception as e:
            last=e; time.sleep(1)
    res['status']='error'; res['error']=f"{type(last).__name__}: {last}"[:200]; return res
def main():
    out_path=sys.argv[1]
    rows=list(csv.DictReader(open('data/systems.csv')))
    print('census',len(rows),'->',out_path,flush=True)
    out=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for i,r in enumerate(ex.map(scan,rows)):
            out.append(r)
            if i%200==0: print(i,collections.Counter(x['status'] for x in out),flush=True)
    json.dump({'fetched_at':int(time.time()),'systems':out},open(out_path,'w'))
    print(collections.Counter(x['status'] for x in out))
    print('stations',sum(x.get('n_stations',0) for x in out))
if __name__=='__main__': main()
