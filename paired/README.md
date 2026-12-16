# Paired timings and source coverage

Run the commands below from the archive root. The analysis reads 30 archived inputs and regenerates all six CSV files in this directory. To check that none of the results depend on precomputed tables in this directory, run the analysis in a second copy containing only the five Python scripts under `paired/` and the complete `SAF/` directory.

~~~text
python -B paired/analyse.py
python -B paired/verify.py
~~~

Leave assertions enabled. The first script uses only the standard library and was tested with Python 3.12.4. The optional second script checks the Wilcoxon statistic and exact probability with SciPy, the Vargha-Delaney statistic against the normalized Mann-Whitney U statistic, and the Holm adjustment with statsmodels. The versions used here are NumPy 1.26.4, SciPy 1.13.1 and statsmodels 0.14.2. None of these steps starts a timing run.

## Locate a comparison

Filter `statistics.csv` by `study`, `case`, `method` and `control`. For example, `solver,deep_0,SAF,Local` compares offloading with four local threads. Keep the first three fields and change the control to `DirtyDueKeep` for full input with deferral or `SAFnow` for immediate replies with selected input. In this study `deep_1` denotes one dedicated thread. Cases `deep_2` through `deep_4` add one through three competing jobs on that processor. Other studies use different suffixes, including link rates and CPU quota units.

The same four fields identify five rows in `pairs.csv`. Each row contains the paired seed or window, unit, two elapsed times in milliseconds and the path to the underlying observations. The 2,260 rows reuse controls and inputs. Each individual contrast has five pairs. Replays, calls and overlapping windows provide no additional independent replications.

## Read the estimates

Let T denote the tested method and C the control. Lower elapsed time wins.

- `method_median`, `control_median` and their means summarize each arm separately. The delta columns summarize C minus T in milliseconds. A positive delta favors the tested method.
- `median_speedup` is the median of the five C/T ratios. The paired percentage savings use 100 times (1 - T/C) within each pair. The minimum and maximum are observed values. `saving_from_means_pct` instead uses the ratio of the two sample means.
- `wins`, `losses`, `ties` and `paired_win_share` use matched seeds. `A12` compares every tested time with every control time across seeds. Both shares give half credit to ties. An A12 above 0.5 favors the tested method. The 25 cross-combinations describe marginal separation and add no independent observations.
- `Wplus` and `Wminus` are the sums of the ranks of absolute differences for positive and negative deltas. `W` is the smaller sum. The paired rank-biserial correlation equals their difference divided by their sum. It ranges from -1 to 1 and is positive when the larger rank sum favors the tested method.
- `p_two` uses all 32 possible sign assignments for the two-sided signed-rank test. All five differences in each comparison were nonzero and had distinct absolute values. The reference distribution assumes independent differences symmetric about zero under the null. Shared inputs, overlapping windows and the single host limit the interpretation. Even five wins give a minimum two-sided probability of 0.0625. `p_holm` applies Holm adjustment separately to the 252 measured comparisons and the 200 modeled comparisons. All adjusted values equal 1. These retrospective comparisons establish neither significance at 0.05 nor equivalence.

## Trace the inputs

`collect.py` defines the groups and preserves the within-seed summaries used by each study. `legacy.py` reconstructs per-call window means and totals for 32-call library sessions. `more.py` adds further kernel controls. `analyse.py` computes the statistics. The following groups use times in milliseconds.

- `kernel`, `kernel_extra` and `reference` use the two TCP kernels at 96 or 320 calls. The reference measures only the local kernel. All five protocols share that timer. `manual` and `manual_extra` use a separate plan-reuse run with setup costs charged where incurred. `editlog` uses the lower backend. `readonly` compares 15 library queries.
- `resident`, `paced`, `solver` and `quota_check` vary the image solver's data retention, link delay and client allocation. `training` and `quota_train` cover two incremental estimators.
- `online` and `continuous` cover classifier sessions. `codec` uses the synchronized profiling run. `link_image` and `link_train` vary added link delays.
- `model` compares two policies with local time and the per-seed minimum among Full, Delta, FieldPrune, FieldDelta and Lazy. `model_abl` compares SAF with four ablations under LTE. Both groups report modeled mean call latency.

`legacy.csv` contains the intermediate kernel, manual and read-only pairs. `descriptives.csv` reports means, medians, standard deviations, extrema and tie checks. Its diagnostic `diff_` columns use T minus C, the opposite sign from the savings in `statistics.csv`.

## Check coverage

`coverage.csv` supplies the numerator and denominator of each screen, reach count and sensitivity check. `inference_join.csv` matches 214 inference entries to a separate census of 10,627 definitions using package, source path, class, method and definition line. Its screen and compilation fields describe the census. An `outside` label marks the unmatched entry. Of 213 matches, eight met the extended indexing syntax. Seven could read the entire receiver and one required fallback. None passed the final screen. The entry counts with and without the most frequent lookup refer to selected tests in two packages. They cannot estimate production usage.
