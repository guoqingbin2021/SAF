"""Recompute direct calls and receipts, validate TCP records and summarize measured trials."""
from collections import defaultdict
from functools import lru_cache
import hashlib
import csv
import json
from pathlib import Path
import random
from statistics import fmean, median
import argparse

import measure as m
import retest as t
import numpy as np

TIMES = ['client_prepare_ns', 'exchange_ns', 'client_apply_verify_ns', 'worker_prepare_ns',
         'worker_kernel_ns', 'worker_reply_prepare_ns', 'client_plan_bind_ns', 'client_compare_ns',
         'reference_kernel_ns']
DEFAULT = ['tcp96.json', 'tcp320.json', 'retest96.json', 'retest320.json']


def check(cond):
    if not cond:
        raise RuntimeError("TCP evidence failed verification")


@lru_cache(None)
def reference(ds, seed, calls, ways):
    ref, events = m.make_session(ds, seed, calls)
    steps = []
    for i, (src, edits, args) in enumerate(events):
        m.apply_edits(ref, edits)
        result = list(ref.query(*args))
        proof = [m.commit(ref, args, i*ways+j).hex() for j in range(ways)]
        steps.append((src, result, m.runtime.digest(ref), proof))
    return steps


def verify(d):
    routes = d['protocols']
    grouped = t.NEW in routes
    check(routes == m.PROTOCOLS + ([t.NEW] if grouped else []))
    check((t.hashes() if grouped else m.hashes()) == d['sha256'])
    check(d['seeds'] == list(m.SEEDS) and d['block_bytes'] == m.PAGE)
    check(d['data_sha256'] == {name: v[1] for name,v in m.DATASETS.items()})
    check(d['client_pid'] != d['worker_pid'])
    length, ways = d['calls'], len(routes)
    expected = {(ds,seed,rep) for ds in m.DATASETS for seed in m.SEEDS for rep in range(d['repeats'])}
    check(len(d['sessions']) == len(expected))
    sources = defaultdict(set)
    for s in d['sessions']:
        ds, seed, rep = s['dataset'], s['seed'], s['rep']
        expected.remove((ds, seed, rep))
        steps = reference(ds, seed, length, ways)
        check(len(s['rows']) == length*ways and len(s['observed_reads']) == length and not s['fallback'])
        if rep == 0:
            for step in steps:
                check(step[0] not in sources[ds])
                sources[ds].add(step[0])
        for i, (src, result, h, proof) in enumerate(steps):
            batch = s['rows'][ways*i:ways*(i+1)]
            order = list(routes)
            random.Random(f'rows/{ds}/{seed}/{rep}/{i}').shuffle(order)
            for j, r in enumerate(batch):
                check(r['call'] == i and r['order'] == j and r['source'] == src and r['ok'])
                check(r['protocol'] == r['route'] == order[j] and r['sequence'] == i*ways+j)
                check(r['state_digest'] == r['reference_digest'] == h and r['receipt'] == proof[j])
                check(r['actual'] == r['expected'] == result)
                check(r['ns'] == sum(r[k] for k in TIMES[:3]))
                check(r['ns'] > 0 and min(r['up_bytes'],r['down_bytes']) > 0)
            by = {r['protocol']: r for r in batch}
            check(by[m.STATIC]['wire_request_page_ids'] == by[m.MATCHED]['wire_request_page_ids'])
            for proto in [m.PERSIST,m.COMPILED]+([t.NEW] if grouped else []):
                for k in ['planned_page_ids','wire_request_page_ids']:
                    check(by[m.GUARDED][k] == by[proto][k])
            check(set(s['observed_reads'][i]).issubset(by[m.COMPILED]['planned_page_ids']))
        check(s['final_reference_digest'] == steps[-1][2])
    check(not expected)


