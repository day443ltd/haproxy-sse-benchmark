"""Audit captured runs, produce independent CSV files. Python standard library."""
from pathlib import Path
import csv, re, sys, json, hashlib
from statistics import median
def write(path, rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def hashfile(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def analysis(out):
    out=Path(out)
    meta=[json.loads(i) for i in (out/'commands.jsonl').read_text().splitlines()]
    assert meta[-1]['complete']
    arms=['direct']+[i['arm'] for i in meta if 'arm' in i]
    rounds=meta[0]['rounds']
    assert len(arms)==6
    native=any(x.get('phase')=='native' for x in meta)
    for rec in meta:
        if 'arm' in rec:
            assert hashfile(out/'config'/(rec['arm']+'.cfg'))==rec['config_sha256']
    pylog=(out/'python'/'source.log').read_text()
    assert pylog.count('"GET /events HTTP/1.1" 200')==len(arms)*rounds
    print(out, 'source reset count',pylog.count('ConnectionResetError:'))
    numbered,events,bench,requests,summary=[],[],[],[],[]
    for arm in arms:
        if arm!='direct':
            lines=(out/'proxy'/(arm+'.log')).read_text().splitlines()
            for method,n in [('GET /events',rounds),('POST /v1/chat/completions',rounds*5 if native else 0)]:
                relevant=[l for l in lines if '"'+method+' HTTP/1.1"' in l]
                assert len(relevant)==n and all(' 200 ' in l for l in relevant)
        for trial in range(1,rounds+1):
            key=dict(arm=arm,trial=trial)
            file=f'{trial:02}_{arm}.txt'
            lines=(out/'python'/file).read_text().splitlines()
            assert len(lines)==23
            fields=[r.split() for r in lines[1:22]]
            assert [int(e[0]) for e in fields]==list(range(1,22))
            times=[float(e[1]) for e in fields]
            gaps=[float(e[2]) for e in fields[1:]]
            assert all(b>=a and abs((b-a)-g)<=.101 for a,b,g in zip(times,times[1:],gaps))
            assert [times[0],times[-1],max(gaps)]==list(map(float,re.findall(r'\d+\.\d+',lines[-1])))
            numbered.append(dict(**key,first_ms=times[0],last_ms=times[-1],max_gap_ms=max(gaps),
                                gaps_under_1ms=sum(g<1 for g in gaps),gaps_over_200ms=sum(g>200 for g in gaps)))
            for seq,t,g in fields:
                events.append(dict(**key,event=seq,elapsed_ms=t,gap_ms='' if g=='-' else g))
            if not native: continue
            txt=(out/'native'/file).read_text()
            assert '5 requests, 5 ok, 0 failed, 1000 tokens' in txt
            pairs=re.findall(r'gw\s+(\d+): ok\s+ttft=\s*([\d.]+)ms\s+emit-delay\(first\)=\s*([\d.]+)ms\s+tokens=200\s+wall=([.\d]+)s',txt)
            assert sorted(int(p[0]) for p in pairs)==list(range(5)),file
            for idx,ttft,delay,seconds in pairs:
                requests.append(dict(**key,stream=idx,ttft_ms=ttft,first_delivery_ms=delay,wall_s=seconds))
            rec=key.copy()
            for prefix,field,n in [('inter-token (client)','gap',995),('emit->recv (tokens)','delivery',995),('TTFT (client)','ttft',5),('TTFT emit->recv(1st)','first_delivery',5)]:
                line=next(l for l in txt.splitlines() if l.startswith(prefix))
                assert ('n='+str(n)+' ') in line
                for stat in ('mean','min','p50','p95','p99','max'):
                    rec[field+'_'+stat+'_ms']=float(re.search(r' '+stat+r'=([.\d]+)ms',line)[1])
            bench.append(rec)
        item={'arm':arm}
        for label,arr,cols in [('python',numbered,['first_ms','last_ms','max_gap_ms']),('native',bench,['delivery_p95_ms','gap_p99_ms']),('native',requests,['ttft_ms'])]:
            if not arr: continue
            for col in cols:
                values=[float(e[col]) for e in arr if e['arm']==arm]
                for method in (median,min,max):
                    item[label+'_'+method.__name__+'_'+col]=round(method(values),4)
        summary.append(item)
        print(arm,'first,last,max gap,range | native batch p95 median/min/max:',*(item.get('python_'+c) for c in ['median_first_ms','median_last_ms','median_max_gap_ms','min_max_gap_ms','max_max_gap_ms']),*(item.get('native_'+c+'_delivery_p95_ms','') for c in ['median','min','max']))
    for name,rows in [('events',events),('numbered',numbered),('native-batches',bench),('native-requests',requests),('summary',summary)]:
        if rows: write(out/(name+'.csv'),rows)
    print('Validated',len(numbered),'numbered streams,',len(events),'events,',len(requests),'chat streams,',len(requests)*200,'simulated tokens')
if __name__=='__main__':
    analysis(sys.argv[1] if len(sys.argv)>1 else 'results')
