"""Independent, untimed local replay: quantify matrix updates and break one demand guard."""
from mutable import (ROOT,psutil,data,SEEDS,METHODS,prepare,update,matrix,digest,np,
                     local_callback,pack,pickle,PAGE,L,os,csv)
import statistics

def replay():
    psutil.Process().cpu_affinity([int(os.environ.get('MUTABLE_CHECK_CPU','24'))])
    x,y=data()
    rows=[]
    for s in SEEDS:
        for method in METHODS:
            m,batches,probe=prepare(x,y,s,method)
            m=pickle.loads(pack(m))
            replica=pickle.loads(pack(m))
            for step,(args,yb) in enumerate(batches,1):
                peak=int(np.bincount(yb,minlength=20).max())
                before=matrix(m).copy()
                assert update(m,args)
                changed=(before.view('u1').ravel()!=matrix(m).view('u1').ravel())
                pages=int(np.add.reduceat(changed,np.arange(0,len(changed),PAGE)).astype(bool).sum())
                changed_cells=int((before!=matrix(m)).sum())
                # Fault: the device synchronizes only when >22 rather than >=22.
                if peak>22 or step==L:
                    replica=pickle.loads(pack(m))
                proper=local_callback(m,probe,peak,22)
                mutant=local_callback(replica,probe,peak,22)
                missed=(peak==22 and step!=L)
                nwrong=int(np.count_nonzero(proper!=mutant)) if proper is not None else 0
                miss_state=int(proper is not None and digest(m)!=digest(replica))
                assert not nwrong or missed
                rows.append(dict(method=method,seed=s,step=step,peak=peak,
                        matrix_B=before.nbytes,changed_raw_B=int(changed.sum()),
                        unequal_float64_B=8*changed_cells,changed_pages=pages,client_missed_read=int(missed),
                        incorrect_state=miss_state,incorrect_labels=nwrong,
                        expected_state=digest(m),expected_prediction=digest(proper)))
    with (ROOT/'results'/'diagnostic.csv').open('w',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    for m in METHODS:
        t=[r for r in rows if r['method']==m]
        print(m,len(t),'mean different float64 MB',statistics.mean(r['unequal_float64_B'] for r in t)*1e-6,
            'mean changed bytes MB',statistics.mean(r['changed_raw_B'] for r in t)*1e-6,
            'mean touched pages',statistics.mean(r['changed_pages'] for r in t),
            'missed uses',sum(r['client_missed_read'] for r in t),'wrong states',sum(r['incorrect_state'] for r in t),
            'wrong prediction vectors',sum(r['incorrect_labels']>0 for r in t),
            'wrong labels',sum(r['incorrect_labels'] for r in t))

if __name__=='__main__': replay()
