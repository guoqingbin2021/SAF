"""Collect five matched timing blocks per comparison from the archived SAF runs."""
from pathlib import Path
from collections import defaultdict,Counter
from statistics import mean,median,stdev
import csv,json,math
import legacy
H=Path(__file__).resolve().parent
ROOT=next(p for p in H.parents if (p/'SAF/extended').is_dir())
E=ROOT/'SAF/extended'
def rows(p):
 with (E/(p+'.csv')).open(encoding='utf-8-sig',newline='') as file:
  return list(csv.DictReader(file))
def write(name,data):
 with (H/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
  w.writeheader()
  w.writerows(data)
def by(data,cols):
 d=defaultdict(list)
 for r in data:d[tuple(r[k] for k in cols.split())].append(r)
 return sorted(d.items())
def census():
 x=rows('v4/scope/definitions')
 y=rows('corpus/methods')
 m=rows('v6/reach/methods')
 k=lambda r:tuple(r[a] for a in ['project','path','class_name','method','line'])
 definitions={k(r):r for r in x}
 inferkeys={tuple(r[a] for a in ['package','file','cls','method','line']) for r in y}
 assert len(x)==len(definitions)==len(m)==10627 and len(y)==len(inferkeys)==214
 selected=lambda r:r['root_read']=='False' and r['compile']=='compiled'
 for i in m:
  r=definitions[k(i)]
  assert (i['expanded']=='1')==selected(r) and (i['direct']=='1')==(selected(r) and r['screen']=='direct')
 match=[definitions[a] for a in sorted(inferkeys & set(definitions))]
 targeted=[r for r in m if r['project'] in ['networkx','scipy']]
 rr=[r for r in targeted if int(r['distinct_test_items'])]
 out={}
 def add(label,num,den):
  out[label]=dict(measure=label,count=num,denominator=den,percent=100*num/den)
 for name,subset in [('direct',[r for r in x if r['screen']=='direct']),('expanded',[r for r in x if r['screen']!='none'])]:
  n=sum(map(selected,subset))
  add(name+'_screen',len(subset),len(x))
  add(name+'_without_root_of_eligible',n,len(x))
  add(name+'_without_root_of_screen',n,len(subset))
  add(name+'_compiled',sum(r['compile']=='compiled' for r in subset),len(subset))
 add('inference_possible_root_of_generated',sum(i['possible_root_read']=='True' for i in y),sum(i['outcome']=='compiled' for i in y))
 add('inference_generated_no_root_of_all',sum(i['possible_root_read']=='False' and i['outcome']=='compiled' for i in y),len(y))
 add('inference_in_census',len(match),len(y))
 add('inference_in_expanded_syntax',sum(r['screen']!='none' for r in match),len(match))
 add('inference_among_332',sum(selected(i) for i in match),332)
 add('candidate_share_of_reached',sum(r['expanded']=='1' for r in rr),len(rr))
 add('reached_share_of_targeted_candidates',sum(r['expanded']=='1' for r in rr),sum(r['expanded']=='1' for r in targeted))
 for r in rows('v6/reach/counts'):
  if r['suite']!='all':continue
  assert int(r['methods'])==len(rr) and int(r['items_expanded'])==771 and int(r['items_direct'])==769
  add('tests_reaching_candidates',int(r['items_expanded']),int(r['items']))
  key='seed_'+r['seed']
  assert sum(int(i[key]) for i in m)==int(r['calls'])
  mx=max(m,key=lambda i:int(i[key]))
  assert mx['method']=='__getitem__' and mx['class_name']=='DisjointSet' and mx['expanded']=='1'
  for delete in (0,1):
   v=int(mx[key])*delete
   add(('without_lookup_' if delete else 'all_entries_')+key,int(r['expanded_calls'])-v,int(r['calls'])-v)
 write('coverage',list(out.values()))
 write('inference_join',[dict(zip(['package','file','cls','method','line'],a),screen=definitions.get(a,{}).get('screen','outside'),status=definitions.get(a,{}).get('compile',''),possible_root=definitions.get(a,{}).get('root_read','')) for a in sorted(inferkeys)])
 print('Overlap',Counter((i['screen'],i['compile'],i['root_read']) for i in match))
def collect():
 data=[]
 def pair(series,case,seed,a,b,x,y,src,unit='session_ms'):
  assert min(x,y)>0 and math.isfinite(x+y)
  data.append(dict(study=series,case=case,method=a,control=b,seed=int(seed),unit=unit,method_ms=x,control_ms=y,source=src))
 def filekey(f):return 'SAF/extended/'+f+'.csv'
 def wide(p,g,keys,arm,t,policy):
  for z,sub in by(rows(p),keys+' seed'):
   v={r[arm]:float(r[t]) for r in sub}
   assert len(v)==len(sub)
   for a,b in policy(v):
    pair(g,'_'.join(z[:-1]),z[-1],a,b,v[a],v[b],filekey(p))
 from more import protocols
 protocols(E,pair)
 legacy.main()
 with (H/'legacy.csv').open(encoding='utf8') as f:
  for r in csv.DictReader(f):
   series=r['group']
   a,b={'kernel':('Compiled','StaticCell'),'manual':('Compiled','HandPages'),'readonly':('PlanCached','FullCached')}[series]
   pair(series,r['contrast'],r['seed'],a,b,float(r['method_ms']),float(r['control_ms']),r['source'],'session_ms' if series=='readonly' else 'call_ms')
 p='v3/switch/by_session'
 for z,sub in by(rows(p),'dataset link backend calls seed'):
  dataset,link,backend,pc,s=z
  if backend!='lower' or pc!=('320' if link=='loop' else '96'):continue
  v={a:mean(float(i['ms']) for i in sub if i['protocol']==a) for a in ('sparse','dense')}
  pair('editlog',f'{dataset}_{link}_{pc}',s,'sparse','dense',v['sparse'],v['dense'],filekey(p),'call_ms')
 p='five_seed/session_metrics'
 for z,sub in by(rows(p),'workload network seed'):
  wl,network,s=z
  v={r['strategy']:float(r['mean_latency_ms']) for r in sub}
  assert len(v)==10
  best=min(v[a] for a in ('Full','Delta','FieldPrune','FieldDelta','Lazy'))
  for a in ['SAF','SAF-noDefer']:
   for name,value in [('BestFive',best),('Local',float(sub[0]['local_latency_ms']))]:
    pair('model',wl+'_'+network,s,a,name,v[a],value,filekey(p),'modeled_call_ms')
  if network=='LTE':
   for c in ('SAF-noCache','SAF-noRegion','SAF-noWriteSet','SAF-noDefer'):
    pair('model_abl',wl+'_LTE',s,'SAF',c,v['SAF'],v[c],filekey(p),'modeled_call_ms')
 def allvs(a,omit=()):return lambda v:[(a,b) for b in sorted(v) if b!=a and b not in omit]
 wide('v4/heavy/resident-by_seed','resident','case','method','total_ms',allvs('SAF'))
 wide('v4/heavy/paced_by_seed','paced','case gbps','method','ms',allvs('SAF'))
 wide('v4/library/results/by_seed','training','method threshold','mode','session_ms',allvs('Auto'))
 wide('v5/heavy/seeds','solver','case sharing','arm','ms',allvs('SAF',('SAFloop',)))
 wide('v5/heavy/confirm_seeds','quota_check','case units','method','ms',allvs('SAF'))
 wide('v5/library/results/seeds','quota_train','method units','arm','session_ms',lambda v:[('Auto','Local'),('Auto','Eager'),('Auto1G','Local')])
 wide('v6/joint/seeds','online','series','mode','ms',allvs('Joint'))
 p='v6/joint/continuous_seeds'
 for r in rows(p):pair('continuous',r['length']+'_'+r['competitors'],r['seed'],'Joint','Local',float(r['Joint']),float(r['Local']),filekey(p))
 wide('v6/profile/clock/seeds','codec','method units','arm','session_ms',lambda v:[('View','Auto'),('View1G','Auto1G')])
 p='v6/link/image_seeds'
 for z,sub in by(rows(p),'jobs mbps seed'):
  jobs,mbps,s=z
  if mbps=='0':continue
  v={r['method']:float(r['ms']) for r in sub}
  v['Local']=float(sub[0]['local_ms'])
  for a,b in [('Tile','Row'),('Tile','Local'),('Row','Local')]:
   pair('link_image',jobs+'_'+mbps,s,a,b,v[a],v[b],filekey(p))
 wide('v6/link/train_seeds','link_train','method','arm','ms',lambda v:[(a,'Local') for a in sorted(v) if a!='Local'])
 groups=by(data,'study case method control')
 summaries=[]
 for key,entries in groups:
  assert len(entries)==len({r['seed'] for r in entries})==5,key
  x=[r['method_ms'] for r in entries];y=[r['control_ms'] for r in entries]
  ds=[a-b for a,b in zip(x,y)]
  summary=dict(zip(('study','case','method','control'),key))
  for col,values in [('method',x),('control',y),('diff',ds)]:
   for agg in (mean,median,stdev,min,max):summary[col+'_'+agg.__name__]=agg(values)
  summary['zeros']=ds.count(0)
  summary['ties_abs']=len(ds)-len(set(map(abs,ds)))
  summary['distinct_nonzero']=len({abs(d) for d in ds if d!=0})
  summaries.append(summary)
 print('Blocks',len(data),'comparisons',len(groups),Counter(k[0] for k,v in groups))
 write('pairs',data);write('descriptives',summaries)
if __name__=='__main__':census();collect()

