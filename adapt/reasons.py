"""Review dispositions for the fixed second screen. Includes one different return form."""
import csv
from pathlib import Path
D=Path(__file__).resolve().parent
omit=dict(NotificationCollection='sequence',LazyDictionary='lazy property',Result='external result directory',ArrayWrapper='array',Index='disk persistence',CardData='receiver dictionary itself',Catalog='reloadable catalog',Namespace='no matched getter',Proxy='wrapped receiver',Spines='source arm rejected getter with exception handler',ElementWrapper='element storage',DerSequence='sequence',NodeKeywords='slotted storage',Stash='identity keys',dirpath='Windows GUI adapter',Lines='returns self and uses sequence',_AttributeCollector='no matched getter',Properties='slotted storage',Data='graph storage',TemporalData='graph storage',ObjectProxy='wrapped receiver',MemoryCachedArray='array')
with (D/'writers.csv').open(encoding='utf8') as f,(D/'roles.csv').open('w',newline='',encoding='utf8') as dest:
    w=csv.writer(dest);w.writerow('project file cls field role'.split())
    for r in csv.DictReader(f):
        if r['status']=='plain' and r['fn']=='__setitem__':
            w.writerow([r[k] for k in ('project','file','cls','field')]+[omit.get(r['cls'],'adapted')])
