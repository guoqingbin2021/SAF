# SAF V4 replication guide

This archive retains the V3 results and source. Start with README-v3.md for earlier controls. SHA256SUMS.txt covers all archive entries except itself. The subdirectories below are relative to SAF/extended/v4. Inspect the frozen CSVs before running experiments in a working copy. The protocols use Python serialization between trusted local peers. Do not expose them as services.

## Recompute without a GPU

From heavy run these commands using Python 3.12, NumPy 1.26.4, pandas 2.2.2 and Matplotlib 3.8.4. Preserve the exact distributed source bytes because the checks verify hashes.

    python -B summarise.py
    python -B verify_paced.py
    python -B figure.py large_state.pdf

The first command recomputes sessions, by_seed, summary and paired tables from calls.csv and audit.csv, and the corresponding files with a resident- prefix. The second matches the 5,760 link sensitivity observations to their reference records and recomputes paced_by_seed.csv and paced_summary.csv. The last redraws the figure. Run python -B verify.py from library to check the estimator outcomes. See library/README.md for data preparation and page accounting. The scope/README.md gives the corpus commands. Original inputs for the definitions and the 15-query trace come from V3.

## Repeat the measurements

The Windows installation had 32 logical processors on an Intel Xeon Platinum 8458P and NVIDIA A40 GPUs. We used one A40 for a formal experiment, a warm process, cold application state and a persistent loopback TCP stream. See heavy/meta.json for versions. The environment includes PyTorch 2.5.1+cu121, CuPy 13.6.0, Numba 0.59.1 and psutil. Select a CUDA 12 capable device, make NVRTC available and set the client and worker affinity lists in the scripts to available CPUs before porting to a different machine. Do not compare hashes of edited scripts to the archived measurements. The processor allocation is local to each experiment. Other processes were active during some runs, including corpus and estimator studies on other processor sets and a separate GPU pilot. Timings vary with host load. For the frozen runs the timed protocols were ordered randomly within each repetition. Pilot files are separate and excluded from every summary.

From heavy in a working copy run the following.

    python -B run.py
    python -B resident.py
    python -B changes.py
    python -B paced.py
    python -B summarise.py
    python -B verify_paced.py
    python -B figure.py large_state.pdf

The input is the training partition of MNIST. kernel.py downloads https://storage.googleapis.com/tensorflow/tf-keras-datasets/mnist.npz and checks SHA-256 before loading it. The 20 Newsgroups loader separately downloads the by-date archive and checks the checksum recorded by scikit-learn. No copy of those two datasets is included. The scripts reproduce execution and transfers, not classifier accuracy. Data access is unnecessary to recompute the two new sets of timings from the raw recordings.

## Reading the results

The image solver is a constructed benchmark on real masked images. Its aligned batch is a whole transfer unit. V3 analysis generates the read and write indices and a specialized adapter recognizes a simple local predicate. There are no client-side edits to the image field. A retained full replica therefore incurs no scan and no further uploads after the first call. No trace tests arbitrary Python effects. The single-seed pilots informed implementation and are exploratory. The host-staged comparison is recorded separately from the post hoc GPU-retention and link retests. The latter reuse input seeds. They are sensitivity analyses, not independent replications.

| Label in a recording | Interpretation |
| --- | --- |
| Jit1 and Jit4 | Native local stencil on one and four CPU threads |
| Torch1 | Local one-thread tensor expressions |
| GPU and GPUkeep | Local A40 with per-call host staging or GPU retention |
| Dirty and DirtyKeep | Full initial host replica, no later host edits, immediate row replies |
| DirtyDue and DirtyDueKeep | Same full input, defer replies until a preview or close |
| SAFnow | Generated row plan with immediate replies |
| SAF | Generated row plan and local callback, staged in run.py and GPU-resident in resident.py and paced.py |
| Hand | Same traffic with specialized hand-written rules |
| SAFcpu | Host-staged selective protocol on a four-thread CPU worker |
| SAFstage | Host-staged GPU protocol, matched again in the retention retest |

A timing includes setup_ns plus elapsed_ns. plan_ns is already included. The session initial data copy common to every arm is outside the clock. Every protocol starts with empty worker state. Each client checks returns, previews and final state. Only separate audit trials send intermediate digests. In paired.csv a positive percentage means the automatic plan used less time or fewer bytes. warm_ms drops the entire first request but retains the closing flush. The paced study adds a single blocking wait before a request using both directions of known row payload. It measures no physical network. Each paired timing uses a seed median over three repetitions, then reports the median of five seed reductions. The library results instead compare averages over the three repetitions and five seeds. Threshold 22 was chosen to produce intermittent checks. The library adapter analyzes an application callback and does not infer internal scikit-learn writes.

## Link from claims to evidence

| Material | Evidence | Limits |
| --- | --- | --- |
| Article large-state figure and transfer contrasts | heavy/resident-paired.csv and heavy/resident-by_seed.csv | Repeated fixed-shape rows and known local code |
| Supplement host staging and sensitivity | heavy/paired.csv, heavy/value_changes.csv, heavy/paced.csv | Application waits include scheduling overhead |
| Two incremental estimators and missed predictions | library/results/summary.csv, calls.csv, diagnostic.csv and ideal_sessions.csv | Whole-estimator callback in one project |
| Candidate counts and query matching | scope/definitions.csv, scope/observed.csv | No population-level estimate of actual benefit |
| Missed helper mutations | scope/effects.csv and scope/guard.csv | Per-call local state reconstruction, no TCP or speed claims |
