"""Compile SAF plans for concrete Python definitions in two installed release trees."""
import ast
import csv
import importlib
import inspect
import json
import sys
import warnings
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parents[1]))
from footprint import Analyzer

TARGETS = {"predict", "predict_proba", "transform"}
EXCLUDE = {"test", "tests", "examples", "datasets", "sandbox", "benchmarks"}

def has_root_read(plan_source):
    for call in ast.walk(ast.parse(plan_source)):
        if not isinstance(call, ast.Call) or not call.args:
            continue
        if not isinstance(call.args[0], ast.Name) or call.args[0].id != "_ROOT":
            continue
        if isinstance(call.func, ast.Attribute) and call.func.attr == "rd":
            return True
        if (isinstance(call.func, ast.Attribute) and call.func.attr == "rec"
                and len(call.args) > 1 and isinstance(call.args[1], ast.Constant)
                and call.args[1].value in {"r", "rw"}):
            return True
    return False


def definitions(package):
    root = Path(package.__file__).parent
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root)
        if EXCLUDE.intersection(rel.parts) or path.name.startswith("test_"):
            continue
        tree = ast.parse(path.read_bytes(), filename=str(rel))
        module = ".".join((package.__name__, *rel.with_suffix("").parts))
        module = module.removesuffix(".__init__")
        for cls in tree.body:
            if not isinstance(cls, ast.ClassDef) or cls.name.startswith("_"):
                continue
            for f in cls.body:
                if not isinstance(f, ast.FunctionDef) or f.name not in TARGETS:
                    continue
                args = f.args.posonlyargs + f.args.args
                if not args or args[0].arg != "self":
                    continue
                body = [s for s in f.body if not (isinstance(s, ast.Expr) and
                                                   isinstance(s.value, ast.Constant))]
                if not body or all(isinstance(s, (ast.Raise, ast.Pass)) for s in body):
                    continue
                if any("abstractmethod" in ast.unparse(d) for d in f.decorator_list):
                    continue
                yield module, path, rel, cls.name, f


def classify(module, path, clsname, f):
    try:
        cls = getattr(importlib.import_module(module), clsname)
        method = inspect.unwrap(getattr(cls, f.name))
        if (getattr(method, "__qualname__", None) != f"{clsname}.{f.name}" or
                Path(inspect.getsourcefile(method)).resolve() != path.resolve()):
            return "unresolved", "descriptor or source mismatch", "", "", ""
    except Exception as exc:
        return "unresolved", type(exc).__name__ + ": " + str(exc).splitlines()[0][:160], "", "", ""
    try:
        analyzer = Analyzer(method)
    except Exception as exc:
        return "error", type(exc).__name__ + ": " + str(exc).splitlines()[0][:160], "", "", ""
    fields = ",".join(sorted(analyzer.read_fields | analyzer.write_fields))
    if analyzer.fallback:
        return "fallback", analyzer.fallback_reason, fields, "", ""
    return "compiled", "", fields, len(analyzer.plan_src.splitlines()), has_root_read(analyzer.plan_src)


def main():
    rows = []
    versions = {}
    for name in ("sklearn", "statsmodels"):
        package = importlib.import_module(name)
        versions[name] = package.__version__
        for module, path, rel, clsname, func in definitions(package):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                outcome, reason, fields, lines, root_read = classify(module, path, clsname, func)
            rows.append(dict(package=name, version=versions[name], module=module,
                             file=rel.as_posix(), line=func.lineno, cls=clsname,
                             method=func.name, outcome=outcome, reason=reason,
                             fields=fields, plan_lines=lines, possible_root_read=root_read))
    with (BASE / "methods.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = {name: dict(Counter(r["outcome"] for r in rows if r["package"] == name))
               for name in versions}
    print(json.dumps(dict(versions=versions, summary=summary), indent=2))


if __name__ == "__main__":
    main()
