"""Additional remote controls and the shared local reference timer."""
import json
from statistics import mean
def protocols(E,pair):
 for pc in [96,320]:
  for scenario in ['live','setup']:
   folder='v3/'+scenario
   base=folder+('/tcp' if scenario=='live' else '/runs')+str(pc)+'.json'
   raw=json.loads((E/base).read_text(encoding='utf8'))
   for t in ['optdigits','bikeshare']:
    for seed in range(5):
     ss=[i for i in raw['sessions'] if i['dataset']==t and i['seed']==seed]
     assert len(ss)==3
     pool=[r for s in ss for r in s['rows']]
     ps=sorted(set(r['protocol'] for r in pool))
     runtime={p:sum(r['ns'] for r in pool if r['protocol']==p) for p in ps}
     def out(group,m,c):
      pair(group,t+'_'+str(pc),seed,m,c,runtime[m]/(3*pc*1000000),runtime[c]/(3*pc*1000000),'SAF/extended/'+base,'call_ms')
     if scenario=='live':
      # All protocols share a single reference-kernel measurement for each input.
      refs={}
      for s in ss:
       for r in s['rows']:
        k=s['rep'],r['call'],r['source']
        assert refs.setdefault(k,r['reference_kernel_ns'])==r['reference_kernel_ns']
      assert len(refs)==3*pc
      runtime['LocalKernel']=sum(refs.values())
      for p in ps:
       out('reference',p,'LocalKernel')
       if p not in ['CompiledPlan4K','StaticCell4K']:out('kernel_extra','CompiledPlan4K',p)
     else:
      runtime['Compiled']+=sum(s['compiler_ns'] for s in ss)
      runtime['Checked']+=sum(s['checked_setup_ns'] for s in ss)
      for ctrl in ['Checked','HandScan']:out('manual_extra','Compiled',ctrl)
