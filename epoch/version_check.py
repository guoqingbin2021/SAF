"""Exercise actual releases with two dependency environments. No timers here."""
import sys,subprocess,os,json,shutil,csv
from pathlib import Path
from releases import VERSIONS
D=Path(__file__).resolve().parent
def main():
    assert __debug__
    if len(sys.argv)<2:raise SystemExit('python epoch/version_check.py path/to/modern/python.exe [new_folder]')
    py=Path(sys.argv[1]).resolve()
    place=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else (D.parent/'versions-rerun')
    source=D.parent
    root=place/'epoch';out=root/'releases';out.mkdir(parents=True,exist_ok=False)
    (place/'flow').mkdir(exist_ok=True)
    for p in ('releases.py','upstream.py','live.py','observation.py'):shutil.copyfile(D/p,root/p)
    shutil.copyfile(source/'flow/channel.py',place/'flow/channel.py')
    text=(D/'live.py').read_text('utf8').replace("V=[('0.20.1','5.3.3'),('0.21.2','6.2.1')]","V=[tuple(os.environ['SAF_RELEASE'].split(','))]*2")
    (root/'release_live.py').write_text(text,encoding='utf8')
    env=dict(os.environ,SAF_VENDOR=os.environ.get('SAF_VENDOR',str(source.parent/'vendor')),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    report=[]
    for i,(a,b) in enumerate(VERSIONS):
        child=env.copy()
        if i>=2:
            child.pop('PYTHONPATH',None)
            child['PYTHONNOUSERSITE']='1'
        child.update(SAF_RELEASE=a+','+b,SAF_STAGE=str(min(i,1)))
        python=str(py) if i>=2 else sys.executable
        info=subprocess.check_output([python,'-c','import numpy,pandas,scipy,psutil;print(numpy.__version__,pandas.__version__,scipy.__version__,psutil.__version__)'],env=child,text=True).strip()
        subprocess.run([python,'-B',str(root/'releases.py'),str(i)],check=True,env=child)
        n='cases%d.csv'%i
        ref=D/'releases'/n
        agree=(out/n).read_bytes()==ref.read_bytes() if ref.exists() else None
        report.append([i,a,b if i<5 else '',info,len((out/n).read_text().splitlines())-1,agree])
        print(report[-1],flush=True)
    with (place/'check.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow(['step','river','cachetools','numpy_pandas_scipy_psutil','rows','identical_to_archive']);w.writerows(report)
    assert all(v[-1] is not False for v in report)
if __name__=='__main__':main()
