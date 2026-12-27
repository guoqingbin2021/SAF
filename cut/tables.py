"""Emit the supplementary route table from the complete comparison family."""
from pathlib import Path
import pandas as pd,numpy as np,json,sys
D=Path(__file__).resolve().parent
def main(out):
 a=pd.read_csv(D/'effects.csv')
 top=r"""\begin{table}[tb]
\centering\small
\caption{Paired savings against LazyRow, LazyField, Hand and Separate. The first two numeric columns give median elapsed times in milliseconds. Remaining entries are percentages. Negative entries favor the control. Bold entries pass Holm adjustment in the corresponding time or traffic family.}
\label{tab:cutrows}
\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}lrrrrrrr@{}}
\toprule
 &\multicolumn{2}{c}{Time (ms)}& Traffic &\multicolumn{4}{c}{Time saved (\%)}\\
\cmidrule(lr){2-3}\cmidrule(lr){5-8}
Workload & SAF & Row & vs.\ Row & Row & Field & Hand & Separate\\
\midrule"""
 rows=[top]
 apps=['Retry','Specifier','Choice','River','Graph','MNIST','Dense','Sparse']
 for route,place in [('near','Hangzhou'),('far','Beijing')]:
    rows.append(r'\multicolumn{8}{@{}l}{\emph{'+place+r'}}\\')
    q=a[a.route==route]
    if q.empty:continue
    m=json.load((D/route/'run.json').open())
    print(route,'RTT:',np.median(m['rtt'])/1e6,m['host']['cpu'],m['worker']['cpu'],m['host']['python'],m['worker']['numpy'])
    print('matrix',np.median(m['host']['parallel_ns'])/1e6,np.median(m['worker']['parallel_ns'])/1e6)
    t=pd.read_csv(D/route/'sessions.csv')
    print('framed total',sum(t.up+t.down))
    u=t.groupby('arm')[['up','down','ns']].sum()
    print(u.to_string())
    for app in apps:
        m=q[q.app==app].set_index(['metric','ref'])
        p=m.loc[('ns','Row')]
        def cell(v):
            y=f'{v.save:.2f}'
            if y=='-0.00':y='0.00'
            return (r'$\mathbf{'+y+'}$' if v.holm<.05 else '$'+y+'$')
        rows.append(' & '.join([app,f'{p.x/1e6:.2f}',f'{p.y/1e6:.2f}',cell(m.loc[('bytes','Row')])]+[cell(m.loc[('ns',k)]) for k in ['Row','Field','Hand','Separate']])+r'\\')
    if route=='near':rows.append(r'\midrule')
    y=q[q.metric=='ns']
    for ref,g in y.groupby('ref'):
        print(ref, 'median %.3f'%(g.save.median()),'sig',sum((g.holm<.05)&(g.save>0)),sum((g.holm<.05)&(g.save<0)),'range',round(g.save.min(),3),round(g.save.max(),3))
    print(y[y.ref=='Row'][['app','save','delta','lo','hi','a12','holm']].round(4).to_string(index=False))
 rows.append(r"""\bottomrule
\end{tabular*}
\end{table}""")
 (out/'TABLE.txt').write_text('\n'.join(rows),'utf8')
if __name__=='__main__':main(Path(sys.argv[1]))
