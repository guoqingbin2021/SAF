"""Post hoc WAN sensitivity of the two cases that beat CPU4 by median.
Same client and worker logic. Add one blocking wait for each row-payload session step
using the known frame lengths. An optimistic model excludes header lengths and loss.
This is application-level waiting, not shaping or a physical network.
"""
from resident import *
import time,csv
import resident
import pandas as pd
ORIG=resident.send_frame
def paced_send(c,msg):
    if isinstance(msg,tuple) and len(msg)==7:
        shape,upload,k,n,due,backend,audit=msg
        goal=0 if rate==0 else rtt*1e-3+(len(upload)+len(due))*3211264*8/(rate*1e9)
        t=ns()
        if goal:time.sleep(goal)
        costs.append((goal*1e9,ns()-t))
    return ORIG(c,msg)
def main():
    global rate,rtt,costs
    pin([0,1,2,3]);d=data()
    resident.send_frame=paced_send
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(180)
        token=secrets.token_bytes(32)
        p=mp.Process(target=server,args=(s.getsockname()[1],token));p.start()
        try:
            warm()
            c,_=s.accept()
            with c, (H/'paced.csv').open('w',newline='') as f:
                c.settimeout(240);c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert read_exact(c,len(token))==token and receive_frame(c)[0]=='ready'
                w=csv.writer(f);w.writerow('case seed rep method order step row up down elapsed_ns setup_ns plan_ns result preview gbps rtt_ms scheduled_ns actual_ns'.split())
                for seed in SEEDS:
                    for case in ['reuse','deep']:
                        a,keys=trace(d,seed,case);ref=reference(a,keys,*CASES[case][-2:])
                        for rep in range(3):
                            items=[(r,delay,m) for r,delay in [(0,0),(10,0.2),(1,1)] for m in ['DirtyDueKeep','SAF','Hand','Jit4']]
                            random.Random(f'wan-{seed}-{case}-{rep}').shuffle(items)
                            for i,(rate,rtt,method) in enumerate(items):
                                costs=[]
                                out=run(c,a,keys,ref,case,seed,rep,method,i,False)
                                if method=='Jit4':costs=[(0,0)]*16
                                assert len(costs)==16
                                for row,timing in zip(out,costs):w.writerow(row+(rate,rtt)+timing)
                        f.flush()
                        print(seed,case,flush=True)
                send_frame(c,None)
        finally:
            p.join(5)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0
if __name__=='__main__':main()