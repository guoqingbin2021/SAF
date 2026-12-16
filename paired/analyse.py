"""Exact paired tests. Run 'python -B analyse.py' here after extraction."""
from itertools import product
from fractions import Fraction
from collect import *
def scores(x,y):
 # Positive difference means saved time. Compute exact midranks and discard zeros.
 d=[b-a for a,b in zip(x,y)]
 nz=[a for a in d if a]
 ranks=[sum(2*(abs(b)<abs(a))+(abs(b)==abs(a)) for b in nz)+1 for a in nz]
 wp=sum(r for a,r in zip(nz,ranks) if a>0)/2
 wm=sum(ranks)/2-wp
 W=min(wp,wm)
 obs=abs(2*(wp-wm))
 p=sum(abs(sum(a*b for a,b in zip(ranks,s)))>=obs for s in product((-1,1),repeat=len(nz)))/(2**len(nz))
 wins=sum(a>0 for a in d);losses=sum(a<0 for a in d)
 a12=sum((a<b)+.5*(a==b) for a in x for b in y)/(len(x)*len(y))
 return dict(n_pairs=len(x),wins=wins,losses=losses,ties=len(x)-len(nz),A12=a12,
             paired_win_share=(wins+.5*(len(x)-len(nz)))/len(x),W=W,Wplus=wp,Wminus=wm,
             rank_biserial=(wp-wm)/(wp+wm) if nz else 0,p_two=p)
def main():
 census();collect()
 data=list(csv.DictReader((H/'pairs.csv').open(encoding='utf8')))
 result=[]
 for key,b in by(data,'study case method control'):
  r=dict(zip(('study','case','method','control'),key))
  r.update(unit=b[0]['unit'],seeds=' '.join(str(i['seed']) for i in b))
  x=[Fraction(i['method_ms']) for i in b];y=[Fraction(i['control_ms']) for i in b]
  d=[c-a for a,c in zip(x,y)]
  ratio=[100*(1-a/c) for a,c in zip(x,y)]
  r.update(method_median=float(median(x)),control_median=float(median(y)),method_mean=float(mean(x)),control_mean=float(mean(y)),
     median_delta_ms=float(median(d)),delta_min_ms=float(min(d)),delta_max_ms=float(max(d)),
     median_speedup=float(median(c/a for a,c in zip(x,y))),saving_median_pct=float(median(ratio)),
     saving_min_pct=float(min(ratio)),saving_max_pct=float(max(ratio)),saving_from_means_pct=float(100*(1-mean(x)/mean(y))))
  r.update(scores(x,y))
  r.update(family='model' if key[0].startswith('model') else 'measured')
  assert len(set(map(abs,d)))==5 and r['ties']==0
  result.append(r)
 for family,group in by(result,'family'):
  acc=0
  for j,r in enumerate(sorted(group,key=lambda a:a['p_two'])):
   acc=max(acc,min(1.,(len(group)-j)*r['p_two']))
   r['p_holm']=acc
  print(family,len(group),Counter(r['p_two'] for r in group))
 write('statistics',result)
 assert min(i['p_two'] for i in result)==.0625 and all(i['p_holm']==1 for i in result)
if __name__=='__main__':main()

