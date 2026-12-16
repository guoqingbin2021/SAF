"""Rebuild every transmitted payload from the direct UCI reference and audit all prefixes."""
import argparse
from collections import defaultdict
import hashlib
import csv
from pathlib import Path
import json
import label_width as w
from label_width import m, np, check


def verify(s):
    bits = s['bits']
    base, events = m.make_session(w.DIGITS,s['seed'],w.CALLS)
    base.labels = base.labels.astype('uint'+str(bits))
    layout = m.Layout(m.schema(base))
    label_pids = set(layout.ids_for({'labels'}))
    first = min(label_pids)
    check(len(label_pids)==s['label_pages'] and base.labels.nbytes==s['labels_B'],'layout')
    check((s['rejected']=='not a bare argument')==(bits>8),'invalid refusal')
    names = {w.REFERENCE,w.WHOLE,w.BUCKET} | ({w.CURRENT} if bits==8 else set())
    shadows = {name:{} for name in names}
    cumulative = {name:0 for name in names}
    rows = []
    for i,((src,edits,args),rec) in enumerate(zip(events,s['rows'],strict=True)):
        m.apply_edits(base,edits)
        _,_,slot,start,stop = args
        check(rec['call']==i and rec['source']==src and rec['bucket']==[start,stop],'source')
        check(set(rec['results'])==names,'missing selector')
        item = bits//8
        possible = {first+(j*item)//m.PAGE for j in range(start,stop)}
        seen = set(rec['read_pages'])
        check(len(seen&label_pids)==1,'bad observed label')
        for name,result in rec['results'].items():
            planned = set(result['planned'])
            expected = (possible if name==w.BUCKET else label_pids if name==w.WHOLE
                        else (seen&label_pids))
            check(seen<=planned and planned&label_pids==expected,'bad planned page')
            check(len(result['selection_ns'])==w.NREP and min(result['selection_ns'])>0,'timing')
            sent, total, labels = [], 0, 0
            for pid in result['planned']:
                field,j = layout.keys[pid]
                blob = getattr(base,field).tobytes()[j*m.PAGE:(j+1)*m.PAGE]
                if shadows[name].get(pid)!=blob:
                    sent.append(pid)
                    total += len(blob)
                    if pid in label_pids:
                        labels += len(blob)
                    shadows[name][pid] = blob
            check(sent==result['sent'] and total==result['payload_B'] and labels==result['label_B'],
                  'transmission mismatch')
            cumulative[name] += total
        got = list(base.query(*args))
        check(got==rec['expected'] and m.runtime.digest(base)==rec['state_digest'],'direct output')
        for name,result in rec['results'].items():
            check(result['returned']==got and result['receipt']==m.commit(base,args,i).hex(),'receipt')
            check(result['writes']==[['errors',slot],['seen',slot]],'write targets')
            for field,_ in result['writes']:
                shadows[name][layout.bases[field]]=getattr(base,field).tobytes()
            delta = cumulative[name]-cumulative[w.REFERENCE]
            check(delta>=0,'impossible prefix')
            rows.append(dict(bits=bits,seed=s['seed'],calls=i+1,route=name,
                             cumulative_B=cumulative[name],extra_B=delta))
    return rows


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',nargs='?',type=Path,default=Path('label_width.json'))
    cfg = parser.parse_args()
    data = json.loads(cfg.input.read_text(encoding='utf-8'))
    check(data['sha256']=={**m.hashes(),'label_width.py':
          hashlib.sha256(Path(w.__file__).read_bytes()).hexdigest()},'sources')
    check(data['summary']==list(w.table(data['sessions'])),'summary')
    check(sorted((s['bits'],s['seed']) for s in data['sessions'])==
        [(b,k) for b in w.BITS for k in w.SEEDS],'sampling')
    rows = [r for s in data['sessions'] for r in verify(s)]
    out = cfg.input.with_name(cfg.input.stem+'_prefix.csv')
    with out.open('w',encoding='utf-8',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print('Verified',len(rows),'method-call pairs')
    print('width route | prefixes with extra bytes | maximum transient extra bytes')
    for bits in w.BITS:
        for name in (w.BUCKET,w.WHOLE):
            marks=[r['extra_B'] for r in rows if r['route']==name and r['bits']==bits]
            print(bits,name,sum(v>0 for v in marks),max(marks))

