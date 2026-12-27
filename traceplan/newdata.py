"""UCI Sentiment Labelled Sentences, ID 331. Fetch once into the vendor directory."""
from pathlib import Path
import os,sys,zipfile,hashlib
URL='https://archive.ics.uci.edu/static/public/331/sentiment+labelled+sentences.zip'
H='afc26626d710899948693e1a61405dce197f57ffa719fa1130d346b4cc095343'
def stream(path,bow):
    assert hashlib.sha256(path.read_bytes()).hexdigest()==H
    records=[]
    with zipfile.ZipFile(path) as z:
        for file in ('amazon_cells','imdb','yelp'):
            for ln in z.read('sentiment labelled sentences/'+file+'_labelled.txt').decode('utf8').splitlines():
                if '\t' not in ln:continue
                s,y=ln.rsplit('\t',1);x=bow.transform_one(s)
                if x:records.append((x,y=='1'))
    return records
if __name__=='__main__':
    from urllib.request import urlopen
    raw=urlopen(URL,timeout=60).read()
    assert hashlib.sha256(raw).hexdigest()==H
    Path(sys.argv[1]).write_bytes(raw)


