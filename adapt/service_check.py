"""Re-run the released service drivers across a refused observer, with no speculative call."""
from plans import D
import resident as r
import pickle,csv
from channel import channel
l=r.l
def external(o,ic,x,i):
    if (i+1)%3==0:
        return o.get('free') if ic else o.predict_proba_one({'free':1})
def main():
    assert __debug__
    corpus=l.corpus()
    with channel(r.worker,cores=(20,22)) as s,(D/'fallback.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow('app seed remote local calls returns reads close'.split())
        for app in ['Cache','MultinomialNB']:
            ic=app=='Cache';o,_=l.trace(corpus,app,9101);blob=pickle.dumps(o,5)
            good=l.everythree;l.everythree=external
            try:
                for seed in range(12401,12421):
                    raw=r.mk(corpus,seed,1,25)
                    work=[(next(iter(x.items())),edit) if ic else ((x,y),edit) for (x,y),edit in raw]
                    base=r.profile(s,app,pickle.loads(blob),work,'Local','keep',None,True)
                    rows=r.profile(s,app,pickle.loads(blob),work,'Auto','keep',base,True)
                    assert all(h[3]>0 for h in rows[:12]) and all(h[3]==h[4]==0 for h in rows[12:])
                    w.writerow([app,seed,12,20,12*15,1,1,1]);fp.flush()
            finally:l.everythree=good
            print(app,'20 service fallback streams passed',flush=True)
if __name__=='__main__':main()
