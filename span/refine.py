"""Materialize a matched follow-up from the frozen client. No worker changes."""
from pathlib import Path
import hashlib,sys
def build(d):
    s=(d/'runner.py').read_text()
    s=s.replace('20201,20221','20301,20321').replace('Local Ready Hand Span Separate Flush Fresh','Local Ready Hand Span')
    s=s.replace('order=arms.copy()',"""order=arms+(['Pick','Expert'] if config else [])""")
    s=s.replace("manual_arm=arm=='Hand'","manual_arm=arm in ('Hand','Expert');selected=arm in ('Pick','Expert')")
    s=s.replace("('Span','Separate','Flush')","('Span','Separate','Flush','Pick')")
    s=s.replace("    src,entry=registry(app,j)","    src,entry=registry(app,j)")
    s=s.replace("    def lower(self,app,j,version):","    def lower(self,app,j,version,selected):")
    s=s.replace("        names=fields+['count'];self.table[version]=names",'''        names=fields+['count']
        if selected:
            # Recognize the entire tiny, pure read graph. No subscript in the
            # worker is replaced unless each access and caller is accounted for.
            dump=lambda t:ast.dump(ast.parse(textwrap.dedent(t)),include_attributes=False)
            require=lambda expr: (_ for _ in ()).throw(ValueError('unrecognized index')) if not expr else None
            require(set(src)=={'run','scale','base'})
            require(dump(src['run'])==dump('def run(self,x):return self.scale(x)+self.base()'))
            require(dump(src['base'])==dump('def base(self):return self.center[0]'))
            value=ast.parse(src['scale']).body[0].body[0].value
            target=value.value.attr
            require(dump(src['scale'])==dump('def scale(self,x):return self.'+target+'[x]'))
            require(target!='center' and target in fields)
            names=['center',target,'count']
        self.table[version]=names''')
    s=s.replace('lease.lower(app,j,version)','lease.lower(app,j,version,selected)')
    s=s.replace("            if changing:","            if changing:")
    s=s.replace('                    for k,a in valid.items():','                    for k,a in (() if schemas[old] is schemas[j] else valid.items()):')
    s=s.replace('parts=state;valid={k:set(names) for k in state}','parts=state')
    s=s.replace('                    for k,v in patch.items():valid[k].update(v)','                    assert schemas[0] is schemas[1]')
    s=s.replace("            changed+=sum(map(len,parts.values()))","""            if selected:
                col=names[1]
                # Overwrite the worker's read-only view as one patch. Every
                # demanded position is present, duplicates collapse by index.
                for k in touched:
                    row=parts.setdefault(k,{})
                    if 'center' in row:row['center']={0:state[k]['center'][0]}
                    row[col]={}
                for k,x in calls:
                    src=state[k][col]
                    if type(src)!=bytes or type(x)!=int or not 0<=x<len(src):raise ValueError('bad input')
                    parts[k][col][x]=src[x]
            changed+=sum(map(len,parts.values()))""")
    return s.encode()
if __name__=='__main__':
    source=build(Path(__file__).resolve().parent)
    Path(sys.argv[1]).write_bytes(source)
    print(hashlib.sha256(source).hexdigest())

