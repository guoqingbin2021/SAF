"""Access-plan slicing: static analysis that turns an offloaded method into a lightweight
*access plan*.  Executed on the client with the concrete arguments, the plan enumerates the
exact state regions (object fields, dict keys, array sub-regions) the method will read/write,
without performing the method's heavy computation.

Soundness strategy
  * every state access of the method is recorded (reads, key reads, writes, read-writes);
  * index expressions are re-computed on the client when their backward slice is light;
  * otherwise they are *widened* (whole dimension / all keys / index-of-index -> element set);
  * loops/branches whose control is opaque are over-approximated (body executed once with
    loop-carried variables widened; both branches recorded).
"""
import ast
import inspect
import textwrap
import time
import types

import numpy as np

HEAVY_FUNCS = {"dot", "matmul", "einsum", "tensordot", "inner", "outer", "kron", "convolve", "correlate",
               "sort", "argsort", "partition", "argpartition", "percentile", "quantile", "median", "lexsort",
               "inv", "solve", "svd", "eig", "eigh", "lstsq", "cholesky", "qr", "pinv", "det",
               "fft", "rfft", "irfft", "ifft", "fft2", "ifft2", "sliding_window_view", "pad", "histogram",
               "cumsum", "cumprod", "unique"}
HEAVY_MODULES = {"linalg", "fft"}
MUTATORS = {"append", "extend", "insert", "pop", "remove", "clear", "update", "setdefault", "sort", "reverse",
            "fill", "resize", "put", "itemset", "popitem", "add", "discard", "__setitem__"}
META_ATTRS = {"shape", "dtype", "ndim", "size", "itemsize", "nbytes"}


class _All:
    def __repr__(self):
        return "ALL"


ALL = _All()


class Vals:
    """Index-of-index widening: the accessed elements are a subset of these values."""
    def __init__(self, v):
        self.v = np.unique(np.asarray(v).ravel())


class Unsupported(Exception):
    pass


# ============================================================================ recorder (plan runtime)
class Recorder:
    def __init__(self, obj):
        self.obj = obj
        self.recs = []

    @staticmethod
    def pa(p, a):
        return p + (("a", a),)

    @staticmethod
    def ps(p, i):
        return p + (("s", i),)

    def resolve(self, p):
        cur = self.obj
        for kind, v in p:
            cur = getattr(cur, v) if kind == "a" else cur[v]
        return cur

    def rd(self, p, mode="r"):
        self.recs.append((p, mode))
        return self.resolve(p)

    def rec(self, p, mode="r"):
        self.recs.append((p, mode))

    def key(self, p, k):
        self.recs.append((p + (("s", k),), "k"))

    def get(self, p, k, d=None):
        self.recs.append((p + (("s", k),), "k"))
        return self.resolve(p).get(k, d)

    def has(self, p, k):
        self.recs.append((p + (("s", k),), "k"))
        return k in self.resolve(p)

    def meta(self, p, a):
        self.recs.append((p, "m"))
        return getattr(self.resolve(p), a)

    def length(self, p):
        o = self.resolve(p)
        self.recs.append((p, "m" if isinstance(o, np.ndarray) else "r"))
        return len(o)

    @staticmethod
    def vals(w):
        return Vals(w)


# ============================================================================ helpers on the AST
def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _call_name(func):
    if isinstance(func, ast.Name):
        return func.id, []
    if isinstance(func, ast.Attribute):
        chain = []
        cur = func
        while isinstance(cur, ast.Attribute):
            chain.append(cur.attr)
            cur = cur.value
        return func.attr, chain
    return None, []


def _N(name, ctx=None):
    return ast.Name(id=name, ctx=ctx or ast.Load())


def _call(fn, *args):
    if "." in fn:
        obj, meth = fn.split(".")
        f = ast.Attribute(value=_N(obj), attr=meth, ctx=ast.Load())
    else:
        f = _N(fn)
    return ast.Call(func=f, args=list(args), keywords=[])


def _const(v):
    return ast.Constant(value=v)


def _stmt(e):
    return ast.Expr(value=e)


