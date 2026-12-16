# Incremental training under client CPU limits

## Research question and scope

When client CPU time is scarce, is it faster to train locally or send updates to a worker? Both strategies run on the same constrained client. The client prepares requests, derives the condition for local model access, sends and receives models, deserializes replies and makes local predictions. The worker starts independently on a different logical processor before the client quota takes effect. We left system power settings unchanged.

As in V4, we used scikit-learn 1.4.2, the 20 Newsgroups corpus and a threshold of 22. A client callback uses the class counts in the current batch to decide whether to predict. The program extracts the branch condition from that callback. Each session starts with a fitted model and runs 16 updates on batches of 256 documents. The client synchronizes the full model whenever it needs a local prediction and again at session close. We called both library methods unchanged. This experiment tests how a restricted callback controls whole-model write-back. It does not analyze which parts of the parameter matrices the library methods read or write.

## Host, quotas and calibration

The Windows host has 32 logical processors. We pinned the client and worker to one logical processor each and limited BLAS and OpenMP to one thread each. The V4 library baseline also used a single thread. The four-thread baseline belongs to a separate image experiment.

One quota unit represents one ten-thousandth of total host CPU time. A setting of 0 applies processor affinity alone. The Windows Job Object hard cap limits the CPU time available to the process. It permits short bursts, so a fixed reduction in clock frequency would have a different effect. Before and after timing each group, we ran a SHA-256 loop for at least three seconds and recorded the ratio of process CPU time to wall time. The measured ranges below express that ratio as a percentage of the available time on one logical processor.

| Quota units | Nominal cap on one logical processor | Measured utilization | Processor IDs (client, worker) |
|---:|---:|---:|---|
| 0 | No additional cap | About 100% | 20, 22 |
| 156 | 49.92% | 51.6% to 58.8% | 25, 26 |
| 78 | 24.96% | 27.1% to 29.3% | 27, 28 |
| 39 | 12.48% | 10.8% to 14.7% | Classification (29, 30), clustering (31, 23) |

Groups ran concurrently on different logical processors. They may have competed for memory bandwidth or experienced scheduling effects. All four strategies in a group used the same processor pair. At quota 39 each task had its own pair. These measurements show how performance varies with CPU time on one x86 host. They do not predict the performance of a particular ARM board.

## Main results

Times are mean wall-clock milliseconds for 16 updates. Local trains on the client. Eager trains on the worker and returns the full model after every update. Auto uses the same loopback TCP connection and returns the model when the client needs to read it. Auto1G adds a delay to Auto to represent a symmetric 1 Gb/s link with a 1 ms round trip per request. Each win counts a seed for which the strategy was faster than Local at the same client quota.

| Task | Quota | Local time ratio | Local | Eager | Auto | Auto1G | Auto wins | Auto1G wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SGDClassifier | 0 | 1.00 | 246.53 | 725.82 | 420.07 | 1437.63 | 0/5 | 0/5 |
| SGDClassifier | 156 | 1.33 | 328.23 | 794.43 | 453.30 | 1444.51 | 0/5 | 0/5 |
| SGDClassifier | 78 | 3.40 | 838.49 | 1423.35 | 659.43 | 1433.90 | 4/5 | 0/5 |
| SGDClassifier | 39 | 7.86 | 1938.80 | 3024.51 | 1191.78 | 1634.63 | 5/5 | 4/5 |
| MiniBatchKMeans | 0 | 1.00 | 174.02 | 691.71 | 353.86 | 1385.05 | 0/5 | 0/5 |
| MiniBatchKMeans | 156 | 1.23 | 213.77 | 750.25 | 418.91 | 1383.00 | 0/5 | 0/5 |
| MiniBatchKMeans | 78 | 3.43 | 597.05 | 1372.63 | 596.46 | 1465.95 | 3/5 | 0/5 |
| MiniBatchKMeans | 39 | 7.96 | 1385.65 | 3048.41 | 1220.09 | 1524.55 | 3/5 | 1/5 |

For each quota, method and seed, we ran the four strategies in randomized order over three repetitions. We averaged the three session times within each seed and then averaged across the five seeds. The reported percentage reduction equals 100 × (1 − mean strategy time / mean control time). The local time ratio uses Local at quota 0 for the same task as its denominator. The five seeds reuse some documents, so the 7,680 updates cannot be treated as independent samples.

At the tightest quota, Auto reduced classification time by 38.53% relative to Local. With the added delay, Auto1G still saved 15.69%. For clustering, Auto saved 11.95% and Auto1G took 10.02% longer. Auto beat Eager for both tasks at every quota and seed. The synchronization time saved on loopback may be insufficient to offset link costs.

