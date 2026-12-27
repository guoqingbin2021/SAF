"""Recover only the 24 reviewed changes from local upstream Git objects and verify all inputs."""
from pathlib import Path
import sys,os,csv,hashlib,json,subprocess
import miner,edits
D=Path(__file__).resolve().parent
pins=json.loads((D/'reviewed.json').read_text())
docs=[None]*(max(map(int,pins))+1)
with (D/'revisions.csv').open(encoding='utf8') as fp:
    for row in csv.DictReader(fp):
        i=int(row['id'])
        d={k:row[k] for k in ('project','rev','parent','path','cls','fn')}
        d.update(indirect=int(row['indirect']),sha=[],fields=[],sources=[])
        repo=Path(os.environ['SAF_GIT'])/row['project']
        for end,name in [('parent','old'),('rev','new')]:
            spec=row[end]+':'+row['path']
            def git(*args):return subprocess.check_output(['git',*args],cwd=repo)
            raw=git('show',spec)
            d[name]=git('rev-parse',spec).decode().strip()
            d['sha'].append(hashlib.sha256(raw).hexdigest())
            fields,src=miner.expand(miner.tree(raw)[d['cls']],d['fn'])
            d['fields'].append(fields);d['sources'].append(src)
        assert edits.signature(d)==pins[str(i)],i
        docs[i]=d
assert {str(i) for i,q in enumerate(docs) if q is not None}==set(pins)
Path(sys.argv[1]).write_text(json.dumps(docs),'utf8')
print('Reviewed upstream source identities checked:',len(pins))

