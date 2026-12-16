"""Measure UCI Digits page-selection sensitivity to label width, without transport."""
import argparse
from collections import Counter
import copy
import csv
import hashlib
import inspect
import json
from pathlib import Path
import random
from statistics import fmean, median
from types import SimpleNamespace
import measure as m
import numpy as np

DIGITS = 'optdigits'
BITS = [8,16,32,64]
SEEDS = list(m.SEEDS)
CALLS = 96
NREP = 3
REFERENCE, CURRENT, WHOLE, BUCKET = 'OrderedPlan','PageSelector','AllLabels','BucketLabels'
PLAN = 'e68c7bb98cca928eb9527fe2419eaa6cc6a1de6765818abe4488bac3c4e6ce49'
METHOD = '64b996b8afaf4eced82606fc27911dc48e78c050af6b6508b0cbfd538a07879b'


def check(test, message):
    if not test:
        raise AssertionError(message)


class LabelBound(m.PageSelector):
    """A manually justified substitution for exactly the UCI DigitSearch kernel."""
    def __init__(self, obj, guard, layout, whole):
        src = guard.analyzer.plan_src
        check(hashlib.sha256(src.encode()).hexdigest()==PLAN, 'unexpected recorder')
        check(hashlib.sha256(inspect.getsource(type(obj).query).encode()).hexdigest()==METHOD,
              'unexpected kernel')
        check(not guard.fallback and len(obj.labels)==len(obj.templates)
              and obj.templates.ndim==2 and obj.labels.ndim==1, 'invalid shape')
        # The nonempty slice has stop-start rows. Its distance vector contains
        # exactly one entry per row, so argmin must lie in [0,stop-start).
        src = src.replace('start + nearest','slice(start, stop, None)')
        rewritten = SimpleNamespace(analyzer=SimpleNamespace(plan_src=src),fallback=False)
        super().__init__(obj,rewritten,layout)
        self.limit = len(obj.labels)
        if whole:
            head = layout.bases['labels']
            modified = []
            for op in self.ops:
                if op[1] == head:
                    modified.extend(('page',head+i,0,0,0,0)
                                    for i in range((obj.labels.nbytes+m.PAGE-1)//m.PAGE))
                else:
                    modified.append(op)
            self.ops = modified

    def __call__(self, obj, args, layout):
        _,_,_,lo,hi = args
        check(0<=lo<hi<=self.limit, 'empty/out-of-bounds bucket')
        return super().__call__(obj,args,layout)


class Replica:
    """Unbounded mirror with an independent sender and poisoned remote receiver."""
    def __init__(self, obj, layout, selector):
        self.host = copy.deepcopy(obj)
        self.worker = m.skeleton(DIGITS,layout.shape)
        self.host_pages = m.bind(self.host,layout)
        self.worker_pages = m.bind(self.worker,layout)
        self.prev = {}
        self.selector = selector
        self.layout = layout
        self.label_ids = set(layout.ids_for({'labels'}))

    def exchange(self, args, i, pages, writes, expected, digest):
        sent, payload, label_bytes = [], 0, 0
        for p in pages:
            data = self.host_pages[p].tobytes()
            if self.prev.get(p) != data:
                self.worker_pages[p][:] = data
                self.prev[p] = data
                sent.append(p)
                payload += len(data)
                if p in self.label_ids:
                    label_bytes += len(data)
        got = self.worker.query(*args)
        check(got==expected,'bad return')
        check(writes == [('errors',args[2]),('seen',args[2])],'bad inferred writes')
        for f,k in writes:
            host = getattr(self.host,f)
            host[k] = getattr(self.worker,f)[k]
            p = self.layout.bases[f] + k*host.itemsize//m.PAGE
            self.prev[p] = self.host_pages[p].tobytes()
        check(m.commit(self.host,args,i)==m.commit(self.worker,args,i),'bad receipt')
        check(m.runtime.digest(self.host)==digest,'state mismatch')
        return dict(sent=sent,payload_B=payload,label_B=label_bytes,returned=got,
                    writes=writes,receipt=m.commit(self.host,args,i).hex())


def run(seed,bits):
    obj,events = m.make_session(DIGITS,seed,CALLS)
    nominal = copy.deepcopy(obj)
    obj.labels = obj.labels.astype('uint'+str(bits))
    check(np.array_equal(obj.labels, nominal.labels),'label change')
    layout = m.Layout(m.schema(obj))
    reader,reads = copy.deepcopy(obj), {}
    for field, arr in vars(reader).items():
        setattr(reader,field,m.ReadLog(arr,layout.bases[field],reads))
    g = m.DirectGuard(type(obj).query,m.Analyzer(type(obj).query))
    compilers = {REFERENCE:lambda: lambda host,args,lay: m.ordered_plan(host,g,args,lay),
                 CURRENT:lambda: m.PageSelector(obj,g,layout),
                 WHOLE:lambda: LabelBound(obj,g,layout,True),
                 BUCKET:lambda: LabelBound(obj,g,layout,False)}
    replicas,setup = {},{}
    reject = None
    for name,build in compilers.items():
        start = m.now()
        try:
            sel = build()
        except ValueError as e:
            check(name==CURRENT and bits>8,'unexpected refusal')
            reject = str(e)
            continue
        setup[name] = m.now()-start
        replicas[name] = Replica(obj,layout,sel)
    check((reject is not None)==(bits>8),'wrong compiler eligibility')
    label_set = set(layout.ids_for({'labels'}))
    rows = []
    for i,(source,edits,args) in enumerate(events):
        for state in [nominal,obj,reader]+[r.host for r in replicas.values()]:
            m.apply_edits(state,edits)
        reads.clear()
        observed = reader.query(*args)
        expected = obj.query(*args)
        check(nominal.query(*args)==observed==expected,'dtype modified result')
        digest = m.runtime.digest(obj)
        choices,times = {},{k:[] for k in replicas}
        for repeat in range(NREP):
            ordering = list(replicas)
            random.Random(f'pick/{seed}/{bits}/{i}/{repeat}').shuffle(ordering)
            for name in ordering:
                replica = replicas[name]
                select = replica.selector
                start = m.now()
                pair = select(replica.host,args,layout)
                elapsed = m.now()-start
                times[name].append(elapsed)
                check(choices.setdefault(name,pair)==pair,'selection changed on repetition')
        exact = set(choices[REFERENCE][0])
        check(exact & label_set == set(reads) & label_set and len(exact & label_set)==1,
              'incorrect label page')
        rec = dict(call=i,source=source,bucket=list(args[3:]),read_pages=list(reads),
                   expected=expected,state_digest=digest,results={})
        for route,replica in replicas.items():
            pages,writes = choices[route]
            check(len(set(pages)) == len(pages),'duplicate page')
            check(set(reads)<=exact<=set(pages),'underfetch')
            check(set(pages)-label_set == exact-label_set,'nonlabel page changed')
            if route == CURRENT:
                check(choices[REFERENCE]==choices[route],'primary lowering mismatch')
            info = replica.exchange(args,i,pages,writes,expected,digest)
            rec['results'][route] = dict(planned=pages,selection_ns=times[route],
                extra_label_pages=len(set(pages)-exact),**info)
        rows.append(rec)
    return dict(seed=seed,bits=bits,labels_B=obj.labels.nbytes,label_pages=len(label_set),
                rejected=reject,setup_ns=setup,rows=rows)


def table(sessions):
    for bits in BITS:
        ss = [s for s in sessions if s['bits']==bits]
        for proto in [REFERENCE,CURRENT,WHOLE,BUCKET]:
            if proto==CURRENT and bits>8:
                continue
            samples = [r['results'][proto] for s in ss for r in s['rows']]
            ref = [r['results'][REFERENCE] for s in ss for r in s['rows']]
            ns = [t for r in samples for t in r['selection_ns']]
            diff = [r['payload_B']-b['payload_B'] for r,b in zip(samples,ref)]
            cumulative = [sum(diff[i:i+CALLS]) for i in range(0,len(diff),CALLS)]
            check(min(cumulative)>=0,'invalid window totals')
            prefix = {}
            for stop in [1,8,32,96]:
                extra = [sum(diff[i:i+stop]) for i in range(0,len(diff),CALLS)]
                prefix['prefix_'+str(stop)+'_extra_B'] = fmean(extra)
            yield dict(bits=bits,route=proto,calls=len(samples),labels_B=ss[0]['labels_B'],
                label_pages=ss[0]['label_pages'],timings=len(ns),
                mean_select_us=fmean(ns)/1e3,median_select_us=median(ns)/1e3,
                median_construct_ms=median(s['setup_ns'][proto] for s in ss)/1e6,
                extra_label_page_requests=sum(r['extra_label_pages'] for r in samples),
                requested_pages=fmean(len(r['planned']) for r in samples),
                sent_pages=fmean(len(r['sent']) for r in samples),
                sent_payload_B_per_call=fmean(r['payload_B'] for r in samples),
                sent_label_B_per_session=sum(r['label_B'] for r in samples)/len(ss),
                windows_with_extra_bytes=sum(v>0 for v in cumulative),
                max_extra_B=max(cumulative),**prefix)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--client',type=int,default=22)
    ap.add_argument('--out',type=Path,default=Path('label_width'))
    cfg = ap.parse_args()
    dest = [cfg.out.with_suffix(ext) for ext in ['.json','.csv']]
    if any(p.exists() for p in dest):
        raise FileExistsError(dest)
    hashes = {**m.hashes(),'label_width.py':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    cpus = m.pin(cfg.client)
    pairs = [(s,b) for s in SEEDS for b in BITS]
    random.Random('label-width').shuffle(pairs)
    results = [run(s,b) for s,b in pairs]
    summary = list(table(results))
    data = dict(client_cpu=cpus,seeds=SEEDS,calls=CALLS,timing_repeats=NREP,
                data_sha256=m.DATASETS[DIGITS][1],sha256=hashes,sessions=results,summary=summary)
    dest[0].write_text(json.dumps(data,separators=(',',':'),allow_nan=False)+'\n',encoding='utf-8')
    with dest[1].open('w',encoding='utf-8',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    print(dest[1].read_text(encoding='utf-8'))

