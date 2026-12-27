# SAF

Source companion to Updating State Transfer Plans across Versions of Offloaded Python Methods.

SAF derives state requests from a restricted Python method and its caller, keeps pending changes until an observation or overwrite, and revises descriptions when dependencies change. This research prototype assumes trusted code, serial execution and explicit binding information. It does not transparently support arbitrary Python.

## Current release

Read [the replication instructions](cut/README.md) first. The active receiver analysis and caller front end are cut/core.py and cut/observer.py. All older directories retain historical implementations for the results obtained with those versions. Do not use the older implementations as correctness fixes. Run python -B cut/remote.py --pilot --out ../pilot from either distribution. Run python -B verify.py only in the complete archive. It performs no network calls. No cloud account is needed to check the archived results.

## Prior window experiments

The prior window study is documented in [its original guide](span/README.md). Its reference implementation lives in span/core.py. The historical folders keep prior results, including the older field collector and its measured failure cases. The four research questions cover observation correctness and scope, remote time and traffic, mechanisms and equally optimized controls, and maintenance. The prior cloud comparisons used these two samples.

* Window study and mechanism controls, seeds 20201 to 20220.
* Follow-up without redundant schema checks, seeds 20301 to 20320. The hand-written selectors have access to the same grouping and cross-version retention.

Run python -B span/runner.py --pilot --out ../pilot for a smoke test from either distribution. Run python -B verify.py from the experiment distribution for offline verification. Its CLAIMS.csv and EVIDENCE.csv index the paper. No cloud account is needed.

## Earlier experiments and evidence

The paper uses four questions. This earlier round is in proof. Runs under cloud/runtime describe an earlier version. Do not attribute those host measurements to the new bindings. The GitHub companion contains source and input pins. Use the full experiment archive for offline analysis. In a clean extraction use CPython 3.12.4 with the versions in requirements-check.txt and assertions enabled.

    python -B verify.py
    python -B proof/check.py
    python -B proof/results.py ../recomputed
    python -B proof/figures.py ../replotted

The first command already includes the second. No external downloads, compiler, credentials or cloud subscription are necessary for these checks. They verify the collected evidence and rerun deterministic examples. They do not rerun upstream code or recreate the measured machine times. The CSVs in proof/summary use positive time savings for a faster candidate, including for comparisons with HandFree. The column x is the candidate median and y is the reference median, both in milliseconds. Rank tests use the paired differences. An interval containing zero does not establish equality.

### Recollecting in a disposable source copy

Keep the inputs and results in separate directories. Do not run collection scripts in the evidence archive. Use the vendor and source instructions below. The tests execute upstream Python and require a trusted, disposable environment. Only use the binary protocol with a trusted child process. Do not expose a pickle endpoint. No cloud controller or access keys are distributed.

1. For the 24 controlled updates, the 41 native candidates and the helper checks, prepare reviewed-changes.json and source-versions as below. The 36 pairs with two valid endpoints are computed from the full screen. Each frozen predecessor is checked on its own release first.

       python -B proof/aliases.py proof/aliases.csv
       python -B traceplan/edges.py proof/edges.csv
       python -B learn/edits.py ../reviewed-changes.json proof
       python -B traceplan/effects.py ../reviewed-changes.json proof
       python -B proof/fair.py ../source-versions ../new-endpoints

2. For profiled source releases, use fresh work directories. The two component lists are releases.txt and holdout.txt in proof. Use the exact source pins. The third pass is the development sample and holdout is the independent set. Earlier scripts upstream.py and second.py are diagnostic. Do not pool attempts. The original runs used the host pytest environment and an extra dependency directory. Set PROOF_TEST_DEPS to its absolute path. Use separate isolated test dependencies as needed. The supplement and suite.csv retain missing components and failing test runs. Project tests and timing can differ on a new machine.

       python -B proof/sources.py ../releases
       python -B proof/fetchhold.py ../releases
       python -B proof/third_proof.py ../releases ../test-logs proof/third
       python -B proof/holdout_proof.py ../releases ../test-logs2 proof/holdout

   Source distribution extraction may require a short absolute path on Windows. Use the table of observed exits when interpreting coverage. The extra packages were hypothesis 6.112.1, freezegun 1.5.1, pretend 1.0.9, nose 1.3.7, railroad-diagrams 3.0.1, ephemeral-port-reserve 1.1.4, pytest-mock 3.14.0 and pytest-xprocess 0.23.0. After generating summary/paired.csv, run the additional source-body diagnostic with python -B proof/returns.py ../releases. A return summary preserves argument aliases. It never licenses skipping argument evaluation. No service consumes a speculative replay projection.

