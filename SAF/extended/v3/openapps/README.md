# External Python methods

The source census checks whether arguments directly index receiver fields
and whether the analyzer compiles plans. The loopback experiment calls
unmodified library methods on a purposive set of read-only inputs. It tests
a projection adapter over SAF's original analyzer. It makes no inference
about the prevalence of safe offloading, whole applications, energy or the
mutable page protocol.

## Reproduce

Keep this directory under SAF/extended/v3. Run commands here in an isolated
Python 3.12 environment. The original machine used Anaconda Python 3.12.4 on
Windows. Install the releases in requirements.txt with a package manager
that provides builds for your platform. releases.csv records the package
metadata links. Set OMP_NUM_THREADS, OPENBLAS_NUM_THREADS and MKL_NUM_THREADS
to one before running Python.

~~~powershell
python -B scan.py
python -B benchmark.py
python -B report.py
python -B legacy.py
python -B nested.py
~~~

For the optional Gensim compatibility check, install SciPy 1.12.0 into
the private subdirectory .private12 with pip's --target and --no-deps
options, then run python -B repair_scan.py. Keep the primary environment
on SciPy 1.13.1. Running the scripts writes new files with the same names.
Use a working copy to retain the archived measurements. report.py only
needs the standard library to regenerate summaries from existing traces.

## Inputs

- [Optical Recognition of Handwritten Digits](https://doi.org/10.24432/C50P49)
  and [Bike Sharing](https://doi.org/10.24432/C5W894) are the original
  archives under ../../realworld/workloads/data. For licenses and sources
  see ../../realworld/workloads/DATA.md.
- [Online Retail](https://doi.org/10.24432/C5BW33) uses
  ../../realworld/retail/data/online-retail.zip. See ../../realworld/retail/README.md.
- NetworkX supplies the Les Miserables graph and Astropy supplies the UCD
  vocabulary. The disjoint-set grouping of digit row identifiers and the
  query sequences are generated fixtures.
- environment.json gives SHA-256 values for the archives and package
  releases. The host's threadpoolctl 2.2.0 failed during BLAS detection
  when fitting SpectralCoclustering. An isolated install of threadpoolctl
  3.6.0 resolved the failure without changing the original environment.

## Source census

scan.py checks installed package trees and calls the classifier from
../../corpus/survey.py. Across 3,215 files it checked 10,627 definitions.
The 603 candidates are listed in census.csv. census.json counts 484
compiled plans, 74 explicit fallbacks, 44 unresolved definitions and one
compilation error. Of the compiled plans, 202 contain possible root reads.
The AST rule tests whether a positional argument name occurs inside a
direct subscript on a receiver field. It misses aliases and may count
unreachable accesses.

Gensim 4.3.2 imports scipy.linalg.triu, absent from the installed SciPy
1.13.1. repair_scan.py reruns the same Gensim scan with private SciPy
1.12.0. The two gensim_scipy112 files report 29 compiled plans, including
16 possible root reads, one fallback and two unresolved Pyro4 imports.
The original census retains the failures.

## Trace interpretation

queries.py creates real library objects and evaluates the analyzer on each
underlying definition. plans-*.json lists receiver classes, module paths,
source lines, method hashes, generated plans, one raw diagnostic per seed
and compilation time. Eleven methods came from the census. The other four
probes cover interpolation, a similarity transform, standardization and OLS
prediction. Selection favored practical, repeatable indexed reads.

benchmark.py spawns a worker for each seed over persistent localhost TCP
with Nagle disabled. Up to two client and worker pairs run concurrently.
The client randomizes protocol order within each query. A full untimed
call primes imports before each session. Caches start empty, remain
separate by protocol and reset at method boundaries.

Full sends the complete receiver. Fields sends statically mentioned
attributes unless unresolved calls or potential root reads require the
full receiver. Plan evaluates the analyzer's plan before sending a field
or a selected entry. It widens nested subscripts to the first key's full
value. Each protocol runs with fresh state and again with unbounded
retention on an immutable source. PlanCached records exact serialized
indices. It does not deduplicate partially overlapping array selections.
The adapter requests a complete receiver on unsupported operations, root
reads, plan failures and while loops. `by_method.csv` lists all 15 methods.

traces-*.csv includes request and reply bytes, elapsed microseconds,
protocol order, call number, method, route, process IDs and checks.
Each packet contains an eight-byte length prefix and a protocol 5 pickle.
The wire format uses equal-sized numeric protocol tags. The timer includes
selection, serialization, the TCP exchange, reconstruction and method
execution through reply decoding. It excludes model setup, compilation,
warmup and independent verification. Each remote result must match a local
call. An untimed replay checks serialized receiver state before and after
each call. The pandas projection lacks the unused axis slot, so its audit
serializes the arrays and any available axes directly. The client checks
the original receiver digest after every query. These checks do not test
object identity or alias preservation.

The six protocols returned 14,400 matching results for 2,400 paired inputs.
Region selection covered 1,600 inputs across ten methods. Three methods
with root reads, a while loop and a plan exception account for the other
five. report.py calculates ratios of session totals per method and seed.
It takes the median paired ratio across five seeds for each method, then
the median and geometric mean across methods. by_seed.csv, by_method.csv
and aggregate.json preserve all three levels. Warm time ratios use each
session's median over calls 2 through 32. Ratios above one favor Plan.

## Failures and follow-ups

- pilot.log records a three-query diagnostic. NetworkX exposes a descriptor
  before instance adjacency is initialized. Checking attribute presence
  alone failed. A later attempt checking only the instance dictionary lost
  retained pandas columns stored in slots. A return mismatch caught this
  on a repeated query. The final adapter checks for an initialized container
  and reruns every seed. The pilot also identified the missing step in a
  SciPy component traversal and the statsmodels omitted-argument error.
- preliminary.json retains group statistics for the preceding five-protocol
  run with text labels. The final rerun with equal-width numeric tags and
  FieldsCached superseded the preliminary per-call files.
- legacy.py repeats the seven probes in ../../corpus/field_checks.py with
  their original seeds 0 to 4. An isolated specialization handles the
  optional-argument pattern only when the value is None. legacy.json
  contains the generated plans and packet sizes. Only OLS benefits.
- nested.py diagnoses the NetworkX loss. It serializes and reconstructs
  a two-level dictionary entry for existing edges. For all five original
  seeds it verifies each of the three cached protocol byte counts against
  the original trace. It repeats the comparison on five new seeds.
  nested.csv reports serialized sizes in this additional replay. It does
  not measure elapsed time. Neither diagnostic changes the main benchmark.
