"""Translate straight-line SAF recorder code to page and scalar-write queries.

Restricted to trusted, pure local expressions, fixed C-order arrays, complete rows,
positive unit-stride basic slices, scalar indices and one-dimensional gathers.
The host must preserve each array's shape, dtype and layout for a session.
"""
import ast
import numpy as np

PAGE = 4096


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def recorder(n):
    return (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name) and n.func.value.id == "_R")


class PageSelector:
    def __init__(self, obj, guard, layout):
        require(not guard.fallback, "a conservative fallback was requested")
        root = ast.parse(guard.analyzer.plan_src).body[0]
        params = {a.arg: i for i, a in enumerate(root.args.args[1:])}
        self.ops, self.writes = [], []
        aliases, seen = {}, set()
        self.elided = []
        self.shape = layout.shape

        def position(name):
            require(isinstance(name, ast.Name) and name.id in params, "not a bare argument")
            return params[name.id]

        def bind(call):
            path = call.args[0]
            if isinstance(path, ast.Name):
                path = aliases[path.id]
            require(recorder(path) and path.func.attr == 'ps', 'unrecognized subscript')
            field, sub = path.args
            require(recorder(field) and field.func.attr == 'pa' and
                    ast.unparse(field.args[0]) == '_ROOT', 'expected a direct field')
            name = ast.literal_eval(field.args[1])
            a = getattr(obj, name)
            require(isinstance(a, np.ndarray) and a.flags.c_contiguous
                    and a.ndim >= 1 and a.nbytes and a.dtype.isnative
                    and not a.dtype.hasobject, 'fixed numeric arrays only')
            base, size, stride = layout.bases[name], len(a), a.nbytes // len(a)
            mode = 'r' if len(call.args) == 1 else ast.literal_eval(call.args[1])
            require(mode in ('r', 'w', 'rw'), 'unsupported effect')
            if 'w' in mode:
                require(a.ndim == 1, 'exact scalar writes only')
                self.writes.append((name, position(sub), size))
            if 'r' not in mode:
                return
            if a.nbytes <= PAGE:
                if base not in seen:
                    self.ops.append(('page', base, 0, 0, 0, 0))
                    seen.add(base)
                if not isinstance(sub, ast.Name) or sub.id not in params:
                    self.elided.append((name, ast.unparse(sub)))
            elif isinstance(sub, ast.Call) and ast.unparse(sub.func) == 'slice':
                require(len(sub.args) == 3 and ast.literal_eval(sub.args[2]) in (None, 1),
                        "only positive unit strides")
                self.ops.append(('range', base, position(sub.args[0]), position(sub.args[1]),
                                 stride, size))
            else:
                self.ops.append(('rows', base, position(sub), 0, stride, size))

        for st in root.body:
            require(isinstance(st, (ast.Assign, ast.Expr)), "requires straight-line plan")
            if isinstance(st, ast.Assign):
                require(len(st.targets) == 1 and isinstance(st.targets[0], ast.Name)
                        and st.targets[0].id not in params, 'nonlocal or rebinding assignment')
                aliases[st.targets[0].id] = st.value
            for call in ast.walk(st.value):
                if recorder(call):
                    require(call.func.attr in ('pa', 'ps', 'rd', 'rec'), 'unexpected recorder use')
                    if call.func.attr in ('rd', 'rec'):
                        bind(call)

    def __call__(self, obj, args, layout):
        require(layout.shape == self.shape, 'layout changed')
        pages, writes = {}, {}
        for kind, base, left, right, stride, size in self.ops:
            if kind == 'page':
                pages[base] = None
            elif kind == 'range':
                start, stop, _ = slice(args[left], args[right]).indices(size)
                if start < stop:
                    for page in range(base + start * stride // PAGE,
                                      base + (stop * stride - 1) // PAGE + 1):
                        pages[page] = None
            else:
                rows = args[left]
                if isinstance(rows, (int, np.integer)):
                    rows = [rows]
                elif isinstance(rows, np.ndarray) and rows.ndim == 1 and rows.dtype.kind in 'iu':
                    rows = sorted(int(x) % size for x in rows.tolist())
                else:
                    raise ValueError('expected an integer or one-dimensional gather')
                for row in rows:
                    require(-size <= row < size, 'invalid row index')
                    row = row % size
                    for page in range(base + row * stride // PAGE,
                                      base + ((row+1) * stride - 1) // PAGE + 1):
                        pages[page] = None
        for name, index, size in self.writes:
            row = args[index]
            require(isinstance(row, (int, np.integer)) and -size <= row < size, 'bad write index')
            writes[(name, int(row) % size)] = None
        return list(pages), list(writes)

