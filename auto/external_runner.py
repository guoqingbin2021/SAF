"""Collection fix for sdist tests outside site-packages. Preserve fully qualified test IDs."""
from pathlib import Path
import runpy,pytest,os,sys,json
orig=pytest.main
paths=json.loads(sys.argv[2])
root=Path(os.path.commonpath(paths))
if root.is_file():root=root.parent
def run(args,**kw):
    return orig(['--rootdir='+str(root) if a.startswith('--rootdir=') else a for a in args],**kw)
pytest.main=run
runpy.run_path(str(Path(__file__).with_name('observer.py')),run_name='__main__')

