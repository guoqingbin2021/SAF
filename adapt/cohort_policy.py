"""A conservative cost gate. Count actual sampled record bytes, amortize one opening."""
import pickle,itertools
from policy import Controller
class Gate(Controller):
    def choose_table(self,table,valid,full,opening,first,limited,loss):
        if full:return True
        if limited:return False
        if valid==len(table):return True
        if not opening and valid<.85*len(table):return False
        sample=tuple(itertools.islice(table.items(),8))
        unit=len(pickle.dumps(sample,5))/max(1,len(sample))
        # Guard the first estimate against unusually long requests. A scalar record
        # is cheap to restore. Rich records pay separately for object reconstruction.
        weight=6 if all(type(v) is int for k,v in sample) else 60
        field=3300+len(table)*unit*max(weight,min(30,self.ns_byte))
        fan=min(16,max(first,self.fan))
        horizon=3 if loss else 24
        inspect=horizon*16*(1650+fan*(80+.15*min(self.cost,400)))*(1+self.rate)
        return field<inspect

