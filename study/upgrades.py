"""Replay new calls with an old field map. No historical code is executed.
This targeted sample is conditional on field drift in the 2021-22 comparison.
All methods in the four chosen classes with added fields are included except
rvs (changes RNG state). Reconstruct value-only views for trusted inputs."""
from pathlib import Path
import sys,csv,inspect,pickle,time,ast,hashlib,textwrap
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'SAF/extended/realworld/workloads'))
import workloads,numpy as np,psutil
from sklearn.decomposition import KernelPCA
from scipy.integrate import solve_ivp
from scipy.stats import gaussian_kde,multivariate_normal
from demand import demand,source
def objects(seed):
    a,b,*_=workloads.data('optdigits')
    gen=np.random.default_rng(seed)
    x=a[gen.permutation(len(a))[:128],:64].astype(float)/16
    x0=b[gen.permutation(len(b))[:8],:64].astype(float)/16
    z=KernelPCA(n_components=8,kernel='rbf',fit_inverse_transform=True,random_state=seed).fit(x)
    yield z,'inverse_transform',z.transform(x0)
    sol=solve_ivp(lambda t,x:-x,[0.,2.],x[0,:4],dense_output=True,max_step=.1).sol
    yield sol,'__call__',gen.uniform(0,2,12)
    x=x.reshape(-1,2,32).mean(axis=2);x0=x0.reshape(-1,2,32).mean(axis=2)
    kde=gaussian_kde(x.T)
    for n in ['evaluate','pdf','logpdf']:yield kde,n,x0.T
    z=multivariate_normal(x.mean(0),np.cov(x.T),seed=seed)
    for n in ['pdf','logpdf','cdf','logcdf']:yield z,n,x0
def key(r):return r['project'],r['path'],r['class_name'],r['method']
def read(fn):
    with (D/fn).open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
def run():
    psutil.Process().cpu_affinity([26])
    now={(r['class_name'],r['method']):r for r in read('longitudinal.csv') if r['drift']=='1'}
    prev={key(r):r for r in read('older.csv')}
    rows=[]
    for seed in range(3101,3121):
        for o,n,args in objects(seed):
            cls=type(o)
            r=now[cls.__name__,n]
            old=prev[key(r)]['fields'].split('|')
            current=r['fields'].split('|')
            assert set(current)-set(old)==set(r['added'].split('|'))
            def find(k):return source(inspect.getattr_static(cls,k))
            fresh=demand(find(n),find)[0]
            assert list(fresh)==current
            raw=vars(o)
            original=pickle.dumps(raw,protocol=5)
            golden=getattr(o,n)(args)
            assert original==pickle.dumps(raw,protocol=5)
            for arm,F in [('Whole',list(raw)),('Stale',old),('Bare',fresh),('Refresh',fresh),('Updated',current)]:
                # All policies except Bare share the explicit KDE storage binding.
                # Missing obsolete fields are simply omitted in the stale negative control.
                needed={'_weights' if f=='weights' and cls==gaussian_kde and arm!='Bare' else f for f in F}
                subset={f:v for f,v in raw.items() if f in needed}
                pkt=pickle.dumps(subset,protocol=5)
                target=object.__new__(cls)
                vars(target).update(pickle.loads(pkt))
                before=pickle.dumps(vars(target),protocol=5)
                try:
                    actual=getattr(target,n)(args)
                    result='ok' if np.array_equal(actual,golden,equal_nan=True) else 'different'
                    if before!=pickle.dumps(vars(target),protocol=5):result='mutated'
                except Exception as e:result=type(e).__name__
                rows.append([seed,cls.__name__,n,r['changed'],arm,'|'.join(sorted(needed)),len(pkt),result])
                if arm in ('Whole','Updated','Refresh'):assert result=='ok',rows[-1]
    with (D/'upgrades.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow('seed cls method body_change arm fields size result'.split());w.writerows(rows)
if __name__=='__main__':run()