3. For binding comparisons prepare SAF_VENDOR and SAF_SENTIMENT as below, with OPENBLAS_NUM_THREADS and OMP_NUM_THREADS both set to 1. Use CPython 3.12, setuptools and a C compiler for the compiled arms. Build locally, then run these commands in the repository root.

       python -B proof/run.py
       python -B proof/build.py
       python -B proof/guardtest.py
       python -B proof/fastrun.py
       python -B proof/leaserun.py

   Guarded reuse is restricted to the audited classes and callbacks. A lease is only valid within a synchronous owner that excludes outside changes. Per-partition output is merged into the two files for each round. The raw combined records and stream indices are retained. The manifest excludes intermediate shards and native binaries.

4. For the two-process experiment use the source histories in mined.json, SMS and River from SAF_VENDOR, networkx, NumPy, psutil and the MNIST training images from https://ossci-datasets.s3.amazonaws.com/mnist/train-images-idx3-ubyte.gz with the hash checked by prepare.py. Set PYTHONHASHSEED to 7100 before launching Python. The runner accepts a local worker by default. The initial folder uses the first syntax cache and the parent uses the revised one. The initial runner and revised runner have separate seeds and manifests.

       python -B proof/route/initial/prepare.py ../mined.json ../train-images-idx3-ubyte.gz ../portable1
       python -B ../portable1/runner.py --out proof/route/initial/loop
       python -B proof/route/prepare.py ../mined.json ../train-images-idx3-ubyte.gz ../portable2
       python -B ../portable2/runner.py --out proof/route/loop

   Interpret retries, choices and specifiers as adapted version paths with manual counters, collections and input generation. The worker returns ordinary batch outputs. All counters are committed before replacing the version or closing the stream. The portable experiment does not benchmark the compiled service guard. Use the companion archive to rebuild statistics from the recorded runs without recreating third-party code.



### Revised host study

The measured runs of the portable protocol live in proof/route under match (Hangzhou to Hangzhou, 2 to 2 vCPUs), near (Hangzhou to Hangzhou, 2 to 8) and far (Hangzhou to Beijing, 2 to 8). They reuse the second local manifest and seeds. The trial on seed 17000 was a pilot only. Rebuild portable2 with the steps above and verify the six hashes against proof/route/manifest.json. Recompute the input diagnostics with the following command.

    python -B proof/route/overlap.py ../portable2 ../overlap.csv

For independent collection, use mutually trusted hosts with a previously verified private SSH configuration, strict host keys and the same files in the working directory on both ends. No account identifiers, private keys or provisioning commands are included. Create an isolated Python 3.10 environment named env under the working directory and install proof/route/requirements.txt. Use PYTHONHASHSEED=7100, OPENBLAS_NUM_THREADS=1 and OMP_NUM_THREADS=1 at both ends. The client's SSH alias points to a user restricted to running the following command from the worker's corresponding directory. The binary stream contains pickle values. Never connect this runner to an untrusted host.

    ./env/bin/python -B runner.py worker

The client reads a preconfigured SSH config at ../.ssh/bench. From the staged client directory run each alias separately with a new output path. All three use the same paired inputs.

    ./env/bin/python -B runner.py --out match --peer match
    ./env/bin/python -B runner.py --out near --peer near
    ./env/bin/python -B runner.py --out far --peer far

A completed run has complete set to true in run.json and 2,800 records in sessions.csv. The second local round and the three remote rounds are checked separately. The files in proof/summary include routes.csv for measured comparisons and sensitivity.csv for a separate calculation subtracting all recorded planning time from Closure. That calculation is a sensitivity analysis only. It is not another measured policy. A positive value in save favors SAF. The 35 primary tests and seven diagnostic tests are adjusted separately within each route. The same 20 seeds occur on every host pair. The seven workloads include three adapted histories and supplied outer patterns. In particular, repeated observations of a version change do not increase the number of changes.


