"""Offloading runtimes.  Every strategy really executes the offloaded method on a *server
mirror* that only contains the data the strategy shipped, then writes results back into the
client object; byte counts are taken from what is actually shipped.

  Full        whole reachable state up & down every call (MAUI/ThinkAir/cloudpickle style)
  FieldPrune  only the fields the method mentions (static field-level analysis), whole fields
  Delta       server keeps a replica; dirty 4 KB pages / changed entries both ways (COMET/DSM style,
              oracle dirty tracking at zero cost)
  FieldDelta  FieldPrune + Delta
  Lazy        on-demand DSM: server faults pages on first access (oracle access trace), 1 RTT/fault
  SAF (ours)  access-plan footprint x server-cache staleness, exact write-set write-back
"""
import copy
import hashlib
import math
import pickle
import time

import numpy as np

from footprint import ALL, Vals

PAGE = 4096
SKEL_B, META_B, RUN_B, ABSENT_B = 32, 64, 8, 16


class Fault(Exception):
    pass


def local_fields(cls):
    """static field-level footprint of the client-side (non-offloaded) code; None = all fields."""
    import footprint
    an = footprint.Analyzer(cls.client_step)
    if an.fallback:
        return None
    return set(an.read_fields | an.write_fields)


def _visible(lp, lf):
    return lf is None or lp[0][1] in lf


# ================================================================== object-graph helpers
def is_inst(o):
    return hasattr(o, "__dict__") and type(o).__module__ not in ("builtins", "numpy") \
        and not isinstance(o, (type, np.ndarray)) and not callable(o)


def flatten(o, lp=()):
    if isinstance(o, np.ndarray):
        yield lp, o
    elif isinstance(o, dict):
        for k in list(dict.keys(o)):
            yield from flatten(dict.__getitem__(o, k), lp + (("k", k),))
    elif is_inst(o):
        for k, v in vars(o).items():
            yield from flatten(v, lp + (("a", k),))
    else:
        yield lp, o


def psize(v):
    return len(pickle.dumps(v, protocol=5))


def digest(o):
    h = hashlib.blake2b(digest_size=16)
    for lp, v in sorted(flatten(o), key=lambda x: repr(x[0])):
        h.update(repr(lp).encode())
        if isinstance(v, np.ndarray):
            h.update(str((v.shape, v.dtype)).encode())
            h.update(np.ascontiguousarray(v).view(np.uint8).tobytes())
        else:
            h.update(pickle.dumps(v, protocol=5))
    return h.hexdigest()


