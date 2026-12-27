"""Independent mutations, outcomes before applying any result and boundaries of the value model."""
from pathlib import Path
import random,csv,sys,copy,collections
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'learn'))
import edits as e
class Model:
    def create(self):self.flag=1
    def drop(self):del self.flag
    def insert(self):
        x=self.flag;del self.flag;self.flag=x
    def order(self):self.flag={'b':2,'a':1}
    def nested(self):
        x=self.flag.pop('a');self.flag['a']=x
    def boolean(self):self.flag=True
    def number(self):self.flag=1.0
    def tuple_value(self):self.flag=(1,2)
    def signed(self):self.flag=-0.0
    def exceptional(self):
        self.flag=23
        raise KeyError('missing')
    def identity(self):return self.flag
def main(p):
    with open(p,'w',newline='') as f:
        w=csv.writer(f);w.writerow(['seed','case','exact','mutation','refusal'])
        for seed in range(14201,14221):
            k=random.Random(seed).randrange(1000,100000)
            for name,value in [('create',{}),('drop',{'flag':k}),('insert',{'flag':k,'z':2}),('order',{'flag':{'a':1,'b':2}}),('nested',{'flag':{'a':1,'b':2}}),('boolean',{'flag':1}),('number',{'flag':1}),('tuple_value',{'flag':[1,2]}),('signed',{'flag':0.})]:
                v=dict(pre=k,**value,tail=k+1)
                # Exact minimal example without any pre-existing field.
                if name=='create' and seed%2:v={}
                truth=e.local(Model,name,copy.deepcopy(v),())[0]
                assert truth==e.projected(Model,name,copy.deepcopy(v),(),['flag'])[0]
                assert truth!=e.compare_view(None,(),v)
                try:assert truth!=e.projected(Model,name,copy.deepcopy(v),(),[])[0]
                except AttributeError:pass
                w.writerow([seed,name,1,1,0])
            a=[k];cyc=[a];cyc.append(cyc)
            for name,v,args in [('shared',{'flag':a,'z':a},()),('escape',{'flag':a},(a,)),('cycle',{'flag':cyc},()),('opaque',{'flag':collections.OrderedDict()},())]:
                try:e.projected(Model,'identity',v,args,['flag'])
                except e.Refusal:pass
                else:raise AssertionError()
                w.writerow([seed,name,0,0,1])
            v={'flag':k}
            try:e.projected(Model,'exceptional',v,(),['flag'])
            except KeyError:assert v=={'flag':k}
            else:raise AssertionError()
            assert e.local(Model,'identity',{'flag':a},())[0]==e.projected(Model,'identity',{'flag':[k]},(),['flag'])[0]
            w.writerow([seed,'rollback',0,0,1])
if __name__=='__main__':main(sys.argv[1] if len(sys.argv)>1 else D/'mutations.csv')

