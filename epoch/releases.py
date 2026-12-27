"""Exercise additional pinned distribution releases on separate SMS blocks.
The generated module differs from live.py in its version list only."""
from pathlib import Path
import csv,pickle,json,subprocess,sys,os,hashlib,warnings
D=Path(__file__).resolve().parent
VERSIONS=[('0.20.1','5.3.3'),('0.21.2','5.5.2'),('0.22.0','6.0.0'),('0.23.0','6.2.1'),('0.24.1','7.0.0'),('0.25.0','7.0.0')]
if os.environ.get('SAF_RELEASE'):
    import release_live as l
def panel(index):
    stage=min(1,index)
    root=D/'releases'
    data=l.corpus()
    with (root/f'cases{index}.csv').open('w',newline='') as f,l.channel(l.serve,cores=(18,20)) as s:
        w=csv.writer(f)
        w.writerow('step version app seed arm outcome nodes rebuilt body_changed returns reads close'.split())
        for name in l.NAMES:
            ic=name=='Cache'
            if ic and index==5:continue
            ver=VERSIONS[index][int(ic)]
            before=root/f'{index-1}_{name}.json'
            history=json.loads(before.read_text('utf8')) if index and before.exists() else None
            try:
                plan,rebuild=l.compile_plan(l.make(name),l.callback(ic),ic,history)
            except (ValueError,AttributeError):
                w.writerow([index,ver,name,'','screen','refused',0,0,0,0,0,0]);continue
            (root/f'{index}_{name}.json').write_text(json.dumps(plan,sort_keys=True),'utf8')
            assert plan==json.loads(json.dumps(l.compile_plan(l.make(name),l.callback(ic),ic,None)[0])) or json.loads(json.dumps(plan))==json.loads(json.dumps(l.compile_plan(l.make(name),l.callback(ic),ic,None)[0]))
            obj,_=l.trace(data,name,9101);blob=pickle.dumps(obj,5)
            changed=sum(1 for k,v in plan['graph'].items() if history and k!='@' and v['hash']!=history['graph'].get(k,{}).get('hash'))
            for seed in range(9501,9521):
                start=3400+16*(seed-9501)
                work=data[start:start+16]
                if ic:work=[next(iter(x.items())) for x,_ in work]
                base,_=l.session(s,name,pickle.loads(blob),work,'Local',None)
                for arm in ['Fresh','Reuse','Hand']+(['Stale'] if history else []):
                    out,m=l.session(s,name,pickle.loads(blob),work,arm,history)
                    result=l.compare(out,base)
                    if arm!='Stale':assert min(result)==1
                    w.writerow([index,ver,name,seed,arm,'ok' if min(result) else 'mismatch',len(plan['graph']),m[6],changed,*result])
            print(index,name,rebuild,changed,flush=True)
if __name__=='__main__':
    if len(sys.argv)>1:
        panel(int(sys.argv[1]))
    else:
        (D/'releases').mkdir(exist_ok=True)
        template=(D/'live.py').read_text('utf8')
        path=D/'release_live.py'
        src=template.replace("V=[('0.20.1','5.3.3'),('0.21.2','6.2.1')]","V=[tuple(os.environ['SAF_RELEASE'].split(','))]*2")
        if path.exists() and path.read_text('utf8')!=src:raise FileExistsError(path)
        path.write_text(src,encoding='utf8')
        for j,(a,b) in enumerate(VERSIONS):
            env=dict(os.environ,SAF_RELEASE=a+','+b,SAF_STAGE=str(min(1,j)),OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1')
            subprocess.run([sys.executable,'-B',__file__,str(j)],check=True,env=env)
