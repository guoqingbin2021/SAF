"""Region-aware serial ownership on the retained SAF mirror.

Inputs are trusted benchmark source and plain contiguous arrays.  The protocol
uses the same byte accounting and direct comparison oracle as SAF/runtime.py.
There is no extra execution of the offloaded method to obtain a plan.
"""
import ast
import inspect
import operator
from pathlib import Path
import sys
import textwrap

import numpy as np

BASE = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(BASE), str(BASE / "extended" / "oracle")]
import footprint
import runtime as rt
from direct_guard import DirectGuard


def tree(fn):
    return ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]


def attr(n, receiver):
    return (isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
            and n.value.id == receiver)


def dependencies(node, receiver, links):
    fields = set()
    for e in ast.walk(node):
        if attr(e, receiver):
            fields.add(e.attr)
        elif isinstance(e, ast.Name):
            fields.update(links.get(e.id, ()))
    return fields


def effect_conflicts(an):
    """Guard tests/indices derived from a possibly mutated field, ignoring order."""
    if an.fallback:
        return ["unsupported"]
    nodes = list(ast.walk(an.fdef))
    origin = {}
    # Propagate through ordinary assignments, including chains and tuple targets.
    last = -1
    while last != sum(map(len, origin.values())):
        last = sum(map(len, origin.values()))
        for e in nodes:
            if isinstance(e, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and e.value is not None:
                roots = dependencies(e.value, an.S, origin)
                targets = e.targets if isinstance(e, ast.Assign) else [e.target]
                for target in targets:
                    for n in ast.walk(target):
                        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                            origin.setdefault(n.id, set()).update(roots)
    sensitive = set()
    for e in nodes:
        if isinstance(e, (ast.If, ast.IfExp, ast.While)):
            expr = e.test
        elif isinstance(e, ast.Subscript):
            expr = e.slice
        elif isinstance(e, (ast.For, ast.comprehension)):
            expr = e.iter
        else:
            continue
        sensitive.update(dependencies(expr, an.S, origin))
    return sorted(an.write_fields & sensitive)


OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}


def integer_expr(node, env):
    if node is None:
        return None
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.Name) and type(env.get(node.id)) is int:
        return env[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](integer_expr(node.left, env), integer_expr(node.right, env))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -integer_expr(node.operand, env)
    raise ValueError("not an integer-only selector")


def key(node, env):
    if isinstance(node, ast.Slice):
        return slice(*(integer_expr(t, env) for t in (node.lower, node.upper, node.step)))
    if isinstance(node, ast.Tuple):
        return tuple(key(e, env) for e in node.elts)
    return integer_expr(node, env)


def plain_array(x):
    return (type(x) is np.ndarray and x.ndim in (1, 2) and x.flags.c_contiguous
            and not x.dtype.hasobject and x.size > 0)


def local_summary(cls):
    """Handle a direct indexed local step or a receiver passed to Class.method.

    No hidden writes can safely be excluded when the receiver escapes.  In the
    simple unbound forwarder case inspect the callee's fields but never assume
    its local arguments match the caller's. Other receiver escapes force eager
    visibility. The returned slices are only proposals, checked on every call.
    """
    definition = tree(cls.client_step)
    receiver, index = [p.arg for p in definition.args.args[:2]]
    parent = {child:node for node in ast.walk(definition) for child in ast.iter_child_nodes(node)}
    fields = set()
    known_all = set()
    selectors = {}
    for n in ast.walk(definition):
        if not isinstance(n, ast.Name) or n.id != receiver:
            continue
        node = parent[n]
        if attr(node, receiver):
            fields.add(node.attr)
            up = parent[node]
            if isinstance(up, ast.Call) and up.func is node:
                return None, {}, index
            if isinstance(up, ast.Subscript) and up.value is node:
                selectors.setdefault(node.attr, []).append(up.slice)
            else:
                known_all.add(node.attr)
            continue
        if (isinstance(node, ast.Call) and node.args and node.args[0] is n
                and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)):
            owner = cls.client_step.__globals__.get(node.func.value.id)
            if owner in cls.__mro__:
                callee = getattr(owner, node.func.attr, None)
                if inspect.isfunction(callee):
                    f = tree(callee)
                    s = f.args.args[0].arg
                    for outer in ast.walk(f):
                        for child in ast.iter_child_nodes(outer):
                            if isinstance(child, ast.Name) and child.id == s:
                                if not attr(outer, s):
                                    return None, {}, index
                                if callable(getattr(owner, outer.attr, None)):
                                    return None, {}, index
                                known_all.add(outer.attr)
                    continue
        return None, {}, index
    return fields | known_all, {f:v for f,v in selectors.items() if f not in known_all}, index


