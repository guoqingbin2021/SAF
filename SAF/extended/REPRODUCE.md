# Experiments supporting the SAF manuscript

Extract the experiment ZIP into a fresh directory. The paths below start at the directory containing `SAF`. The inherited scripts and historical tables are under `SAF/` and `SAF/results/`. The new experiments and execution records are under `SAF/extended/`. The three final trace files are the data used for the model comparisons.

The extensions ran on Windows 11 with Python 3.12.4, NumPy 1.26.4, SciPy 1.13.1 and Matplotlib 3.8.4. The source survey also used scikit-learn 1.4.2, statsmodels 0.14.2, pandas 2.2.2 and threadpoolctl 2.2.0. The latter combination affected which module imports resolved on this host. Compiled numerical dependencies and timing can vary by distribution. The older archive supplies minimum Python-library requirements only.

| Evidence | Entry point | Recorded output |
|---|---|---|
| Three archived 30-call seeds | `SAF/bench.py` and `SAF/analyze.py` | `SAF/results/bench_final_s*.json` |
| Matched seed analysis and network sweep | `SAF/extended/trace/trace_analysis.py` | `session_metrics.csv`, `bandwidth_rtt_grid.csv` and `trace_summary.json` beside the script |
| Formula and break-even checks | `SAF/extended/trace/model_checks.py` | `model_checks.json`, with per-call inputs for the worked example and agreement counts for both metrics |
| Worked footprint and write-back examples | `SAF/extended/trace/footprint_examples.py` | `footprint_examples.json`, with per-call mask comparisons, a replay of the first ARMap call, and matched eager and deferred download accounts for two seed-0 sessions |
| Figures from traces and worked example | `SAF/extended/trace/trace_figures.py` and `plan_figure.py` in the same directory | Vector PDFs under `TOSEM_Overleaf/figues/` |
| Measured two-process requests | `SAF/extended/tcp/tcp_bench.py` | `tcp_results.json`, with separate `plot_measured.py` for the figure |
| Independent element masks | `SAF/extended/oracle/array_oracle.py` | `oracle_results.json` |
| Original and conservative semantic replays | `SAF/extended/oracle/guard_bench.py` | `guard_results.json` |
| Primary benchmarks with eager write-back and guard | `SAF/extended/guarded_main/replay.py`, `same_host_control.py`, `archive_lte.py` | Thirty session traces, same-host control and same-archive LTE comparisons |
| Library definition census and fitted receivers | `SAF/extended/corpus/survey.py` and `field_checks.py` | `methods.csv` and `field_checks.json` |
| Unmodified robustness driver rerun | `SAF/robust.py`, launched from a fresh folder containing `results/` | `SAF/extended/replay/results/robust.json` |

The TCP, oracle and guarded-main directories have their own README files with commands and definitions. The supplement gives the analysis equations and comparison denominators. Regenerate outputs in a working copy. Several inherited drivers write to fixed paths even when the main experiment uses a new tag.

The original robustness table recorded 900/900 passing calls. The fresh unmodified driver recorded 600/900 using an immediate physical-state check. The logical-state checks, independent array oracle, two changes to the dispatch and write-back policies, and the new main-suite replay supply separate evidence. Read the two result sets using their stated checks.
