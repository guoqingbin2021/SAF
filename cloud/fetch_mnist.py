"""Download the training images only for use with runner.py --mnist mnist.gz."""
from pathlib import Path
import urllib.request,struct,hashlib,io,gzip,zipfile,sys
URL='https://mindspore-website.obs.cn-north-4.myhuaweicloud.com/notebook/datasets/MNIST_Data.zip'
ALT='https://ossci-datasets.s3.amazonaws.com/mnist/train-images-idx3-ubyte.gz'
SHA='741c988805d008ac6e4c904b69001ba184c24b2c540a4ef403f4c71b676cf757'
def verify(b):
    assert len(b)==47040016 and struct.unpack('!IIII',b[:16])==(2051,60000,28,28)
    assert hashlib.sha256(b[16:]).hexdigest()==SHA
def fetch(url):
    with urllib.request.urlopen(url,timeout=50) as f:
        data=f.read(14_000_000)
    if url==URL:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            k,=[n for n in z.namelist() if n.endswith('/train-images-idx3-ubyte') and '__MACOSX' not in n]
            assert z.getinfo(k).file_size==47040016
            b=z.read(k)
    else:b=gzip.decompress(data)
    verify(b)
    return b
def main():
    assert __debug__
    path=Path('mnist.gz')
    if path.exists():
        verify(gzip.decompress(path.read_bytes()))
        print('Using verified MNIST',SHA);return
    for url in (URL,ALT):
        try:
            b=fetch(url)
        except Exception as e:
            print(url,type(e).__name__,str(e)[:120],flush=True)
            continue
        with path.open('xb') as f:f.write(gzip.compress(b,compresslevel=3,mtime=0))
        print('Checked 60000 images from',url,SHA,flush=True)
        return
    raise ValueError('No valid copy')
if __name__=='__main__':main()