def metrics(rows):
    vals = np.array([r['ns'] for r in rows],dtype=float) / 1e6
    out = dict(n=len(rows),mean_ms=float(vals.mean()),p50_ms=float(np.median(vals)),
               p95_ms=float(np.quantile(vals,0.95)),up_B=fmean(r['up_bytes'] for r in rows),
               down_B=fmean(r['down_bytes'] for r in rows),
               pages_sent=fmean(len(r['wire_request_page_ids']) for r in rows),
               pages_retained=fmean(r['retained_pages'] for r in rows))
    for k in TIMES:
        out[k[:-2]+'us'] = fmean(r[k] for r in rows)/1000 if k in rows[0] else None
    return out


def summarize(p):
    raw = p.read_bytes()
    d = json.loads(raw)
    verify(d)
    out = dict(sha256=hashlib.sha256(raw).hexdigest(),calls=d['calls'],repeats=d['repeats'],
               verified_rows=sum(len(s['rows']) for s in d['sessions']),datasets={})
    rows_out = []
    for ds in m.DATASETS:
        ss = [s for s in d['sessions'] if s['dataset'] == ds]
        stats = dict(compiler_median_ms=median(s['compiler_ns'] for s in ss)/1e6,
                     lowering_median_ms=median(s['lowering_ns'] for s in ss)/1e6,
                     sources={},all_calls={},first={},after_first={},wins_by_mean_latency={})
        for s in ss:
            stats['sources'][s['seed']] = [s['rows'][0]['source'], s['rows'][-1]['source']]
        for proto in d['protocols']:
            pairs = [(s['seed'], r) for s in ss for r in s['rows'] if r['protocol'] == proto]
            for phase, pred in [('all_calls',lambda r:True),('first',lambda r:r['call']==0),
                                ('after_first', lambda r:r['call']>0)]:
                recs = [(k, r) for k, r in pairs if pred(r)]
                if not recs:
                    continue
                vals = metrics([r for _,r in recs])
                vals['mean_ms_by_seed'] = [fmean(r['ns'] for k,r in recs if k == sd)/1e6 for sd in d['seeds']]
                stats[phase][proto] = vals
                rows_out.append(dict(file=p.name,dataset=ds,protocol=proto,phase=phase,
                    **{k:v for k,v in vals.items() if k!='mean_ms_by_seed'},
                    **{'ms_seed_'+str(sd):v for sd, v in zip(d['seeds'],vals['mean_ms_by_seed'])}))
        for test in [m.COMPILED]+([t.NEW] if t.NEW in d['protocols'] else []):
            a = stats['all_calls'][test]
            wins = {}
            for proto, ref in stats['all_calls'].items():
                if proto == test:
                    continue
                wins[proto] = dict(faster_seed_windows=sum(x<y for x,y in
                        zip(a['mean_ms_by_seed'],ref['mean_ms_by_seed'])),
                    latency_reduction_pct=100*(1-a['mean_ms']/ref['mean_ms']),
                    frame_reduction_pct=100*(1-(a['up_B']+a['down_B'])/(ref['up_B']+ref['down_B'])))
            stats['wins_by_mean_latency'][test] = wins
            print(p.name, ds, test, 'vs StaticCell4K', wins[m.MATCHED])
        out['datasets'][ds] = stats
    return out,rows_out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('files',nargs='*',default=DEFAULT)
    ap.add_argument('--out',type=Path,default=Path('report'))
    cfg = ap.parse_args()
    report, all_rows = {}, []
    for file in cfg.files:
        p = Path(file)
        summary, rows = summarize(p)
        report[p.name] = summary
        all_rows.extend(rows)
    paths = [cfg.out.with_suffix(ext) for ext in ('.json','.csv')]
    if any(p.resolve() == Path(f).resolve() for p in paths for f in cfg.files):
        raise ValueError('report must differ from all raw files')
    paths[0].write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    with paths[1].open('w',encoding='utf-8',newline='') as stream:
        w = csv.DictWriter(stream,fieldnames=list(all_rows[0]))
        w.writeheader()
        w.writerows(all_rows)
    print('All checks passed for', sum(r['verified_rows'] for r in report.values()), 'transactions')

