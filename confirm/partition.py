"""Serial actor contract. Partition supplied by harness. No aliases between actors.
A transition touches just actors[key]. An observer sees that actor every period.
Opaque argument actions come from a legal pre-generated trace. No external effects.
"""
import inspect,textwrap,ast,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'SAF/extended/v3/live'))
from lower import normalize
class Batch:
    def change(self,key,action):
        return transition(self.actors[key],action)
    def observe(self,key,step):
        if (step+1)%8==0:
            return self.actors[key]
class Contract:
    def __init__(self,cls):
        def expression(f):
            return ast.parse(textwrap.dedent(inspect.getsource(f))).body[0].body
        body=expression(cls.change)
        if len(body)!=1 or not isinstance(body[0],ast.Return):raise ValueError()
        expr=body[0].value
        if not isinstance(expr,ast.Call) or ast.unparse(expr.func)!='transition' or expr.keywords or len(expr.args)!=2:raise ValueError()
        sub=expr.args[0]
        if not isinstance(sub,ast.Subscript) or ast.unparse(sub.value)!='self.actors' or ast.unparse(expr.args[1])!='action':raise ValueError()
        self.pos=list(inspect.signature(cls.change).parameters).index(ast.unparse(sub.slice))-1
        if self.pos!=0:raise ValueError()
        obs=expression(cls.observe)
        if len(obs)!=1 or not isinstance(obs[0],ast.If) or obs[0].orelse:raise ValueError()
        if len(obs[0].body)!=1 or ast.unparse(obs[0].body[0])!='return self.actors[key]':raise ValueError()
        test=obs[0].test
        if not isinstance(test,ast.Compare) or len(test.ops)!=1 or not isinstance(test.ops[0],ast.Eq) or ast.literal_eval(test.comparators[0])!=0:raise ValueError()
        mod=test.left
        if not isinstance(mod,ast.BinOp) or not isinstance(mod.op,ast.Mod) or ast.unparse(mod.left)!='step + 1':raise ValueError()
        self.period=ast.literal_eval(mod.right)
        if type(self.period) is not int or self.period<1:raise ValueError()
    def choose(self,args,n,i):
        return normalize(args[self.pos],n),(i+1)%self.period==0
def admit(method,registered):
    # A public method alone never supplies an actor isolation certificate.
    return method is registered
