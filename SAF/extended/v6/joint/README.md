# Joint digit triage with scikit-learn

## What runs together

The benchmark uses the UCI Optical Recognition of Handwritten Digits training and test files bundled in the replication archive. The data loader verifies their source ZIP before use. It sorts the 3,823 training vectors by total ink and partitions them into 32 buckets using training quantiles. A query selects a bucket by its ink sum. From the second query onward, the client replaces one template and label in the previous query's bucket with that labeled example. A cursor rotates through each bucket. This is a constructed online workflow on real records. The first input of each window has no preceding replacement.

The application method in application.py fits an unmodified scikit-learn 1.4.2 NearestNeighbors object on the active slice and calls its original kneighbors method with a brute-force search. The index selects a label in the mutable receiver. The application updates two counters for that bucket and returns the predicted digit. The fitted object is temporary. All routes, including local execution, fit it anew. A service that retains a separate fitted index per bucket would have different costs.

The application owns the partition, replacements, labels, counters, notification and reset. We wrote that code. The experiment uses a trusted read-only contract for the library calls on the supplied inputs. It does not recover their internal effects by analyzing scikit-learn. This experiment adds no method to the earlier static corpus screen.

### Three decisions in the same request and reply

1. The existing analyzer in SAF/footprint.py produces the recorder in meta.json. Its slice executes fit and kneighbors to discover the exact label. The existing v3/live/lower.py selector observes that all 3,823 one-byte labels fit in one 4,096-byte page. It retains the range of template pages and omits the label-index computation on the client. In an untimed replay, audit.py uses Python call profiling on the original unwrapped method code objects. The 480 calls in trace.csv each triggered one fit and one kneighbors call in the recorder, zero in the lowered selector and one each in the application body. Both selectors returned the same read pages and scalar writes on this replay.
2. The client compares only selected input pages against the last bytes sent. It transmits absent or stale pages. The worker starts each session with poisoned unfilled arrays. Its two counter pages are initialized once and then updated through scalar patches. Across five windows, 1,840 input or initialization page checks found 725 unchanged pages. The client sent 300 previously absent and 815 changed pages.
3. The client analyzes the source of notify and reset. The accepted notification has one comparison between scalar arguments and a direct tuple of indexed counters. The worker evaluates the extracted comparison after computing the prediction. On a mistake it returns the two current counter cells for that bucket in the same reply. The client runs the actual callback locally. All outstanding cells return at close. This rule triggered 40 times, including once at close. The application resets the bucket used two calls earlier before steps 13, 26 and so on, using zero-based indices. The source checker accepts direct assignments of zero. The reset schedule and input edits are supplied by the application. A reset sends only the two overwritten cells and cancels their outstanding values. Other outstanding cells on those pages survive. All 35 resets encountered a different outstanding cell on the same page. The resets superseded 66 pending counter values.

The analysis covers these trusted definitions with direct fields, scalar integer arguments and fixed, disjoint contiguous arrays. It assumes ordinary integer comparisons and array access. The benchmark refuses unsupported callbacks. Five negative probes check unsupported reads or resets, and a sixth checks the reversed predicate and field order. No claim about arbitrary dynamic Python follows from these checks.

## Timing and checks

Seeds 0 through 4 specify five disjoint 96-example test windows. The nine policies run three times per seed in randomized order within each repetition. The client and worker use separate Windows processes pinned to logical processors 12 and 14 with one numerical thread per process. Other host activity can affect them. All policies start with the same application contents. Connections and library routines are warm. Receiver state at the worker starts cold.

The base timing sums plan setup and call intervals through the local callback. Input construction, common client edits, oracle computation, recording and post-session audit delivery are outside those intervals. The worker records its counters after sending each reply. This work can overlap client processing. At session close the test obtains the worker trace separately and compares every counter state to a local replay. It also verifies every prediction, callback observation and the client's final digest of all four arrays. The observer does not supply the protocol with missing state. Processing of the worker's trace and the final digest contributes no application bytes.

The median of three sessions represents each seed. The next table shows the median across the five seed times. Savings use the median of the five within-seed reductions. Positive savings favor Joint. Byte and cell totals count each of the five windows once. The wire totals include serialized requests, responses and length headers.

| Policy | Session ms | Joint time saving | Joint wins | Both directions in bytes | Returned cells |
|---|---:|---:|---:|---:|---:|
| Local | 50.09 | -65.83% | 0/5 | 0 | 0 |
| Logged | 78.04 | -6.44% | 0/5 | 5,049,532 | 334 |
| Hand | 78.27 | -6.04% | 0/5 | 4,652,160 | 334 |
| NoCache | 82.58 | 0.01% | 3/5 | 7,611,373 | 334 |
| WholeStats | 82.62 | -0.76% | 1/5 | 4,656,528 | 646 |
| Joint | 83.05 | reference | | 4,652,160 | 334 |
| Eager | 84.32 | 1.49% | 5/5 | 4,661,796 | 960 |
| FullCache | 85.47 | 3.46% | 5/5 | 5,049,532 | 334 |
| Repeat | 157.68 | 47.54% | 5/5 | 4,652,160 | 334 |

