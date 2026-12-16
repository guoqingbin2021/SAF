"""A guarded effect extension of the archived access-plan compiler.

The transport adapter in profiles.py admits a closed set of source/type
contracts. These syntax rules alone do not certify general Python methods.
"""
import ast
import inspect
import math
import sys
import textwrap
import types
import _heapq
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from footprint import Analyzer, Unsupported, _stmt, _call, _const, _N


class Local(Exception):
    """Reject before planning or remote execution. Run the call locally once."""


def require(condition, reason):
    if not condition:
        raise Unsupported(reason)


# Retain the actual identities rather than matching the spelling of callee names.
PUSH, ADVANCE, LENGTH, TUPLE, LOG = _heapq.heappush, next, len, tuple, math.log


def resolve(fn, name):
    return fn.__globals__.get(name, fn.__builtins__.get(name))


def root(e, receiver, aliases):
    if isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id == receiver:
        return e.attr
    if isinstance(e, ast.Name):
        return aliases.get(e.id)
    return None


def expected_bindings(fn):
    # Exact public methods only. Native names cannot be replaced with user
    # wrappers before compilation, even if the wrappers themselves look pure.
    wanted = {'BinaryHeap.insert': {'heappush': PUSH, 'next': ADVANCE},
              'PathBuffer.push': {'tuple': TUPLE, 'heappush': PUSH, 'next': ADVANCE},
              'DisjointSet.add': {'len': LENGTH},
              'MutableProbDist.update': {'math': math},
              '_AxesStack.add': {'next': ADVANCE}}
    names = wanted.get(fn.__qualname__)
    return names is not None and math.log is LOG and all(
        resolve(fn,name) is value for name,value in names.items())


def compile_guarded(fn):
    """Public entry for the closed transport. A refusal leaves the client authoritative."""
    from profiles import CONTRACTS
    p = next((c for c in CONTRACTS if fn is c.fn), None)
    if p is None:
        raise Local("unregistered method")
    if not expected_bindings(fn):
        raise Local("unexpected native binding")
    try:
        plan = Effects(fn, p)
    except (OSError, ValueError, TypeError, SyntaxError, IndexError) as problem:
        raise Local("cannot certify source") from problem
    if plan.fallback:
        raise Local(plan.fallback_reason)
    return plan


