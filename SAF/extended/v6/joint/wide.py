"""Repeat the continuous timer on the established 320-call window length."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bench import *
from stream import rolling,compete
def session(seed):
    obj,events=t.make_session('optdigits',seed,320)
    _,_,edges,breaks=data('optdigits')
    changes=[]
    cursor=breaks[:-1].copy()
    for i,(source,_,args) in enumerate(events):
        edits=[]
        if i:
            pixels,target,g,lo,hi=events[i-1][2]
            pos=int(cursor[g])
            edits=[('templates',pos,pixels.astype(np.uint8)),('labels',pos,target)]
            cursor[g]=lo+(pos-lo+1)%(hi-lo)
        # Rotating reset in the benchmark application. No look-ahead.
        reset=events[i-2][2][2] if i and i%13==0 else None
        changes.append((source,edits,args,reset))
    return triage(obj),changes

def execute():
    t.pin(12)
    token=secrets.token_bytes(32);probes={}
    with threadpool_limits(limits=1),socket.socket() as listener:
        hot()
        listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(180)
        p=mp.Process(target=remote,args=(listener.getsockname()[1],token));p.start()
        try:
            s,_=listener.accept()
            with s,(HERE/'wide.csv').open('w',newline='') as stream:
                s.settimeout(180);s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert t.read_exact(s,len(token))==token
                writer=None
                assert t.psutil.Process(p.pid).cpu_affinity()==[14]
                for seed in range(5):
                    obj,events=session(seed);ref=golden(obj,events)
                    shares=[0,2]
                    random.Random(f'competitors-{seed}').shuffle(shares)
                    for count in shares:
                        with compete(count):
                            probes[str((seed,count))]=caps.calibrate(1.2)
                            for rep in range(3):
                                modes=['Local','Joint']
                                random.Random(f'stream-{seed}-{count}-{rep}').shuffle(modes)
                                for rank,m in enumerate(modes):
                                    row=rolling(s,seed,rep,rank,count,m,obj,events,ref)
                                    if writer is None:
                                        writer=csv.DictWriter(stream,fieldnames=row)
                                        writer.writeheader()
                                    writer.writerow(row)
                                stream.flush()
                    print(seed,flush=True)
                t.send_frame(s,None)
        finally:
            p.join(6)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0
    files=[HERE/'bench.py',HERE/'application.py',HERE/'stream.py',HERE/'wide.py',HERE/'wide.csv',
           HERE.parents[1]/'v5'/'heavy'/'corunner.py',Path(caps.__file__)]
    (HERE/'wide.json').write_text(json.dumps(dict(probes=probes,
          sha256={p.relative_to(HERE.parents[2]).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in files}),indent=2),encoding='utf8')
if __name__=='__main__':execute()

