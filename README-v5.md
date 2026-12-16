# SAF V5 replication guide

The V5 experiments ask when a client with less CPU time benefits from offloading. They cover 1,260 timed sessions of 16 calls each. The client faces the same CPU constraint whether it runs the method locally or sends work to another process. Both processes run on one Windows host. The results measure sensitivity to CPU availability and added link delay. They cannot establish the performance of a particular mobile device or physical network.

This archive preserves the V4 files, including the earlier controls and their original pilots. See `README-v4.md` for the large-state and incremental learning experiments and `README-v3.md` for the preceding studies. V5 pilots and task logs are excluded. `SHA256SUMS.txt` covers all files except itself.

## Check the recordings offline

Extract the complete archive into a fresh directory. Preserve file contents and line endings for the hash checks. The commands below start at the directory containing `SAF`. They use Python 3.12.4, NumPy 1.26.4, pandas 2.2.2 and Matplotlib 3.8.4. They require neither a GPU nor the source datasets.

```powershell
python -B SAF/extended/v3/verify.py
python -B SAF/extended/v5/heavy/report.py
python -B SAF/extended/v5/heavy/verify_confirm.py
python -B SAF/extended/v5/library/verify.py
python -B SAF/extended/v5/heavy/figure.py client_budget.pdf
```

Run the first command before regenerating any tables. It validates the archive manifest and checks the earlier design totals. The next three commands verify and regenerate the V5 summaries from the timed records. The last command draws the figure from the seed summaries. It plots the CPU-sharing image study and the two estimator studies with the added link delay. The separate image quota check appears in `confirm_summary.csv`.

## Follow the evidence

All paths below are relative to `SAF/extended/v5`. Each condition uses five seeds and three repetitions per seed. Each session starts with fresh application state, a warm runtime and an established loopback TCP connection. The time includes setup for the plan, the first upload and the final synchronization where applicable. Sum `elapsed_ns` and `setup_ns` across the 16 calls. Wait times are already included. Count wins across seeds.

### Image repair under CPU contention

See `heavy/design.md` and `heavy/meta.json`. The 9,600 calls in `heavy/calls.csv` cover 600 sessions using seeds 11, 23, 37, 53 and 71. In the `sharing` column, 0 denotes four local threads, 1 a dedicated single thread, and 2 through 4 a thread sharing one logical processor with one through three other jobs. The worker retains active batches on an NVIDIA A40. The client uses the CPU even when it runs the method locally.

The 128-sweep case (`deep`) compares local execution with selection and deferred replies (`SAF`), a full initial replica with deferred replies (`DirtyDueKeep`), selection with immediate replies (`SAFnow`) and a hand-written policy (`Hand`). The extra `SAFloop` control omits the added delay. The 48-sweep check (`reuse`) compares local execution with delayed-link SAF. Paced calls wait once before sending for 1 ms plus the time to transfer both directions of image payload at 1 Gb/s. This calculation excludes framing overhead.

`heavy/report.py` checks each step against the V4 records, including row, frame sizes, return value and preview. It writes `sessions.csv`, `seeds.csv`, `paired.csv` and `summary.csv` in `heavy`. For each seed, take the median session time over repetitions for each arm. Divide the control time by the SAF time within that seed and report the median of these five ratios. A ratio above one favors SAF. Dividing the two displayed median times can give a different value.

### Image repair under a Windows CPU quota

`heavy/check*.csv` and the matching JSON files contain 2,880 calls across 180 sessions using seeds 101, 103, 107, 109 and 113. The client runs one thread under three allocations. `heavy/verify_confirm.py` checks the schedules, outcomes and transfer counts and writes `confirm_seeds.csv` and `confirm_summary.csv` using the same paired calculation. Keep this run separate from the CPU-sharing experiment because the resource control and seeds both changed.

### Incremental learning

The records in `library/results/cap*.csv` contain 7,680 updates across 480 sessions using the first set of seeds. Both processes run on separate logical processors with single-threaded BLAS and OpenMP. The worker runs the original scikit-learn methods on a CPU. A local callback controls when the client retrieves the complete model. `Eager` returns it on each call. `Auto` returns it at a local check or at close. `Auto1G` adds one wait after receiving the reply and before decoding the model. The wait covers 1 ms and the transfer time for both application frames at 1 Gb/s.

`library/verify.py` compares frame sizes, predictions and closing state with V4. It regenerates `calibration.csv`, `sessions.csv`, `seeds.csv`, `seed_pairs.csv` and `summary.csv` in `library/results`. The estimator studies average the three repetitions within each seed, then average over seeds. The percentage saving is `100 * (1 - test_mean / control_mean)`. See `library/README.md` for the per-seed results and sensitivity to using medians.

## Repeat the timings in a working copy

These commands overwrite measurements. Use a separate extraction and keep the archived V4 reference data in place. Run the TCP experiments only between trusted local processes because they use Python serialization. For hardware and dependency details see `README-v4.md`. The original host had 32 logical processors. CPU affinity in the scripts assumes these processor IDs exist. Windows Job Object limits use ten-thousandths of aggregate CPU time. On this host 156, 78 and 39 nominally allow 49.92%, 24.96% and 12.48% of one logical processor. Zero leaves only the affinity constraint. Actual CPU shares vary. Inspect `heavy/calibration.csv`, `heavy/check*.json` and `library/results/calibration.csv`. A blocked process may regain CPU budget during a wait.

For image repair use PyTorch 2.5.1+cu121, CuPy 13.6.0, Numba 0.59.1, psutil and a CUDA 12 environment with NVRTC. The V4 loader fetches MNIST and verifies its SHA-256. From the extraction root run the following in PowerShell.

```powershell
Push-Location SAF/extended/v5/heavy
$env:CUDA_VISIBLE_DEVICES = '0'
python -B edge.py
python -B report.py
foreach ($u in 0,78,156) {
    python -B confirm.py $u
}
python -B verify_confirm.py
Pop-Location
```

For the estimators use scikit-learn 1.4.2, SciPy 1.13.1, threadpoolctl 3.6.0 and psutil along with the offline dependencies. Download and verify the 20 Newsgroups training archive once before launching the parallel runs. The launcher uses distinct CPU pairs for its five processes. The two estimators run separately at limit 39. The commands below also regenerate the combined figure.

```powershell
Push-Location SAF/extended/v4/library
python -B -c "import news_data; news_data.data()"
Pop-Location
Push-Location SAF/extended/v5/library
python -B launch.py
python -B verify.py
Pop-Location
python -B SAF/extended/v5/heavy/figure.py client_budget.pdf
```
