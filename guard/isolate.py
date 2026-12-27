"""Run every simple writer against complete and projected fixture mappings."""
import sys,csv,ast,hashlib,random,importlib.metadata as meta,types,__future__
from pathlib import Path
from projects import rule,D
SELECT={'LocaleDataDict','Tag','SchemaBase','DomainWithDefaultDict','KernTable_format_0','TrackTableEntry','TrackData','MutableSortedMap'}
SKIP={'Index':'sequence','FDSelect':'sequence','table__c_v_t':'array','TTCollection':'sequence','ResourceReader':'external file','FakeFont':'test double','LazyProxy':'lazy property','ConverterState':'optional dependency'}
def main():
    data=list(csv.DictReader((D/'writers.csv').open(encoding='utf8')))
    rows=[];attempts=[]
    for r in data:
        if r['status']!='plain':continue
        p=meta.distribution(r['project']).locate_file(r['file'])
        raw=p.read_bytes()
        assert hashlib.sha256(raw).hexdigest()==r['sha']
        f=next(i for i in ast.walk(ast.parse(raw)) if type(i)==ast.FunctionDef and i.name==r['fn'] and i.lineno==int(r['line']))
        t=rule(f);assert t[0]=='plain'
        label=SKIP.get(r['cls'],'live' if r['cls'] in SELECT else 'unbound') if f.name=='__setitem__' else 'no paired item API in protocol'
        if t[1]=='__dict__':label='object namespace excluded'
        n=0
        if t[1]!='__dict__':
            # Exclude decorators/default effects. Only the frozen single-store body executes.
            f.args.defaults=[];f.args.kw_defaults=[];f.name='put'
            mod=ast.Module(body=[f],type_ignores=[])
            ns={};exec(compile(mod,r['file'],'exec',flags=__future__.annotations.compiler_flag),ns)
            for seed in range(11101,11121):
                rng=random.Random(seed)
                key='K'+str(rng.randrange(100,100000))
                value=rng.randrange(999999)
                args=(key,value) if t[2]==0 else (value,key)
                full=types.SimpleNamespace();small=types.SimpleNamespace()
                setattr(full,t[1],{'other':-1});setattr(small,t[1],{})
                a=ns['put'](full,*args);b=ns['put'](small,*args)
                origin=getattr(full,t[1]);result={'other':-1,**getattr(small,t[1])}
                assert origin==result and (a is full)==(b is small)
                n+=1
        rows.append([r['project'],r['file'],r['cls'],r['fn'],r['field'],label,n])
    with (D/'roles.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow('project path cls fn field status cases'.split());w.writerows(rows)
if __name__=='__main__':main()
