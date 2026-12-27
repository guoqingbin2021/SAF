"""Adversarial boundaries under the portable row contract. Independent arithmetic oracle."""
from pathlib import Path
import copy,sys,subprocess,csv,random
import runner as r
def oracle(state,work):
    seen=[];ans=[]
    for j,ops,patch,observe,_ in work:
        for k,z in patch.items():state[k].update(z)
        for k,x in ops:
            v=state[k];n=v[('left','right')[j]][x]+v['center'][0]
            v['count']+=n;ans.append(n)
        if observe is not None:seen.append(state[observe]['count'])
    return ans,seen,r.snapshot(state)
def main(out):
    with subprocess.Popen([sys.executable,'-B',r.__file__,'worker'],stdin=-1,stdout=-1) as child,out.open('w',newline='') as f:
        w=csv.writer(f);w.writerow('seed mode rounds edits carried returns observe close'.split())
        for seed in range(20501,20521):
            a,work,cap,schemas=r.generate('Sparse',seed,(12,32,20,20,25,5))
            for mode in ['schema','barrier','evict','local','overwrite','warm','new_layout','union']:
                v=copy.deepcopy(a);layout=schemas;ops=list(work);size=cap
                if mode in ('schema','new_layout','union'):
                    other=dict(schemas[0])
                    for key in ['count','center'] if mode=='union' else (['count'] if mode=='schema' else ['center']):
                        other[key]=(key,'new',1)
                    layout=(schemas[0],other)
                if mode=='barrier':ops=[(j,x,p,k,True) for j,x,p,k,_ in ops]
                if mode=='overwrite':
                    j,x,p,k,_=ops[2];ops[2]=(j,x,{x[0][0]:{'center':bytes([11])*len(v[0]['center'])}},k,False)
                if mode=='evict':size=3
                expected=oracle(copy.deepcopy(v),ops)
                if mode=='local':
                    total=[];obs=[];rounds=carry=edits=0
                    for l,h,m in [(0,6,'Span'),(6,12,'Local'),(12,32,'Span')]:
                        result,u=r.session(child,'Sparse',m,v,ops[l:h],size,layout)
                        total+=result[0];obs+=result[1];rounds+=u[13];carry+=u[11];edits+=u[14]
                    seen=total,obs,r.snapshot(v)
                else:
                    seen,u=r.session(child,'Sparse','Span',v,ops,size,layout);rounds=u[13];carry=u[11];edits=u[14]
                    if mode=='barrier':assert rounds==len(ops)
                assert seen==expected
                w.writerow([seed,mode,rounds,edits,carry,1,1,1])
        r.write(child.stdin,None);assert child.wait(10)==0
    for key in ['semantics','version','encoding']:
        assert not r.compat({'f':(key,0)},{'f':(key,1)},{'f'},())
    assert not r.compat({'f':1},{'f':1},{'f'},['f'])
    for app in r.apps+list(r.network):
        for version in [0,1]:
            fields=r.core.Index().install(*r.registry(app,version))
            assert fields+['count']==r.expert(app,version)
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else r.D/'guards.csv')

