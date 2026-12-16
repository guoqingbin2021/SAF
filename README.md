# SAF replication package

**Access Plans for Selective State Transfer in Edge Computation Offloading of Python Methods**

## Check the results offline

Extract the ZIP into an empty directory. Open a terminal in the directory containing `SAF/`, `paired/` and this file. Use Python 3.12 with assertions enabled. The following command needs only the standard library.

```sh
python -B verify_artifact.py
```

The script verifies the files against `SHA256SUMS.txt`. It copies the 30 inputs listed in `paired/inputs.txt` and the analysis scripts into a temporary directory, regenerates six CSV tables from scratch and compares them byte for byte with the archived tables. It leaves the originals unchanged. Allow about 250 MB of temporary disk space. This check requires no network connection, GPU or external data.

To cross-check the statistics in a fresh Python 3.12 environment, install the analysis dependencies and run the extended check.

```sh
python -m pip install -r requirements-check.txt
python -B verify_artifact.py --independent
```

The second check uses SciPy and statsmodels to verify the signed ranks, two-sided exact probabilities, Vargha–Delaney effect sizes and Holm adjustments. [The analysis guide](paired/README.md) explains why the five observations in each comparison remain the unit of analysis. The 252 measured and 200 modeled comparisons reuse inputs and controls. The individual calls do not give additional independent observations.

## Where to find the code and evidence

The section numbers below refer to the supplement. The directory names v3 through v6 identify experiment groups in the source tree. Run timing experiments and scripts that rewrite tables in a separate working copy.

| Supplement | Study | Code and instructions |
| --- | --- | --- |
| 1–7 | Page selection, manual controls, ownership checks, library calls, joint TCP replay, link delays and cache retention | [Experiment guide](README-v3.md) and [source tree](SAF/extended/v3/) |
| 8 | Image repair, incremental estimators and library coverage | [Large-state guide](README-v4.md) and [source tree](SAF/extended/v4/) |
| 9 | CPU sharing and quota experiments | [CPU allocation guide](README-v5.md) and [source tree](SAF/extended/v5/) |
| 10 | Helper effects and library checks | [Effects](SAF/extended/v6/effects/README.md), [test coverage](SAF/extended/v6/reach/README.md) and [mixed keys](SAF/extended/v6/typed/README.md) |
| 11–12 | Online classifier, client overhead and link sensitivity | [Joint study](SAF/extended/v6/joint/README.md), [profiling](SAF/extended/v6/profile/README.md) and [links](SAF/extended/v6/link/README.md) |
| 13–18 | Earlier controls, constructed workloads, TCP, cache policies and consistency checks | [Experiment index](README-previous.md) and [original trace study](SAF/extended/REPRODUCE.md) |
| 19 | Paired estimates and source surveys | [Reproduction guide](paired/README.md), [comparisons](paired/statistics.csv), [pairs](paired/pairs.csv) and [coverage](paired/coverage.csv) |

Section 20 gives the entry points. Start with [the analyzer](SAF/footprint.py) and [the runtime](SAF/runtime.py) for the original implementation. The later protocols and checks live alongside their own experiment records. Some earlier scripts use historical filenames and output directories for figures. No paper source files are required.

## Data and platforms

The package includes the UCI [Optical Digits and Bike Sharing](SAF/extended/realworld/workloads/DATA.md) archives and [Online Retail](SAF/extended/realworld/retail/README.md), with attribution and license details in the linked guides. For new timing runs, [the image loader](SAF/extended/v4/heavy/kernel.py) fetches MNIST and [the text loader](SAF/extended/v4/library/news_data.py) fetches 20 Newsgroups. The [native adapter](SAF/extended/realworld/cache_policies/README.md) downloads pinned sources and builds on x86-64 Linux or WSL.

The check environment covers offline analysis. For new measurements, follow the individual guides for Windows CPU controls, CUDA, native builds and package versions. Machine load, CPU assignments and software versions affect elapsed time. The loopback measurements with added waits do not measure a physical wireless link. Keep the original seeds and session boundaries. Keep pilots, fault injections and modeled outcomes separate from timed comparisons.

