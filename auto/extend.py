"""Post-freeze object panels. The fixtures are the only per-class information."""
import recipe as r
from recipe import D
import importlib,sys,importlib.metadata as md
subjects=['bidict.bidict','munch.Munch','addict.Dict','dotmap.DotMap','box.Box','frozendict.frozendict','immutables.Map','cacheout.Cache','cachelib.SimpleCache','sortedcollections.OrderedSet','sortedcollections.ValueSortedDict']
def panel():
    from panel import workloads
    rows={'r'+str(i):bytes(a).hex() for i,a in enumerate(workloads.data('optdigits')[0])}
    for item in subjects:
        p,c=item.split('.')
        def make(p=p,c=c):
            cls=getattr(importlib.import_module(p),c)
            if c.endswith('Set'):return cls(list(rows))
            try:
                v=cls(dict(rows))
                if len(v)==len(rows):return v
            except Exception:pass
            v=cls()
            for k,x in rows.items():v[k]=x
            return v
        yield p,c,make,list(rows)
if __name__=='__main__':
    if sys.argv[1]=='version':
        from panel import panel
        assert [md.version(p) for p in ['cachetools','sortedcontainers','werkzeug']]==['5.5.2','2.3.0','3.1.3']
        r.evaluate(panel,'version')
    else:r.evaluate(panel,'held')

