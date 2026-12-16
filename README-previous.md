# Replicating the five-seed study

Extract to a working copy. Seeds 0 through 4 define each replicated experiment. Files in `SAF/results` are the historical machine's records. Use the directories below for the five-seed results and actual process-boundary timings. Directory-specific README files record exact versions, data attribution, CPU/thread settings and commands.

| Question | Entry point | Archived evidence |
| --- | --- | --- |
| Ten constructed workloads and five transfer baselines | `SAF/extended/five_seed/run_five.py`, then `analyze_five.py` | Fifty workload/seed JSON files, separate rank and ablation CSVs, execution and environment logs |
| Read-only TCP | `python -B SAF/extended/tcp/tcp_bench.py --seeds 0 1 2 3 4 --calls 10 --output readonly-repeat.json` | `SAF/extended/revision/readonly_tcp.json` |
| Mutable TCP over UCI digits and bikes | [Workload instructions](SAF/extended/realworld/workloads/README.md), including the native adapter build | `tcp_extended_results.json` (primary eleven-way run) and `tcp_extended_verification.json`. Other TCP results in this directory are pilots |
| SIEVE, 3L-Cache, S4-FIFO and classical controls | [Native build, code versions and paper links](SAF/extended/realworld/cache_policies/README.md) | `policy_sessions.csv` and `policy_ranks.csv`; CloudPhysics is an activation diagnostic |
| Online Retail training and cache demand | [Retail reproduction](SAF/extended/realworld/retail/README.md) | Raw licensed workbook, compressed page reference streams, training results, rank and lifetime CSVs |
| Correctness, full primary replay and mutation checks | `python -B SAF/extended/revision/check_semantics.py guards` (or `primary`, `mutants`) | `guards.json`, `primary.json`, `mutants.json` in that directory |
| External code and fitted library objects | `SAF/extended/corpus/survey.py`, `SAF/extended/revision/library_replay.py` | Census of 214 definitions and 35 dynamically checked fit/seed combinations |

Raw datasets for Optical Recognition of Handwritten Digits and Bike Sharing are under `SAF/extended/realworld/workloads/data/`, and Online Retail is under `SAF/extended/realworld/retail/data/`. The respective DATA and README files give the UCI links, CC BY 4.0 licenses, transformations and original authors. The native build downloads pinned public source archives and checks digests. The replays require x86-64 Linux or WSL for that adapter. Numerical training and the main benchmark were measured under Windows. A fresh build can have a different native binary hash. The primary mutable measurements were made in WSL so all finite policies could use the same native interface. Keep the same-host comparison groups when reporting time.

The five-seed CPU runs cap BLAS threads. Each method update is chronological within a session. Keep this order when parallelizing across workloads. For retail, compare the warmed loop and a separate cold-JIT-inclusive sum. Recorded times do not include data download, Excel parsing or held-out evaluation.

For regeneration of paper figures see `five_seed/plot_effects.py`, `realworld/workloads/plot_results.py`, `revision/plot_policy_grid.py` and `realworld/retail/plot_cache.py` under `SAF/extended`. The constructed grid illustration comes from `trace/plan_figure.py`.
