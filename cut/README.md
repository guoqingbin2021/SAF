# Reproducing the caller and row studies

Use the full experiment archive for recorded evidence. The source distribution includes the executable files, input subset and version pins. Start at the project root. All checks require Python assertions. The deployment was serial, with only trusted code and channels. Do not load arbitrary pickle payloads or run unreviewed third-party tests on a working machine.

## Offline

The Windows analysis environment used CPython 3.12.4, NumPy 1.26.4, pandas, SciPy, Matplotlib, pytest and psutil. See the root instructions for historical dependencies. Set PYTHONHASHSEED=7100, OMP_NUM_THREADS=1 and OPENBLAS_NUM_THREADS=1 before starting Python. Run the following in a new working copy.

    python -B cut/remote.py --pilot --out ../pilot
    python -B cut/check.py
    python -B cut/census.py
    python -B cut/plot.py ../figures
    python -B verify.py

The pilot also runs from the GitHub archive. The other commands require the original measurements. check.py verifies the ten deployed sources or inputs against the returned manifest, all recorded outcomes and order assignments, the historical panel denominator, the caller, shadowing and migration regressions, both statistical summaries and plot generation. verify.py also covers the predecessor studies. It does not buy resources, contact cloud hosts, download packages or execute third-party tests. Original time stamps are not re-created. See CLAIMS.csv and EVIDENCE.csv at the root of the full archive.

## Fresh sessions

Run each command in a separate Python process. Never overwrite the archived runs. The life and session outputs can share an empty destination. In a working copy, use the directory names loop, near and far under cut to recompute effects with summarize.py. Prefixes are nested.

    python -B cut/run.py --out ../new/loop
    python -B cut/run.py --life --out ../new/loop
    python -B cut/boundary.py ../new
    python -B cut/transitions.py ../new
    python -B cut/regress.py ../new/regression.csv

For a trusted two-host reproduction, install cut/requirements.txt in matching Linux environments. Copy the ten files in manifest.json unchanged to both ends. From that directory on the client use python -B remote.py --peer near --out near or substitute far at both positions. Configure an existing trusted SSH alias in ../.ssh/bench, with host key verification and a forced command running python -B engine.py in the worker directory. This uses binary standard input and output. No cloud control code, keys, machine addresses or account identifiers are included. Reconfigure only a dedicated, authorized test environment. The free local pilot needs no SSH. The two-host grid is the short seven workloads plus Sparse. Long, Pressure, MiB1, MiB4 and the 512-session sweep run locally. The code, data subset and license notes for the earlier work are under span. The new benchmark uses the same cases, jobs and pixel data. Numeric and image projections have restricted grammar. The logged Row, Dirty, Field, Auto and Separate names denote LazyRow, DirtyRow, LazyField, SAF and ungrouped SAF.

Timings are nanoseconds, memory columns use process peak KiB and bytes include application framing. Planning and preparation overlap. The residual includes uninstrumented work. Use ns for elapsed time. Each worker starts without cached receiver state for each session, while the initialized registry may persist. Read study.md and the supplement for the timing boundary and negative controls. The optional two further live methods mentioned in the design were not added to the timed panel. The independent release and Git studies below address applicability separately.

## History and upstream reproduction

Use a disposable copy with internet access for retrieval only, then review new upstream content and isolate test execution from credentials, writable projects and the network. Package tests and reduced-class execution are outside the offline audit. Re-fetching pinned heads may depend on upstream retention. Git and the Python test environment must be installed. Use a fresh bare-repository directory, export SAF_GIT as its absolute path, and keep the listed hash order. The context JSON is an intermediate cache of public source, regenerated from the pinned manifests.

    python -B cut/repos.py ../repos
    python -B cut/miner.py ../screen.json
    python -B cut/mine.py ../screen.json cut
    python -B cut/replay.py ../screen.json cut
    python -B cut/unique.py ../screen.json cut
    python -B cut/layouts.py ../screen.json cut

The expanded context uses at most three levels, so results concern reduced source, not every real dispatch. Repeated seed identifiers in history.csv do not imply different effective inputs. Use varied.csv for the independent sensitivity analysis and count transitions once. layouts.csv records initialized values under primitive bindings. Its eligibility check requires the same nonempty parameter list and an actual change in assignment text. Type and identity tokens are trusted. No business meaning is inferred from an undocumented semantic change.

The native test panel is separate. Use a short Windows path. Set PROOF_TEST_DEPS to an absolute isolated directory containing the test plugins listed in test-deps.txt. The two intermediate suite CSVs retain earlier setup attempts. Only native/suite.csv drives eligibility. Some packages, tests or releases were unavailable or failed, and dependency changes can alter test collection. We do not include upstream test payloads.

    python -B cut/fetchhold.py ../releases
    python -B cut/native.py ../releases ../scratch cut/native
    python -B cut/native_summary.py

The paper reports results from the fixed project and release lists. The current code uses cut/core.py and cut/binding.py. Legacy files under span and older directories retain prior behavior for attribution. In particular, the old analyzer does not implement the new scope and depth guards.
