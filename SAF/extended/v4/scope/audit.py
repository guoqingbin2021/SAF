"""Replay the V3 screening rule and test sensitivity to local syntax.
Run with Python 3.12 in the pinned V3 environment, using -B.
No candidate method body is executed by this analysis.
"""
import argparse
import ast
import csv
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import sys
import warnings
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
V3 = HERE.parents[1] / "v3" / "openapps"
SKIP = {"test", "tests", "examples", "datasets", "sandbox", "benchmarks",
        "testing", "testing_utils", "_tests", "bench", "docs", "doc", "demo", "demos"}
SPECIAL = {"__getitem__", "__setitem__", "__contains__", "__call__"}
PROJECTS = {"sklearn": "scikit-learn", "skimage": "scikit-image"}
NESTED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
EXTRA = ("field_alias", "derived_index", "nested_index", "get_lookup")


def loadcsv(name):
    with name.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def savecsv(name, rows):
    with (HERE / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def uid(row):
    return (row["project"], row["path"], row["class_name"], row["method"], int(row["line"]))


def receiver_field(n):
    return isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self"


def mentions(n, names):
    return any(isinstance(z, ast.Name) and z.id in names for z in ast.walk(n))


def immediate_body(f):
    # Skip nested definitions and signatures for the *extra* checks only.
    todo = list(f.body)
    while todo:
        t = todo.pop()
        if not isinstance(t, NESTED):
            yield t
            todo.extend(ast.iter_child_nodes(t))


def lhs_kind(t):
    """Detect self.x = ..., self.x[...] = ..., self.x[a].y = ... and del."""
    if not isinstance(t, (ast.Attribute, ast.Subscript)) or not isinstance(t.ctx, (ast.Store, ast.Del)):
        return ""
    if receiver_field(t):
        return "field"
    indexed = isinstance(t, ast.Subscript)
    while isinstance(t, (ast.Attribute, ast.Subscript)):
        indexed |= isinstance(t, ast.Subscript)
        if receiver_field(t):
            return "indexed" if indexed else "attribute_chain"
        t = t.value
    return ""


def inspect_syntax(f, keys):
    # Preserve the V3 criterion exactly, even for nested AST nodes.
    all_sub = [t for t in ast.walk(f) if isinstance(t, ast.Subscript) and receiver_field(t.value)]
    direct = [t for t in all_sub if mentions(t.slice, keys)]
    found = {}
    if direct:
        found["direct"] = ast.unparse(direct[0])
    nodes = list(immediate_body(f))
    binds = Counter(t.id for t in nodes if isinstance(t, ast.Name) and isinstance(t.ctx, (ast.Store, ast.Del)))
    # Track a single earlier, unconditional method-body assignment and one hop.
    alias, derived = {}, {}
    for t in f.body:
        if not (isinstance(t, ast.Assign) and len(t.targets) == 1 and isinstance(t.targets[0], ast.Name)):
            continue
        name = t.targets[0].id
        if name in keys or binds[name] != 1:
            continue
        if receiver_field(t.value):
            alias[name] = t
        if mentions(t.value, keys):
            derived[name] = t
    assignments = {}
    in_body = set()
    for t in nodes:
        if lhs_kind(t):
            assignments.setdefault(lhs_kind(t), ast.unparse(t))
        if isinstance(t, ast.Call) and isinstance(t.func, ast.Attribute) and t.func.attr == "get":
            if t.args and receiver_field(t.func.value) and mentions(t.args[0], keys):
                found.setdefault("get_lookup", ast.unparse(t))
        if not isinstance(t, ast.Subscript):
            continue
        if receiver_field(t.value):
            if mentions(t.slice, keys):
                in_body.add(t)
            for n in ast.walk(t.slice):
                if (isinstance(n, ast.Name) and n.id in derived and
                        derived[n.id].end_lineno < t.lineno):
                    found.setdefault("derived_index", ast.unparse(derived[n.id]) + " -> " + ast.unparse(t))
        if not mentions(t.slice, keys):
            continue
        if isinstance(t.value, ast.Name) and t.value.id in alias and alias[t.value.id].end_lineno < t.lineno:
            found.setdefault("field_alias", ast.unparse(alias[t.value.id]) + " -> " + ast.unparse(t))
        if isinstance(t.value, (ast.Attribute, ast.Subscript)) and not receiver_field(t.value):
            z = t.value.value
            while isinstance(z, (ast.Attribute, ast.Subscript)):
                if receiver_field(z):
                    found.setdefault("nested_index", ast.unparse(t))
                    break
                z = z.value
    key = next((x for x in ("direct",) + EXTRA if x in found), "none")
    stats = dict(any_direct_sub=int(bool(all_sub)), screen=key, direct_in_body=int(bool(in_body)),
                 direct_store_or_delete=int(any(isinstance(t.ctx, (ast.Store, ast.Del)) for t in in_body)),
                 any_self_lhs=int(bool(assignments)), indexed_self_lhs=int("indexed" in assignments),
                 **{k: int(k in found) for k in EXTRA},
                 example=found.get(key, ""), write_example=assignments.get("indexed", next(iter(assignments.values()), "")))
    return stats


def classify(mod, path, cls, f):
    import survey
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        outcome, reason, fields, depth, root = survey.classify(mod, path, cls, f)
    return {"compile": outcome, "root_read": str(root), "reason": reason, "plan_lines": depth}


def census(compile_extra):
    ref = loadcsv(V3 / "census.csv")
    earlier = {uid(r): r for r in ref}
    assert len(earlier) == len(ref) == 603
    direct = set()
    rows, manifests = [], []
    by_pkg = json.loads((V3 / "census.json").read_text(encoding="utf8"))
    for release in by_pkg:
        pkg = release["project"]
        version = importlib.metadata.version(PROJECTS.get(pkg, pkg))
        if version != release["release"]:
            raise RuntimeError(f"{pkg}: expected {release['release']}, got {version}")
        root = Path(importlib.util.find_spec(pkg).origin).parent
        count = files = 0
        for path in sorted(root.rglob("*.py")):
            rel = path.relative_to(root)
            if SKIP.intersection(rel.parts) or path.name.startswith(("test_", "conftest")):
                continue
            raw = path.read_bytes()
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(raw, filename=str(rel))
            files += 1
            manifests.append(dict(project=pkg, version=version, path=rel.as_posix(), sha256=hashlib.sha256(raw).hexdigest()))
            mod = ".".join((pkg, *rel.with_suffix("").parts)).removesuffix(".__init__")
            for c in tree.body:
                if not isinstance(c, ast.ClassDef) or c.name.startswith("_"):
                    continue
                for f in c.body:
                    if not isinstance(f, ast.FunctionDef) or (f.name.startswith("_") and f.name not in SPECIAL):
                        continue
                    a = f.args.posonlyargs + f.args.args
                    if len(a) < 2 or a[0].arg != "self" or any("abstractmethod" in ast.unparse(d) for d in f.decorator_list):
                        continue
                    count += 1
                    row = dict(project=pkg, path=rel.as_posix(), class_name=c.name, method=f.name, line=f.lineno)
                    row.update(inspect_syntax(f, {arg.arg for arg in a[1:]}))
                    cond = row["screen"]
                    row.update(compile="", root_read="", reason="", plan_lines="")
                    if cond == "direct":
                        id0 = uid(row)
                        direct.add(id0)
                        old = earlier[id0]
                        assert row["example"] == old["example"], (id0, row["example"], old["example"])
                        row.update({k: old[k] for k in ("compile", "root_read", "reason", "plan_lines")})
                    elif cond != "none" and compile_extra:
                        row.update(classify(mod, path, c.name, f))
                    rows.append(row)
        assert count == release["checked"] and files == release["files"], (pkg, count, files)
        print(f"{pkg} {count} definitions matched V3", flush=True)
    assert direct == earlier.keys() and len(rows) == 10627 and len(manifests) == 3215
    savecsv("manifest.csv", manifests)
    savecsv("definitions.csv", rows)
    savecsv("additional.csv", [r for r in rows if r["screen"] in EXTRA])
    return rows


def nroot(r):
    return r["compile"] == "compiled" and r["root_read"] == "False"


def counts(rows):
    return dict(methods=len(rows), direct_sub=sum(r["any_direct_sub"] for r in rows),
                direct=sum(r["screen"]=="direct" for r in rows), extra=sum(r["screen"] in EXTRA for r in rows),
                compiled=sum(r["compile"] == "compiled" for r in rows),
                possible_root=sum(r["root_read"]=="True" for r in rows), no_root=sum(map(nroot, rows)),
                fallback=sum(r["compile"]=="fallback" for r in rows), unresolved=sum(r["compile"]=="unresolved" for r in rows),
                error=sum(r["compile"]=="error" for r in rows),
                direct_store_or_delete=sum(r["direct_store_or_delete"] for r in rows),
                any_self_lhs=sum(r["any_self_lhs"] for r in rows), indexed_self_lhs=sum(r["indexed_self_lhs"] for r in rows),
                no_root_with_self_lhs=sum(nroot(r) and r["any_self_lhs"] for r in rows),
                no_root_with_indexed_lhs=sum(nroot(r) and r["indexed_self_lhs"] for r in rows))


def summarize(rows):
    direct = [r for r in rows if r["screen"]=="direct"]
    extra = [r for r in rows if r["screen"] in EXTRA]
    groups = {"all":rows, "direct":direct, "direct_no_root":[r for r in direct if nroot(r)], "extra":extra,
              "direct_or_extra":direct+extra}
    groups.update({k:[r for r in extra if r[k]] for k in EXTRA})
    summary = {k:counts(v) for k,v in groups.items()}
    summary["direct_outside_immediate_body_only"]=sum(not r["direct_in_body"] for r in direct)
    summary["extra_multi_match"]=sum(sum(r[k] for k in EXTRA)>1 for r in extra)
    legacy = loadcsv(V3 / "gensim_scipy112.csv")
    summary["gensim_isolated_no_root"]=sum(map(nroot,legacy))
    summary["direct_no_root_with_isolated_gensim"]=summary["direct_no_root"]["methods"]+sum(map(nroot,legacy))
    projects = list(dict.fromkeys(r["project"] for r in rows))
    out = []
    for p in projects:
        pr = [r for r in rows if r["project"]==p]
        d = counts([r for r in pr if r["screen"]=="direct"])
        e = counts([r for r in pr if r["screen"] in EXTRA])
        out.append(dict(project=p,eligible=len(pr),direct=d["methods"],direct_no_root=d["no_root"],
                        direct_any_lhs=d["any_self_lhs"],direct_indexed_lhs=d["indexed_self_lhs"],
                        direct_no_root_indexed_lhs=d["no_root_with_indexed_lhs"],extra=e["methods"],extra_no_root=e["no_root"]))
    savecsv("projects.csv",out)
    (HERE/"audit.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf8")
    for k in ("direct","direct_no_root","extra"):
        print(k,summary[k])


def self_test():
    checks = [
        ("return self.z[p]", "direct", 0, 0),
        ("self.z[p] += 2", "direct", 1, 1),
        ("del self.z[p]", "direct", 1, 1),
        ("self.z[p][0] = 2", "direct", 0, 1),
        ("self.z[0][p] = 2", "nested_index", 0, 1),
        ("x = self.z\nreturn x[p]", "field_alias", 0, 0),
        ("x = self.z\nx = []\nreturn x[p]", "none", 0, 0),
        ("return self.d.get(p)", "get_lookup", 0, 0),
        ("i = p + 1\nreturn self.z[i]", "derived_index", 0, 0),
        ("return self.z[0]", "none", 0, 0),
    ]
    for b, screen, direct, lhs in checks:
        f = ast.parse("def m(self,p):\n    "+b.replace("\n","\n    ")).body[0]
        r = inspect_syntax(f, {"p"})
        assert (r["screen"], r["direct_store_or_delete"], r["indexed_self_lhs"]) == (screen,direct,lhs), (b,r)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--compile-extra", action="store_true", help="run the V3 compiler on additional definitions")
    parser.add_argument("--cpus", help="bind to comma-separated CPU IDs (requires psutil)")
    opts = parser.parse_args()
    if opts.cpus:
        import psutil
        psutil.Process().cpu_affinity([int(x) for x in opts.cpus.split(",")])
    for var in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        os.environ[var]="1"
    for var in ("MPLCONFIGDIR","XDG_CACHE_HOME","ASTROPY_CONFIG_DIR","ASTROPY_CACHE_DIR"):
        os.environ[var]=str(HERE / ".cache" / var)
    sys.path.insert(0, str(HERE.parents[1] / "corpus"))
    self_test()
    summarize(census(opts.compile_extra))
