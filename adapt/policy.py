"""A batch barrier is the only point at which the representation can change."""
class Controller:
    def __init__(self):
        self.cost=0.;self.fan=0.;self.rate=.25;self.ns_byte=10.
    def choose(self,total,valid,full,opening,first,limited,loss,static=False):
        if full:return True
        if limited:return False
        # If every entry is present, use the implicit validity representation for free.
        if valid==total:return True
        if static:return total<=128
        # Estimate one batch from the visible first call and recent calls.
        fan=max(first,self.fan)
        reuse=min(1.,valid/max(total,1))
        horizon=2 if loss else 16
        sparse=horizon*16*fan*(160+min(180,self.cost)*(1-reuse))*(1+self.rate)
        # A full promotion must reload the entire field even if partly warm.
        dense=total*max(120,min(80,self.ns_byte)*24)+3000
        return dense<sparse
    def learn(self,keys,checks,reads,transit,volume):
        self.cost=.5*self.cost+.5*checks/max(1,keys)
        self.fan=.5*self.fan+.5*keys/16
        self.rate=.5*self.rate+.5*reads/16
        self.ns_byte=.75*self.ns_byte+.25*min(80,transit/max(volume,1))

