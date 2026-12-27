"""Responsive alternative fixed after observing the first constructed streams."""
class Meter:
    def __init__(self,paid=True):
        self.paid=paid;self.clear()
    def clear(self):
        self.credit=self.streak=self.last=self.density=self.age=0
    def opening(self,table,n,full,loss,limited):
        if loss:self.clear()
        if full:return True
        if limited:return False
        if n==len(table):return True
        if not self.paid or self.age<3 or self.streak<2 or n*3<len(table):return False
        return self.credit > 1.25*(35000+len(table)*1350)
    def observe(self,t,k,m):
        self.age+=1
        self.streak=self.streak+1 if m*16<=k else 0
        self.credit=.94*self.credit+min(.32*t,65*(k-m),55000)
    def reply(self,due,n,complete):
        if not complete:return False
        f=due/n
        self.density=.6*self.density+.4*f
        self.last=f>=.84 if self.last else f>=.96 and self.density>=.69
        return self.last