### Follow-up on the cost of a configured mirror

The second client is generated from the hash-checked first client. The worker code is unchanged. The scope is stated in proof/route/ready.md. After staging portable2, run python -B proof/route/ready.py ../portable2 and compare the SHA-256 of client2.py against client_source in the corresponding run.json. The generation step changes the client arms, seeds and two field policies. No cached validity crosses sessions. Use client2.py in place of runner.py for the commands above, with a new empty destination, and keep the original worker entry. The four directories in proof/ready each contain 1,400 sessions with seeds 17801 through 17820. For a new local collection use python -B ../portable2/client2.py --out newlocal. The report stores 28 comparisons per route in proof/summary/ready.csv. EagerMirror has immediate replies. ReadyMirror replies at the same times as SAF. Both upload the receiver once with no source analysis and no later full scan, under the condition that no external client write or cache loss occurs.


The extra schedules are summarized in proof/ready/overlap.csv. Recreate the file with python -B proof/route/overlap.py ../portable2 ../extra-overlap.csv --ready. Dense uses the same row order but distinct image assignments.


## Earlier reference and free-switch comparisons

Use CPython 3.12.4 with assertions enabled. The full measurement archive contains all inputs for offline verification. In its root run the following.

    python -B verify.py
    python -B traceplan/check.py
    python -B traceplan/report.py ../summary-new
    python -B traceplan/figures.py ../figures-new

The first command includes the second. Report and plot commands are optional separate outputs. The GitHub source companion omits measurement CSVs except input identities and selection manifests. Both packages can run traceplan/oracle_tests.py and traceplan/edges.py with a destination CSV argument. Use a writable copy and keep the original hashes. Earlier studies retain their own seeds and limitations. The historical helper timing panel uses the old executor. Use learn/edits.py for the repaired reference and learn/edits_legacy.py only to inspect the previous implementation.

### Previous loopback sessions

Use the vendor releases from epoch/fetch.py as described below, with single-thread BLAS. Set SAF_SENTIMENT to an absolute file path. This input is Sentiment Labelled Sentences by Dimitrios Kotzias (2015), UCI, doi.org/10.24432/C57604, CC BY 4.0, tokenized as word counts. Windows affinity assumes 32 logical processors. If recollecting, run in order in the copy.

    python -B traceplan/newdata.py "$env:SAF_SENTIMENT"
    python -B traceplan/collect.py
    python -B traceplan/stress.py
    python -B traceplan/repeat_stress.py
    python -B traceplan/repeat_collect.py

The last two ran concurrently on disjoint logical CPUs. The policy slot Scout in the main_ and probes records uses choice.py. In the test_ and seconds records it uses meter.py. Keep only merged files. Seeds 14101 through 14120 and 14901 through 14920 index service panels. Seeds 14701 through 14720 and 14801 through 14820 index the controlled pressure panels. File-order inputs, shuffled SMS indices and the independent review corpus have separate index spaces. Distinct digests inside a condition do not imply disjoint messages. Pressure panels reuse the SMS vocabulary with generated access patterns. A policy receives counters and observed times only. The loopback protocol includes binding and online decisions. State snapshots and the direct reference comparison are outside timed calls.

### Pinned inputs and real software

In a disposable copy, set SAF_GIT to the project checkout directory from learn/roots.csv. Run learn/sources.py and learn/miner.py as below. The reduced 24-change run needs reviewed-changes.json. The complete 1,572-candidate scan uses mined.json from the original shallow histories. The frozen native endpoint list in traceplan/selected.json does not require rerunning the broad search.

    python -B learn/sources.py ../reviewed-changes.json
    python -B learn/edits.py ../reviewed-changes.json traceplan
    python -B traceplan/effects.py ../reviewed-changes.json
    python -B traceplan/isolated.py ../mined.json
    python -B traceplan/pick.py ../source-versions
    python -B traceplan/native.py ../source-versions ../temporary-endpoints
    python -B traceplan/suites.py ../source-versions ../suite-logs
    python -B traceplan/clickcheck.py ../source-versions