def prefix_writes(an, obj, args):
    """Only unconditional leading assignments with plain argument or scalar RHS.

    The caller contract excludes shared input buffers.  The result masks are
    applied at the actual transfer, never to remove write observations.
    """
    bindings = dict(zip(an.params[1:], args))
    masks = {}
    for stmt in an.fdef.body:
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets)==1):
            break
        t = stmt.targets[0]
        if not (isinstance(t, ast.Subscript) and attr(t.value, an.S)):
            break
        if not (isinstance(stmt.value, ast.Constant) or
                (isinstance(stmt.value, ast.Name) and stmt.value.id in bindings)):
            break
        a = getattr(obj, t.value.attr, None)
        if not plain_array(a):
            break
        try:
            ix = key(t.slice, bindings)
            lp = (("a", t.value.attr),)
            masks.setdefault(lp, np.zeros_like(a, dtype=bool))[ix] = True
        except (ValueError, KeyError, IndexError, TypeError, ArithmeticError):
            break
    return {lp:m.reshape(m.shape[0], -1) for lp,m in masks.items()}


class RegionSAF(rt.SAF):
    def __init__(self, cls, analyzer, *, merge=True, local=True, regional=True, ordered=True):
        super().__init__(cls, analyzer, defer=True)
        self.merge, self.ordered = merge, ordered
        self.fields, self.selectors, self.counter = local_summary(cls)
        if not local:
            self.fields, self.selectors = self.lf, {}
        if not regional:
            self.selectors = {}
        self.step_number = 0
        self.killed = {}
        self.partial_merges = self.mixed_blocks = self.kill_units = 0
        self.partial_pulls = self.pulled_bytes = 0

    def _ship_array(self, client, unit, need_mask_fn):
        lp = unit.lp
        em = self.owned.get(lp)
        killed = self.killed.get(lp)
        if isinstance(em, str) or (em is not None and not self.merge):
            return 0
        if em is None and killed is None:
            return super()._ship_array(client, unit, need_mask_fn)
        a = rt.get_lp(client, lp)
        g = rt.Geo(a)
        need = need_mask_fn(g)
        # Let the original runtime allocate metadata, but move no data here.
        meta = super()._ship_array(client, unit, lambda geom:np.zeros_like(need))
        if not need.any():
            return meta
        if em is not None:
            self.partial_merges += 1
            if self._mget(lp) is None or self._mget(lp).shape != a.shape:
                raise ValueError("Array resizing during deferred ownership")
        if killed is not None:
            self.kill_units += int(killed.sum())
        skip = killed if em is None else em if killed is None else (em | killed)
        m = rt.get_lp(self.mirror, lp)
        x, y = g.v3(a), g.v3(m)
        # Only copy client-owned cells, including for partially valid blocks.
        # Block validity is advisory; valid blocks are still compared bytewise.
        valid = self.valid[lp]
        pitch = (g.nbr*g.br, g.nbc*g.kc)
        def reduce(mask):
            padded = np.pad(mask, ((0,pitch[0]-g.rows),(0,pitch[1]-g.cols)))
            return padded.reshape(g.nbr, g.br, g.nbc, g.kc).any((1,3))
        def expand(mask):
            return mask.repeat(g.br,0).repeat(g.kc,1)[:g.rows,:g.cols]
        changed = reduce((x != y).any(2) & ~skip)
        stale = need & (~valid | changed)
        untouched = ~skip
        whole = stale & ~reduce(skip)
        partial = stale & ~whole
        fragments = expand(partial) & untouched
        transfer = expand(whole) | fragments
        if em is not None:
            self.mixed_blocks += int((partial & reduce(em) & reduce(untouched)).sum())
        y[transfer] = x[transfer]
        valid |= need
        # Two disjoint run lists: complete blocks and residual row-major cells.
        return (meta + int(g.bbytes[whole].sum()) + int(fragments.sum()) * g.u
                + rt.RUN_B * (rt.runs(whole) + rt.runs(fragments)))

    def call(self, client, args):
        self.partial_merges = self.mixed_blocks = self.kill_units = 0
        self.partial_pulls = self.pulled_bytes = 0
        self.step_number += 1
        self.killed = prefix_writes(self.an, client, args) if self.ordered else {}
        self.lf = None if self.fields is None else set(self.fields)
        local_masks = {}
        # The next local step counter is public and starts at zero. Pushing the
        # required subset with this reply costs no independent round trip.
        for field, selectors in self.selectors.items():
            val = getattr(client, field, None)
            if not plain_array(val) or field not in self.an.write_fields:
                continue
            mask = np.zeros_like(val, dtype=bool)
            try:
                for sel in selectors:
                    mask[key(sel, {self.counter:self.step_number})] = True
            except (ValueError, KeyError, IndexError, TypeError, ArithmeticError):
                mask[:] = True
            # Force a mask even for an already deferred field. Dynamic steps
            # never silently discard any remote writes left by an earlier call.
            self.lf.discard(field)
            local_masks[(("a",field),)] = mask.reshape(mask.shape[0],-1)
        result = super().call(client,args)
        for lp, wanted in local_masks.items():
            pending = self.owned.get(lp)
            if pending is None:
                continue
            if isinstance(pending,str):
                pending = np.ones_like(wanted)
            due = wanted & pending
            if due.any():
                v = rt.get_lp(client,lp)
                geo = rt.Geo(v)
                geo.v3(v)[due] = geo.v3(rt.get_lp(self.mirror,lp))[due]
                size = int(due.sum()) * geo.u + rt.RUN_B * rt.runs(due)
                self.partial_pulls += 1
                self.pulled_bytes += size
                result.down += size
                pending[due] = False
            if pending.any():
                self.owned[lp] = pending
            else:
                self.owned.pop(lp)
        return result


