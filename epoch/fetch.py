"""Retrieve pinned CPython 3.12 Windows distributions and the SMS archive."""
from pathlib import Path
from urllib.request import urlopen
import os,hashlib,json,zipfile
D=Path(__file__).resolve().parent
T=Path(os.environ.get('SAF_VENDOR',D.parent.parent/'vendor')).resolve()
def fetch(url,path,expected):
    raw=path.read_bytes() if path.exists() else urlopen(url,timeout=90).read()
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError(path.name)
    if not path.exists():path.write_bytes(raw)
def main():
    T.mkdir(exist_ok=True,parents=True)
    fetch('https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip',T/'sms.zip','1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3')
    for name,(file,h) in json.loads((D/'sources.json').read_text()).items():
        pkg,v=name.split('-')
        folder=T/name;folder.mkdir(exist_ok=True)
        path=folder/file
        url=None
        if not path.exists():
            meta=json.load(urlopen('https://pypi.org/pypi/'+pkg+'/'+v+'/json',timeout=30))
            url=next(x['url'] for x in meta['urls'] if x['filename']==file and x['digests']['sha256']==h)
        fetch(url,path,h)
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if not (folder/n).resolve().is_relative_to(folder):raise ValueError(n)
            if not (folder/pkg).exists():z.extractall(folder)
        print('verified',name)
if __name__=='__main__':main()
