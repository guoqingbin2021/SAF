"""Independent NumPy byte-coordinate checks for the fixed-layout page selectors."""
from collections import Counter
import hashlib
import json
from pathlib import Path

import measure as m
import retest as t
import numpy as np

PAGE = m.PAGE


class Fixture:
    def gather(self, rows, slot):
        self.tally[slot] += 1
        return self.samples[rows]

    def interval(self, left, right, slot):
        self.tally[slot] += 1
        return self.samples[left:right]

    def indirect(self, start, stop):
        chosen = int(np.argmin(self.samples[start:stop]))
        return self.labels[start+chosen]


def guard_for(f):
    return m.DirectGuard(f,m.Analyzer(f))


def check(cond, context):
    if not cond:
        raise AssertionError(context)


def check_rejection(f, *args):
    try:
        f(*args)
    except (ValueError, TypeError):
        return 1
    raise AssertionError('expected an unsupported case to be rejected')


def expected_pages(arr, key, base):
    # NumPy selects elements in an independently indexed byte grid. This also
    # covers rows longer than one page and rows crossing page boundaries.
    byte_grid = np.arange(arr.nbytes,dtype=np.int64).reshape(*arr.shape,arr.itemsize)
    touched = np.asarray(byte_grid[key]).reshape(-1)
    return {base+int(p) for p in np.unique(touched//PAGE)}


def run(seed):
    rng = np.random.default_rng(seed)
    stats = Counter()
    ag, ai = guard_for(Fixture.gather), guard_for(Fixture.interval)
    for dtype in [np.uint8,np.int16,np.float32,np.float64]:
        width = np.dtype(dtype).itemsize
        for cols in sorted({1,3,32,PAGE//width-1,PAGE//width,PAGE//width+1,2*PAGE//width+3}):
            rowbytes = width*cols
            lengths = sorted({max(1,PAGE//rowbytes-1),max(1,PAGE//rowbytes),
                              PAGE//rowbytes+1,2*PAGE//rowbytes+3})
            for n in lengths:
                case = Fixture()
                case.samples = np.zeros((n,cols),dtype=dtype)
                case.tally = np.zeros(1027,dtype=np.int64)
                lay = m.Layout(m.schema(case))
                stats['layouts'] += 1
                sam, tal = lay.bases['samples'], lay.bases['tally']
                gather = [cls(case,ag,lay) for cls in (m.PageSelector,t.FastGather)]
                interval = [cls(case,ai,lay) for cls in (m.PageSelector,t.FastGather)]
                vectors = [np.array(v,dtype=np.int64) for v in [
                    [],[0],[-1],[-n,n-1],[0,0,0,0],[0,-1,0,-n,-1]]]
                vectors += [rng.integers(-n,n,size=17,dtype=np.int32),
                            rng.integers(0,n,size=9,dtype=np.uint32)]
                keys = [('gather', key) for key in vectors]
                keys += [('scalar',key) for key in [0,-1,-n,n-1,int(rng.integers(-n,n))]]
                keys += [('slice',slice(a,b)) for a,b in [
                    (0,0),(0,n),(-n,0),(-1,n),(-2*n,2*n),(n-1,1),(n,n+1),
                    (PAGE//rowbytes-1,PAGE//rowbytes+1),
                    (int(rng.integers(-n,n)),int(rng.integers(-n,n)))]]
                for i, (kind,key) in enumerate(keys):
                    slot = [0,511,512,513,1023,1024,1026,-1,-1027][i%9]
                    expected = expected_pages(case.samples,key,sam)|expected_pages(case.tally,slot,tal)
                    if kind == 'slice':
                        sels, args = interval, (key.start,key.stop,slot)
                    else:
                        sels, args = gather, (key,slot)
                    lhs, rhs = (sel(case,args,lay) for sel in sels)
                    pages, writes = lhs
                    check(lhs==rhs, ('gather mismatch',n,cols,key))
                    check(expected.issubset(pages),('missing byte',dtype,n,cols,key,lhs,expected))
                    check(writes == [('tally',slot%len(case.tally))], ('bad write',writes,slot))
                    if expected != set(pages):
                        check(case.samples.nbytes<=PAGE and case.samples[key].size == 0,
                              ('unexplained overestimate',n,cols,key,lhs,expected))
                        stats['one_page_empty_overestimates'] += 1
                    else:
                        stats['exact'] += 1
                    stats[kind] += 1
                    stats['checked'] += 1
    return dict(stats)


def threshold():
    out = {}
    guard = guard_for(Fixture.indirect)
    for n in (PAGE-1,PAGE,PAGE+1):
        obj = Fixture()
        obj.samples = np.arange(n,dtype=np.float32)
        obj.labels = np.zeros(n,dtype=np.uint8)
        lay = m.Layout(m.schema(obj))
        if n > PAGE:
            check_rejection(m.PageSelector,obj,guard,lay)
            out[n] = 'rejected indirect multi-page index'
            continue
        sel = m.PageSelector(obj,guard,lay)
        for left,right in [(0,1),(0,n),(n-1,n),(1023,1026)]:
            pages,_ = sel(obj,(left,right),lay)
            useful = expected_pages(obj.samples,slice(left,right),lay.bases['samples'])
            useful |= expected_pages(obj.labels,left,lay.bases['labels'])
            check(set(pages)==useful,('threshold',n,left,right))
        out[n] = dict(checked=4,elided=sel.elided)
    return out


def negative_controls():
    obj = Fixture()
    obj.samples = np.zeros((2048,2),dtype=np.float64)
    obj.tally = np.zeros(1027,dtype=np.int64)
    guard = guard_for(Fixture.gather)
    lay = m.Layout(m.schema(obj))
    original = m.PageSelector(obj,guard,lay)
    fast = t.FastGather(obj,guard,lay)
    results = {}
    changed = m.Layout({**lay.shape, 'samples':((1024,2),obj.samples.dtype.str)})
    for label, bad in [('shape',((0,0),changed)),('float',((np.array([0.3]),1),lay)),
                       ('matrix',((np.array([[1]]),1),lay)),('invalid_scalar',((2048,1),lay)),
                       ('invalid_write',((0,1027),lay))]:
        results[label] = sum(check_rejection(sel,obj,*bad) for sel in (original,fast))
    # Original lowering, like the legacy runtime, assumes legal indices and
    # normalizes vector entries modulo the length. Invalid calls are out of scope.
    invalid = np.array([2048,-2049])
    pages,_ = original(obj,(invalid,0),lay)
    check(fast(obj,(invalid,0),lay) == original(obj,(invalid,0),lay), 'expected generic path')
    narrow = Fixture()
    narrow.samples = obj.samples
    narrow.tally = np.zeros(24,dtype=np.int64)
    compact = m.Layout(m.schema(narrow))
    direct = t.FastGather(narrow,guard,compact)
    check_rejection(direct,narrow,(invalid,0),compact)
    results['out_of_range_gather'] = dict(base_normalizes=pages,
        grouped_with_multi_page_scalar_falls_back=True,grouped_direct_rejects=True)
    from workloads import DATASETS
    valid = Counter()
    for ds in DATASETS:
        for seed in m.SEEDS:
            for n in (96,320):
                sample, events = m.make_session(ds,seed,n)
                for _,_,args in events:
                    if ds == 'bikeshare':
                        rows = args[0]
                        check(rows.ndim == 1 and rows.dtype.kind in 'iu' and
                              min(rows) >= 0 and max(rows) < len(sample.counts),'bad gather')
                        valid['gathers'] += 1
                        valid['gather_entries'] += len(rows)
                    else:
                        check(0<=args[3]<args[4]<=len(sample.labels)==len(sample.templates),
                              'bad bucket')
                        valid['intervals'] += 1
                    check(0 <= args[2] < len(sample.seen) == len(sample.errors),'bad slot')
                    valid['slots'] += 1
    results['valid_windows_across_both_lengths'] = dict(valid)
    non_contiguous = Fixture()
    non_contiguous.samples = obj.samples[:,::2]
    non_contiguous.tally = obj.tally
    results['non_contiguous'] = sum(check_rejection(cls,non_contiguous,guard,
          m.Layout(m.schema(non_contiguous))) for cls in (m.PageSelector,t.FastGather))
    guard.fallback = True
    results['fallback'] = sum(check_rejection(cls,obj,guard,lay) for cls in (m.PageSelector,t.FastGather))
    return results


if __name__ == '__main__':
    runs = [run(seed) for seed in m.SEEDS]
    out = dict(sha256={**t.hashes(),'boundary.py':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
               seeds=list(m.SEEDS),per_seed=runs,total=dict(sum(map(Counter,runs),Counter())),
               threshold=threshold(),controls=negative_controls())
    print({k:out[k] for k in ['total','threshold','controls']})
    Path('boundary.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')