The source step checks both endpoint files against SHA-256. Use trusted upstream checkouts and the original test dependencies. Additional test dependency pretend 1.0.9 may be installed separately with its directory in SAF_TEST_DEP. The two Click failures also occur without the profiler at the same shared endpoint. Counts in observed.csv cover only profiled entries, capped at 500 per endpoint run. The test path passes only independent primitive values. Test exceptions, repeated inputs and opaque objects remain explicit. The original native setup attempt is in initial.csv and initial_calls.csv. The final assay supplies missing version metadata for urllib3 and adds deque inspection. It rejects lock state. The native assay checks copies of real objects with selected fields omitted. It does not measure network time or establish general Python safety. A full receiver is the complete control for these adapted native calls. Updated compact manual descriptions are available only for the 24-change fixture cohort. Fixture changes and native calls measure separate evidence. No elapsed time is converted to developer hours.

Set SAF_WHEELS as in the older panel and use the same prior class dependencies for the expanded binder. For the independent auxiliary scan, use a fresh destination.

    python -B traceplan/mappings.py
    python -B traceplan/fetch.py ../more-wheels --locked
    python -B traceplan/external.py ../more-wheels

The initial external screen encountered special instance dictionary storage. external_initial.py documents that failed probe. The corrected scan refuses double-underscore storage before constructing any isolated instance. Count the duplicate Box bodies separately from the project total. This probe tests source forms only. It cannot establish deployment coverage. The measured runtime uses the earlier 16 setters plus five successful trial classes. All such calls require a trusted receiver with exclusive ownership.

The policy, pressure, follow-up, binding and screening locks identify the corresponding files. They are content records, not independently timestamped registrations. The second launcher entry point was corrected before collecting its service records. The initial and follow-up pressure rules were unchanged during their respective runs. Recollecting data changes times and file hashes. Record those outcomes separately.



## Online choices, paired accessors and revision tests

The prior series lives in learn. The earlier adapt directory contains the initial policies, Gate, and the supplied bindings. The source-only companion includes the collectors and pinned inputs by identifier. Use the complete experimental archive for offline statistics. Only a new collection requires third-party inputs or Internet access.

### Start with the archived measurements

Use Windows x64, CPython 3.12.4 and requirements-check.txt. Run from the extracted root with assertions enabled.

    python -B verify.py
    python -B learn/check.py
    python -B learn/report.py ../summary-check
    python -B learn/figures.py ../plot-check

The first command includes the second. The last two give separate outputs for inspection. The new audit independently computes all 14 primary contrasts from batch times, enumerates the signed ranks, checks Holm within families, validates observation and revision counts, regenerates the three new figures and reruns the mapping boundary suite. It does not collect new loopback times, fetch or execute third-party projects, run on mobile devices or repeat the historical cloud sessions. learn/summary/pairs.csv has one row per seed and contrast. In effects.csv, positive values of saving and bytes favor method over ref. Median time ratios use the paired sums, not ratios of separately reported medians. The full report includes overlapping subsets. Primary families contain eight policy and six binding tests. A12 uses all cross-arm pairs. The independent units are seeds within a fixed input design. Counts of projects and revision pairs are separate. Figures in the article include earlier studies.

### Collect in another writable copy

Use the older installation notes below for the same dependencies, host assumptions, loopback affinity and the path in SAF_VENDOR. Install the service releases and SMS data with epoch/fetch.py before timing. The study used one BLAS and OpenMP thread. Verify the public input hashes. Collectors replace their own CSV files. Preserve an untouched archive for verification.

    python -B learn/collect.py
    python -B learn/boundaries.py ../boundaries-test.csv

POLICY.md and policy.lock identify the policy and fixed design. The four River partitions and the Cache partition cover seeds 13101 through 13120. The client and worker are separate processes. main_*_idx.csv contains document indices, not message text. The ordered condition indexes filtered file order. All other conditions index the original corpus permutation. Each service has 96,000 records including Local. Keep the merged files and exclude numbered partitions. The policy cannot read the condition name or future arguments. Arm setup is per seed, with independent state per receiver. The budget is a heuristic estimate, not a prediction trained on test results. The full-return mode only fired in four-message stress tests. Neither plan beats fixed keys reliably across the 15 workloads.

