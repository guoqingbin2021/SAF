"""The same implementation-independent protocol is shared by all policies.
The application supplies the class and an approved pure, in-bounds label expression.
Slot positions refer to arguments after self. Only the listed changes are defined."""
import bridge as b
from bridge import j,t
def auto(cls,o):
    analysis=t.Analyzer(cls.query)
    guard=t.DirectGuard(cls.query,analysis)
    if guard.fallback:raise ValueError('cannot guard')
    fields=analysis.write_fields
    lay=t.Layout(t.schema(o))
    p=t.PageSelector(o,guard,lay)
    if p.elided!=[('labels','start + nearest')]:raise ValueError('not a certified expression')
    return p,j.callback(cls.notify,fields),j.resets(cls.reset,fields)
def compact(o,template,lo,hi,pages,stores,cmp,observe,reset):
    # A small declarative manual policy. No repeated code for the wire protocol.
    def select(o,args,layout):
        a=getattr(o,template)
        p=layout.bases[template]
        start,stop,_=slice(args[lo],args[hi]).indices(len(a))
        reads=list(range(p+start*a.strides[0]//4096,p+(stop*a.strides[0]-1)//4096+1)) if start<stop else []
        reads.extend(layout.bases[f] for f in pages)
        return reads,[(f,args[2]) for f in stores]
    return select,(cmp,(0,1),tuple((f,2) for f in observe)),reset
def explicit(o):
    def select(o,args,layout):
        start,stop=args[3:5]
        p=layout.bases['templates']
        reads=list(range(p+start//64,p+(stop-1)//64+1))
        reads.extend([layout.bases['labels'],layout.bases['errors'],layout.bases['seen']])
        return reads,[('errors',args[2]),('seen',args[2])]
    return select,('NotEq',(0,1),(('errors',2),('seen',2))),('errors','seen')
# Each tuple is a separate compact maintenance patch from the same parent.
pair=('errors','seen')
def policy(version):
    return ('templates',4 if version=='flip' else 3,3 if version=='flip' else 4,
          ('labels',)+pair+(('extra',) if version in ('write','read') else ()),
          pair+(('extra',) if version=='write' else ()),
          {'equal':'Eq','less':'Lt','ge':'GtE'}.get(version,'NotEq'),
          {'swap':pair[::-1],'one':pair[:1]}.get(version,pair),
          {'reset1':pair[:1],'reset2':pair[1:]}.get(version,pair))
def declaration(version):
    return 'compact(o,'+','.join(map(repr,policy(version)))+')'
def automatic(cls,o):
    return auto(cls,o)

