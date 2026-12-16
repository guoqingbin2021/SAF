"""Verify local/offload thresholds against analyze.model and save every paired margin.

Run: python -B SAF/extended/trace/model_checks.py
Only model_checks.json (or --output) is written. The packed table layout is described
in the result, which also contains readable summaries and one worked example.
"""
import argparse
import base64
from contextlib import chdir
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch
import zlib

import numpy as np

HERE = Path(__file__).resolve().parent
SAF = HERE.parents[1]
sys.path.insert(0, str(SAF))
import analyze

KEYS = ("up", "down", "rtt", "t_plan")
TOL = 1e-12
SIDE = 1e-6
PACKED_COLUMNS = ("H_seconds", "Q_T_seconds", "Q_E_joules", "T_local_minus_model_seconds",
                  "E_local_minus_model_joules", "T_delta_margin_error_seconds", "T_B_margin_error_seconds",
                  "E_delta_margin_error_joules", "E_B_margin_error_joules")


def maximum(store, name, vector):
    value = float(np.max(np.abs(vector)))
    store[name] = max(store.get(name, 0.), value)


def model(inputs, delta, rate, kappa, rtt):
    """Use the archived implementation with temporary, process-local profile settings."""
    up, down, rounds, plan, execute = inputs
    run = {"exec": execute, "strategies": {"candidate": dict(zip(KEYS, (up, down, rounds, plan)))}}
    network = (rate / 1e6, kappa * rate / 1e6, rtt)
    with patch.object(analyze, "DEV", delta), patch.dict(analyze.NETS, {"_check": network}):
        return analyze.model(run, "candidate", "_check")


def metric_terms(inputs, metric, rtt, kappa, delta):
    up, down, rounds, plan, execute = inputs
    copy = (up + down) / analyze.SER
    h = execute - plan - copy
    server_wait = execute + copy + rounds * rtt
    if metric == "T":
        cpu = 1.
        link = 8 * (up + down / kappa)
        rest = server_wait
    else:
        cpu = analyze.P_CPU
        link = 8 * (analyze.P_TX * up + analyze.P_RX * down / kappa)
        rest = analyze.P_IDLE * server_wait
    return cpu, h, link, rest, cpu * delta * h - rest


def counts():
    return dict(points=0, direct_wins=0, near_actual=0, denominator_positive=0, denominator_zero=0,
                denominator_negative=0, denominator_min=None, denominator_max=None,
                raw_disagreements=0, disagreements_outside_tolerance=0, boundary_failures=0,
                side_checks=0, side_disagreements=0, sides_within_tolerance=0)


def test_axis(inputs, metric, axis, delta, rate, kappa, rtt, remote, s, maxima):
    cpu, h, link, rest, q = metric_terms(inputs, metric, rtt, kappa, delta)
    if axis == "delta":
        param, den, num = delta, cpu * h, rest + link / rate
        expanded = delta * den - num
    else:
        param, den, num = rate, q, link
        expanded = den - num / rate
    execute = inputs[-1]
    local = cpu * delta * execute
    direct = local - remote
    tolerance = TOL * np.maximum(1, np.maximum(abs(remote), abs(local)))
    positive = den > 0
    # Entries with nonpositive denominators have no positive threshold. The value 1
    # only keeps vectorized model evaluations finite at those masked positions.
    critical = np.divide(num, den, out=np.ones_like(den), where=positive)
    mismatch = (positive & (param > critical)) != (direct > 0)
    s["points"] += len(direct)
    s["direct_wins"] += int((direct > 0).sum())
    s["near_actual"] += int((abs(direct) <= tolerance).sum())
    s["denominator_positive"] += int(positive.sum())
    s["denominator_zero"] += int((den == 0).sum())
    s["denominator_negative"] += int((den < 0).sum())
    for key, value, fn in (("denominator_min", float(den.min()), min),
                           ("denominator_max", float(den.max()), max)):
        s[key] = value if s[key] is None else fn(s[key], value)
    s["raw_disagreements"] += int(mismatch.sum())
    s["disagreements_outside_tolerance"] += int((mismatch & (abs(direct) > tolerance)).sum())
    maximum(maxima, f"{metric}_{axis}_margin_error", direct - expanded)
    if positive.any():
        for side in (-1, 0, 1):
            displaced = critical * (1 + side * SIDE)
            new_delta = displaced if axis == "delta" else delta
            new_rate = displaced if axis == "B" else rate
            lat, energy = model(inputs, new_delta, new_rate, kappa, rtt)
            new_remote = lat if metric == "T" else energy
            new_local = cpu * new_delta * execute
            margin = (new_local - new_remote)[positive]
            tol = TOL * np.maximum(1, np.maximum(abs(new_remote), abs(new_local)))[positive]
            if side:
                s["side_checks"] += len(margin)
                s["side_disagreements"] += int((side * margin <= 0).sum())
                s["sides_within_tolerance"] += int((abs(margin) <= tol).sum())
            else:
                maximum(maxima, f"{metric}_{axis}_boundary_residual", margin)
                s["boundary_failures"] += int((abs(margin) > tol).sum())
    return direct, direct - expanded


