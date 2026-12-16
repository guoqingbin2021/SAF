"""Observe instance-array field lookups in selected unmodified library methods."""
import inspect
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.decomposition import PCA
from sklearn.isotonic import IsotonicRegression
from sklearn.naive_bayes import GaussianNB
from sklearn.preprocessing import MinMaxScaler, StandardScaler
from statsmodels.genmod.generalized_linear_model import GLM
from statsmodels.regression.linear_model import OLS

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from footprint import Analyzer


def cases(seed):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(160, 4))
    y = x[:, 0] + rng.normal(size=len(x))
    query = rng.normal(size=(8, 4))
    for estimator in (StandardScaler(), MinMaxScaler(), PCA(n_components=2, svd_solver="full")):
        yield estimator.fit(x), "transform", (query.copy(),)
    yield GaussianNB().fit(x, y > 0), "predict", (query.copy(),)
    yield IsotonicRegression(out_of_bounds="clip").fit(x[:, 0], y), "predict", (query[:, 0],)
    for model in (OLS(y, x), GLM(y, x)):
        params = model.fit().params
        yield model, "predict", (params,)


def check(model, name, args):
    cls = type(model)
    arrays = {k for k, v in vars(model).items() if isinstance(v, np.ndarray)}
    touched = set()

    class Traced(cls):
        def __getattribute__(self, key):
            if key in arrays:
                touched.add(key)
            return super().__getattribute__(key)

    # Keep the real receiver class's methods, properties, and numerical kernels.
    traced = object.__new__(Traced)
    vars(traced).update(vars(model))
    public = getattr(cls, name)
    expected = public(model, *args)
    actual = public(traced, *args)
    np.testing.assert_allclose(expected, actual)
    observed = set(touched)
    func = inspect.unwrap(public)
    analyzer = Analyzer(func)
    result = dict(receiver=cls.__name__, public_method=name, body=func.__qualname__,
                  observed=sorted(observed), full_fallback=analyzer.fallback)
    try:
        # Generated plans use positional arguments without method defaults.
        bound = inspect.signature(func).bind(model, *args)
        bound.apply_defaults()
        plan_args = list(bound.arguments.values())[1:]
        records = analyzer.plan(model, tuple(plan_args))
        # A root record covers every field. Metadata-only records also get credit
        # at this coarse granularity, which favors the generated plan.
        root_read = any(not p and mode in ("r", "rw") for p, mode in records)
        planned = set(arrays) if root_read else {
            p[0][1] for p, _ in records if p[0][0] == "a" and p[0][1] in arrays}
        result.update(root_read=root_read, planned=sorted(planned), missing=sorted(observed - planned),
                      outcome="missing" if observed - planned else "covers")
    except Exception as e:
        result.update(outcome="plan error", error=type(e).__name__ + ": " + str(e))
    return result


def main():
    rows = [dict(seed=seed, **check(model, name, args))
            for seed in range(3) for model, name, args in cases(seed)]
    (HERE / "field_checks.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf8")
    for row in rows[:7]:
        print(row)


if __name__ == "__main__":
    main()
