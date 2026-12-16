"""Read the official scikit-learn 20 Newsgroups train archive without extracting its files."""
import hashlib
from pathlib import Path
import tarfile
import urllib.request
import numpy as np
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.preprocessing import normalize

ROOT=Path(__file__).resolve().parent
NAME='20news-bydate.tar.gz'
URL='https://ndownloader.figshare.com/files/5975967'
CHECKSUM='8f1b2514ca22a5ade8fbb9cfa5727df95fa587f4c87b786e15c759fa66d95610'

def data():
    path=ROOT/NAME
    if not path.is_file():
        urllib.request.urlretrieve(URL, path)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=CHECKSUM:
        raise ValueError('Unexpected corpus hash')
    with tarfile.open(path,'r:gz') as archive:
        rows=[]
        for f in archive:
            if f.isfile() and f.name.startswith('20news-bydate-train/'):
                rows.append((f.name,archive.extractfile(f).read().decode('latin-1')))
    rows.sort()
    cat=[name.split('/')[1] for name,_ in rows]
    class_names,y=np.unique(cat,return_inverse=True)
    x=CountVectorizer(dtype=np.float64).fit_transform(t for _,t in rows).tocsr()
    # Canonicalize the sparse rows before splitting into batches.
    x.sort_indices()
    normalize(x,copy=False)
    assert len(class_names)==20 and x.shape==(11314,130107), (x.shape,len(class_names))
    return x, y.astype(np.int64,copy=False)
