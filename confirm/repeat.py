"""Twenty disjoint UCI blocks per dataset on a persistent connection.
Each plan is reused across 16 measured cold-state sessions.
"""
import sys
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'SAF/extended/v3/setup'))
import compare as c
import measure as m
from joint import make_session
import csv,random,socket,multiprocessing as mp,secrets
def main():
    m.pin(28)
    m.PROTOCOLS=c.ROUTES
    m.make_session=make_session
    with socket.socket() as server:
        server.bind(('127.0.0.1',0));server.listen();server.settimeout(120)
        token=secrets.token_bytes(32)
        worker=mp.Process(target=m.worker,args=(server.getsockname()[1],token,30));worker.start()
        with server.accept()[0] as conn,(D/'repeat.csv').open('w',newline='') as f:
            conn.settimeout(120);conn.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
            assert m.read_exact(conn,len(token))==token
            w=csv.writer(f);w.writerow('dataset seed session mode calls ns setup_ns bytes ok'.split())
            order=[(d,s) for d in ['optdigits','bikeshare'] for s in range(2001,2021)]
            random.Random(411).shuffle(order)
            for ds,seed in order:
                c.REUSE.clear()
                for rep in range(16):
                    r=c.run(conn,ds,seed,80,rep)
                    assert r['first_layout']==(rep==0)
                    for name in c.ROUTES:
                        a=[z for z in r['rows'] if z['protocol']==name]
                        assert len(a)==80 and all(z['ok'] for z in a)
                        setup=r['compiler_ns'] if name=='Compiled' else r['checked_setup_ns'] if name=='Checked' else 0
                        w.writerow([ds,seed,rep+1,name,len(a),sum(z['ns'] for z in a),setup,sum(z['up_bytes']+z['down_bytes'] for z in a),1])
                f.flush();print(ds,seed,flush=True)
            m.send_frame(conn,None)
        worker.join(15)
        assert worker.exitcode==0
if __name__=='__main__':main()