For new binding trials, use the older dependencies for both setter panels. Set SAF_WHEELS to an absolute fresh input directory. On PowerShell, with this variable set, run the following in order.

    python -B learn/discovery.py "$env:SAF_WHEELS" --locked
    python -B learn/bind_live.py
    python -B learn/extended_live.py

The locked option attempts the 175 successful downloads in learn/wheels.csv, with SHA-256 comparisons. Confirm all 175 before running the code. Without it the scanner revisits the 202 names and the outcome can change. The other 27 names were unavailable or failed. The initial rule and follow-up have separate locks. Trusted class selection and test data are supplied even in Auto. Manual descriptions prepare inputs and define controls. Auto receives no field name. The constructor follow-up uses the approved class and input data. Registration names in expanded.csv identify the methods. The itemadapter mixin runs on DictAdapter. The original arms use seeds 13201 through 13220, the follow-up 13501 through 13520, and the two boundary suites 13601 through 13620.

### Upstream revisions

Set SAF_GIT to a directory with trusted local Git checkouts named by project in learn/roots.csv. The archive records shallow history boundaries in learn/shallow.json and exact parent and successor paths in learn/revisions.csv. The following reduced replay only needs those projects and objects. The first script reads blobs without importing upstream packages and checks all 24 combined identities against reviewed.json. The second executes the selected normalized bodies in prepared fixtures. Use the reviewed, pinned inputs. The repository collection, upstream test dependencies and wheels are external inputs. Keep all timing results separate from the originals.

    python -B learn/sources.py ../reviewed-changes.json
    python -B learn/edits_legacy.py ../reviewed-changes.json
    python -B learn/native_sources.py ../native

Use a new empty native directory. For the real class follow-up put python_multipart-0.0.37-py3-none-any.whl in that directory (SHA-256 d5b93904aa435d764f9fe8136daf870671aeaba51655be8c1112131bfe8369cd). Install pytest and the matching project test dependencies. The next two commands import actual package code and use the native test tree. The selected older Tornado test is absent. See upstream_tests.csv for final outcomes and setup_events.csv for the earlier setup attempt.

    python -B learn/native_test.py ../native
    python -B learn/native_mask.py ../native

The eight native pairs overlap the 24 fixture pairs. The native streams use seeds 13301 through 13320. The omission probe deliberately removes new fields. It tests a stale projection, not a naturally observed defect. The 24 pairs each use 20 generated inputs, seeds 13401 through 13420. They span 23 identities in 14 projects. Mechanical differences in descriptions do not measure work hours. For the full historical screen use the complete archive with delta/history and guard/transitions.csv, the same 40 shallow checkouts and pinned heads, then run python -B learn/miner.py ../mined.json. The miner records matching denominators and candidates. Different history depth changes the sample. For exact reviewed replay use sources.py regardless of local history depth. After all collections, learn/report.py without an argument writes a new learn/summary directory.



## Checked observers and persistent transfer

Start in the extracted root. This revision supports ordinary trusted CPython 3.12 functions within the stated contracts. Run with assertions enabled. Preserve the measurement archive. Use a copy for new runs. The root requirements cover the offline checks on the Windows host. The examples use loopback and fixed logical processor IDs on a machine with 32 logical CPUs. Adjust affinities for another host and report the change.

    python -B adapt/observe.py observations-check.csv
    python -B guard/cutover.py cutover-check.csv

The first command reproduces 20 expected discrepancies with the archived period-only recognizer and 140 correct streams with target checks. The second retains the read-after-store regression. The earlier versions in adapt/archive are counterexamples or historical comparators. The current interval-only entry points decline fixed targets. Use adapt/plans.py and adapt/observe.py for the literal-target protocol. The driver settles pending updates before calling unsupported code. The checked service form binds the live probe. It relies on trusted library releases, stable primitives and the supplied object and getter contracts. Timing drivers abort on an unsupported workload. They are experimental clients, not a general-purpose offloading service.

The full evidence archive provides additional offline commands. Run these only there.

    python -B adapt/report.py regenerated-adapt
    python -B adapt/charts.py figures
    python -B adapt/check.py
    python -B verify.py

