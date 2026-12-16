"""Soundness micro-benchmark for access-plan slicing: 15 methods with tricky access patterns.
Unshipped server data is poisoned (NaN / random bytes; unknown dict keys & attributes fault), so any
missed access shows up as a wrong result, a wrong client state, or a fault."""
import json
import sys

import numpy as np

import footprint
import runtime


def bump(arr, i):
    arr[i] += 1


class Obj:
    def __init__(self, rng):
        self.count = 0
        self.vec = rng.standard_normal(16)
        self.log = rng.standard_normal(400)


class Robust:
    def __init__(self, rng):
        self.x = rng.standard_normal(4000)
        self.y = rng.standard_normal((64, 16))
        self.z = rng.standard_normal((64, 32))
        self.score = rng.standard_normal(500)
        self.feat = rng.standard_normal((500, 8))
        self.a = rng.standard_normal((100, 8))
        self.b = rng.standard_normal((100, 8))
        self.c = rng.standard_normal((100, 8))
        self.d = np.abs(rng.standard_normal(200)) + 0.1
        self.d[rng.integers(5, 60)] = -1.0
        self.m = {int(k): float(rng.standard_normal()) for k in rng.choice(200, 50, replace=False)}
        self.objs = {i: Obj(rng) for i in range(30)}
        self.cnt = np.zeros(50, np.int64)
        self.buf = rng.standard_normal(300)
        self.bounds = (100, 180)
        self.flag = rng.random(100) < 0.1
        self.v = rng.standard_normal(100)
        self.table = {i: i * 2 for i in range(20)}
        self.big = rng.standard_normal((300, 300))

    def client_step(self, i, rng):
        self.x[rng.integers(0, 4000, 50)] += 1.0
        self.score[rng.integers(0, 500, 20)] = rng.standard_normal(20)
        self.d[rng.integers(0, 200, 5)] = np.abs(rng.standard_normal(5)) + 0.1
        self.m[int(rng.integers(0, 400))] = float(rng.standard_normal())
        self.objs[int(rng.integers(0, 30))].vec += 0.1
        self.big[rng.integers(0, 300), :] += 1
        self.bounds = (int(rng.integers(0, 2000)), int(rng.integers(2100, 4000)))
        return dict(
            alias_chain=(int(rng.integers(0, 3000)),),
            alias_inplace=(int(rng.integers(0, 3000)), int(rng.integers(3001, 4000))),
            opaque_index=(rng.standard_normal(16),),
            index_of_index=(rng.choice(500, 40, replace=False),),
            data_branch=(int(rng.integers(0, 100)), rng.standard_normal(8)),
            while_scan=(),
            dict_membership=([int(k) for k in rng.integers(0, 400, 30)],),
            nested_write=([int(k) for k in rng.choice(30, 5, replace=False)],),
            helper_mutation=(int(rng.integers(0, 50)),),
            neg_step_slice=(),
            write_then_read=(int(rng.integers(10, 200)), rng.standard_normal(20)),
            meta_len=(),
            tuple_unpack=(),
            early_break=(rng.choice(100, 30, replace=False),),
            rebind_dict=(int(rng.integers(0, 50)), int(rng.integers(0, 9))),
        )

    # ------------------------------------------------------------------ 15 offloaded methods
    def alias_chain(self, k):
        a = self.x
        b = a[k:k + 64]
        c = b[::2]
        return float(c.sum())

    def alias_inplace(self, lo, hi):
        w = self.x[lo:hi]
        w *= 0.5
        return float(w.mean())

    def opaque_index(self, q):
        i = int(np.argmax(self.y @ q))
        return self.z[i].copy()

    def index_of_index(self, ids):
        order = np.argsort(self.score[ids])
        top = ids[order[:5]]
        return self.feat[top].sum(0)

    def data_branch(self, k, q):
        if float(self.a[k] @ q) > 0:
            return self.b[k].copy()
        else:
            return self.c[k].copy()

    def while_scan(self):
        i = 0
        while self.d[i] > 0 and i < 199:
            i += 1
        return i

    def dict_membership(self, keys):
        return [self.m[k] if k in self.m else -1.0 for k in keys]

    def nested_write(self, keys):
        s = 0.0
        for k in keys:
            o = self.objs[k]
            o.count += 1
            s += float(o.vec.sum())
        return s

    def helper_mutation(self, j):
        bump(self.cnt, j)
        return int(self.cnt.sum())

    def neg_step_slice(self):
        return float(self.x[-10::-37].sum())

    def write_then_read(self, a, v):
        self.buf[a:a + 20] = v
        return float(self.buf[a - 5:a + 25].sum())

    def meta_len(self):
        n = len(self.x)
        r, c = self.big.shape
        return float(self.x[n // 2]) + float(self.big[r // 2, c // 3])

    def tuple_unpack(self):
        lo, hi = self.bounds
        return float(self.x[lo:hi].mean())

    def early_break(self, ids):
        acc = 0.0
        for i in range(len(ids)):
            if self.flag[ids[i]]:
                break
            acc += float(self.v[ids[i]])
        return acc

    def rebind_dict(self, k, v):
        t = dict(self.table)
        t[k] = v
        self.table = t
        return len(self.table)


METHODS = ["alias_chain", "alias_inplace", "opaque_index", "index_of_index", "data_branch", "while_scan",
           "dict_membership", "nested_write", "helper_mutation", "neg_step_slice", "write_then_read", "meta_len",
           "tuple_unpack", "early_break", "rebind_dict"]


def make(meth):
    cls = type(f"Robust_{meth}", (Robust,), {"OFFLOAD": meth})

    def step(self, i, rng, _m=meth):
        return Robust.client_step(self, i, rng)[_m]
    cls.client_step = step
    cls.__module__ = __name__
    globals()[cls.__name__] = cls
    return cls


def main(n=20, seeds=(0, 1, 2)):
    rows = []
    for meth in METHODS:
        A = make(meth)
        an = footprint.Analyzer(getattr(Robust, meth))
        ok = tot = faults = 0
        upS = upF = 0
        for seed in seeds:
            ref = A(np.random.default_rng(seed))
            cli = A(np.random.default_rng(seed))
            st = runtime.SAF(A, an)
            for i in range(n):
                a1 = ref.client_step(i, np.random.default_rng([seed, i]))
                r_ref = getattr(Robust, meth)(ref, *a1)
                a2 = cli.client_step(i, np.random.default_rng([seed, i]))
                r = st.call(cli, a2)
                good = runtime.deep_equal(r.ret, r_ref) and runtime.digest(cli) == runtime.digest(ref)
                ok += int(good)
                tot += 1
                faults += r.faults
                upS += r.up
                upF += runtime.psize(cli)
        rows.append(dict(method=meth, ok=ok, n=tot, faults=faults, fallback=an.fallback,
                         ship_ratio=upS / upF, plan=an.plan_src))
        print(f"{meth:16s} ok {ok}/{tot} faults {faults} fallback {an.fallback} shipped {100*upS/upF:.2f}% of Full",
              flush=True)
    json.dump(rows, open("results/robust.json", "w"), indent=1)


if __name__ == "__main__":
    main()
