"""Replay the original no-defer strategy on the same host as the guarded candidate."""
import argparse
import hashlib
import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import replay


def compare_file(path):
    trace = json.loads(path.read_text())
    cls = getattr(replay.apps, trace["app"])
    analyzer = replay.footprint.Analyzer(getattr(cls, cls.OFFLOAD))
    control = replay.runtime.STRATEGIES["SAF-noDefer"](cls, analyzer)
    seed = trace["seed"]
    client = cls(replay.np.random.default_rng(seed))
    rows = []
    for row in trace["rows"]:
        i = row["call"]
        args = client.client_step(i, replay.np.random.default_rng([seed, i]))
        run = control.call(client, args)
        rows.append(dict(call=i, up=int(run.up), down=int(run.down), rtt=int(run.rtt),
                         return_match=replay.json_value(run.ret) == row["returned"],
                         state_match=control.logical_digest(client) == row["logical_state"],
                         up_match=int(run.up) == row["up"], rtt_match=int(run.rtt) == row["rtt"]))
    rows[-1]["down"] += int(control.finish(client))
    for row, observed in zip(rows, trace["rows"]):
        row["down_match"] = row["down"] == observed["down"]
    return dict(app=trace["app"], seed=seed, rows=rows, source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                final_match=replay.runtime.digest(client) == trace["final_client_state"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--traces", type=Path, default=replay.HERE / "results")
    parser.add_argument("--out", type=Path, default=replay.HERE / "same_host_nodefer.json")
    cfg = parser.parse_args()
    files = sorted(cfg.traces.glob("*_s*.json"))
    if len(files) != 30:
        raise ValueError(f"Expected thirty complete trace files, found {len(files)}")
    with ProcessPoolExecutor(max_workers=cfg.workers, mp_context=multiprocessing.get_context("spawn")) as workers:
        results = list(workers.map(compare_file, files))
    keys = ("return_match", "state_match", "up_match", "down_match", "rtt_match")
    rows = [r for item in results for r in item["rows"]]
    totals = {key:sum(r[key] for r in rows) for key in keys}
    report = dict(n=len(rows), totals=totals, final_matches=sum(d["final_match"] for d in results), cases=results,
                  script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    cfg.out.write_text(json.dumps(report, separators=(",", ":")) + "\n", encoding="utf-8")
    print({**totals, "final_matches":report["final_matches"]})


if __name__ == "__main__":
    main()