The charts read the archived summaries. The checker compares regenerated CSVs with those summaries, verifies selection locks, reruns the observer counterexample, and checks 19 exact primary tests by sign enumeration. Use the identifiers in adapt/summary/pairs.csv. Positive saving means less time or traffic than the named reference. Time records use ns. Size includes the four-byte frame length. In the rates file, full is the count of field-mode batches, switch counts representation changes, and promote counts paid upgrades without loss. The barrier column covers local preparation. End-to-end ns includes the actual data movement.

### Collecting the corrected application studies

Install the pinned releases and SMS data as described for epoch/fetch.py. On the original host SAF_VENDOR pointed to the existing directory containing sms.zip and the versioned River and cachetools trees. Use one working copy and a writable adapt directory. These commands replace measured files.

    python -B adapt/observe.py --services
    python -B adapt/service_check.py
    python -B adapt/collect.py
    python -B adapt/cohort_collect.py

The two collectors distribute River seeds over four process pairs and use a fifth pair for Cache. They merge the four shards. Only the merged measurements are distributed. See adapt/DESIGN.md and adapt/COHORT.md for separate seed ranges, contextual assumptions and the two policies. The initial pilot informed development and contributes no tests or paper estimates. The cohort policy followed the first study. The older guard measurements predate the observer change. Their callbacks always used the current input. The original upstream.py and linked.py digests in epoch/freeze.json are checked against adapt/archive. The active files have separate locks. The cloud study uses its own recorded runtime.

### Setter studies

    python -B adapt/api_trials.py
    python -B adapt/screen.py
    python -B adapt/reasons.py
    python -B adapt/extra_panel.py
    python -B adapt/report.py

Use the earlier six package versions listed under the independent study for the first command. For the second panel use the distribution versions in adapt/projects.csv. This is a source inventory, not a list of installation commands. Recollection depends on platform-specific and optional libraries. The frozen names are in panel.txt. The original inventory represents the locally installed files at collection. The screen does not import the inspected modules. reasons.py applies the recorded manual classifications. The final eight additional factories are in extension.py and extra_panel.py. They exercise trusted package methods with prepared mappings and substitute values. The compact path alone admitted Spines. The common comparison excludes it because the source binder refused its getter during setup. We retained the exclusion without relaxing the rule. A preliminary font fixture lacked metadata for serialization. The final experiment uses a complete copy of the kerning subtable and was repeated in full after that correction.

The source companion intentionally excludes the measurements and summary tables. The full experimental archive is required to rebuild figures, run the aggregate verification and inspect the raw traces.


## Local examples

Use Python 3.12 and start in the extracted project directory.

    python -m pip install -r requirements-check.txt
    python -B examples/check_plans.py --pages
    python -B validation/order.py fixed
    python -B validation/order.py cloud

The final two commands exercise 1,600 local and 1,000 isolated worker cases on this computer. They do not contact a cloud host. A successful command prints the suite, case count and zero errors for returns, intermediate observations and closing state. Test CSVs are local outputs.

## Code map

* SAF/footprint.py, SAF/runtime.py and SAF/extended/v3 contain the array analysis, page selector and ownership machinery. confirm/joint.py connects the classifier to its caller. The five profiles in SAF/extended/v6/effects have explicit contracts.
* auto/lower.py and auto/protocol.py implement ordered result demand and the keyed protocol. auto/online.py retains the fused implementation needed by the order regression. validation/archive and cloud/runtime preserve older versions for diagnosis. Use cloud/repaired when inspecting the corrected isolated worker.
* validation/maps.py and images.py vary key overlap, resets, previews, active rows and computation. validation/ablate.py uses trusted upstream test captures. validation/changes.csv identifies the method revisions for history.py. The study and delta directories contain maintenance and dependency analyses.
* The separate SAF_Experiments.zip supplies raw observations, selected input archives, additional dependencies, reproduction instructions and the offline verification entry point. The scripts that read session tables, upstream installations, local captures or historical repositories require those inputs. The full artifact is also required to regenerate the eleven result plots. Input data in the isolated worker folders are the numeric summaries needed by the order tests.

The cloud measurements used the original runtime. Both versions are available for comparison. This source distribution makes no warranty of general speedup, no estimate of programmer hours and no claim of a new remote deployment. Keep the included source hash list when matching this release with the experiment archive.


## Corrected instruction path and retained data

