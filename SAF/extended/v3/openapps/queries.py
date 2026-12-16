"""Unchanged library methods with real objects and seeded query streams."""
from __future__ import annotations
import csv, hashlib, io, zipfile, re, functools, inspect, warnings, sys, ast
import numpy as np
from scan import HERE, SAF, PACKAGES, survey
from footprint import Analyzer
sys.path.insert(0,str(HERE/".compat"))
REAL=SAF/'extended/realworld'
ARCHIVES={'digits':REAL/'workloads/data/optdigits.zip','bike':REAL/'workloads/data/bikeshare.zip','retail':REAL/'retail/data/online-retail.zip'}
SEEDS=(11,23,37,53,71)
N=32

@functools.lru_cache(maxsize=1)
def data():
    import openpyxl
    with zipfile.ZipFile(ARCHIVES['digits']) as z:
        X=np.ascontiguousarray(np.loadtxt(io.BytesIO(z.read('optdigits.tra')),delimiter=',')[:,:64])
    with zipfile.ZipFile(ARCHIVES['retail']) as z:
        book=openpyxl.load_workbook(io.BytesIO(z.read('Online Retail.xlsx')),read_only=True,data_only=True)
        docs=[str(r[0]) for r in book.active.iter_rows(min_row=2,max_row=5001,min_col=3,max_col=3,values_only=True) if r[0]]
        book.close()
        words=re.findall('[a-z]+',' '.join(docs).lower())
    with zipfile.ZipFile(ARCHIVES['bike']) as z:
        rows=list(csv.DictReader(io.StringIO(z.read('hour.csv').decode())))
        bike=np.array([[float(r[k]) for k in ('temp','hum','windspeed','cnt')] for r in rows])
    return X,docs,words,bike

def streams(seed):
    from sklearn.cluster import SpectralCoclustering
    from sklearn.preprocessing import StandardScaler
    from nltk.collocations import BigramCollocationFinder, TrigramCollocationFinder
    from nltk.metrics.association import BigramAssocMeasures, TrigramAssocMeasures
    from networkx import les_miserables_graph
    from astropy.io.votable.ucd import UCDWords
    from dask.highlevelgraph import MaterializedLayer
    from xarray.core.nputils import NumpyVIndexAdapter
    import pandas as pd
    from pandas.core.internals.array_manager import ArrayManager
    from matplotlib.ticker import FixedFormatter
    from scipy.cluster.hierarchy import DisjointSet
    from scipy.interpolate import interp1d
    from skimage.transform import SimilarityTransform
    from statsmodels.regression.linear_model import OLS
    rng=np.random.default_rng(seed)
    def indices(n):
        return list(map(int,rng.integers(0,n,N)))
    def single(seq):
        return [(seq[i],) for i in indices(len(seq))]
    X,docs,words,bike=data()
    c=SpectralCoclustering(n_clusters=8,random_state=seed).fit(X+0.01)
    yield c,'get_indices',single(range(8)),'digits'
    for Finder,Measures in [(BigramCollocationFinder,BigramAssocMeasures),(TrigramCollocationFinder,TrigramAssocMeasures)]:
        o=Finder.from_words(words)
        grams=list(o.ngram_fd)
        yield o,'score_ngram',[(Measures.pmi,*grams[i]) for i in indices(len(grams))],'retail'
    g=les_miserables_graph()
    edges=list(g.edges)
    yield g,'get_edge_data',[edges[i] for i in indices(len(edges))],'LesMiserables'
    u=UCDWords()
    yield u,'get_description',single(list(u._descriptions)),'UCD'
    yield u,'normalize_capitalization',single(list(u._descriptions)),'UCD'
    yield MaterializedLayer({i:X[i:i+32] for i in range(0,len(X),32)}),'__getitem__',single(range(0,len(X),32)),'digits'
    yield NumpyVIndexAdapter(X),'__getitem__',[((rng.integers(0,len(X),16),rng.integers(0,64,16)),) for i in range(N)],'digits'
    mgr=ArrayManager([np.ascontiguousarray(col) for col in X.T],[pd.RangeIndex(len(X)),pd.RangeIndex(X.shape[1])])
    yield mgr,'iget_values',single(range(64)),'digits'
    yield FixedFormatter(np.array(docs)),'__call__',[(float(i),i) for i in indices(len(docs))],'retail'
    d=DisjointSet(range(len(X)))
    for j in range(len(X)):
        if j%5:d.merge(j-j%5,j)
    yield d,'subset',single(range(len(X))),'digits-rows'
    yield interp1d(np.arange(len(bike)),bike[:,3]),'__call__',[(i+.5,) for i in indices(len(bike)-1)],'bike'
    yield SimilarityTransform(scale=2.,rotation=0.2,translation=(1.,1.)),'__call__',[(bike[i:i+16,:2],) for i in indices(len(bike)-16)],'bike'
    yield StandardScaler().fit(X),'transform',[(X[i:i+8],) for i in indices(len(X)-8)],'digits'
    model=OLS(bike[:,3],bike[:,:3])
    yield model,'predict',[(np.linalg.lstsq(bike[i:i+1024,:3],bike[i:i+1024,3],rcond=None)[0],) for i in indices(len(bike)-1024)],'bike'

def analyze(o,name):
    func=inspect.unwrap(getattr(type(o),name))
    plan=Analyzer(func)
    plan.signature=inspect.signature(func)
    plan.root_read=survey.has_root_read(plan.plan_src)
    plan.while_loop=any(isinstance(i,ast.While) for i in ast.walk(plan.fdef))
    return plan

def records(plan,o,args):
    bound=plan.signature.bind(o,*args)
    bound.apply_defaults()
    return plan.plan(o,tuple(bound.arguments.values())[1:])

if __name__=='__main__':
    import pickle,traceback
    for o,name,qs,src in streams(SEEDS[0]):
        try:
            a=analyze(o,name)
            args=qs[0]
            y=getattr(o,name)(*args)
            print(type(o).__name__,name,a.read_fields,a.write_fields,len(pickle.dumps(o,5)),type(y),a.while_loop,str(records(a,o,args))[:270])
        except Exception:
            traceback.print_exc()


