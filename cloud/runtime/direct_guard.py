"""Prototype guard for direct receiver-field writes intersecting direct condition reads."""
import ast
import inspect
import textwrap

import runtime


def direct_field(node, receiver):
    while isinstance(node, (ast.Subscript, ast.Attribute)):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == receiver:
            return node.attr
        node = node.value
    return None


def conflicts(method):
    definition = ast.parse(textwrap.dedent(inspect.getsource(method))).body[0]
    receiver = definition.args.args[0].arg
    writes, controls = set(), set()
    for node in ast.walk(definition):
        if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, (ast.Store, ast.Del)):
            writes.add(direct_field(node, receiver))
        if isinstance(node, (ast.If, ast.IfExp, ast.While)):
            controls.update(direct_field(e, receiver) for e in ast.walk(node.test))
    return sorted((writes & controls) - {None})


class DirectGuard:
    def __init__(self, method, analyzer):
        self.analyzer = analyzer
        self.fields = conflicts(method)
        self.fallback = bool(self.fields) or analyzer.fallback

    def plan(self, obj, args):
        if self.fields:
            return [((), "rw")]
        return self.analyzer.plan(obj, args)

    def session(self, cls, defer=True):
        if self.fields:
            return runtime.Full(cls, self.analyzer)
        return runtime.SAF(cls, self.analyzer, defer=defer)
