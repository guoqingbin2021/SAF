"""Fit the seven existing library probes at five seeds, preserving their original definitions."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "corpus"))
from field_checks import cases, check


if __name__ == "__main__":
    rows = [dict(seed=seed, **check(model, name, args))
            for seed in range(5) for model, name, args in cases(seed)]
    (HERE / "library_replay.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(len(rows), {state:sum(r["outcome"]==state for r in rows) for state in sorted({r["outcome"] for r in rows})})
