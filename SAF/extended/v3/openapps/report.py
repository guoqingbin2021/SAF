"""Aggregate independent units at the method level and keep timing separate from bytes."""
from pathlib import Path
import csv,json,statistics as stats,math
from collections import Counter,defaultdict
here=Path(__file__).resolve().parent
def read(f):
    with f.open(encoding='utf8') as h:return list(csv.DictReader(h))
def write(path,rows):
    with path.open('w',newline='',encoding='utf8') as h:
        w=csv.DictWriter(h,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
env=json.loads((here/'environment.json').read_text())
rows=[r for seed in env['seeds'] for r in read(here/f'traces-{seed}.csv')]
names=list(dict.fromkeys(r['receiver_method'] for r in rows))
groups=defaultdict(list)
for r in rows:
    assert int(r['match'])==int(r['read_only'])==1
    assert r['client']!=r['worker']
    groups[(r['receiver_method'],r['variant'],int(r['seed']))].append(r)
for g in groups.values():
    assert sorted(int(i['call']) for i in g)==list(range(env['calls']))
summary=[]; byseed=[]
for n in names:
    r0=groups[n,'Plan',env['seeds'][0]][0]
    row=dict(project=r0['project'],method=n,route=r0['route'])
    byseries=[]
    for seed in env['seeds']:
        series=dict(**row,seed=seed)
        for v in ['Full','Fields','Plan','FullCached','FieldsCached','PlanCached']:
            raw=groups[n,v,seed]
            series[v+'_B']=sum(int(i['up'])+int(i['down']) for i in raw)
            series[v+'_us']=round(sum(float(i['us']) for i in raw),2)
            series[v+'_warm_us']=stats.median([float(i['us']) for i in raw[1:]])
            series[v+'_cold_B']=int(raw[0]['up'])+int(raw[0]['down'])
        byseries.append(series);byseed.append(series)
    for k in list(byseries[0])[4:]:
        row[k]=stats.median(i[k] for i in byseries)
    for a,b in [('Full','Plan'),('Fields','Plan'),('FullCached','PlanCached'),('FieldsCached','PlanCached')]:
        for suffix in ['B','us','warm_us','cold_B']:
            row[a+'_over_'+b+'_'+suffix]=round(stats.median(i[a+'_'+suffix]/i[b+'_'+suffix] for i in byseries),6)
    summary.append(row)
write(here/'by_seed.csv',byseed);write(here/'by_method.csv',summary)
agg={}
for label,selected in [('all',summary),('selected',[r for r in summary if r['route']=='selected'])]:
    out=dict(methods=len(selected),projects=len(set(r['project'] for r in selected)))
    for k in list(summary[0]):
        if '_over_' not in k:continue
        vals=[r[k] for r in selected]
        out[k]=dict(median=round(stats.median(vals),5),gm=round(stats.geometric_mean(vals),5),wins=sum(v>1 for v in vals),equal=vals.count(1.0))
    agg[label]=out
agg['paired_calls']=len(rows)//6
agg['remote_returns']=len(rows)
agg['routes']=dict(Counter(r['route'] for r in rows if r['variant']=='Plan'))
(here/'aggregate.json').write_text(json.dumps(agg,indent=1),encoding='utf8')
print(agg)
for r in summary:
    print(r['method'],*[r[k] for k in ['Full_over_Plan_B','Fields_over_Plan_B','FullCached_over_PlanCached_B','Full_over_Plan_us','FullCached_over_PlanCached_us']])


