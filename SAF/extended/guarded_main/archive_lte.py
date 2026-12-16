"""Compare archive-only LTE model predictions at equal seed, input and machine."""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SAF = HERE.parents[1]
sys.path.insert(0, str(SAF))
import analyze


def main():
    rows, summaries = [], {}
    for seed in range(3):
        runs = json.loads((SAF / "results" / f"bench_final_s{seed}.json").read_text())
        for run in runs:
            methods = analyze.BASE + ["SAF-noDefer", "SAF"]
            mean_ms = {m: float(1000 * np.mean(analyze.model(run, m, "LTE")[0])) for m in methods}
            best = min(analyze.BASE, key=mean_ms.get)
            rows.append(dict(app=run["app"], seed=seed, partial=run["app"] not in analyze.CONTROL,
                             n=len(run["exec"]), fastest_baseline=best, latency_ms=mean_ms,
                             eager_ratio=mean_ms["SAF-noDefer"] / mean_ms[best],
                             default_ratio=mean_ms["SAF"] / mean_ms[best]))
        partial = [r for r in rows if r["seed"] == seed and r["partial"]]
        summary = {}
        for variant in ("eager", "default"):
            ratios = np.array([r[f"{variant}_ratio"] for r in partial])
            gmean = float(np.exp(np.log(ratios).mean()))
            summary[variant] = dict(geometric_mean_ratio=gmean, reduction_pct=100 * (1-gmean),
                                    lower=int(np.sum(ratios < 1)),
                                    loss_apps=[r["app"] for r in partial if r[f"{variant}_ratio"] > 1])
        summaries[seed] = summary
    pooled = {v:float(100 * (1 - np.exp(np.mean([np.log(s[v]["geometric_mean_ratio"]) for s in summaries.values()]))))
              for v in ("eager", "default")}
    output = dict(profile="LTE", rates_and_rtt=analyze.NETS["LTE"], controls=sorted(analyze.CONTROL),
                  baseline_set=analyze.BASE, rows=rows, seed_stats=summaries, pooled_reduction_pct=pooled)
    (HERE / "archive_lte.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summaries, indent=2))
    print("Three-seed geometric-mean percentage reductions:", pooled)


if __name__ == "__main__":
    main()
