"""Settled observations only. No workload, application name, seed or arm ranking."""
from itertools import islice
from time import perf_counter_ns
import pickle
class Scout:
    def __init__(self,paid=True):
        self.paid=paid;self.clear()
    def clear(self):
        self.spend=self.streak=self.scale=self.last=self.density=self.age=0
    def opening(self,table,n,full,loss,limited):
        if loss:self.clear()
        if full:return True
        if limited:return False
        if n==len(table):return True
        if not self.paid or self.age<4 or self.streak<2 or n*2<len(table):return False
        if not self.scale:
            sample=tuple(islice(table.items(),16));start=perf_counter_ns()
            size=len(pickle.dumps(sample,5))
            self.scale=(max(3000,perf_counter_ns()-start)*2+size*14)/len(sample)
        return self.spend>2*(20000+len(table)*self.scale)
    def observe(self,t,k,m):
        self.age+=1
        repeated=max(0,k-m)
        self.streak=self.streak+1 if repeated>=.8*k else 0
        self.spend=.78*self.spend+min(.19*t,180*repeated,90000)
    def reply(self,due,n,complete):
        if not complete or due*5<n*3:
            self.last=False;self.density*=.5;return False
        f=due/n;self.density=.6*self.density+.4*f
        self.last=f>=.84 if self.last else f>=.96 and self.density>=.69
        return self.last

