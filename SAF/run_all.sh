#!/usr/bin/env bash
# One-shot reproduction of the SAF pre-experiment.
# Usage: bash run_all.sh [tag]   (default tag: repro)
set -euo pipefail
cd "$(dirname "$0")"
TAG="${1:-repro}"
PY="${PYTHON:-python3}"
STRATS="Full,FieldPrune,Delta,FieldDelta,Lazy,SAF,SAF-noCache,SAF-noRegion,SAF-noWriteSet,SAF-noDefer"
mkdir -p results figs
for s in 0 1 2; do
  "$PY" bench.py all "$STRATS" "$s" "$TAG" > "results/bench_${TAG}_s${s}.log" 2>&1 &
done
wait
"$PY" analyze.py "$TAG" > "results/analyze_${TAG}.log" 2>&1
"$PY" robust.py   > "results/robust_${TAG}.log" 2>&1
"$PY" mutants.py  > "results/mutants_${TAG}.log" 2>&1
echo "done: results/summary_${TAG}.md, results/robust.json, results/mutants.json, figs/"
