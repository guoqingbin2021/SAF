"""Mutation analysis of the soundness oracle: inject defects into the footprint and check that the
poisoned-mirror differential test detects them (wrong result / wrong client state / fault)."""
import json

import numpy as np

import apps
import footprint
import robust
import runtime
from footprint import ALL, Vals


def _shrink(idx):
    def one(c):
        if isinstance(c, slice) and c.stop is not None and c.start is not None:
            return slice(c.start, c.stop - 1, c.step)
        return c
    return tuple(one(c) for c in idx) if isinstance(idx, tuple) else one(idx)


def _unwiden(idx):
    def one(c):
        if c is ALL or isinstance(c, Vals):
            return 0
        return c
    return tuple(one(c) for c in idx) if isinstance(idx, tuple) else one(idx)


def mut_path(p, f):
    return tuple((k, f(v)) if k == "s" else (k, v) for k, v in p)


MUTANTS = {
    "drop10": lambda recs, rng: [r for r in recs if rng.random() > 0.10],          # missed accesses
    "lost_write": lambda recs, rng: [(p, "r" if m in ("w", "rw") else m) for p, m in recs],
    "off_by_one": lambda recs, rng: [(mut_path(p, _shrink), m) for p, m in recs],
    "no_widen": lambda recs, rng: [(mut_path(p, _unwiden), m) for p, m in recs],
}


class MutAnalyzer:
    def __init__(self, an, mut, seed=0):
        self.an, self.mut = an, mut
        self.rng = np.random.default_rng(seed)
        self.read_fields, self.write_fields = an.read_fields, an.write_fields

    fixed = None

    def plan(self, obj, args):
        if self.fixed is not None:                 # use exactly the mutated footprint inspected above
            f, self.fixed = self.fixed, None
            return f
        return MUTANTS[self.mut](self.an.plan(obj, args), self.rng)


def signature(obj, recs):
    """what SAF would ship / write back for these records (block masks, exact write regions, py leaves)."""
    sig = {}
    for u in runtime.units_of(obj, recs):
        k = (repr(u.lp), u.kind)
        if u.kind == "arr":
            a = runtime.get_lp(obj, u.lp)
            g = runtime.Geo(a)
            if u.mode in ("r", "rw") or not u.exact:
                m = runtime.block_mask(g, u.rows, u.cols)
                sig[k + ("up",)] = sig.get(k + ("up",), np.zeros_like(m)) | m
            if u.mode in ("w", "rw"):
                sig.setdefault(k + ("wb",), set()).add(
                    (None if u.rows is None else u.rows.tobytes(), None if u.cols is None else u.cols.tobytes()))
        else:
            sig.setdefault(k + (u.mode in ("w", "rw"),), set()).add(repr(u.key))
    return {kk: (v.tobytes() if isinstance(v, np.ndarray) else frozenset(v)) for kk, v in sig.items()}


def run_subject(A, meth_owner, mut, n=10, seed=0):
    an = footprint.Analyzer(getattr(meth_owner, A.OFFLOAD))
    ma = MutAnalyzer(an, mut, seed)
    ref = A(np.random.default_rng(seed))
    cli = A(np.random.default_rng(seed))
    st = runtime.SAF(A, ma, cache=False)
    changed = False
    for i in range(n):
        a1 = ref.client_step(i, np.random.default_rng([seed, i]))
        r_ref = getattr(meth_owner, A.OFFLOAD)(ref, *a1)
        a2 = cli.client_step(i, np.random.default_rng([seed, i]))
        # does the mutant actually change the footprint on this call?
        orig = an.plan(cli, a2)
        mutd = MUTANTS[mut](orig, np.random.default_rng([seed, i, 7]))
        ma.fixed = mutd
        if signature(cli, orig) != signature(cli, mutd):
            changed = True
        try:
            r = st.call(cli, a2)
        except Exception:
            return changed, True
        if r.faults or not runtime.deep_equal(r.ret, r_ref) or runtime.digest(cli) != runtime.digest(ref):
            return changed, True
    return changed, False


def main():
    subjects = [(A, A) for A in apps.APPS] + [(robust.make(m), robust.Robust) for m in robust.METHODS]
    rows = []
    for mut in MUTANTS:
        killed = applicable = 0
        for A, owner in subjects:
            ch, det = run_subject(A, owner, mut)
            if ch:
                applicable += 1
                killed += int(det)
                rows.append(dict(mutant=mut, subject=A.__name__, detected=det))
        print(f"{mut:12s} non-equivalent {applicable:2d}  detected {killed:2d}  ({100*killed/max(applicable,1):.0f}%)",
              flush=True)
    json.dump(rows, open("results/mutants.json", "w"), indent=1)


if __name__ == "__main__":
    main()
