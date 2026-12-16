from pathlib import Path
import pandas as pd
H=Path(__file__).resolve().parent
x=pd.read_csv(H/'prefix.csv')
assert (x.missing_pages+x.stale_pages==x.select_pages).all()
assert len(x)==44100
x['ratio']=x.select_pages/x.dense_pages
x['fresh_ratio']=x.select_pages/x.fresh_pages
x=x.drop_duplicates(['pages','read_pct','edit_pct','overlap_real','cap_pct','seed','calls'])
assert (x[x.cap_pct==100].ratio<=1).all()
print('unique realised design rows/7:',len(x)/7)
x['more']=x.ratio>1
x['equal']=x.ratio==1
x['fewer']=x.ratio<1
tab=x.groupby(['calls','cap_pct']).agg(runs=('pages','size'),more=('more','sum'),equal=('equal','sum'),fewer=('fewer','sum'),median=('ratio','median'),highest=('ratio','max'))
print(tab.loc[[1,20,500]])
tab.to_csv(H/'capacity.csv')
sample=x.query('pages==400 and read_pct==10 and overlap_real==1 and calls==500')
a=sample.groupby(['edit_pct','cap_pct']).mean(numeric_only=True)[['select_pages','dense_pages','missing_pages','stale_pages','ratio']]
print(a);a.to_csv(H/'constant.csv')
probs=x.query('pages==400 and read_pct==10 and calls==500').groupby(['overlap_real','edit_pct','cap_pct']).ratio.mean()
probs.to_csv(H/'slice.csv')

