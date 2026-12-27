"""Unit-specific denominators and diagnostics. Counts never pool input draws with revisions."""
from pathlib import Path
import pandas as pd, json,sys
D=Path(__file__).resolve().parent
def census():
 read=lambda x:pd.read_csv(D/(x+'.csv'),keep_default_na=False)
 a=read('mined');f=read('files');w=read('fixtures');r=read('varied');t=read('rechecked')
 print('files',f.shape,f.matched.sum(),f.changed.sum(),f.rev.nunique(),f.project.nunique(),f.status.value_counts().to_dict())
 print('masks',len(a),a.revision.nunique(),a.unchanged.sum(),a.different.sum(),a.partial.sum(),a[a.unchanged==1].partial.sum())
 print('new wide',a.new.eq('*').sum(),'old wide',a.old.eq('*').sum(),'hits',a.hits.sum(),'parses',a.parsed.sum(),a.total.sum(),'visits',a.visited.sum(),a.full.sum())
 print('replay',w.status.value_counts().to_dict())
 g=r.assign(fail=~r.outcome.isin(['match','unsupported','error'])).groupby('id').agg(diverse=('input','nunique'),faults=('fail','sum'))
 print('sensitivity',r.outcome.value_counts().to_dict())
 z=w.join(g,on='id')
 def num(label,x):
    print(label,len(x),x.project.nunique(),x.rev.nunique(),len(x.drop_duplicates(['project','path','cls','fn'])),x.same.sum(),x.ctor.sum())
 num('explicit',w)
 num('complete',w[w.status.isin(['ran','witness'])])
 num('exact',w[w.status=='witness'])
 num('entry',w[(w.status=='witness') & (w.ctor==0)])
 num('distinct',z[z.diverse==20])
 num('vary',z[(z.faults==20)&(z.diverse==20)])
 num('intersection',z[(z.faults==20)&(z.diverse==20)&(z.status=='witness') & (z.ctor==0)])
 print(z[(z.same==1)&(z.status=='witness')][['project','fn','trial','diverse','faults']])
 for xs in (t,t[t.eligible==1]):
    print(xs.project.value_counts().to_dict(),xs.sum(numeric_only=True).to_dict())
 for x in ['callers','migration','regressions','side_cases','regression']:
    u=read(x);print(x,len(u),u.sum(numeric_only=True).to_dict())
 print(read('callers').groupby('caller').sum(numeric_only=True))
if __name__=='__main__':census()
