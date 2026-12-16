# UCI Online Retail training and cache experiment

Daqing Chen's *Online Retail* (2015) is distributed by the UCI Machine Learning Repository under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The archive in [data/online-retail.zip](data/online-retail.zip) is an unchanged copy of UCI's workbook distribution. The license permits sharing and adaptation with attribution, a link to the license and an indication of changes. The two compressed page streams in this directory derive from our filtering, chronological partitioning and model execution. [Dataset and license notice](https://archive.ics.uci.edu/dataset/352/online+retail) · [DOI](https://doi.org/10.24432/C5BW33) · [Original ZIP](https://archive.ics.uci.edu/static/public/352/online+retail.zip)

## Population and outcome

The workbook has 541,909 lines. We discarded 9,288 cancellation lines and 134,697 further lines with no customer. The remaining 397,924 lines all had positive quantity. We retained all stock codes meeting these rules. The eligible population contains 4,339 customers and 3,665 stock codes. Workbook order resolves ties in invoice time. Each of the five disjoint time strata uses its first approximately 80% of eligible lines for one chronological training pass. Boundaries move left to avoid splitting the same timestamp. The remaining lines provide held-out targets. Stratum number 0–4 also seeds the initial factors. The strata cover different dates.

The regression target is the natural logarithm of one plus the observed quantity on a transaction line. Each customer and stock code has one contiguous 512-byte row with one bias and 63 latent factors, all float64. Rows occupy a single page-aligned C-order matrix and share pages without padding. Only entities in each training prefix get rows. Predictions sum a global intercept, the available biases and the inner product when both rows are known. A sequential SGD step uses the pre-update vector values in both gradients. The process updates the global intercept and both rows. The learning rate is 0.015, its global-intercept multiplier is 0.2, and the row penalty is 0.01. The regression baseline predicts the mean log quantity in the training prefix.

The NumPy and Numba kernels start from identical states and process the same rows in order. We compare all pre-update predictions, the full final table, the final intercept and all held-out predictions. Checks use relative tolerance 1e-11 and absolute tolerance 1e-12. Both implementations run on one core with single-thread numerical libraries. Each stratum supplies three timing repetitions per implementation, alternating the starting order. Timings measure the training loops including pre-update predictions. Parsing, initialization and held-out evaluation occur outside the timer. The recorded JIT warmup includes compilation and a four-line call. It can be added once when the five sequential windows share one process.

The instrumented reference reads the byte addresses of both actual row views in each training step. Dividing their offsets from the common page-aligned matrix base by 4,096 gives the reference stream, in customer then stock-code order. The stream measures payload-page demand for this model state. The scalar intercept, arguments, updated-page write-back and host page faults have separate semantics. Each cache starts empty. Eight policies replay the same stream at 16, 64, 128 and 256 pages. The full-history stream runs one session through every eligible line with a single model and ID assignment. It measures steady learning behavior and supplies no held-out accuracy estimate.

## Reproduction

Use a working copy because the drivers overwrite their result files. The measurement host used Python 3.12.4, NumPy 1.26.4, Numba 0.59.1, openpyxl 3.1.2, psutil and threadpoolctl 3.6.0 on Windows. The policy adapter ran in Linux under WSL. A Linux environment also supports these Python drivers. Use a Linux x86-64 build environment as described in the [native policy build instructions](../cache_policies/README.md).

From the directory containing `SAF`, these commands reproduce the models, obtain the page streams and run the policy sweeps.

```sh
retail=SAF/extended/realworld/retail
policies=SAF/extended/realworld/cache_policies
python3 -m pip install 'numpy==1.26.4' 'numba==0.59.1' 'openpyxl==3.1.2' 'threadpoolctl==3.6.0' psutil
python3 -B "$retail/retail_data.py" /tmp/retail.npz --archive "$retail/data/online-retail.zip"
python3 -B "$retail/train_retail.py" /tmp/retail.npz /tmp/retail-pages.json
python3 -B "$retail/full_history.py" /tmp/retail.npz /tmp/retail-lifetime.json
bash "$policies/build_policy.sh"
python3 -B "$policies/retail_replay.py" /tmp/retail-pages.json
python3 -B "$policies/retail_replay.py" /tmp/retail-lifetime.json --lifetime
```

To replay the supplied exact reference streams after building the native adapter, use these commands.

```sh
python3 -B "$policies/retail_replay.py" "$retail/data/training_pages.json.gz"
python3 -B "$policies/retail_replay.py" "$retail/data/lifetime_pages.json.gz" --lifetime
```

[training_results.json](training_results.json) contains the original environment, samples, split timestamps, training times, prediction metrics, state checks and source checksums. [history_results.json](history_results.json) records the uninterrupted trajectory. Native miss counts, admission and learning diagnostics, and rankings appear in [retail_sessions.csv](../cache_policies/retail_sessions.csv), [retail_ranks.csv](../cache_policies/retail_ranks.csv) and [retail_lifetime.csv](../cache_policies/retail_lifetime.csv). Each per-session offline lower bound allows admission bypass. It keeps those pages with the earliest next uses among the current residents and the incoming page. The per-session digest covers the compact JSON list of page IDs followed by one LF, independently of host text-file line endings.
