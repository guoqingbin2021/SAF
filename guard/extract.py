"""Collect changed receiver summaries from the archived history panel."""
from pathlib import Path
import os,subprocess,csv,sys,ast,json,hashlib,warnings
from concurrent.futures import ThreadPoolExecutor
D=Path(__file__).resolve().parent;E=D.parent
G=Path(os.environ.get('SAF_GIT',E.parent/'repos'))
root=E/'delta/history'
def lines(p):return list(csv.DictReader(p.open(encoding='utf8')))
def get(job):
    pkg,path,rev=job
    p=subprocess.run(['git','show',rev+':'+path],cwd=G/pkg,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    if p.returncode:return {}
    try:t=ast.parse(p.stdout)
    except Exception:return {}
    a={}
    for c in ast.walk(t):
        if type(c)!=ast.ClassDef:continue
        a[c.name]={f.name:ast.unparse(f) for f in c.body if type(f)==ast.FunctionDef}
    return a,hashlib.sha256(p.stdout).hexdigest()
def main():
    warnings.filterwarnings('ignore')
    ids={};events=[]
    for p in sorted(root.glob('*_events.csv')):
        pkg=p.stem.replace('_events','')
        hist={v['rev']:v for v in lines(root/(pkg+'.csv'))}
        for v in lines(p):
            if v['before']==v['after']=='emit' and '1' in (v['field_change'],v['write_change'],v['key_change']):
                h=hist[v['rev']]
                w=[(pkg,v['file'],h[k]) for k in ['parent','rev']]
                events.append((v,h,w));ids.update(dict.fromkeys(w))
    with ThreadPoolExecutor(8) as pool:db=dict(zip(ids,pool.map(get,ids)))
    records=[]
    for i,(v,h,w) in enumerate(events):
        c=v['class'];fn=v['method']
        if not all(db[k] and fn in db[k][0].get(c,{}) for k in w):continue
        versions=[db[k][0][c] for k in w]
        records.append(dict(i=i,repo=h['repo'],parent=h['parent'],rev=h['rev'],file=v['file'],cls=c,fn=fn,changed=int(v['directly_changed']),sources=versions,sha=[db[k][1] for k in w]))
    dest=Path(sys.argv[1]);dest.write_text(json.dumps(records),'utf8')
    print(len(events),len(records),len(set(v['rev'] for v in records)))
if __name__=='__main__':main()
