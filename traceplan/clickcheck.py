from pathlib import Path
import sys,csv,subprocess,os
D=Path(__file__).resolve().parent
root=Path(sys.argv[1]).resolve()
results=[]
for x in csv.DictReader((D/'suites.csv').open()):
    if x['project']!='click' or x['code']!='1':continue
    import json
    h=next(r for r in json.loads((D/'selected.json').read_text()).values() if r['rev']==x['rev'])[['parent','rev'][int(x['version'])]]
    folder=root/('click_'+h[:12])
    env=dict(os.environ,PYTHONHASHSEED='21',PYTHONUTF8='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONPATH=os.pathsep.join([str(folder/'src'),str(folder)]))
    z=subprocess.run([sys.executable,'-B','-m','pytest','-q','--disable-warnings','--tb=short','-p','no:cacheprovider','tests/test_options.py::test_flag_value_and_default[opt_params49-args49-False]'],cwd=folder,capture_output=True,env=env,timeout=120)
    msg=z.stdout.decode('utf8',errors='replace');results.append([x['rev'],h,z.returncode,int("AssertionError: assert 'True' == 'False'" in msg)])
    print(results[-1])
with (Path(sys.argv[2]) if len(sys.argv)>2 else D/'clickcheck.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow('transition endpoint code same_error'.split());w.writerows(results)

