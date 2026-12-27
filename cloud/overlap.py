"""Recreate the timed input digests and quantify sample reuse on CPython 3.10-3.12."""
import sys,json,csv,hashlib,gzip
from pathlib import Path
import numpy as np
d=Path(__file__).resolve().parent
sys.path.insert(0,str(d/'runtime'))
import protocol as p, fusion as lib,runner
runner.np=np
raw=np.frombuffer(gzip.decompress(Path(sys.argv[1]).read_bytes())[16:],dtype=np.uint8).reshape(60000,28,28)
assert hashlib.sha256(raw).hexdigest()=='741c988805d008ac6e4c904b69001ba184c24b2c540a4ef403f4c71b676cf757'
inputs=[[v] for v in json.loads((d/'runtime/inputs.json').read_text())]
for regime,first in [('repeat',7101),('mixed',7201),('images',7301)]:
    sets=[]; traces={}
    for seed in range(first,first+20):
        picture=regime=='images'
        if picture:
            a=np.random.default_rng(seed).permutation(60000)[:1024].reshape(16,64)
            work=runner.trace(raw,seed)
            sets.append(set(a[work[1]].ravel()))
            traces[seed]=hashlib.sha256(work[0]).hexdigest()
        else:
            work=p.instance(lib.task(inputs,seed)[0],seed,regime)
            sets.append(set(k for k,delta in work[1]))
            traces[seed]=hashlib.sha256(json.dumps(work[1:],default=sorted).encode()).hexdigest()
    print(regime,len(set.union(*sets)),'distinct /',sum(map(len,sets)),'seed-item pairs')
    for site in ('near','far'):
        path=d/'results'/(site+('-images' if picture else '-maps'))/'sessions.csv'
        table={int(r['seed']):r['trace'] for r in csv.DictReader(path.open()) if r['regime']==regime}
        assert traces==table,(site,regime)
print('Rebuilt both routes from the same 60 seeded inputs.')