def worked_example(run):
    st, index, delta, rate, kappa, rtt = "SAF-noDefer", 0, 3., 10e6, 4., .045
    rec = run["strategies"][st]
    inputs = [np.array([float(rec[k][index])]) for k in KEYS] + [np.array([run["exec"][index]])]
    u, d, n, p, e = [float(v[0]) for v in inputs]
    c = (u+d) / analyze.SER
    client, tx, rx, wait, server = delta*(p+c), 8*u/rate, 8*d/(kappa*rate), n*rtt, e+c
    lat, energy = model(inputs, delta, rate, kappa, rtt)
    result = dict(seed=0, app=run["app"], strategy=st, zero_based_call=index, profile="LTE", u_bytes=u,
                  d_bytes=d, rtt_count=n, plan_s=p, reference_s=e, copy_s=c, delta=delta,
                  up_bits_per_s=rate, down_bits_per_s=kappa*rate, rtt_s=rtt,
                  latency_s=dict(client=client, tx=tx, rx=rx, rtt=wait, server=server, total=float(lat[0])),
                  energy_J=dict(cpu=2*client, tx=1.25*tx, rx=rx, idle=.3*(wait+server), total=float(energy[0])),
                  thresholds={})
    for m in ("T", "E"):
        cpu,h,link,rest,q = metric_terms(inputs, m, rtt, kappa, delta)
        for axis, den, num in (("delta",cpu*h,rest+link/rate),("B",q,link)):
            critical = num / den
            sides = []
            for factor in (.99, 1., 1.01):
                nd = critical*factor if axis == "delta" else delta
                nr = critical*factor if axis == "B" else rate
                lt,en = model(inputs, nd, nr, kappa, rtt)
                rem = lt if m == "T" else en
                loc = cpu*nd*inputs[-1]
                margin = float((loc-rem)[0])
                sides.append(dict(factor=factor, local_minus_remote=margin, strict_win=margin>0))
            result["thresholds"][f"{m}_{axis}"] = dict(denominator=float(den[0]), critical=float(critical[0]),
                                                        sides=sides)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "model_checks.json")
    cfg = parser.parse_args()
    with chdir(SAF):
        runs = analyze.load("final")
    if len(runs) != 10 or any(len(sessions) != 3 for sessions in runs.values()):
        raise ValueError("Expected ten applications and three seed files")
    summary, maxima, groups, blocks = {}, {}, [], []
    for app, sessions in runs.items():
        for seed, run in enumerate(sessions):
            if len(run["strategies"]) != 10 or len(run["exec"]) != 30:
                raise ValueError(f"Unexpected archive dimensions for {app}, seed {seed}")
            for st, record in run["strategies"].items():
                calls = [np.array(record[k], dtype=float) for k in KEYS] + [np.array(run["exec"])]
                means = [np.array([v.mean()]) for v in calls]
                for net,(up,down,rtt) in tuple(analyze.NETS.items()):
                    rate, kappa = up*1e6, down/up
                    for delta in (3., 10.):
                        with patch.object(analyze, "DEV", delta):
                            named = analyze.model(run, st, net)
                        groups.append([app,seed,st,net,delta])
                        for level,inputs in (("calls",calls),("means",means)):
                            remote = model(inputs, delta, rate, kappa, rtt)
                            columns = {}
                            for i,metric in enumerate(("T","E")):
                                target = named[i] if level == "calls" else named[i].mean()
                                maximum(maxima,f"{level}_{metric}_vs_named_model",remote[i]-target)
                                _,h,_,_,q = metric_terms(inputs, metric, rtt, kappa, delta)
                                columns["H"] = h
                                columns[f"Q_{metric}"] = q
                                for axis in ("delta","B"):
                                    key = f"{level}_{metric}_{axis}"
                                    s = summary.setdefault(key, counts())
                                    margin,error = test_axis(inputs,metric,axis,delta,rate,kappa,rtt,remote[i],s,maxima)
                                    columns[metric] = margin
                                    columns[f"{metric}_{axis}"] = error
                            order = ("H","Q_T","Q_E","T","E","T_delta","T_B","E_delta","E_B")
                            blocks.append(np.column_stack([columns[k] for k in order]))
    table = np.vstack(blocks).astype("<f8")
    raw = table.tobytes()
    sources = [Path(__file__), SAF / "analyze.py"] + [SAF/"results"/f"bench_final_s{s}.json" for s in range(3)]
    failures = sum(v["disagreements_outside_tolerance"]+v["boundary_failures"]+v["side_disagreements"]
                   for v in summary.values())
    overall = dict(paired_call_points=summary["calls_T_delta"]["points"],
                   paired_mean_points=summary["means_T_delta"]["points"],
                   strict_decisions=sum(v["points"] for v in summary.values()),
                   raw_disagreements=sum(v["raw_disagreements"] for v in summary.values()),
                   finite_thresholds=sum(v["denominator_positive"] for v in summary.values()),
                   side_checks=sum(v["side_checks"] for v in summary.values()),
                   side_disagreements=sum(v["side_disagreements"] for v in summary.values()))
    output = dict(tolerance="1e-12 * max(1, abs(local), abs(remote)), in s for T or J for E",
                  side_relative_displacement=SIDE, strict_rule="remote < local; equality is a tie",
                  parameters=dict(delta=[3,10],copy_bytes_per_s=analyze.SER,profile_Mbps_Mbps_s=analyze.NETS,
                                  CPU_W=analyze.P_CPU,TX_W=analyze.P_TX,RX_W=analyze.P_RX,idle_W=analyze.P_IDLE),
                  denominators=dict(H="e-p-(u+d)/SER, seconds; delta-energy denominator is P_CPU*H",
                                    Q_T="delta*H - (e+c+n*r), seconds",
                                    Q_E="P_CPU*delta*H - P_idle*(e+c+n*r), joules"),
                  overall=overall, summary=summary, absolute_error_maxima=maxima, validation_failures=failures,
                  paired=dict(group_columns=["app","seed","strategy","network","delta"], groups=groups,
                              rows_per_group="30 original calls at indices 0..29, then mean of those inputs",
                              columns=PACKED_COLUMNS, shape=list(table.shape),dtype="<f8",order="C",
                              encoding="base64(zlib(little-endian float64 row-major bytes))",
                              raw_sha256=hashlib.sha256(raw).hexdigest(),
                              values=base64.b64encode(zlib.compress(raw, level=6)).decode("ascii")),
                  worked_example=worked_example(runs["SensorAnomaly"][0]),
                  sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    cfg.output.write_text(json.dumps(output,separators=(",",":"),allow_nan=False)+"\n",encoding="utf-8")
    print(f"{len(groups)} session/profile/slowdown pairings; {len(table)} paired rows; {failures} failures")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