This edition uses epoch/stream.py and epoch/packed.py with the ordered single-store recognizer. Both mapping and image measurements for these decoders were collected again. The 90,000 Source records use the unchanged source path. The experiment archive places the preceding code under guard/before and the preceding instruction timings under guard/preceding. The old code is retained only to reproduce the return-value discrepancy. Do not use it as an accepted selector. guard/DESIGN.md, PROJECTS.md and NATIVE.md distinguish the planned comparisons from follow-ups.

Start at the root of a fresh extraction. Never disable assertions. Use the primary CPython 3.12 environment. The repaired examples require local loopback TCP sockets and the listed processor affinities. These commands run both forms of the archived counterexample and the repaired boundaries. The two programs do not need a cloud account.

    python -B guard/before_trial.py old-cases.csv
    python -B guard/cutover.py new-cases.csv
    python -B epoch/regress.py ordered-cases.csv

The 80 discrepancies are expected for the archive. The repaired programs must pass 880 invalid-operation and cutover checks and 240 valid cold/hit pairs. A false match or retained invalid binding stops execution. The end of a previous block can leave pending writes. The cutover test requests the remainder before issuing the rejected code locally. The hot path assumes trusted, serial kernels with stable globals. A client must establish the listed contracts before using these patterns.

### Recollecting the additional workloads

Use a working copy. These commands replace measured files. The first uses the same downloaded releases as epoch/live.py. Run epoch/fetch.py first. For independent.py and native.py the six runtime distributions were Babel 2.11.0, Twisted 23.10.0, beautifulsoup4 4.14.3, fonttools 4.51.0, numba 0.59.1 and altair 5.0.1 with the Matplotlib and NumPy versions in the check requirements. Import their normal dependencies. The font comes from Matplotlib's DejaVu Sans distribution. The locale source is Babel's English language mapping. These tests do not redistribute the font or the locale data.

    python -B guard/resident.py
    python -B guard/independent.py
    python -B guard/native.py

The two resident tables each have 57,600 timed rows and 3,200 diagnostic rows. The diagnostic flag distinguishes a callback replacement and an intervening local update. Per-session time includes protocol work. Initial object construction and comparison to the local reference are excluded for every arm. The condition column in guard/summary/effects.csv records the marginal subset. Prefix 31 in the resident records is the separate warm-only total for sessions 2 through 32. Other prefix counts start at session 1. None of the figures treat the warm-only subtotal as a prefix. Primary denotes the full sequence and the two supplied controls. The independent workload has one arm ordering per stream and method. The native workload uses three shuffled repetitions and takes a median of complete eight-batch totals. Scope differs across the studies.

For a fresh source scan, match the distribution records in guard/projects.csv. Missing distributions and package versions can change the screen. The frozen list and code digest are in guard/lock.txt. Run guard/projects.py, then guard/isolate.py. The writer list includes all syntax rejections. The roles file documents the second-stage choices. Tests of isolated assignments on prepared mappings do not indicate deployability. The live screen uses explicitly reviewed item reads, owner types, factories and input shapes. The holder for SchemaBase is an actual Config instance. Twisted uses stand-in values for its domain objects. In the two native workloads the inputs change existing entries. Programs that create or delete keys need additional contracts.

For history recollection, point SAF_GIT to a directory containing the project repositories named as in delta/history, with both snapshots available locally. The collector reads files at the recorded revisions. Run only on trusted, reviewed sources. The executable fixtures use selected bodies, mock services and supplied missing state, and do not execute an entire upstream application. Provide a scratch path for the intermediate JSON outside the distributed project.

    python -B guard/extract.py PATH_TO_SCRATCH_JSON
    python -B guard/versions.py PATH_TO_SCRATCH_JSON

The 29 distinct parent–commit pairs comprise 20 method changes and nine constructor changes. Two callers stay unchanged. Every selected transition has a distinguishing input under the recorded fixtures. The 20 variants per change are coverage checks. They are not distinct changes, and a constructor without arguments may yield identical repeated observations.

### Offline evidence checks in the full experiment archive

    python -B guard/analysis.py regenerated-guard
    python -B guard/plots.py figures
    python -B guard/check.py

