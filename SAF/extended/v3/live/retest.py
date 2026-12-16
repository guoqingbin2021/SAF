"""Pair the original compiled selector and an aligned-gather variant on the same requests."""
import hashlib
from pathlib import Path

import measure as m
from lower import PageSelector, require, np, PAGE


NEW = 'GroupedPlan4K'
original_invoke = m.invoke
original_hashes = m.hashes
original_session = m.run_session


class FastGather(PageSelector):
    """Map rows straight to page numbers before sorting or deduplicating."""
    def __init__(self, *args):
        super().__init__(*args)
        self.generic = super().__call__
        self.fast = any(op[0] == 'rows' and PAGE % op[4] == 0 for op in self.ops)
        self.fast = self.fast and all(k == 'page' or (k == 'rows' and PAGE % s == 0)
                                      for k, _, _, _, s, _ in self.ops)

    def __call__(self, obj, args, layout):
        if not self.fast:
            return self.generic(obj, args, layout)
        require(layout.shape == self.shape, 'layout changed')
        pages, writes = {}, {}
        for kind, base, left, _, stride, size in self.ops:
            if kind == 'page':
                pages[base] = None
                continue
            rows = args[left]
            if not isinstance(rows, np.ndarray):
                return self.generic(obj, args, layout)
            require(rows.ndim == 1 and rows.dtype.kind in 'iu', 'invalid gather')
            ijs = rows.tolist()
            if not ijs:
                continue
            minimum = min(ijs)
            require(minimum >= -size and max(ijs) < size, 'invalid row index')
            if minimum < 0:
                ijs = [i % size for i in ijs]
            group = PAGE // stride
            for page in sorted({i // group for i in ijs}):
                pages[base+page] = None
        for name, index, size in self.writes:
            row = args[index]
            require(isinstance(row, (int, np.integer)) and -size <= row < size, 'bad write index')
            writes[(name, int(row) % size)] = None
        return list(pages), list(writes)


def invoke(conn, route, obj, args, guard, layout, local, call, sequence, lower):
    if route == m.COMPILED:
        lower = lower.generic
    return original_invoke(conn, route, obj, args, guard, layout, local, call, sequence, lower)


def session(*args):
    s = original_session(*args)
    for k in (NEW, m.COMPILED):
        if sum(r["protocol"] == k for r in s["rows"]) != s['calls']:
            raise RuntimeError('Missing measurements')
    for k in ['call', 'planned_page_ids', 'wire_request_page_ids', 'state_digest', 'actual']:
        if ([r[k] for r in s['rows'] if r['protocol'] == NEW] !=
                [r[k] for r in s['rows'] if r['protocol'] == m.COMPILED]):
            raise RuntimeError(f'Divergence in {k}')
    return s


def hashes():
    return {**original_hashes(), 'retest.py': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}


if __name__ == '__main__':
    m.PROTOCOLS.append(NEW)
    m.PageSelector = FastGather
    m.invoke = invoke
    m.run_session = session
    m.hashes = hashes
    m.main()

