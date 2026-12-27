from pathlib import Path
import json,pandas as pd,sys
D=Path(__file__).resolve().parent
def main(out):
    rows=[]
    for folder in ['third','holdout']:
        g=json.load((D/folder/'plans.json').open())
        df=pd.read_csv(D/folder/'replay.csv');h=pd.read_csv(D/folder/'suite.csv')
        print(folder,df.fresh.value_counts().to_dict())
        for project,(a,b) in g.items():
            ok=h[h.project==project].exit.eq(0).all()
            for k in sorted(set(a)&set(b)):
                q=df[(df.project==project)&(df.method==k)&(df.status=='paired')]
                x=q[q.endpoint==0];y=q[q.endpoint==1]
                if not len(x) or not len(y):continue
                old=a[k]['mask'];new=b[k]['mask']
                rows.append(dict(panel=folder,project=project,method=k,eligible=int(ok),full=int(new is None),strict=int((y.kept<y.fields).all()),changed=int(old!=new),partial=int(old!=new and None not in (old,new)),pre=int(x.fresh.eq('match').all()),frozen=int(y.frozen.eq('match').all()),fresh=int(y.fresh.eq('match').all()),continuation=y.continuation.eq('match').sum()))
    w=pd.DataFrame(rows);w.to_csv(out/'rechecked.csv',index=False)
    print(w[w.eligible==1].groupby('panel').sum(numeric_only=True).to_string())
    print('nonpass',w[w.eligible==1].query('pre==0 or fresh==0 or frozen==0').method.to_list()[:5])
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else D)