class FieldCover:
    """A branch-independent cover for closed, explicit receiver-field bodies."""
    def __init__(self, fields):
        self.fields = tuple(sorted(fields))

    def plan(self, client, args):
        # All directly referenced fields are treated as both read and written.
        # No prediction based on a pre-write branch or index value is needed.
        return [((("a",f),),"rw") for f in self.fields]


def closed_cover(an):
    if an.fallback:
        return None
    fields = set()
    for n in ast.walk(an.fdef):
        if isinstance(n, ast.Call) and not (isinstance(n.func,ast.Name) and
                n.func.id in ("float","int","bool","len","range","abs")):
            return None
        if isinstance(n,(ast.Delete,ast.Yield,ast.YieldFrom,ast.Await)):
            return None
        if attr(n,an.S):
            if not isinstance(n.ctx,ast.Load):
                return None
            fields.add(n.attr)
        for e in ast.iter_child_nodes(n):
            if isinstance(e,ast.Name) and e.id==an.S and not attr(n,an.S):
                return None
    return FieldCover(fields) if fields else None


def create(cls, variant):
    an = footprint.Analyzer(getattr(cls,cls.OFFLOAD))
    if variant == 'original':
        return rt.SAF(cls, an), []
    if variant == 'v2_eager':
        guard = DirectGuard(getattr(cls,cls.OFFLOAD), an)
        return guard.session(cls,defer=False), guard.fields
    if variant == 'v2_guard':
        guard = DirectGuard(getattr(cls,cls.OFFLOAD), an)
        return guard.session(cls,defer=True), guard.fields
    guarded = [] if variant == 'no_guard' else effect_conflicts(an)
    if guarded:
        plan = closed_cover(an) if variant != 'object_guard' else None
        if plan is None:
            return rt.Full(cls,an), guarded
        # The conservative cover may overstate the actual write set. A local
        # reader or writer sees each such field before the next local step.
        fallback = rt.SAF(cls, plan, defer=True)
        fallback.lf = local_summary(cls)[0]
        return fallback, guarded
    return RegionSAF(cls, an, merge=variant!='no_merge', local=variant!='no_local',
                     regional=variant!='field_local', ordered=variant!='no_order'), []
