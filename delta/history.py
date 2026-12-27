from collect import D,git,directory
from evolve import *
import csv,random,re,io,json,warnings,concurrent.futures as cf,gc,os
DIR=D/'history'
modes=['Full','File','Method','Dependency','SAF']
def keep(p,base):
    return p.startswith(base+'/') and p.endswith('.py') and not set(p.split('/'))&{'test','tests','testing','examples','example','vendor','_vendor','vendored','benchmarks'} and not p.split('/')[-1].startswith('test_')
def source(repo,base,head):
    p=directory(repo)
    raw=git(p,'log','-201','--first-parent','--no-renames','--no-abbrev','--raw','--diff-merges=first-parent','--format=COMMIT %H',head).decode('utf8','replace')
    items=[]
    for l in raw.splitlines():
        if l.startswith('COMMIT '):items.append((l[7:],{}))
        if l.startswith(':') and '\t' in l:
            meta,path=l.split('\t',1)
            if keep(path,base):items[-1][1][path]=meta.split()[3]
    diff=[(items[i+1][0],h,v) for i,(h,v) in enumerate(items[:-1]) if v][:60][::-1]
    if not diff:raise ValueError(repo)
    tree={}
    for l in git(p,'ls-tree','-r',diff[0][0],'--',base).decode('utf8','replace').splitlines():
        if '\t' in l:
            meta,path=l.split('\t',1)
            if keep(path,base):tree[path]=meta.split()[-1]
    ids=sorted(set(tree.values())|{h for _,_,v in diff for h in v.values() if h!='0'*40})
    import subprocess as sp
    r=sp.run(['git','cat-file','--batch'],input=('\n'.join(ids)+'\n').encode(),cwd=p,capture_output=True,check=True)
    f=io.BytesIO(r.stdout);src={}
    for h in ids:
        header=f.readline().split();assert header[0].decode()==h and header[1]==b'blob'
        src[h]=f.read(int(header[2]));assert f.read(1)==b'\n'
    return len(items)-1,tree,diff,src
def run(meta):
    repo,base,part,head=meta
    warnings.filterwarnings('ignore',category=SyntaxWarning)
    edges0,tree,changes,raw=source(repo,base,head)
    defs={};byfile={}
    def ingest(batch):
        changed=set();bad=amb=0
        for path,h in batch.items():
            frag,err,conflict=parse(path,raw[h]) if h!='0'*40 else ({},0,0)
            bad+=err;amb+=conflict
            prior=byfile.get(path,set())
            for k in prior|set(frag):
                if k not in defs or k not in frag or defs[k][0]!=frag[k][0]:changed.add(k)
            for k in prior-set(frag):del defs[k]
            defs.update(frag);byfile[path]=set(frag)
        return changed,bad,amb
    t=ns();_,initial_bad,initial_amb=ingest(tree);parse0=ns()-t
    t=ns();before=cold(defs);init=ns()-t
    mem=storage(before);allkeys=set(defs);allversions={(k,v[0]) for k,v in defs.items()}
    startcount=len(defs);out=[];events=[];initial=changes[0][0];src0=len(tree)
    # Each incremental arm starts from the same clean preceding snapshot.
    for seq,(parent,rev,paths) in enumerate(changes):
        t=ns();changed,bad,amb=ingest(paths);parse_ns=ns()-t
        allkeys.update(defs);allversions.update((k,defs[k][0]) for k in changed if k in defs)
        order=modes[:];random.Random(rev).shuffle(order)
        record=dict(repo=repo,part=part,seq=seq,rev=rev,parent=parent,files=len(paths),bad=bad,ambiguous=amb,methods=len(defs),changed=len(changed),parse_ns=parse_ns,order='|'.join(order))
        samples={};gc.collect(0)
        for m in order:
            gc.disable()
            t=ns();after,compiled,linked=update(m,before,defs,changed,set(paths));elapsed=ns()-t
            gc.enable()
            record.update({m+'_ns':elapsed,m+'_build':compiled,m+'_link':linked});samples[m]=after
        ref=samples['Full']
        prev=before[2];now=ref[2]
        changed_sig={k for k in prev.keys()|now.keys() if prev.get(k)!=now.get(k)}
        record.update(emit=sum(v[0]=='emit' for v in now.values()),keyed=sum(v[0]=='emit' and bool(v[3]) for v in now.values()),edits=len(changed_sig),outside=len(changed_sig-changed),dropped=len(prev.keys()-now.keys()),added=len(now.keys()-prev.keys()))
        for k in sorted(changed_sig):
            a=prev.get(k,('absent',));b=now.get(k,('absent',))
            events.append([rev,*k,int(k in changed),a[0],b[0],int(a[0]==b[0]=='emit' and a[1]!=b[1]),int(a[0]==b[0]=='emit' and a[2]!=b[2]),int(a[0]==b[0]=='emit' and a[3]!=b[3]),tag(str(a)),tag(str(b))])
        for m,s in samples.items():
            wrong={k for k in now if s[2].get(k)!=now[k]}|set(s[2]).difference(now)
            record[m+'_diff']=len(wrong)
            record[m+'_stale']=sum(s[2].get(k,('absent',))[0]=='emit' for k in wrong)
            if m!='Method':assert s==ref,(repo,seq,m,list(wrong)[:2])
        out.append(record)
        before=ref
    name=repo.split('/')[-1]
    with (DIR/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
    with (DIR/(name+'_events.csv')).open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow('rev file class method directly_changed before after field_change write_change key_change old_id new_id'.split());w.writerows(events)
    stats=dict(repo=repo,part=part,head=head,initial=initial,inspected=edges0,transitions=len(changes),files0=src0,methods0=startcount,unique=len(allkeys),versions=len(allversions),initial_parse_errors=initial_bad,ambiguous0=initial_amb,index_ns=parse0,initial_ns=init,initial_cache_B=mem,end_cache_B=storage(before))
    (DIR/(name+'.json')).write_text(json.dumps(stats,indent=1))
    print(repo,stats['transitions'],len(allkeys),sum(r['Method_diff'] for r in out),flush=True)
if __name__=='__main__':
    DIR.mkdir(exist_ok=True)
    jobs=[tuple(r) for r in list(csv.reader((D/'heads.csv').open()))[1:] if r[2] in sys.argv[1:] or r[0] in sys.argv[1:]]
    assert jobs
    with cf.ProcessPoolExecutor(int(os.environ.get('SAF_WORKERS','6'))) as pool:list(pool.map(run,jobs))