class Analyzer:
    """Builds the access plan of `func` (an unbound method)."""

    def __init__(self, func):
        t0 = time.perf_counter()
        self.func = func
        src = textwrap.dedent(inspect.getsource(func))
        self.fdef = ast.parse(src).body[0]
        self.params = [a.arg for a in self.fdef.args.args]
        self.S = self.params[0]
        self.glob = func.__globals__
        self.fallback = False
        self.read_fields, self.write_fields = set(), set()
        try:
            self._prepass()
            self.plan_src = self._build()
            code = compile(self.plan_src, f"<plan:{func.__qualname__}>", "exec")
            ns = dict(self.glob)
            ns.update(_ROOT=(), _ALL=ALL, np=np)
            exec(code, ns)
            self._plan = ns["__plan__"]
        except Unsupported as e:          # conservative fallback: whole state, read-write
            self.fallback = True
            self.fallback_reason = str(e)
            self.plan_src = "# fallback: whole state"
            self._plan = None
        self.analysis_time = time.perf_counter() - t0

    # ------------------------------------------------------------------ public
    def plan(self, obj, args):
        r = Recorder(obj)
        if self._plan is None:
            r.rec((), "rw")
        else:
            self._plan(r, *args)
        return r.recs

    # ------------------------------------------------------------------ pre-pass
    def _rooted(self, e, aliases):
        if isinstance(e, ast.Name):
            return e.id == self.S or e.id in aliases
        if isinstance(e, ast.Attribute):
            return e.attr not in META_ATTRS and self._rooted(e.value, aliases)
        if isinstance(e, ast.Subscript):
            return self._rooted(e.value, aliases)
        return False

    def _is_user_func(self, name):
        f = self.glob.get(name)
        return isinstance(f, types.FunctionType)

    def _user_func_heavy(self, name, seen=None):
        seen = seen or set()
        if name in seen:
            return False
        seen.add(name)
        f = self.glob.get(name)
        try:
            tree = ast.parse(textwrap.dedent(inspect.getsource(f)))
        except (OSError, TypeError):
            return True
        for n in ast.walk(tree):
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.MatMult):
                return True
            if isinstance(n, (ast.For, ast.While)):
                return True
            if isinstance(n, ast.Call):
                nm, chain = _call_name(n.func)
                if nm in HEAVY_FUNCS or HEAVY_MODULES & set(chain):
                    return True
                if nm and self._is_user_func(nm) and self._user_func_heavy(nm, seen):
                    return True
        return False

    def _heavy(self, e):
        for n in ast.walk(e):
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.MatMult):
                return True
            if isinstance(n, ast.Lambda):
                return True
            if isinstance(n, ast.Call):
                nm, chain = _call_name(n.func)
                if nm in HEAVY_FUNCS or HEAVY_MODULES & set(chain):
                    return True
                if nm in MUTATORS and isinstance(n.func, ast.Attribute) and self._rooted(n.func.value, self.alias_cand):
                    return True
                if nm and isinstance(n.func, ast.Name) and self._is_user_func(nm) and self._user_func_heavy(nm):
                    return True
                if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                        and n.func.value.id == self.S:
                    return True                       # self.method(...) call
        return False

    def _prepass(self):
        body = self.fdef.body
        # 1. alias candidates (names ever bound to a state path)
        self.alias_cand = set()
        changed = True
        while changed:
            changed = False
            for n in ast.walk(self.fdef):
                if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    if self._rooted(n.value, self.alias_cand) and n.targets[0].id not in self.alias_cand:
                        self.alias_cand.add(n.targets[0].id)
                        changed = True
        # 2. assignments with control context
        self.assigns = {}      # name -> list of (rhs_names, heavy, ctx)

        def add(name, rhs_nodes, ctx):
            nm, hv = set(), False
            for r in rhs_nodes:
                nm |= _names(r)
                hv = hv or self._heavy(r)
            self.assigns.setdefault(name, []).append((nm, hv, ctx))

        def targets_of(t):
            if isinstance(t, ast.Name):
                return [t.id]
            if isinstance(t, (ast.Tuple, ast.List)):
                return [x for e in t.elts for x in targets_of(e)]
            if isinstance(t, ast.Starred):
                return targets_of(t.value)
            return []

        def comp_walk(node, ctx):
            for n in ast.walk(node):
                if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
                    for g in n.generators:
                        for nm in targets_of(g.target):
                            add(nm, [g.iter], ctx)

        def walk(stmts, ctx):
            for s in stmts:
                for e in ast.iter_child_nodes(s):
                    if isinstance(e, ast.expr):
                        comp_walk(e, ctx)
                if isinstance(s, ast.Assign):
                    for t in s.targets:
                        for nm in targets_of(t):
                            add(nm, [s.value], ctx)
                        if isinstance(t, (ast.Subscript, ast.Attribute)) and not self._rooted(t, self.alias_cand):
                            base = t
                            while isinstance(base, (ast.Subscript, ast.Attribute)):
                                base = base.value
                            if isinstance(base, ast.Name):
                                add(base.id, [s.value, t], ctx)
                elif isinstance(s, ast.AugAssign):
                    t = s.target
                    base = t
                    while isinstance(base, (ast.Subscript, ast.Attribute)):
                        base = base.value
                    if isinstance(base, ast.Name) and not self._rooted(t, self.alias_cand):
                        add(base.id, [s.value, t], ctx)
                elif isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and \
                        isinstance(s.value.func, ast.Attribute) and isinstance(s.value.func.value, ast.Name) and \
                        s.value.func.attr in MUTATORS and not self._rooted(s.value.func.value, self.alias_cand):
                    add(s.value.func.value.id, s.value.args, ctx)
                elif isinstance(s, ast.For):
                    for nm in targets_of(s.target):
                        add(nm, [s.iter], ctx)
                    walk(s.body, ctx + [("for", s.iter)])
                    walk(s.orelse, ctx)
                elif isinstance(s, ast.While):
                    walk(s.body, ctx + [("while", s.test)])
                    walk(s.orelse, ctx)
                elif isinstance(s, ast.If):
                    walk(s.body, ctx + [("if", s.test)])
                    walk(s.orelse, ctx + [("if", s.test)])
                elif isinstance(s, (ast.With, ast.Try)):
                    walk(s.body, ctx)
                    for h in getattr(s, "handlers", []):
                        walk(h.body, ctx)
                    walk(getattr(s, "orelse", []), ctx)
                    walk(getattr(s, "finalbody", []), ctx)
                elif isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Global,
                                    ast.Nonlocal, ast.AsyncFor, ast.AsyncWith)):
                    raise Unsupported(type(s).__name__)

        walk(body, [])
        # 3. index uses (seed of the backward slice)
        seed = set()
        for n in ast.walk(self.fdef):
            if isinstance(n, ast.Subscript) and self._rooted(n.value, self.alias_cand):
                seed |= _names(n.slice)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and \
                    self._rooted(n.func.value, self.alias_cand) and n.func.attr == "get" and n.args:
                seed |= _names(n.args[0])
            if isinstance(n, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in n.ops) and \
                    any(self._rooted(c, self.alias_cand) for c in n.comparators):
                seed |= _names(n.left)
            if isinstance(n, (ast.For, ast.If)):
                inner = n.body + n.orelse
                if any(self._rooted(x, self.alias_cand) for st in inner for x in ast.walk(st)
                       if isinstance(x, (ast.Attribute, ast.Subscript, ast.Name))):
                    seed |= _names(n.iter if isinstance(n, ast.For) else n.test)
            if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
                for g in n.generators:
                    seed |= _names(g.iter)
        # 4. opaque variables (fixpoint)
        opaque = set()
        changed = True
        while changed:
            changed = False
            for v, lst in self.assigns.items():
                if v in opaque or v in self.alias_cand:
                    continue
                for nm, hv, ctx in lst:
                    bad = hv or bool(nm & opaque)
                    for kind, c in ctx:
                        if kind == "while" or self._heavy(c) or (_names(c) & opaque):
                            bad = True
                    if bad:
                        opaque.add(v)
                        changed = True
                        break
        self.opaque = opaque
        locals_ = set(self.assigns) | set(self.params[1:])
        needed = {x for x in seed if x in locals_}
        work = list(needed)
        while work:
            v = work.pop()
            for nm, _, ctx in self.assigns.get(v, []):
                for c in ctx:
                    nm = nm | _names(c[1])
                for x in nm:
                    if x in locals_ and x not in needed and x not in self.opaque:
                        needed.add(x)
                        work.append(x)
        self.needed = needed - self.alias_cand

    # ------------------------------------------------------------------ plan generation
    def _light(self, e):
        return not self._heavy(e) and not (_names(e) & self.opaque)

    def _path(self, e):
        if isinstance(e, ast.Name):
            if e.id == self.S:
                return _N("_ROOT")
            return _N(e.id)
        if isinstance(e, ast.Attribute):
            if isinstance(e.value, ast.Name) and e.value.id == self.S:
                self.read_fields.add(e.attr)
            return _call("_R.pa", self._path(e.value), _const(e.attr))
        if isinstance(e, ast.Subscript):
            return _call("_R.ps", self._path(e.value), self._idx(e.slice))
        raise Unsupported("path")

    def _idx(self, s):
        if self._light(s):
            return self._conv(s)
        if isinstance(s, ast.Tuple):
            return ast.Tuple(elts=[self._idx(x) for x in s.elts], ctx=ast.Load())
        self.pending += self._recs(s)
        if isinstance(s, ast.Slice):
            return _call("slice", _const(None))
        if isinstance(s, ast.Subscript) and self._light(s.value):
            return _call("_R.vals", self._tx(s.value))
        return _N("_ALL")

    def _conv(self, s):
        if isinstance(s, ast.Tuple):
            return ast.Tuple(elts=[self._conv(x) for x in s.elts], ctx=ast.Load())
        if isinstance(s, ast.Slice):
            return _call("slice", *[self._tx(x) if x is not None else _const(None)
                                    for x in (s.lower, s.upper, s.step)])
        return self._tx(s)

    def _tx(self, e):
        """Value-computing transform for light, kept expressions."""
        an = self

        class T(ast.NodeTransformer):
            def visit_Call(self, n):
                f = n.func
                if isinstance(f, ast.Attribute) and an._rooted(f.value, an.cur_alias):
                    p = an._path(f.value)
                    args = [self.visit(a) for a in n.args]
                    if f.attr == "get":
                        return _call("_R.get", p, *args)
                    if f.attr in MUTATORS:
                        raise Unsupported("mutating call in kept expression")
                    return ast.Call(func=ast.Attribute(value=_call("_R.rd", p), attr=f.attr, ctx=ast.Load()),
                                    args=args, keywords=[self.visit(k) for k in n.keywords])
                if isinstance(f, ast.Name) and f.id == "len" and n.args and an._rooted(n.args[0], an.cur_alias):
                    return _call("_R.length", an._path(n.args[0]))
                return self.generic_visit(n)

            def visit_Attribute(self, n):
                if an._rooted(n.value, an.cur_alias):
                    if n.attr in META_ATTRS:
                        return _call("_R.meta", an._path(n.value), _const(n.attr))
                    return _call("_R.rd", an._path(n))
                return self.generic_visit(n)

            def visit_Subscript(self, n):
                if an._rooted(n.value, an.cur_alias):
                    return _call("_R.rd", an._path(n))
                return self.generic_visit(n)

            def visit_Name(self, n):
                if isinstance(n.ctx, ast.Load) and (n.id == an.S or n.id in an.cur_alias):
                    return _call("_R.rd", an._path(n))
                return n

            def visit_Compare(self, n):
                if len(n.ops) == 1 and isinstance(n.ops[0], (ast.In, ast.NotIn)) and \
                        an._rooted(n.comparators[0], an.cur_alias):
                    r = _call("_R.has", an._path(n.comparators[0]), self.visit(n.left))
                    return r if isinstance(n.ops[0], ast.In) else ast.UnaryOp(op=ast.Not(), operand=r)
                return self.generic_visit(n)

        import copy
        return T().visit(copy.deepcopy(e))

    def _recs(self, e):
        """Record-only statements for the state accesses inside a dropped expression."""
        out = []
        an = self

        def mutates_param(fname, pos):
            f = self.glob.get(fname)
            try:
                tree = ast.parse(textwrap.dedent(inspect.getsource(f))).body[0]
            except (OSError, TypeError, IndexError):
                return True
            if pos >= len(tree.args.args):
                return True
            p = tree.args.args[pos].arg
            for n in ast.walk(tree):
                if isinstance(n, (ast.Assign, ast.AugAssign)):
                    ts = n.targets if isinstance(n, ast.Assign) else [n.target]
                    for t in ts:
                        if isinstance(t, (ast.Subscript, ast.Attribute)) and p in _names(t):
                            return True
                        if isinstance(n, ast.AugAssign) and isinstance(t, ast.Name) and t.id == p:
                            return True
                if isinstance(n, ast.keyword) and n.arg == "out":
                    return True
            return False

        def visit(n, mode="r"):
            if isinstance(n, ast.Call):
                f = n.func
                if isinstance(f, ast.Attribute) and an._rooted(f.value, an.cur_alias):
                    p = an._path(f.value)
                    if f.attr == "get" and n.args:
                        out.append(_stmt(_call("_R.key", p, an._idx(n.args[0]))))
                        for a in n.args[1:]:
                            visit(a)
                    else:
                        out.append(_stmt(_call("_R.rec", p, _const("rw" if f.attr in MUTATORS else "r"))))
                        for a in n.args:
                            visit(a)
                        for k in n.keywords:
                            visit(k.value)
                    return
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == an.S:
                    raise Unsupported("self-method call")
                if isinstance(f, ast.Name) and an._is_user_func(f.id):
                    for i, a in enumerate(n.args):
                        if an._rooted(a, an.cur_alias):
                            out.append(_stmt(_call("_R.rec", an._path(a),
                                                   _const("rw" if mutates_param(f.id, i) else "r"))))
                        else:
                            visit(a)
                    for k in n.keywords:
                        visit(k.value)
                    return
                if isinstance(f, ast.Name) and f.id == "len" and n.args and an._rooted(n.args[0], an.cur_alias):
                    out.append(_stmt(_call("_R.length", an._path(n.args[0]))))
                    return
                for k in n.keywords:
                    if k.arg == "out" and an._rooted(k.value, an.cur_alias):
                        out.append(_stmt(_call("_R.rec", an._path(k.value), _const("rw"))))
                visit(f)
                for a in n.args:
                    visit(a)
                for k in n.keywords:
                    if not (k.arg == "out" and an._rooted(k.value, an.cur_alias)):
                        visit(k.value)
                return
            if isinstance(n, ast.Attribute) and an._rooted(n.value, an.cur_alias):
                if n.attr in META_ATTRS:
                    out.append(_stmt(_call("_R.rec", an._path(n.value), _const("m"))))
                else:
                    out.append(_stmt(_call("_R.rec", an._path(n), _const(mode))))
                return
            if isinstance(n, (ast.Subscript, ast.Name)) and an._rooted(n, an.cur_alias):
                out.append(_stmt(_call("_R.rec", an._path(n), _const(mode))))
                return
            if isinstance(n, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in n.ops) and \
                    an._rooted(n.comparators[0], an.cur_alias):
                out.append(_stmt(_call("_R.key", an._path(n.comparators[0]), an._idx(n.left))))
                return
            if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
                inner_saved = len(out)
                for g in n.generators:
                    visit(g.iter)
                body = []
                saved = out[:]
                del out[:]
                if isinstance(n, ast.DictComp):
                    visit(n.key)
                    visit(n.value)
                else:
                    visit(n.elt)
                for g in n.generators:
                    for c in g.ifs:
                        visit(c)
                body = out[:]
                out[:] = saved
                if body:
                    stmts = body
                    for g in reversed(n.generators):
                        if an._light(g.iter):
                            stmts = [ast.For(target=g.target, iter=an._tx(g.iter), body=stmts, orelse=[])]
                        # opaque iterator: targets are opaque, body once
                    out.extend(stmts)
                return
            if isinstance(n, ast.Lambda):
                raise Unsupported("lambda")
            for c in ast.iter_child_nodes(n):
                if isinstance(c, ast.expr):
                    visit(c)
                elif isinstance(c, ast.keyword):
                    visit(c.value)
                elif isinstance(c, ast.comprehension):
                    visit(c.iter)

        visit(e)
        return out

    def _flush(self, stmts):
        p, self.pending = self.pending, []
        return p + stmts

    def _gen(self, stmts, light_ctx=True):
        out = []
        for s in stmts:
            self.pending = []
            if isinstance(s, ast.Assign):
                res = []
                for t in s.targets:
                    if isinstance(t, ast.Name):
                        v = t.id
                        if self._rooted(s.value, self.cur_alias):
                            self.cur_alias.add(v)
                            res.append(ast.Assign(targets=[_N(v, ast.Store())], value=self._path(s.value)))
                            continue
                        if v in self.needed and v not in self.opaque and self._light(s.value):
                            res.append(ast.Assign(targets=[_N(v, ast.Store())], value=self._tx(s.value)))
                        else:
                            res += self._recs(s.value)
                        self.cur_alias.discard(v)
                    elif isinstance(t, (ast.Tuple, ast.List)):
                        nms = [x.id for x in ast.walk(t) if isinstance(x, ast.Name)]
                        if any(x in self.needed for x in nms) and self._light(s.value) and \
                                not any(x in self.opaque for x in nms):
                            res.append(ast.Assign(targets=[t], value=self._tx(s.value)))
                        else:
                            res += self._recs(s.value)
                        for x in nms:
                            self.cur_alias.discard(x)
                    elif self._rooted(t, self.cur_alias):
                        res += self._recs(s.value)
                        self._note_write(t)
                        res.append(_stmt(_call("_R.rec", self._path(t), _const("w"))))
                    else:                                   # write into a local container
                        base = t
                        while isinstance(base, (ast.Subscript, ast.Attribute)):
                            base = base.value
                        if isinstance(base, ast.Name) and base.id in self.needed and base.id not in self.opaque \
                                and self._light(s.value) and self._light(t):
                            res.append(ast.Assign(targets=[self._tx_store(t)], value=self._tx(s.value)))
                        else:
                            res += self._recs(s.value) + self._recs_target(t)
                out += self._flush(res)
            elif isinstance(s, ast.AugAssign):
                t = s.target
                if self._rooted(t, self.cur_alias):
                    res = self._recs(s.value)
                    self._note_write(t)
                    res.append(_stmt(_call("_R.rec", self._path(t), _const("rw"))))
                elif isinstance(t, ast.Name) and t.id in self.needed and t.id not in self.opaque \
                        and self._light(s.value):
                    res = [ast.AugAssign(target=_N(t.id, ast.Store()), op=s.op, value=self._tx(s.value))]
                else:
                    res = self._recs(s.value) + self._recs_target(t)
                out += self._flush(res)
            elif isinstance(s, ast.Expr):
                v = s.value
                if isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) and isinstance(v.func.value, ast.Name) \
                        and v.func.attr in MUTATORS and v.func.value.id in self.needed \
                        and v.func.value.id not in self.opaque and self._light(v):
                    out += self._flush([_stmt(self._tx(v))])
                else:
                    out += self._flush(self._recs(v))
            elif isinstance(s, ast.Return):
                out += self._flush(self._recs(s.value) if s.value is not None else [])
            elif isinstance(s, ast.For):
                if self._rooted(s.iter, self.cur_alias):
                    raise Unsupported("iteration over state container")
                light = self._light(s.iter)
                body = self._gen(s.body, light_ctx and light)
                orelse = self._gen(s.orelse, light_ctx)
                self.pending = []
                pre = self._recs(s.iter) if not light else []
                if body:
                    if light:
                        loop = ast.For(target=s.target, iter=self._tx(s.iter), body=body, orelse=[])
                        out += self._flush(pre + [loop]) + orelse
                    else:
                        out += self._flush(pre) + body + orelse
                else:
                    out += self._flush(pre + (self._recs(s.iter) if light else [])) + orelse
            elif isinstance(s, ast.While):
                body = self._gen(s.body, False)
                orelse = self._gen(s.orelse, False)
                self.pending = []
                pre = self._recs(s.test)
                out += self._flush(pre) + body + orelse
            elif isinstance(s, ast.If):
                light = self._light(s.test)
                body = self._gen(s.body, light_ctx and light)
                orelse = self._gen(s.orelse, light_ctx and light)
                self.pending = []
                if (body or orelse) and light:
                    test = self._tx(s.test)
                    out += self._flush([ast.If(test=test, body=body or [ast.Pass()], orelse=orelse)])
                else:
                    out += self._flush(self._recs(s.test)) + body + orelse
            elif isinstance(s, (ast.Break, ast.Continue)):
                if light_ctx:
                    out.append(s)
            elif isinstance(s, (ast.Pass,)):
                pass
            elif isinstance(s, (ast.Assert, ast.Raise)):
                for c in ast.iter_child_nodes(s):
                    if isinstance(c, ast.expr):
                        out += self._flush(self._recs(c))
            elif isinstance(s, (ast.With, ast.Try)):
                for c in getattr(s, "items", []):
                    out += self._flush(self._recs(c.context_expr))
                out += self._gen(s.body, light_ctx)
                for h in getattr(s, "handlers", []):
                    out += self._gen(h.body, light_ctx)
                out += self._gen(getattr(s, "orelse", []), light_ctx)
                out += self._gen(getattr(s, "finalbody", []), light_ctx)
            elif isinstance(s, ast.Delete):
                for t in s.targets:
                    if self._rooted(t, self.cur_alias):
                        self._note_write(t)
                        out += self._flush([_stmt(_call("_R.rec", self._path(t), _const("w")))])
            else:
                raise Unsupported(type(s).__name__)
        return out

    def _tx_store(self, t):
        import copy
        t2 = copy.deepcopy(t)
        if isinstance(t2, ast.Subscript):
            t2.slice = self._tx(t2.slice)
        return t2

    def _recs_target(self, t):
        out = []
        if isinstance(t, ast.Subscript):
            out += self._recs(t.slice)
            out += self._recs_target(t.value)
        elif isinstance(t, ast.Attribute):
            out += self._recs_target(t.value)
        return out

    def _note_write(self, t):
        base = t
        while isinstance(base, (ast.Subscript, ast.Attribute)):
            if isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name) and base.value.id == self.S:
                self.write_fields.add(base.attr)
            base = base.value
        if isinstance(base, ast.Name) and base.id in self.alias_cand:
            self.write_fields |= self.alias_roots.get(base.id, set(self.read_fields))

    def _build(self):
        self.cur_alias = set()
        self.pending = []
        # roots of alias candidates (for field-level write attribution)
        self.alias_roots = {}
        for n in ast.walk(self.fdef):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                    and n.targets[0].id in self.alias_cand:
                roots = set()
                cur = n.value
                while isinstance(cur, (ast.Attribute, ast.Subscript)):
                    if isinstance(cur, ast.Attribute) and isinstance(cur.value, ast.Name) and cur.value.id == self.S:
                        roots.add(cur.attr)
                    cur = cur.value
                if isinstance(cur, ast.Name) and cur.id in self.alias_roots:
                    roots |= self.alias_roots[cur.id]
                self.alias_roots[n.targets[0].id] = roots
        body = self._gen(self.fdef.body)
        if not body:
            body = [ast.Pass()]
        args = [ast.arg(arg="_R")] + [ast.arg(arg=a) for a in self.params[1:]]
        fn = ast.FunctionDef(name="__plan__", args=ast.arguments(posonlyargs=[], args=args, vararg=None,
                                                                  kwonlyargs=[], kw_defaults=[], kwarg=None,
                                                                  defaults=[]),
                             body=body, decorator_list=[], returns=None, type_params=[])
        mod = ast.Module(body=[fn], type_ignores=[])
        ast.fix_missing_locations(mod)
        # static field sets (for the field-level baseline)
        for n in ast.walk(self.fdef):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == self.S:
                self.read_fields.add(n.attr)
        return ast.unparse(mod)
