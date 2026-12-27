"""Compute schedule overlap on the exact staged inputs. Does not load credentials or contact hosts."""
import sys,hashlib,csv,statistics,itertools,json,os
from pathlib import Path
base=Path(sys.argv[1]).resolve()
expected=json.loads(Path(__file__).with_name('manifest.json').read_text())
for file,digest in expected.items():
    assert digest==hashlib.sha256((base/file).read_bytes()).hexdigest()
sys.path.insert(0,str(base))
import runner
seeds=range(17801,17821) if '--ready' in sys.argv[3:] else range(17701,17721)
with open(sys.argv[2],'w',newline='') as f:
    w=csv.writer(f)
    w.writerow('app n unique_sequences key_orders input_states unique_keys keys_per_seed median_jaccard median_arg_jaccard'.split())
    for app in runner.apps:
        plans=[runner.make(app,i)[1] for i in seeds]
        keys=[{key for batch in plan for key,v in batch} for plan in plans]
        args=[{str(v) for batch in plan for key,v in batch} for plan in plans]
        med=lambda p:statistics.median(len(a&b)/len(a|b) for a,b in itertools.combinations(p,2))
        w.writerow([app,len(plans),len(set(map(repr,plans))),len({tuple(k for b in z for k,_ in b) for z in plans}),len({runner.digest(runner.make(app,i)[0]) for i in seeds}),len(set.union(*keys)),statistics.median(map(len,keys)),med(keys),med(args)])
