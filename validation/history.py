"""Execute reviewed upstream method bodies on bounded fixtures. No package import."""
from pathlib import Path
import sys,os,subprocess,csv,random,ast,copy,json,hashlib
from types import SimpleNamespace as NS
D=Path(__file__).resolve().parent;E=D.parent
sys.path.insert(0,str(E/'delta'))
import evolve as ev
G=Path(os.environ.get('SAF_GIT',E.parent/'repos')).resolve()
# repository, revision, class, entry, additional definitions, manually supplied current fields
cases=[
('fastapi','0b9c56947','APIRouter','_mark_routes_changed','','_routes_version _routes_prefix'),
('fastapi','f6167071a','APIRouter','_mark_routes_changed','','_routes_version'),
('Pillow','5c61769a0','ImageFileDirectory_v2','__contains__','','_tags_v2 _tagdata _tag_offsets'),
('pluggy','09fabb162','PluginManager','list_plugin_distributions','','_name2plugin _name2dist'),
('werkzeug','6d03c6a3f','HeaderSet','__getitem__','','_order'),
('werkzeug','6d03c6a3f','HeaderSet','__str__','to_header','_order'),
('werkzeug','e27473b7f','ContentRange','__str__','to_header __bool__','_units _start _stop _length'),
('datasets','b0eb63043','IterableDataset','set_epoch','epoch','_epoch _starting_state_dict'),
('poetry','f323c5474','GenericEnv','is_venv','','_path _base'),
('scikit-learn','167762c0a','ScoringMonitor','teardown','','_channel _routing_cache')]
class Channel:
    def __init__(self):self.calls=0
    def disconnect(self):self.calls+=1
    def __eq__(self,x):return isinstance(x,Channel) and self.calls==x.calls
def fixture(i,seed):
    x=random.Random(seed).randrange(100000,999999)
    return [
    (dict(_routes_version=x,_routes_prefix=str(x)),()),
    (dict(_routes_version=x,_routes_prefix=str(x)),()),
    (dict(_tags_v2={1:2},_tagdata={2:3},_tag_offsets={x:5}),(x if seed%2 else 1,)),
    (dict(_name2plugin={'a':x},_name2dist={'a':x+3}),()),
    (dict(_order=[str(x),str(x+1)]),(seed%2,)),
    (dict(_order=[str(x),str(x+1)]),()),
    (dict(_units='bytes',_start=x,_stop=x+3,_length=x+10),()),
    (dict(_epoch=x,_starting_state_dict={'epoch':x}),(x+(seed%2),)),
    (dict(_path=x,_base=x+(seed%2)),()),
    (dict(_channel=Channel(),_routing_cache={x:x+1}),(None,NS(root_uuid=x)))
    ][i]
def get(pkg,prefix,cls,entry,extra):
    root=E/'delta/history'
    def read(n):
        with (root/n).open(encoding='utf8') as f:return list(csv.DictReader(f))
    row=next(x for x in read(pkg+'_events.csv') if x['rev'].startswith(prefix) and x['class']==cls and x['method']==entry)
    hist=next(x for x in read(pkg+'.csv') if x['rev']==row['rev'])
    defs=[];hashes=[]
    path=row['file']
    for step in ['parent','rev']:
        content=subprocess.check_output(['git','show',hist[step]+':'+path],cwd=G/pkg)
        hashes.append(hashlib.sha256(content).hexdigest())
        source=ev.parse(path,content)[0]
        defs.append({k:v for k,v in source.items() if k[1]==cls and k[2] in [entry]+extra.split()})
    return hist,path,defs,hashes
def execute():
    lines=[];manifest=[]
    for i,(pkg,prefix,cls,entry,extra,manual) in enumerate(cases):
        h,path,(before,after),dig=get(pkg,prefix,cls,entry,extra)
        key=path,cls,entry
        old=ev.cold(before)
        new=ev.cold(after)
        changed={k for k in set(before)|set(after) if before.get(k,(None,))[0]!=after.get(k,(None,))[0]}
        inc,_,_=ev.update('SAF',old,after,changed,{path})
        assert inc[2]==new[2]
        same=ast.dump(ast.Module(before[key][1].body,[]))==ast.dump(ast.Module(after[key][1].body,[]))
        manifest.append([i,pkg,h['repo'],h['parent'],h['rev'],path,cls,entry,*dig,int(same),old[2][key][0],new[2][key][0]])
        # Use the original bodies with deferred annotations, in an isolated fixture class.
        body=[v[1] for v in after.values()]
        module=ast.Module([ast.ClassDef(name=cls,bases=[],keywords=[],decorator_list=[],body=body,type_params=[])],[])
        import __future__
        env={'dump_header':lambda xs:', '.join(xs)}
        exec(compile(ast.fix_missing_locations(module),path,'exec',flags=__future__.annotations.compiler_flag),env)
        typ=env[cls]
        if i==8:typ.base=property(lambda o:o._base)
        def run(initial,args):
            obj=typ();vars(obj).update(copy.deepcopy(initial))
            result=getattr(obj,entry)(*args)
            return result,dict(vars(obj))
        for seed in range(8301,8321):
            state,args=fixture(i,seed)
            target=run(state,args)
            for label,des in [('Stale',old[2][key]),('Manual',('emit',manual.split())),('Fresh',new[2][key]),('Repair',inc[2][key]),('NoBinding',new[2][key])]:
                if des[0]!='emit':
                    assert run(state,args)==target
                    outcome='local'
                else:
                    mapping={} if label=='NoBinding' else {'epoch':'_epoch','base':'_base'}
                    required={mapping.get(k,k) for k in des[1]}
                    if not required<=state.keys():
                        assert run(state,args)==target
                        outcome='guard'
                    else:
                        try:
                            result,mut=run({k:v for k,v in state.items() if k in required},args)
                            merged=state.copy()
                            for k in required:
                                if k in mut:merged[k]=mut[k]
                                else:merged.pop(k,None)
                            outcome='ok' if (result,merged)==target else 'wrong'
                        except (AttributeError,KeyError):outcome='trap'
                lines.append([i,pkg,entry,seed,label,outcome])
    for file,header,items in [('changes','case repo slug parent rev file class method parent_sha new_sha same_body before after',manifest),
                              ('versions','case repo method seed arm outcome',lines)]:
        with (D/(file+'.csv')).open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow(header.split());w.writerows(items)
if __name__=='__main__':execute()
