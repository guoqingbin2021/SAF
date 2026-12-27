from pathlib import Path
import sys,csv
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'learn'))
from discovery import clean,records,fetch,ThreadPoolExecutor
if __name__=='__main__':
    import discovery
    L=Path(sys.argv[1]);L.mkdir(exist_ok=True,parents=True);discovery.L=L
    E=D.parent
    skip={clean(r['project']) for k in ['guard','adapt','learn'] for r in records(E/k/('projects.csv' if k!='learn' else 'wheels.csv'))}|{clean(r) for r in (E/'learn/repositories.txt').read_text().split()}|{'river','cachetools'}
    items=sorted({clean(n) for n in (D/'more.txt').read_text().split()}-skip)
    tasks=[(n,'','') for n in items]
    if '--locked' in sys.argv:tasks=[(r['project'],r['version'],r['hash']) for r in records(D/'extra.csv') if r['status']=='ok']
    with ThreadPoolExecutor(6) as t:db=list(t.map(fetch,tasks))
    with (L/'extra.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('project status version wheel hash url files bad classes methods setters'.split())
        w.writerows(x for x,y in db)
    print(len(items),len(db),sum(x[1]=='ok' for x,y in db))