class Effects(Analyzer):
    """Preserve the enclosing recorder's branch and emit rw at the actual site."""

    def __init__(self, fn, profile):
        self.profile = profile
        self.bindings, self.calls, self.covered = [], {}, set()
        self.inline = []
        super().__init__(fn)

    def _prepass(self):
        # The admission gate deliberately does not accept a class by name.
        require(self.profile.fn is self.func and self.profile.pinned(), "unregistered source")
        from profiles import CONTRACTS
        if self.profile in CONTRACTS:
            require(expected_bindings(self.func), "unexpected native binding")
        require(self.func.__closure__ is None, "closure")
        fields = self.profile.fields
        f = self.fdef
        require(not f.decorator_list, "decorator")
        self.aliases = {}
        for s in f.body:
            if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name):
                k = root(s.value, self.S, self.aliases)
                if k is not None:
                    n = s.targets[0].id
                    require(n not in self.params and n not in self.aliases and k in fields, "ambiguous alias")
                    self.aliases[n] = k
        # All helper sinks are expressions in these profiles. A direct mutable
        # return, conditional binding, call through a local, or expanded arguments
        # are unsupported. Never try the original plan after a failed check.
        for e in ast.walk(f):
            if isinstance(e, ast.Name) and e.id in self.aliases and isinstance(e.ctx, ast.Store):
                require(sum(isinstance(v, ast.Name) and v.id == e.id and isinstance(v.ctx, ast.Store)
                            for v in ast.walk(f)) == 1, "rebound alias")
            if isinstance(e, ast.Return) and e.value is not None:
                require(not any(root(x, self.S, self.aliases) is not None or
                                (isinstance(x, ast.Name) and x.id == self.S)
                                for x in ast.walk(e.value)), "state escape")
            if isinstance(e, ast.Call):
                require(not e.keywords and not any(isinstance(x, ast.Starred) for x in e.args),
                        "keyword or expanded call")
                self.calls[id(e)] = self._classify(e)
        super()._prepass()

    def _binding(self, fn, name):
        require(name not in fn.__code__.co_varnames, "dynamic target")
        value = resolve(fn, name)
        self.bindings.append((fn, name, value))
        return value

    def _classify(self, call):
        g = call.func
        if isinstance(g, ast.Attribute):
            fld = root(g.value, self.S, self.aliases)
            if self.profile.fields.get(fld) == "map" and g.attr == "get":
                return set()  # exact dict, int key, scalar value
            if self.profile.fields.get(fld) == "set" and g.attr == "add":
                return {fld}
            if (g.attr == "log" and isinstance(g.value, ast.Name)
                    and self._binding(self.func, g.value.id) is math and math.log is LOG):
                return set()
            raise Unsupported("unknown receiver method")
        require(isinstance(g, ast.Name), "indirect call")
        fn = self._binding(self.func, g.id)
        fields = [root(a, self.S, self.aliases) for a in call.args]
        # A tuple in heappush may contain a nested next call. That node
        # contributes its own effect during recursive traversal of the AST.
        for j, a in enumerate(call.args):
            if fields[j] is None:
                require(self._primitive(a), "possible argument escape")
        return self._summarize(fn, fields, ())

    def _primitive(self, a):
        if isinstance(a, ast.Name):
            return a.id in self.params[1:]
        if isinstance(a, ast.Tuple):
            return all(self._primitive(t) for t in a.elts)
        if isinstance(a, ast.Call) and isinstance(a.func, ast.Name):
            return self._binding(self.func, a.func.id) is ADVANCE
        return isinstance(a, ast.Constant) and type(a.value) in (int, bool)

    def _summarize(self, fn, args, stack):
        fld = args[0] if args else None
        ty = self.profile.fields.get(fld)
        if fn is ADVANCE:
            require(len(args) == 1 and ty == "count", "unguarded iterator")
            return {fld}
        if fn is PUSH:
            require(len(args) == 2 and ty == "heap" and args[1] is None, "heap payload escape")
            return {fld}
        if fn is LENGTH:
            require(len(args) == 1 and ty in ("map", "heap", "set", "vector", "list"), "custom length")
            return set()
        if fn is TUPLE:
            require(args == [None], "materializing receiver iterator")
            return set()
        # Straight-line forwarding summaries substitute formal -> actual root.
        # Only single-name aliases and nested return/statement calls are legal.
        require(type(fn) is types.FunctionType and fn.__closure__ is None, "unresolved helper")
        require(fn not in stack and len(stack) < 8, "recursive or deep wrapper")
        try:
            f = ast.parse(textwrap.dedent(inspect.getsource(fn))).body[0]
        except (OSError, TypeError, SyntaxError) as ex:
            raise Unsupported("missing helper source") from ex
        require(isinstance(f, ast.FunctionDef) and not f.decorator_list, "opaque wrapper")
        fa = f.args
        require(len(fa.args) == len(args) and not (fa.posonlyargs or fa.defaults or fa.kwonlyargs
                                                  or fa.vararg or fa.kwarg), "wrapper signature")
        local = {p.arg: a for p, a in zip(fa.args, args)}
        self.inline.append(fn.__qualname__)
        changed = set()

        def visit(e):
            if isinstance(e, ast.Name) and e.id in local:
                return local[e.id]
            if isinstance(e, ast.Tuple):
                require(all(visit(t) is None for t in e.elts), "wrapper escape")
                return None
            if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and not e.keywords:
                target = self._binding(fn, e.func.id)
                changed.update(self._summarize(target, [visit(a) for a in e.args], stack + (fn,)))
                return None
            raise Unsupported("unknown wrapper expression")

        for stmt in f.body:
            if (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1
                    and isinstance(stmt.targets[0], ast.Name) and isinstance(stmt.value, ast.Name)):
                n = stmt.targets[0].id
                require(n not in local, "wrapper rebinding")
                local[n] = visit(stmt.value)
            elif isinstance(stmt, (ast.Return, ast.Expr)) and isinstance(stmt.value, ast.Call):
                visit(stmt.value)
            else:
                raise Unsupported("possible wrapper escape")
        return changed

    def _sites(self, e):
        return [id(n) for n in ast.walk(e) if isinstance(n, ast.Call) and self.calls.get(id(n))]

    def _tx(self, e):
        require(not self._sites(e), "effect retained in planner")
        return super()._tx(e)

    def _recs(self, e):
        recs = super()._recs(e)
        sites = self._sites(e)
        self.covered.update(sites)
        for k in sorted({s for i in sites for s in self.calls[i]}):
            self.write_fields.add(k)
            path = _call("_R.pa", _N("_ROOT"), _const(k))
            recs.append(_stmt(_call("_R.rec", path, _const("rw"))))
        return recs

    def _build(self):
        code = super()._build()
        require(all(not fields or key in self.covered for key, fields in self.calls.items()),
                "unaccounted effect")
        return code

    def plan(self, obj, args):
        if self.fallback:
            raise Local(self.fallback_reason)
        if not self.profile.valid(obj, args):
            raise Local("receiver or argument contract")
        if any(resolve(fn, name) is not value for fn, name, value in self.bindings) or math.log is not LOG:
            raise Local("callee rebound")
        return super().plan(obj, args)