def deep_equal(a, b):
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and a.shape == b.shape \
            and np.array_equal(a, b, equal_nan=True)
    if isinstance(a, (list, tuple)):
        return type(a) is type(b) and len(a) == len(b) and all(deep_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return a == b


def get_lp(o, lp):
    for kind, k in lp:
        o = getattr(o, k) if kind == "a" else dict.__getitem__(o, k)
    return o


def set_lp(o, lp, v):
    parent = get_lp(o, lp[:-1])
    kind, k = lp[-1]
    if kind == "a":
        setattr(parent, k, v)
    else:
        dict.__setitem__(parent, k, v)


class PartialDict(dict):
    """Server-side dict that only holds shipped entries; unknown keys fault."""
    def __init__(self):
        super().__init__()
        self.absent = set()
        self.complete = False

    def _known(self, k):
        return dict.__contains__(self, k) or self.complete or k in self.absent

    def __getitem__(self, k):
        if not self._known(k):
            raise Fault(("key", k))
        return dict.__getitem__(self, k)

    def get(self, k, d=None):
        if not self._known(k):
            raise Fault(("key", k))
        return dict.get(self, k, d)

    def __contains__(self, k):
        if not self._known(k):
            raise Fault(("key", k))
        return dict.__contains__(self, k)

    def _all(self):
        if not self.complete:
            raise Fault("iter")

    def __iter__(self):
        self._all()
        return dict.__iter__(self)

    def __len__(self):
        self._all()
        return dict.__len__(self)

    def keys(self):
        self._all()
        return dict.keys(self)

    def values(self):
        self._all()
        return dict.values(self)

    def items(self):
        self._all()
        return dict.items(self)


# ================================================================== array geometry & regions
class Geo:
    def __init__(self, a):
        self.shape, self.dtype = a.shape, a.dtype
        if a.ndim <= 1:
            self.rows, self.cols, self.u = (a.shape[0] if a.ndim else 1), 1, a.itemsize
        else:
            self.rows, self.cols = a.shape[0], a.shape[1]
            self.u = a.itemsize * int(np.prod(a.shape[2:]))
        rb = self.cols * self.u
        if rb <= 64:
            self.kc, self.br = self.cols, max(1, 64 // rb)
        elif rb <= 512:
            self.kc, self.br = self.cols, 1
        else:
            self.kc = max(1, 2 ** int(round(math.log2(64 / self.u)))) if self.u < 64 else 1
            self.br = 16
        self.nbr = -(-self.rows // self.br)
        self.nbc = -(-self.cols // self.kc)
        rs = np.full(self.nbr, self.br); rs[-1] = self.rows - self.br * (self.nbr - 1)
        cs = np.full(self.nbc, self.kc); cs[-1] = self.cols - self.kc * (self.nbc - 1)
        self.bbytes = np.outer(rs, cs) * self.u

    def v3(self, a):
        return a.reshape(self.rows, self.cols, -1).view(np.uint8)


def _sel(spec, n):
    """normalise one index component to an int array (None = whole dim)."""
    if spec is ALL or spec is None:
        return None
    if isinstance(spec, slice):
        if spec == slice(None):
            return None
        return np.arange(*spec.indices(n))
    if isinstance(spec, Vals):
        return spec.v[(spec.v >= -n) & (spec.v < n)] % n
    if isinstance(spec, (int, np.integer)):
        return np.array([int(spec) % n])
    arr = np.asarray(spec)
    if arr.dtype == bool:
        return np.flatnonzero(arr) if arr.ndim == 1 else None
    return np.unique(arr.ravel().astype(np.int64) % n)


def region_of(a, idx):
    """-> (rows, cols, exact) ; rows/cols int arrays or None (whole)."""
    if idx is None:
        return None, None, True
    comps = idx if isinstance(idx, tuple) else (idx,)
    exact = not any(c is ALL or isinstance(c, Vals) for c in comps)
    comps = [c for c in comps if c is not None]
    if any(c is Ellipsis for c in comps):
        comps = comps[:comps.index(Ellipsis)]
    if any(isinstance(c, np.ndarray) and c.dtype == bool and c.ndim > 1 for c in comps):
        return None, None, False
    if a.ndim == 0:
        return None, None, exact
    rows = _sel(comps[0], a.shape[0]) if comps else None
    cols = _sel(comps[1], a.shape[1]) if (a.ndim >= 2 and len(comps) > 1) else None
    return rows, cols, exact


def block_mask(geo, rows, cols):
    rm = np.zeros(geo.nbr, bool)
    cm = np.zeros(geo.nbc, bool)
    if rows is None:
        rm[:] = True
    else:
        rm[np.unique(rows // geo.br)] = True
    if cols is None:
        cm[:] = True
    else:
        cm[np.unique(cols // geo.kc)] = True
    return rm[:, None] & cm[None, :]


def runs(mask):
    f = mask.ravel()
    if not f.any():
        return 0
    return int(f[0]) + int(np.count_nonzero(f[1:] & ~f[:-1]))


def page_mask(geo, nbytes, rows, cols):
    npg = -(-nbytes // PAGE) if nbytes else 0
    if npg == 0:
        return np.zeros(0, bool)
    rb = geo.cols * geo.u
    if rows is None and cols is None:
        return np.ones(npg, bool)
    r = np.arange(geo.rows) if rows is None else rows
    c0, c1 = (0, geo.cols) if cols is None else (int(cols.min()), int(cols.max()) + 1)
    st = (r * rb + c0 * geo.u) // PAGE
    en = (r * rb + c1 * geo.u - 1) // PAGE
    d = np.zeros(npg + 1, np.int64)
    np.add.at(d, st, 1)
    np.add.at(d, en + 1, -1)
    return np.cumsum(d[:-1]) > 0


def page_diff(a, b):
    """dirty 4KB pages between two same-shape arrays."""
    x = np.ascontiguousarray(a).view(np.uint8).ravel()
    y = np.ascontiguousarray(b).view(np.uint8).ravel()
    n = x.size
    npg = -(-n // PAGE)
    pad = npg * PAGE - n
    d = x != y
    if pad:
        d = np.concatenate([d, np.zeros(pad, bool)])
    return d.reshape(npg, PAGE).any(1)


def page_bytes(mask, nbytes):
    if not mask.any():
        return 0
    b = int(mask.sum()) * PAGE
    if mask[-1]:
        b -= mask.size * PAGE - nbytes
    return b + RUN_B * runs(mask)


# ================================================================== units from access records
class U:
    __slots__ = ("lp", "kind", "mode", "rows", "cols", "exact", "key", "rebind")

    def __init__(self, lp, kind, mode, rows=None, cols=None, exact=True, key=None, rebind=False):
        self.lp, self.kind, self.mode = lp, kind, mode
        self.rows, self.cols, self.exact, self.key, self.rebind = rows, cols, exact, key, rebind


def _hk(v):
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.ndarray) and v.ndim == 0:
        return v.item()
    return v


def expand(cur, lp, mode, rebind):
    if rebind:
        return [U(lp, "rebind", mode, rebind=True)]
    if isinstance(cur, np.ndarray):
        return [U(lp, "arr", mode)]
    if isinstance(cur, dict):
        out = [U(lp, "dictall", mode)]
        for k in list(dict.keys(cur)):
            out += expand(dict.__getitem__(cur, k), lp + (("k", k),), mode, False)
        return out
    if is_inst(cur):
        out = [U(lp, "inst", mode)]
        for k, v in vars(cur).items():
            out += expand(v, lp + (("a", k),), mode, False)
        return out
    return [U(lp, "py", mode)]


def resolve(obj, path, mode):
    cur, lp = obj, ()
    for i, (kind, v) in enumerate(path):
        if isinstance(cur, np.ndarray):
            if kind == "s":
                rows, cols, exact = region_of(cur, v)
                return [U(lp, "arr", mode, rows, cols, exact)]
            return [U(lp, "arr", mode)]
        if kind == "a":
            if is_inst(cur):
                if v not in vars(cur):
                    return []                           # class attribute / method: part of the code
                cur, lp = getattr(cur, v), lp + (("a", v),)
            else:
                return [U(lp, "py", mode)]
        else:
            if isinstance(cur, dict):
                rest = path[i + 1:]
                if v is ALL or isinstance(v, Vals):
                    keys = list(dict.keys(cur)) if v is ALL else [_hk(x) for x in v.v if dict.__contains__(cur, _hk(x))]
                    out = [U(lp, "dictall", mode)] if v is ALL else []
                    for k in keys:
                        out += resolve(dict.__getitem__(cur, k), rest, mode) if False else \
                            _resolve_from(dict.__getitem__(cur, k), lp + (("k", k),), rest, mode)
                    return out
                k = _hk(v)
                if not dict.__contains__(cur, k):
                    if mode in ("w", "rw"):
                        return [U(lp + (("k", k),), "rebind", mode, rebind=True)]
                    return [U(lp, "absent", mode, key=k)]
                cur, lp = dict.__getitem__(cur, k), lp + (("k", k),)
            else:
                return [U(lp, "py", mode)]
    if mode == "m":
        return [U(lp, "arr", "m", np.zeros(0, np.int64), np.zeros(0, np.int64))] if isinstance(cur, np.ndarray) else []
    if mode == "k":
        mode = "r"
    return expand(cur, lp, mode, rebind=(mode == "w"))


def _resolve_from(cur, lp, rest, mode):
    us = resolve(cur, rest, mode)
    for u in us:
        u.lp = lp + u.lp
    return us


def units_of(obj, recs):
    out = []
    for p, mode in recs:
        out += resolve(obj, p, mode)
    return out


# ================================================================== strategies
class Result:
    __slots__ = ("ret", "up", "down", "rtt", "t_plan", "faults", "fallback")

    def __init__(self, **kw):
        self.faults, self.fallback, self.t_plan, self.rtt = 0, False, 0.0, 1
        for k, v in kw.items():
            setattr(self, k, v)


def _exec(cls, meth, mirror, args):
    return getattr(cls, meth)(mirror, *args)


class Full:
    name = "Full"

    def __init__(self, cls, an):
        self.cls, self.meth = cls, cls.OFFLOAD

    def call(self, client, args):
        blob = pickle.dumps(client, protocol=5)
        srv = pickle.loads(blob)
        ret = _exec(self.cls, self.meth, srv, args)
        blob2 = pickle.dumps(srv, protocol=5)
        client.__dict__.update(pickle.loads(blob2).__dict__)
        return Result(ret=ret, up=len(blob) + psize(args), down=len(blob2) + psize(ret))


class FieldPrune:
    name = "FieldPrune"

    def __init__(self, cls, an):
        self.cls, self.meth = cls, cls.OFFLOAD
        self.F = sorted(an.read_fields | an.write_fields)
        self.W = sorted(an.write_fields)

    def call(self, client, args):
        d = {f: client.__dict__[f] for f in self.F if f in client.__dict__}
        blob = pickle.dumps(d, protocol=5)
        srv = self.cls.__new__(self.cls)
        srv.__dict__.update(pickle.loads(blob))
        ret = _exec(self.cls, self.meth, srv, args)
        wb = {f: srv.__dict__[f] for f in self.W if f in srv.__dict__}
        blob2 = pickle.dumps(wb, protocol=5)
        client.__dict__.update(pickle.loads(blob2))
        return Result(ret=ret, up=len(blob) + psize(args), down=len(blob2) + psize(ret))


def graph_diff(new, old):
    """bytes to turn `old` into `new` (page-level for arrays, entry-level otherwise)."""
    o = dict(flatten(old)) if old is not None else {}
    b = 0
    seen = set()
    for lp, v in flatten(new):
        seen.add(lp)
        w = o.get(lp, None)
        if isinstance(v, np.ndarray):
            if isinstance(w, np.ndarray) and w.shape == v.shape and w.dtype == v.dtype:
                b += page_bytes(page_diff(v, w), v.nbytes)
            else:
                b += v.nbytes + META_B
        else:
            if lp not in o or isinstance(w, np.ndarray) or pickle.dumps(v, 5) != pickle.dumps(w, 5):
                b += psize(v) + 16
    b += ABSENT_B * sum(1 for lp in o if lp not in seen)
    return b


class Delta:
    name = "Delta"

    def __init__(self, cls, an, fields=None):
        self.cls, self.meth = cls, cls.OFFLOAD
        self.F = fields
        self.mirror = None

    def _view(self, obj):
        if self.F is None:
            return obj
        v = self.cls.__new__(self.cls)
        v.__dict__.update({f: obj.__dict__[f] for f in self.F if f in obj.__dict__})
        return v

    def call(self, client, args):
        cv = self._view(client)
        up = (psize(cv) if self.mirror is None else graph_diff(cv, self.mirror)) + psize(args)
        self.mirror = copy.deepcopy(cv)
        ret = _exec(self.cls, self.meth, self.mirror, args)
        down = graph_diff(self.mirror, cv) + psize(ret)
        client.__dict__.update(copy.deepcopy(self.mirror.__dict__))
        return Result(ret=ret, up=up, down=down)


class FieldDelta(Delta):
    name = "FieldDelta"

    def __init__(self, cls, an):
        super().__init__(cls, an, fields=sorted(an.read_fields | an.write_fields))


class Lazy:
    """On-demand DSM with page granularity; access order from the oracle trace."""
    name = "Lazy"

    def __init__(self, cls, an):
        self.cls, self.meth, self.an = cls, cls.OFFLOAD, an
        self.prev = None          # content the server holds (synced after each call)
        self.valid = {}           # lp -> page bitmap (arrays) / True (py)
        self.lf = local_fields(cls)
        self.owned = None         # server-resident fields never touched by local code (deferred)

    def call(self, client, args):
        up, faults = psize(args), 0
        if self.prev is not None:                       # invalidations caused by client writes
            po = dict(flatten(self.prev))
            for lp, v in flatten(client):
                if lp not in self.valid:
                    continue
                w = po.get(lp)
                if isinstance(v, np.ndarray):
                    if isinstance(w, np.ndarray) and w.shape == v.shape:
                        ch = page_diff(v, w)
                        if ch.any():
                            self.valid[lp] &= ~ch
                            up += RUN_B * runs(ch)
                    else:
                        del self.valid[lp]
                elif w is None or pickle.dumps(v, 5) != pickle.dumps(w, 5):
                    del self.valid[lp]
                    up += RUN_B
        recs = self.an.plan(client, args)
        for p, mode in recs:
            need = 0
            for u in resolve(client, p, mode):
                if u.kind in ("arr",):
                    a = get_lp(client, u.lp)
                    g = Geo(a)
                    pm = page_mask(g, a.nbytes, u.rows, u.cols)
                    v = self.valid.get(u.lp)
                    if v is None or v.shape != pm.shape:
                        v = self.valid[u.lp] = np.zeros(pm.shape, bool)
                        need += META_B
                    miss = pm & ~v
                    if miss.any():
                        need += page_bytes(miss, a.nbytes)
                        v |= miss
                elif u.kind in ("py", "absent"):
                    key = u.lp if u.kind == "py" else u.lp + (("k", u.key),)
                    if not self.valid.get(key, False) is True:
                        need += (psize(get_lp(client, u.lp)) if u.kind == "py" else ABSENT_B)
                        self.valid[key] = True
                elif u.kind == "rebind":
                    pass
                else:
                    if u.lp not in self.valid:
                        need += SKEL_B
                        self.valid[u.lp] = True
            if need:
                faults += 1
                up += need
        mirror = copy.deepcopy(client)
        if self.owned:
            mirror.__dict__.update(copy.deepcopy(self.owned))
        ret = _exec(self.cls, self.meth, mirror, args)
        for lp, v in flatten(mirror):                  # server-written pages are valid at both ends
            if isinstance(v, np.ndarray) and lp in self.valid and self.valid[lp].shape[0] != -(-v.nbytes // PAGE):
                del self.valid[lp]
        vis = [f for f in mirror.__dict__ if self.lf is None or f in self.lf]
        hid = [f for f in mirror.__dict__ if f not in vis]
        mv, cv = self.cls.__new__(self.cls), self.cls.__new__(self.cls)
        mv.__dict__.update({f: mirror.__dict__[f] for f in vis})
        cv.__dict__.update({f: client.__dict__[f] for f in vis if f in client.__dict__})
        down = graph_diff(mv, cv) + psize(ret)
        client.__dict__.update(copy.deepcopy(mv.__dict__))
        self.owned = {f: mirror.__dict__[f] for f in hid}
        self.prev = copy.deepcopy(client)
        return Result(ret=ret, up=up, down=down, rtt=1 + faults)

    def _owned_view(self, client):
        mv, cv = self.cls.__new__(self.cls), self.cls.__new__(self.cls)
        mv.__dict__.update(self.owned or {})
        cv.__dict__.update({f: client.__dict__[f] for f in (self.owned or {}) if f in client.__dict__})
        return mv, cv

    def finish(self, client):
        if not self.owned:
            return 0
        mv, cv = self._owned_view(client)
        b = graph_diff(mv, cv)
        client.__dict__.update(copy.deepcopy(self.owned))
        self.owned = None
        return b

    def logical_digest(self, client):
        if not self.owned:
            return digest(client)
        c = copy.copy(client)
        c.__dict__ = dict(client.__dict__)
        c.__dict__.update(self.owned)
        return digest(c)


class SAF:
    """Ours.  Flags give the ablations."""
    name = "SAF"

    def __init__(self, cls, an, cache=True, region=True, writeset=True, defer=True, name=None):
        self.cls, self.meth, self.an = cls, cls.OFFLOAD, an
        self.cache, self.region, self.writeset, self.defer = cache, region, writeset, defer and cache
        self.lf = local_fields(cls) if defer else None
        self.owned = {}           # lp -> 'all' | element mask : server-resident results (deferred write-back)
        if name:
            self.name = name
        self.reset()

    def reset(self):
        self.mirror = None
        self.valid = {}           # lp -> block bitmap
        self.pyv = {}             # lp -> pickled value held by server
        self.skel = set()

    # -------------------------------------------------- server mirror construction
    def _ensure(self, client, lp):
        """create skeleton containers along lp (excluding the leaf); returns bytes."""
        b = 0
        m, c = self.mirror, client
        for i, (kind, k) in enumerate(lp[:-1]):
            cc = getattr(c, k) if kind == "a" else dict.__getitem__(c, k)
            if kind == "a":
                has = k in m.__dict__
                mm = m.__dict__.get(k)
            else:
                has = dict.__contains__(m, k)
                mm = dict.__getitem__(m, k) if has else None
            if not has:
                if isinstance(cc, dict):
                    mm = PartialDict()
                elif is_inst(cc):
                    mm = type(cc).__new__(type(cc))
                else:
                    raise RuntimeError("non-container on path")
                if kind == "a":
                    m.__dict__[k] = mm
                else:
                    dict.__setitem__(m, k, mm)
                b += SKEL_B
            m, c = mm, cc
        return b

    def _mget(self, lp):
        try:
            return get_lp(self.mirror, lp)
        except (KeyError, AttributeError):
            return None

    def _ship_array(self, client, u, need_mask_fn):
        if u.lp in self.owned:                       # server holds the authoritative copy
            return 0
        a = get_lp(client, u.lp)
        g = Geo(a)
        b = self._ensure(client, u.lp)
        m = self._mget(u.lp)
        if not isinstance(m, np.ndarray) or m.shape != a.shape or m.dtype != a.dtype:
            m = np.empty_like(a)
            if m.dtype.kind == "f":
                m.fill(np.nan)
            else:
                m.view(np.uint8)[...] = np.random.default_rng(0).integers(0, 256, m.nbytes, np.uint8).reshape(m.view(np.uint8).shape)
            set_lp(self.mirror, u.lp, m)
            self.valid[u.lp] = np.zeros((g.nbr, g.nbc), bool)
            b += META_B
        need = need_mask_fn(g)
        if not need.any():
            return b
        v = self.valid[u.lp]
        rb = np.flatnonzero(need.any(1))
        cb = np.flatnonzero(need.any(0))
        if g.nbc == 1 and len(rb) < 0.25 * (rb[-1] - rb[0] + 1):      # sparse rows: fancy-index path
            rows = (rb[:, None] * g.br + np.arange(g.br)[None, :]).ravel()
            rows = rows[rows < g.rows]
            c3, m3 = g.v3(a), g.v3(m)
            drow = (c3[rows] != m3[rows]).reshape(len(rows), -1).any(1)
            dblk = np.zeros(g.nbr, bool)
            dblk[rows[drow] // g.br] = True
            stale = need & (~v | dblk[:, None])
            if stale.any():
                sr = np.flatnonzero(stale[:, 0])
                srows = (sr[:, None] * g.br + np.arange(g.br)[None, :]).ravel()
                srows = srows[srows < g.rows]
                m3[srows] = c3[srows]
                b += int((stale * g.bbytes).sum()) + RUN_B * runs(stale)
            v |= need
            return b
        r0, r1 = rb[0] * g.br, min(g.rows, (rb[-1] + 1) * g.br)
        c0, c1 = cb[0] * g.kc, min(g.cols, (cb[-1] + 1) * g.kc)
        c3, m3 = g.v3(a), g.v3(m)
        dif = (c3[r0:r1, c0:c1] != m3[r0:r1, c0:c1]).any(2)
        R, C = dif.shape
        pr, pc = (-R) % g.br, (-C) % g.kc
        if pr or pc:
            dif = np.pad(dif, ((0, pr), (0, pc)))
        dblk = dif.reshape(dif.shape[0] // g.br, g.br, dif.shape[1] // g.kc, g.kc).any((1, 3))
        sub = (slice(rb[0], rb[-1] + 1), slice(cb[0], cb[-1] + 1))
        stale = np.zeros_like(need)
        stale[sub] = need[sub] & (~v[sub] | dblk)
        if stale.any():
            em = np.repeat(np.repeat(stale[sub], g.br, 0), g.kc, 1)[:R, :C]
            m3[r0:r1, c0:c1][em] = c3[r0:r1, c0:c1][em]
            b += int((stale * g.bbytes).sum()) + RUN_B * runs(stale)
        v |= need
        return b

    def call(self, client, args):
        if not self.cache or self.mirror is None:
            if not self.cache:
                self.reset()
            self.mirror = type(client).__new__(type(client))
        import gc
        gc_on = gc.isenabled()
        gc.disable()
        t0 = time.perf_counter()
        recs = self.an.plan(client, args)
        us = units_of(client, recs)
        t_plan = time.perf_counter() - t0
        if gc_on:
            gc.enable()
        up = psize(args)
        writes = []
        arr_need = {}                                   # lp -> (first unit, [masks or 'all'])
        for u in us:
            if not self.region and u.kind == "arr" and u.mode != "m":
                if u.rows is not None or u.cols is not None:
                    u.exact = False                     # widened write: old contents must be uploaded
                u.rows = u.cols = None
            if u.mode in ("w", "rw"):
                writes.append(u)
            if u.kind == "arr":
                upload = u.mode in ("r", "rw") or not u.exact or (not self.writeset)
                ent = arr_need.setdefault(u.lp, [u, []])
                if upload and u.mode != "m":
                    if (not self.writeset and u.mode in ("w", "rw")) or (u.rows is None and u.cols is None):
                        ent[1].append("all")
                    else:
                        ent[1].append(u)
            elif u.kind == "py":
                if u.mode == "w" or u.lp in self.owned:
                    continue
                v = get_lp(client, u.lp)
                pv = pickle.dumps(v, 5)
                if self.pyv.get(u.lp) != pv:
                    up += self._ensure(client, u.lp) + len(pv)
                    set_lp(self.mirror, u.lp, copy.deepcopy(v))
                    self.pyv[u.lp] = pv
            elif u.kind == "absent":
                key = u.lp + (("k", u.key),)
                if key not in self.skel:
                    up += self._ensure(client, key) + ABSENT_B
                    get_lp(self.mirror, u.lp).absent.add(u.key)
                    self.skel.add(key)
                    self.pyv.pop(key, None)
            elif u.kind in ("dictall", "inst"):
                if u.lp not in self.skel:
                    up += self._ensure(client, u.lp + (("a", "_"),))
                    self.skel.add(u.lp)
                if u.kind == "dictall" and u.mode != "w":
                    md = self._mget(u.lp)
                    if isinstance(md, PartialDict):
                        md.complete = True
            elif u.kind == "rebind":
                if u.lp and u.lp[:-1]:
                    up += self._ensure(client, u.lp)

        def union(g, lst):
            msk = np.zeros((g.nbr, g.nbc), bool)
            for x in lst:
                if x == "all":
                    msk[:] = True
                    break
                msk |= block_mask(g, x.rows, x.cols)
            return msk

        for lp, (u0, lst) in arr_need.items():
            up += self._ship_array(client, u0, lambda g, lst=lst: union(g, lst))
        # ---------------------------------------------- remote execution
        faults = 0
        try:
            ret = _exec(self.cls, self.meth, self.mirror, args)
        except (Fault, AttributeError) as e:          # analysis miss -> conservative recovery
            faults = 1
            self.mirror = copy.deepcopy(client)
            up += psize(client)
            ret = _exec(self.cls, self.meth, self.mirror, args)
            self.valid, self.pyv = {}, {}
            client.__dict__.update(copy.deepcopy(self.mirror.__dict__))
            self.reset()
            return Result(ret=ret, up=up, down=psize(client) + psize(ret), t_plan=t_plan, faults=faults,
                          fallback=True)
        # ---------------------------------------------- write-set write-back
        down = psize(ret)
        done = set()
        for u in writes:
            if self.defer and u.lp and not _visible(u.lp, self.lf):
                if u.kind == "arr" and self.writeset and not (u.rows is None and u.cols is None) \
                        and not isinstance(self.owned.get(u.lp), str):
                    m = get_lp(self.mirror, u.lp)
                    g = Geo(m)
                    em = self.owned.get(u.lp)
                    if em is None:
                        em = np.zeros((g.rows, g.cols), bool)
                    em[np.ix_(np.arange(g.rows) if u.rows is None else u.rows,
                              np.arange(g.cols) if u.cols is None else u.cols)] = True
                    self.owned[u.lp] = em
                else:
                    self.owned[u.lp] = "all"
                continue
            if u.kind == "arr":
                m = get_lp(self.mirror, u.lp)
                c = get_lp(client, u.lp)
                if (not self.writeset) or (u.rows is None and u.cols is None):
                    if (u.lp, None) in done:
                        continue
                    done.add((u.lp, None))
                    c[...] = m
                    down += m.nbytes
                    g = Geo(m)
                    self.valid[u.lp] = np.ones((g.nbr, g.nbc), bool)
                    continue
                key = (u.lp, None if u.rows is None else u.rows.tobytes(), None if u.cols is None else u.cols.tobytes())
                if key in done:
                    continue
                done.add(key)
                if c.ndim <= 1:
                    ix = u.rows
                else:
                    ix = (slice(None) if u.rows is None else u.rows, slice(None) if u.cols is None else u.cols)
                    if u.rows is not None and u.cols is not None:
                        ix = np.ix_(u.rows, u.cols)
                data = m[ix]
                c[ix] = data
                down += data.nbytes + RUN_B * (1 + (0 if u.rows is None else runs(np.diff(u.rows) == 1)))
            elif u.kind in ("rebind", "py"):
                if u.lp in done:
                    continue
                done.add(u.lp)
                nv = self._mget(u.lp)
                try:
                    ov = get_lp(client, u.lp)
                except (KeyError, AttributeError):
                    ov = None
                same = isinstance(ov, np.ndarray) and isinstance(nv, np.ndarray) and ov.shape == nv.shape                     and ov.dtype == nv.dtype
                set_lp(client, u.lp, copy.deepcopy(nv))
                if isinstance(nv, np.ndarray):
                    down += nv.nbytes + (RUN_B if same else META_B)
                    g = Geo(nv)
                    self.valid[u.lp] = np.ones((g.nbr, g.nbc), bool)
                else:
                    pv = pickle.dumps(nv, 5)
                    down += len(pv)
                    if is_inst(nv) or isinstance(nv, dict):
                        for k in [k for k in self.valid if k[:len(u.lp)] == u.lp]:
                            del self.valid[k]
                    else:
                        self.pyv[u.lp] = pv
        return Result(ret=ret, up=up, down=down, t_plan=t_plan, faults=faults)

    def _apply_owned(self, target):
        b = 0
        for lp, em in self.owned.items():
            nv = get_lp(self.mirror, lp)
            if isinstance(em, str) or not isinstance(nv, np.ndarray):
                set_lp(target, lp, copy.deepcopy(nv))
                b += (nv.nbytes + RUN_B) if isinstance(nv, np.ndarray) else psize(nv)
            else:
                g = Geo(nv)
                c3, m3 = g.v3(get_lp(target, lp)), g.v3(nv)
                c3[em] = m3[em]
                b += int(em.sum()) * g.u + RUN_B * runs(em)
        return b

    def finish(self, client):
        b = self._apply_owned(client)
        for lp in self.owned:
            v = get_lp(self.mirror, lp)
            if isinstance(v, np.ndarray):
                g = Geo(v)
                self.valid[lp] = np.ones((g.nbr, g.nbc), bool)
        self.owned = {}
        return b

    def logical_digest(self, client):
        if not self.owned:
            return digest(client)
        c = copy.deepcopy(client)
        self._apply_owned(c)
        return digest(c)


STRATEGIES = {
    "Full": Full, "FieldPrune": FieldPrune, "Delta": Delta, "FieldDelta": FieldDelta, "Lazy": Lazy,
    "SAF": SAF,
    "SAF-noCache": lambda c, a: SAF(c, a, cache=False, name="SAF-noCache"),
    "SAF-noRegion": lambda c, a: SAF(c, a, region=False, name="SAF-noRegion"),
    "SAF-noWriteSet": lambda c, a: SAF(c, a, writeset=False, name="SAF-noWriteSet"),
    "SAF-noDefer": lambda c, a: SAF(c, a, defer=False, name="SAF-noDefer"),
}