| Seed at quota 39 | Local predictions | Classification, Auto reduction | Classification, Auto1G reduction | Clustering, Auto reduction | Clustering, Auto1G reduction |
|---:|---:|---:|---:|---:|---:|
| 11 | 4 | 55.22% | 33.11% | 22.73% | −0.59% |
| 23 | 3 | 39.23% | 21.05% | −8.45% | −13.37% |
| 37 | 4 | 40.23% | 17.36% | 14.34% | −2.10% |
| 53 | 2 | 53.16% | 29.65% | 52.34% | 14.05% |
| 71 | 6 | 2.94% | −24.32% | −21.48% | −46.40% |

Seed 71 required six local predictions and seven synchronizations including session close. Seed 53 required two predictions and three synchronizations. Inputs also varied across seeds, so prediction counts alone cannot explain the differences. At quota 78, Auto reduced mean clustering time by only 0.10%. Using the median of the three repetitions instead of the mean changes the win count from 3/5 to 2/5. For clustering at quota 39, the same change raises the Auto1G win count from 1/5 to 2/5. See `med_wins` in `results/summary.csv`.

## Timing and consistency checks

Each strategy starts with the same fitted model and an empty worker replica. The connection and runtime are warm. Net session wall time sums `elapsed_ns` and `setup_ns` over all steps. It covers plan construction, the initial cold upload, transmission and receipt of the current batch, training, write-back, application of replies, local predictions and final synchronization. We exclude preprocessing, copying the common starting state, logging and computing correctness digests. Each update must return the same object by identity. Prediction digests must match the V4 local audit at each step. We also check the full estimator digest at session close. This experiment does not add a full read of worker state after every update.

For Auto1G, the client waits once after receiving the actual reply frame and before deserializing the returned model. The requested wait is 1 ms plus (8 × application-frame bytes in both directions / 10⁹) seconds. We record the requested and elapsed wait for every exchange. This wait counts toward the session time. The experiment uses loopback and does not simulate packet loss, queueing or a physical network. The constrained process may regain CPU budget while waiting, so adding the delay to a separately measured Auto time need not reproduce Auto1G time.

Only the first step records `whole_trial_cpu_ns`. The process clock covers the entire client trial, including copying the common initial state, computing result digests outside the timed interval and constructing records. It excludes the worker process. The clock has limited resolution. We use this measure for resource diagnostics and never add it to net wall time. For classification, tightening the quota from 0 to 39 increased total client CPU time from 272.92 to 301.04 ms for Local, from 177.08 to 192.71 ms for Auto and from 173.96 to 178.12 ms for Auto1G. Wall time changed much more than CPU time.

## Reproduction

Keep the directory structure intact. Run the commands below from `SAF/extended/v5/library`. Offline verification needs Python 3.12, pandas 2.2.2, NumPy 1.26.4 and the original `mutable.py`, `news_data.py` and `results/calls.csv` under `../../v4/library/`. Preserve the original script bytes and line endings because `verify.py` checks the file hashes. To rebuild summaries from the step records without downloading the corpus, run

~~~text
python -B verify.py
~~~

Retiming also requires Windows Job Object support, an isolated Python environment, psutil, SciPy 1.13.1, scikit-learn 1.4.2 and threadpoolctl 3.6.0. The V4 scripts give priority to `localdeps` if that directory exists under the V4 library directory. For a fresh installation, use an archive copy without that directory. Follow the V4 instructions to prepare `20news-bydate.tar.gz` and check its SHA-256 digest. If the file is missing, call the V4 `news_data.data()` once in a single process to download it before launching concurrent jobs. Check the processor IDs in `launch.py` before running. The quota units yield the nominal percentages above only on a host with 32 logical processors. Run the following commands in a working copy because they update the records.

~~~text
python -B launch.py
python -B verify.py
~~~

The `results/` directory contains the following files.

- `cap*.csv` holds raw timing records. The matching `cap*.json` files record CPU affinity, runtime libraries, data digests and the calibration checks before and after timing.
- `sessions.csv` contains 480 separately timed sessions. `seeds.csv` gives within-seed means.
- `seed_pairs.csv` lists controls and relative reductions for each seed. `summary.csv` gives ratios of means, win counts and sensitivity to median aggregation.
- `calibration.csv` contains the calibration records.

For every run of each strategy, we checked upload and download frame sizes against the V4 records for the same task, seed, step and underlying protocol. Run the TCP experiments that use `pickle` only in a trusted local environment.
