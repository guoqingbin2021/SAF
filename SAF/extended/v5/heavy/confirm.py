"""Independent sensitivity check after the CPU-sharing run.
Use five new permutations and a CPU budget instead of competitors. Run one
allocation per process; always spawn the server before applying the budget.
"""
from edge import *
import edge
NEW=[101,103,107,109,113]
def trial(units):
    assert units in [0,156,78]
    d=data();pin([0,1,2,3]);refs={};inputs={}
    for seed in NEW:
        for case in CASELIST:
            a,keys=trace(d,seed,case)
            refs[case,seed]=reference(a,keys,*CASES[case][-2:])
            inputs[case,seed]=(a,keys)
    resident.send_frame=schedule
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(240)
        token=secrets.token_bytes(32)
        p=mp.Process(target=server,args=(s.getsockname()[1],token));p.start()
        try:
            c,_=s.accept()
            with c:
                c.settimeout(240);c.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                assert read_exact(c,len(token))==token and receive_frame(c)[0]=='ready'
                pin([1]);set_num_threads(1)
                info={'units':caps.bind_cap(1,units),'seeds':NEW,'start':caps.calibrate(3),
                      'client':psutil.Process().cpu_affinity(),'worker':psutil.Process(p.pid).cpu_affinity()}
                assert info['worker']==[8,9,10,11]
                stem=HERE/f'check{units}'
                with stem.with_suffix('.csv').open('w',newline='') as f:
                    w=csv.writer(f)
                    w.writerow('case seed rep method order step row up down elapsed_ns setup_ns plan_ns result preview sharing gbps scheduled_ns actual_ns units final_digest'.split())
                    for rep in range(3):
                        seq=list(inputs)
                        random.Random(f'seed-order-{rep}').shuffle(seq)
                        for case,seed in seq:
                            a,keys=inputs[case,seed];ref=refs[case,seed]
                            arms=[('Local',0),('SAF',1)]
                            random.Random(f'proof-{seed}-{rep}-{case}').shuffle(arms)
                            for j,(m,g) in enumerate(arms):
                                rows=measure(c,a,keys,ref,case,seed,rep,1,m,g,j)
                                w.writerows([row+(units,ref[1]) for row in rows])
                            f.flush()
                        print(units,rep,flush=True)
                info['end']=caps.calibrate(3)
                stem.with_suffix('.json').write_text(json.dumps(info,indent=2),encoding='utf8')
                send_frame(c,None)
        finally:
            p.join(8)
            if p.is_alive():p.terminate();p.join()
        assert p.exitcode==0
if __name__=='__main__':trial(int(sys.argv[1]))
