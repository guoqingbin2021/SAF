import sys,csv
from pathlib import Path
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D/'before'),str(D.parent/'validation'),str(D.parent/'flow')]
import channel,stream,packed,keys2 as k
def main():
    with k.p.channel(k.p.serve,cores=(20,22)) as s,open(sys.argv[1] if len(sys.argv)>1 else D/'before.csv','w',newline='') as h:
        w=csv.writer(h);w.writerow(['engine','seed','hit','returns','observations','closing'])
        k.p.ops[0]=k.l.reject3
        for mode in ['stream','packed']:
            if mode=='packed':packed.enable()
            assert stream.operation(k.l.reject3)==stream.operation(k.l.add)
            for seed in range(9601,9621):
                t,_=k.build(seed,75,'zipf',50,2);base=k.p.ref('builtins.dict',t);cache=k.Binding()
                for hit in [0,1]:
                    try:k.run(s,t,base,None,cache)
                    except AssertionError as x:
                        cur=x.__traceback__.tb_next.tb_frame.f_locals
                        assert cur['ret']!=base[0] and cur['inter']==base[1] and cur['obj']==base[2]
                        w.writerow([mode,seed,hit,0,1,1])
                    else:raise AssertionError('archived fault did not reproduce')
    print('80 archived mismatches confirmed')
if __name__=='__main__':main()