The root verify.py also calls this check. For the two example programs and fresh TCP checks, the original affinity layout needs IDs up to 22. A different machine can adjust the affinity assignments in a separate working copy. The complete new collection uses IDs up to 30. The plot program reads guard/summary. The source-only archive omits measurements and full upstream checkouts. Its project and transition manifests support matching code to the experiment archive. The main and supplementary documents share one figures folder and have separate figure sequences.


## Reuse, closure and released applications

All collection commands write outputs. Use a separate copy of the tree and keep assertions enabled. The published runs used 64-bit Windows, CPython 3.12.4, 32 logical processors and one thread for BLAS, OpenMP and Numba. The timed drivers choose processor IDs up to 30. A smaller host needs a different affinity list. Set OPENBLAS_NUM_THREADS, MKL_NUM_THREADS and OMP_NUM_THREADS to 1 before starting Python. The primary evidence is in the experimental archive. The source archive does not include measured CSVs.

* Read epoch/DESIGN.md, PANELS.md, WARM.md and RETRY.md before interpreting the results. Later decoder variants and retry logic followed earlier observations. The archived epoch/diagnostic rows came from a run stopped when a new key was inserted before the first whole-table serialization. The final analysis excludes that directory. The client now sends the initial mapping before it inserts a placeholder. Neither the prepared input blocks nor the revised controls are evidence about unseen projects.
* For the grid and regression scripts add numba==0.59.1 to the primary environment. Run the commands below from the repository root. Use the same MNIST NPZ as validation/images.py. The two speed.py commands are the compact decoder. The preceding pairs are the source and instruction controls. Regression writes a separate CSV and compares two bindings of each consumer with local execution.

    python -B epoch/regress.py rerun.csv
    python -B epoch/keyed.py
    python -B epoch/raster.py PATH_TO_MNIST_NPZ
    python -B epoch/keys2.py
    python -B epoch/rows2.py PATH_TO_MNIST_NPZ
    python -B epoch/speed.py key
    python -B epoch/speed.py row PATH_TO_MNIST_NPZ

* For the application protocols run epoch/fetch.py in a fresh input directory selected by SAF_VENDOR. By default it writes to a sibling folder named vendor. It retrieves the UCI SMS Spam Collection and exact official distribution wheels, verifying the hashes listed in epoch/sources.json and the dataset digest in fetch.py. The unmodified libraries are loaded from separate directories. Use the primary dependencies in requirements-check.txt for both timed versions, with the normal pandas dependencies installed. Run live before linked so the recorded predecessor graphs exist. A second Windows CPython 3.12 environment for the later release checks needs numpy==2.3.5, pandas==2.2.3, scipy==1.16.3, altair==5.5.0, psutil==7.2.2 and their dependencies.

    python -B epoch/fetch.py
    python -B epoch/live.py
    python -B epoch/linked.py
    python -B epoch/version_check.py PATH_TO_SECOND_PYTHON NEW_OUTPUT_FOLDER

* The version check runs the six release steps, selects the second interpreter from step 2 (zero-based) and compares every outcome CSV with the archive when present. Use a new output path for each run. epoch/releases.py is the original single-environment driver. The two-interpreter check avoids mixing incompatible release requirements. Both run unmodified library code on the described slices. A successful release check is an observation check, not a timing replication.
* The fixed panel requires trusted snapshots from the original upstream test acquisition and matching installations. Set SAF_CAPTURE to that local folder and SAF_GS to the isolated gensim dependencies. Run epoch/fixed.py and epoch/widen.py only with locally produced trusted captures. They serialize Python objects and omit the private inputs from both deliverables. The archive includes the anonymous input digests, attempts, timing panels and recorded failures needed for offline analysis.
* To recompute from the experimental archive, run the following three commands. The figure script uses epoch/summary. To replace the summary after a fresh collection, run summarize.py with no path argument in the working copy. Use check.py on the original archive, since its identities and counts refer to this edition.

    python -B epoch/summarize.py recomputed
    python -B epoch/plots.py figures
    python -B epoch/check.py

Source records for the library study include [River](https://jmlr.org/papers/v22/20-1380.html), [cachetools](https://pypi.org/project/cachetools/6.2.1/) and the [SMS Spam Collection](https://doi.org/10.24432/C5CC84). The runtime constructs inputs for the original methods. It supplies callback, reset, storage and capacity contracts. Do not add these applications to the 4,886-method replay denominator.