Repeat executes the original recorder and checks the label's page before running the same selector and protocol. Its extra time includes the recorder and check. FullCache scans the full input and sends its differences, retaining the same callback. Logged starts with the full input and uses an application edit list to restrict subsequent checks. Hand uses explicit selection and callback rules. NoCache resends selected input pages even if unchanged. Eager returns updated counters on every call. WholeStats returns all outstanding counters on each notification. Joint reduced reply bytes from 27,840 with Eager to 18,204, a 34.61% saving. The reduction in total bytes was only 0.21%. Joint and Hand transmitted identical frame lengths. Their median setup times were 4.01 and 0.12 ms.

The 12,960 base steps all passed the checks. The following three fault injections each ran once per seed outside the timing comparisons. Counts refer to 480 steps or five session closures. One lost value can affect many subsequent checks.

| Fault | Wrong predictions | Wrong callback observations | Wrong worker counter states | Wrong final states |
|---|---:|---:|---:|---:|
| Replace both counter pages on reset | 0 | 11 | 415 | 5 |
| Omit intermediate notifications | 0 | 39 | 0 | 0 |
| Treat previously sent input pages as fresh | 9 | 9 | 240 | 5 |

## CPU sensitivity and a serial link bound

The separate quota study uses the same 96-step protocol with equal limits on local computation and client processing. The worker remains uncapped. A Windows job limit of 39 units on 32 logical processors gives 12.48% of one logical processor nominally. Probes measured 11.57% to 15.45%. Local seed medians ranged from 49.13 to 496.12 ms, and Joint from 86.14 to 580.39 ms. Joint won twice. Short sessions and discontinuous timing intervals are sensitive to bursts in CPU scheduling.

After observing that spread we timed entire sessions from plan setup through the final callback, including common input edits. The continuous timer omits per-call diagnostics and uses either zero or two competing processes sharing the client's logical processor. We then repeated these tests using the 320-step window length from the earlier study. The wider windows change the inputs as well as the duration. The two window lengths can reuse examples. The process CPU clock has limited resolution, so individual short intervals can read zero. The comparison uses wall time.

| Calls | Other jobs | Local ms | Joint ms | Joint wins | Wins across repetition pairs |
|---:|---:|---:|---:|---:|---:|
| 96 | 0 | 48.97 | 82.95 | 0/5 | 0/15 |
| 96 | 2 | 49.13 | 91.49 | 2/5 | 6/15 |
| 320 | 0 | 162.40 | 263.36 | 0/5 | 0/15 |
| 320 | 2 | 415.81 | 257.75 | 5/5 | 15/15 |

With two competing jobs the 320-call windows saved a paired median 37.33% of local time. The median client CPU share in separate busy probes was 34.2%. All timings above are loopback measurements. For serial calls with no overlap, a symmetric 300 Mb/s link and a 10 ms round trip would cost at least 10 ms per call plus eight times the observed application bytes divided by 300,000 in milliseconds. This calculation gives 984.60 to 985.13 ms over 96 steps and 3,271.73 to 3,273.05 ms over 320 steps. Even without computation, the bound exceeds every corresponding local seed median. The experiment measures neither wireless devices nor radio links.

The base, quota and continuous studies cover 40,800 timed steps in 285 sessions. Faults and the profiler replay are separate. Repeated steps share state and do not provide independent samples.

## Reproduction

Run the commands in this directory. The first command verifies existing evidence without opening a socket or reading the original data. Keep all archived source files and line endings intact. It uses Python 3.12, pandas 2.2.2 and NumPy 1.26.4.

~~~text
python -B verify.py
~~~

The verifier validates recorded script and input hashes, schedules, frame counts, the correspondence between the profile and call records, observed results and closing states. It reconstructs the expected counter bytes from predictions and reset events. It regenerates sessions.csv, seeds.csv, summary.csv, faults.csv, continuous_seeds.csv and continuous_summary.csv. Raw inputs are calls.csv, limited.csv, stream.csv, wide.csv, trace.csv and their accompanying metadata.

To retime, use a trusted local working copy on Windows with a compatible processor layout. The scripts use process affinity, Windows Job Objects, local TCP sockets and Python pickle. Use only trusted local peers. The original environment used Python 3.12.4, NumPy 1.26.4, SciPy 1.13.1, scikit-learn 1.4.2, psutil and threadpoolctl 3.6.0. The data loader reads SAF/extended/realworld/workloads/data/optdigits.zip. The following commands overwrite the new-run measurements.

~~~text
python -B bench.py
python -B bench.py --limited
python -B audit.py
python -B stream.py
python -B wide.py
python -B verify.py
~~~

The preliminary directory contains the original eight-policy run with three fault modes. It revealed an extra byte in each automatic request due to different reuse of field names by the serializer. The formal run canonicalized these names and added the Logged control. The verifier confirms the earlier difference. The preliminary scripts preserve their original relative imports. To run that version, copy the two preliminary Python files into a separate copy of this directory, replacing their namesakes there. Never pool these earlier measurements with the current results.
