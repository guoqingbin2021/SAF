"""Derive per-window measurements and paired comparisons for first, warm and cumulative prefixes."""
from collections import defaultdict
from statistics import fmean
import csv
import hashlib
import json
from pathlib import Path
import argparse

from report import metrics, check, m, t

LENGTHS = [1, 2, 4, 8, 16, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320]
LEVELS = ['mean_ms','with_setup_ms','total_B']


def generate(report):
    for filename, ref in report.items():
        src = Path(filename).read_bytes()
        check(hashlib.sha256(src).hexdigest() == ref['sha256'])
        raw = json.loads(src)
        n = raw['calls']
        phases = [('first',0,1), ('warm',1,n)]
        phases += [('prefix',0,stop) for stop in sorted(set(LENGTHS+[n])) if stop<=n]
        for ds in m.DATASETS:
            for seed in raw['seeds']:
                ss = sorted([s for s in raw['sessions'] if s['dataset'] == ds and s['seed'] == seed],
                            key=lambda s:s['rep'])
                by = defaultdict(list)
                for s in ss:
                    for r in s['rows']:
                        by[r['protocol']].append(r)
                common_ms = fmean(s['compiler_ns'] for s in ss)/1e6
                lower_ms = fmean(s['lowering_ns'] for s in ss)/1e6
                for phase,start,stop in phases:
                    if start >= stop:
                        continue
                    results = {}
                    for proto in raw['protocols']:
                        rows = [r for r in by[proto] if start<=r['call']<stop]
                        vals = metrics(rows)
                        check(vals['n'] == (stop-start)*raw['repeats'])
                        setup = 0.0 if start else common_ms + (lower_ms if proto in (m.COMPILED,t.NEW) else 0)
                        vals.update(total_B=vals['up_B']+vals['down_B'],
                                    with_setup_ms=vals['mean_ms']+setup/(stop-start),
                                    session_setup_ms=setup,
                                    accumulated_ms=vals['mean_ms']*(stop-start),
                                    accumulated_B=(vals['up_B']+vals['down_B'])*(stop-start))
                        results[proto] = vals
                    for proto,vals in results.items():
                        comp = {}
                        for metric in LEVELS:
                            a,b = vals[metric],results[m.MATCHED][metric]
                            comp[metric+'_reduction_pct'] = (1-a/b)*100
                            comp[metric+'_win'] = int(a < b)
                        yield dict(file=filename,dataset=ds,phase=phase,first_call=start+1,last_call=stop,
                                   protocol=proto,seed=seed,first_source=by[proto][start]['source'],
                                   last_source=by[proto][stop-1]['source'],**vals,**comp)


def pool(table):
    keys = ('file','dataset','phase','first_call','last_call','protocol')
    by = defaultdict(list)
    for row in table:
        by[tuple(row[k] for k in keys)].append(row)
    for key,group in by.items():
        check(sorted(r['seed'] for r in group)==list(m.SEEDS))
        out = dict(zip(keys,key))
        out['windows'] = len(group)
        for col in ('mean_ms','up_B','down_B','total_B','with_setup_ms','session_setup_ms',
                    'accumulated_ms','accumulated_B','client_prepare_us','exchange_us'):
            out[col] = fmean(r[col] for r in group)
        for metric in LEVELS:
            out[metric+'_wins'] = sum(r[metric+'_win'] for r in group)
            diffs = [r[metric+'_reduction_pct'] for r in group]
            out[metric+'_reduction_pct_paired'] = fmean(diffs)
            out[metric+'_reduction_pct_min'] = min(diffs)
            out[metric+'_reduction_pct_max'] = max(diffs)
            matched = by[(*key[:-1],m.MATCHED)]
            out[metric+'_reduction_pct_pooled'] = 100*(1-out[metric]/fmean(r[metric] for r in matched))
        yield out


def write(path, table):
    with Path(path).open('w',encoding='utf-8',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    print(path,len(table),'rows')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--report',type=Path,default=Path('report.json'))
    ap.add_argument('--out',default='windows')
    cfg = ap.parse_args()
    table = list(generate(json.loads(cfg.report.read_text(encoding='utf-8'))))
    write(cfg.out+'.csv',table)
    write(cfg.out+'_pooled.csv',list(pool(table)))