## Recompute the paired analysis in a working copy

The `paired/` directory adds a retrospective timing analysis and a cross-check of the source surveys. It uses the archived observations and needs no external data, GPU or network connection. From the archive root run the following commands with assertions enabled.

~~~text
python -B paired/analyse.py
python -B paired/verify.py
~~~

The first command uses the Python 3.12 standard library and regenerates six CSV files in `paired/`. The second checks the test statistics and effect sizes using NumPy 1.26.4, SciPy 1.13.1 and statsmodels 0.14.2. See `paired/README.md` for definitions, aggregation and limitations.

## Verify the archived evidence

Use Python 3.12, NumPy 1.26.4, pandas 2.2.2 and Matplotlib 3.8.4. Leave assertions enabled. Run these commands from the extracted archive root. The first verifies the manifest and checks the v3 experiment totals. The remaining commands rebuild tables from recorded results and generate the link plot without downloading data, executing library tests or retiming workloads.

~~~text
python -B SAF/extended/v3/verify.py
python -B SAF/extended/v6/effects/verify.py
python -B SAF/extended/v6/reach/verify.py
python -B SAF/extended/v6/typed/verify.py
python -B SAF/extended/v6/joint/verify.py
python -B SAF/extended/v6/profile/verify.py
python -B SAF/extended/v6/profile/verify_clock.py
python -B SAF/extended/v6/link/verify.py
python -B SAF/extended/v6/link/figure.py link_limits.pdf
~~~

## Additional checks in SAF/extended/v6

- **Effects.** The effects directory contains five source contracts, the analyzer extension and 25 TCP sessions. Check summary.csv for omissions and guards.json for rejected calls. This experiment starts with a complete current receiver, then uses immediate write-back. The comparison with missing helper records uses log projections. A refusal is counted separately.
- **Package tests.** The reach directory records 1,615 selected installed test items per run. The counts.csv, methods.csv, shadow.csv and test_files.csv files separate the static population, entered methods, calls, admissions and source hashes. A local shadow check cannot measure offloading time.
- **Mixed keys.** The typed directory adds a separate adapter after observing the disjoint-set inputs. It validates a serial reconstruction of each call starting from the observed pre-state. All five runs have the same sequence. The test does not expand the static census.
- **Joint decisions.** The joint directory includes the online application, unmodified scikit-learn calls and the comparison with eight alternatives, followed by quota and continuous timing tests. It records 40,800 timed steps across 285 sessions. The preliminary subdirectory is kept for audit. Do not pool those measurements with the main trials. The application defines the bucket policy, counter edits and notification rule.
- **Client costs.** The profile directory holds separate results and clock runs with 7,680 timed calls across 480 sessions. Only the second run has synchronized worker timestamps. Process CPU and worker time overlap elapsed phases. The effect of separating the array buffer is sensitive to timing aggregation under link delay.
- **Link conditions.** The link directory contains 6,240 timed calls across 390 sessions. The image solver uses an explicit rectangle summary. The training protocol uses inline model replies and the same original methods as V5. Both studies use real loopback transport and a modeled additional wait.

The last three studies total 54,720 timed calls in 1,155 sessions. Calls within sessions share state, data can overlap across studies and the seeds are paired. The five-method checks, test-suite traces, mixed-key replay, fault injections, instrumentation checks and development runs are outside these totals.

## Retiming and scope

Each study directory includes a README with working directories, dependencies and rerun commands. Rerun in a separate copy. The image and training studies use Windows-specific resource controls, 32 logical processors and an NVIDIA A40 for the image worker. The machine runs both client and server. The original software environments need the versions specified in the earlier guides. Trust only local peers and inputs when running Python serialization experiments. Opening a real wireless connection or accessing an external device is unnecessary. The artifact does not establish production frequencies, hardware-specific speedups or general soundness for Python.

Three historical tracebacks in `SAF/results/bench_s0.log` through `bench_s2.log` omit a local workstation path. The original experiment source files and all 30 inputs to the paired analysis retain their archived bytes.
