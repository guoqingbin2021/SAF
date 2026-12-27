"""Causal credit and hysteresis, no indication of application or workload."""
from itertools import islice
from pickle import dumps
class Budget:
    def __init__(self):
        self.credit=0.;self.age=0;self.scale=None;self.last=False;self.ratio=0.;self.gap=0
    def opening(self,table,valid,full,loss,limited):
        if loss:
            self.age=0;self.credit=0.;self.scale=None;self.last=False;self.gap=0
        if full:return True
        if limited or self.age<3:return False
        if valid==len(table):return True
        if valid*3<len(table) or self.credit<40000:return False
        # Sample settled records, never the future argument stream.
        if self.scale is None:
            z=tuple(islice(table.items(),12))
            self.scale=180+25*len(dumps(z,5))/max(1,len(z))
        return self.credit>1.5*(12000+self.scale*len(table))
    def observe(self,elapsed,keys,uploaded):
        # Discount accumulation. Cap outliers from scheduling. Common work gets no credit.
        self.age+=1
        marginal=min(elapsed*.23,keys*200+uploaded*500,150000)
        self.credit=.91*self.credit+marginal
    def reply(self,due,n,complete):
        self.gap+=1
        density=due/max(1,n)
        self.ratio=.5*density+.5*self.ratio
        if not complete or density<.55:
            self.last=False;return False
        if self.last and density>=.72:return True
        self.last=density>=.91 and self.ratio>.67 and self.gap>=2
        if self.last:self.gap=0
        return self.last
