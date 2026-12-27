"""Post-discovery native test replays. Numeric ties retain mass 1/2 in A12."""
from report import *
def main(out):
    data=pd.concat([pd.read_csv(D/(k+'.csv')) for k in ('babel','marshmallow')])
    assert len(data)==600 and data.correct.eq(1).all() and (data.inputs==data.frozen).all()
    assert data.groupby(['method','arm']).stream.nunique().eq(20).all()
    data['bytes']=data.up+data.down
    res=[]
    for metric in ['ns','bytes']:
        contrasts=[]
        for key,t in data.groupby('method'):
            d=t.groupby(['seed','arm'])[metric].median().unstack()
            for ref in ['Build','Whole','Hand','Local']:
                if ref=='Local' and metric=='bytes':continue
                contrasts.append(dict(method=key,metric=metric,**test(ref,d.Saved.to_numpy(),d[ref].to_numpy())))
        res+=holm(contrasts)
    save(res,out,'direct')
    print(pd.DataFrame(res).query("ref=='Whole'")[['method','metric','save','x','y','holm']].round(3).to_string(index=False))
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else D)

