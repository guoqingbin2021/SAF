"""Isolate a Gensim dependency conflict. Preserve the original denominator and failures."""
import sys,csv,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'.private12'))
import scipy
from scan import inspect_package
assert scipy.__version__=='1.12.0'
if __name__=='__main__':
    rows,summary=inspect_package('gensim')
    with (HERE/'gensim_scipy112.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (HERE/'gensim_scipy112.json').write_text(json.dumps(summary,indent=1),encoding='utf8')
