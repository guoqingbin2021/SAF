# Profiling the training client

## Question and design

Does a CPU quota increase client work, time waiting for the worker, or both? We timed the two original scikit-learn incremental training methods on 20 Newsgroups. We kept the V4 training batches, application rule and final synchronization. Each client evaluates the extracted condition on every batch and predicts on 64 probe documents when the largest class count reaches 22. Each session has 16 calls. The two processes use a warm, persistent TCP connection on the Windows host. At the start of each session the client has an independent fitted model and the worker has no receiver state. The first upload, plan construction, transfers, predictions and final synchronization are timed. Data preparation, establishing the connection, building the common local starting copy, hashing, logging and correctness checks are outside the timed interval. Work outside that interval can still affect how the OS allocates the next time slice.

We used seeds 11, 23, 37, 53 and 71 with three repetitions and randomized order within each seed and repetition. Summaries take each seed's mean of three session times, then the mean of five seeds. A percentage reduction is 100 times one minus the ratio of these two means. A win counts a seed for which the test has a lower mean. The contrasts files also replace each seed mean with its median as a sensitivity check.

The client and worker each have one logical processor, 29 and 30 for SGDClassifier, 31 and 23 for MiniBatchKMeans. The two pairs run concurrently. Both processes use single-threaded libraries. A Windows Job Object covers only the client, after the worker starts. The two settings are uncapped and 39 units on a host with 32 logical processors, nominally 12.48% of one logical processor. The Local arm faces the same client allocation as the remote arms. Calibration measures CPU time divided by elapsed time during a separate busy probe. The cap can deliver CPU time in bursts. These experiments cannot reproduce the memory system or thermal limits of an ARM device.

## Protocols

- **Local** runs the original estimator update and prediction on the client.
- **Auto** uses the V5 read condition and the same protocol-5 inline model encoding. The offline checks compare request and reply lengths with V4 for every call. The instrumentation and framing code are new, so the new timings are kept separate from V5.
- **View** changes the codec on both peers. A protocol-5 buffer callback pulls the single large parameter array out of the pickle metadata. The sender transmits a contiguous memory view followed by the metadata and a four-byte trailer carrying the metadata length. The receiver fills a fresh writable NumPy buffer using recv_into, and the decoder binds the parameter matrix to that buffer. An assertion checks the decoded matrix address, capacity and layout. This removes copies at the serialization boundary. Socket and kernel copies remain. A new receive buffer avoids overwriting live predictions or a still-referenced model. This implementation requires exactly one large contiguous matrix. The tested estimators satisfy that restriction.
- **Auto1G** and **View1G** use their corresponding protocols and add a single blocking wait after receiving the response and before decoding the model. The target in nanoseconds is 1,000,000 plus eight times the sum of both frame lengths in bytes. That models a 1 ms round trip plus serial transfer at 1 Gb/s. The expected wait is about 1.01 seconds per session. The actual wait is recorded inside the elapsed interval. It cannot be added to the unpaced elapsed time to reconstruct a paced session because waiting can restore CPU budget.

View and Auto issue the same sequence of request and reply frames. View transmits 14 fewer bytes per model, a mean difference of 78.4 bytes per session with 5.6 model transfers including the initial upload. Both protocols exchange about 124 MB over a session. Changes in the time spent packing, sending, receiving and decoding the array can affect the next scheduling decision. The comparison measures the combined implementation change, including the receive allocation and both peers. It does not isolate an individual copy, and the optimization could be applied to other protocols.

## Two separate measurements

The first run in `results` tested Local, Auto and View, with the restricted allocation first. The timed records cover 180 sessions and 2,880 calls. Separate pre-quota replays in the audit files add 960 checks across all three arms and both process pairs for each planned setting. These replays verify every materialized state and never enter the timing summaries. A preliminary single-seed engineering check outside the recorded trial was excluded.

The second run in `clock` added Auto1G, View1G and server timestamps, with the uncapped allocation first. It covers 300 sessions and 4,800 timed calls. Its 3,840 server log rows match existing remote calls one to one and do not increase that count. Warm-ups are excluded. For both runs we checked update identity, every prediction digest and the final client state against the V4 local replay, including modeled array sharing. The verifier also checks all frame sizes. The two runs use the same five seeds and overlapping inputs. They measure timing variation under different instrumentation and ordering on one host. We report them separately.

## Accounting

Per-call records are in nanoseconds. Session time adds elapsed_ns and setup_ns over the 16 steps. The additive parts are setup, decision, encode, send, header, receive, wait if enabled, decode, local update if enabled, and prediction. Setup constructs the read test. Decision computes the peak class count and evaluates the test. Encode includes packing the initial estimator when required, batch serialization and frame construction. Send includes releasing request buffers. Header starts when this send stage ends and stops when the eight-byte reply prefix has been read and unpacked. Receive includes allocating and reading the response body. Decode applies the model reply and releases temporary objects, including the old model where applicable. Prediction includes evaluating the callback at each step.

The worker kernel is timed separately. It overlaps the client intervals and must never be added to them. The CPU column is the client process time accumulated only over the timed setup and step regions. It differs from the V5 whole-trial process clock, which also included preparation and checks. Windows process-time resolution is coarse. Use session averages across repetitions and seeds for that diagnostic. These are elapsed-phase locations, so thread preemption can inflate any phase.

The second run records machine-wide Windows performance-counter timestamps at both peers. The server stores observations in memory until after the run. Its log includes the end of request receipt and metadata decoding, the start and end of the original update, the instant before sending the reply header, and the return from that send. The service interval includes decoding any initial model, computing the update and preparing the response. Server kernel and service times overlap.

The verifier partitions the client header interval at three server timestamps. It clips each split to the measured client interval to account for overlapping I/O. The four additive parts in the clock summaries are time through receipt of the request (to_request_ms), the overlap with worker service (service_ms), the overlap with the reply header send (send_header_ms), and the time remaining after the worker's send returned until the client observed the header (after_header_ms). The last part can include kernel delivery, client rescheduling and prefix handling. The timestamps do not independently measure any one of those causes. Late counts are descriptive counts of calls exceeding 20 or 50 ms in that part. The worker's full service time (srv_service_ms) can differ from its intersection with the header interval.

## Recorded results

Each time in the following tables is the mean elapsed time in milliseconds for all 16 calls. A CPU quota of 39 units gave busy-probe shares of 12.7% to 15.1% in the first run and 12.4% to 15.7% in the second.

| First run | CPU setting | Local | Auto | View | Mean View saving over Auto | View wins |
|---|---|---:|---:|---:|---:|---:|
| SGDClassifier | Uncapped | 259.02 | 432.08 | 388.78 | 10.02% | 5/5 |
| SGDClassifier | 39 units | 2137.06 | 1166.89 | 887.44 | 23.95% | 5/5 |
| MiniBatchKMeans | Uncapped | 170.34 | 352.10 | 312.90 | 11.13% | 5/5 |
| MiniBatchKMeans | 39 units | 1369.59 | 1112.39 | 770.00 | 30.78% | 5/5 |

For Auto, the header interval accounts for 62.23% of the increase in mean time for classification and 62.05% for clustering. The prediction phase accounts for 25.26% and 2.88%, respectively. Client process time for classification went from 139.58 to 164.58 ms. For clustering it went from 136.46 to 135.42 ms. The corresponding restricted View figures were 105.21 and 88.54 ms. In both restricted tasks the View win count fell to four with within-seed medians.

| Second run | CPU setting | Local | Auto | View | Auto1G | View1G |
|---|---|---:|---:|---:|---:|---:|
| SGDClassifier | Uncapped | 259.59 | 426.15 | 390.37 | 1442.41 | 1415.73 |
| SGDClassifier | 39 units | 2080.62 | 1119.59 | 759.82 | 1670.99 | 1584.70 |
| MiniBatchKMeans | Uncapped | 169.60 | 353.43 | 308.27 | 1380.10 | 1337.30 |
| MiniBatchKMeans | 39 units | 1298.89 | 923.63 | 762.56 | 1493.68 | 1432.92 |

In the second run, the Auto header interval accounts for 45.00% of the increase in classification time and 50.59% of the increase in clustering time. The part after the worker returned from sending the header grew from 0.20 to 308.30 ms and from 0.37 to 282.61 ms. These changes alone account for 44.43% and 49.50% of the total increases. Worker training time increased by 3.15 and 3.93 ms. The largest change was in how long it took to observe an already-sent header. We cannot distinguish where the processes waited inside the OS.

With the quota and no added link wait, View saved 32.13% for classification (five wins) and 17.44% for clustering (three wins) over Auto in the second run. With the wait, the reductions were 5.16% (four wins) and 4.07% (three wins). Using each seed's median instead, View1G took 2.84% and 2.09% longer than Auto1G. This reversal makes the apparent savings with the added wait sensitive to how we summarize timing fluctuations.

Under the quota View1G beat local classification on four seeds, reducing mean elapsed time by 23.84%. It beat local clustering on two seeds and took 10.32% longer on average. Quota enforcement, competing host activity, memory allocation and scheduling can affect the outcome. No physical wireless link, handheld CPU or power meter was used.

## Reproduction

Run commands from `SAF/extended/v6/profile`. Offline recomputation needs Python 3.12, pandas 2.2.2, NumPy 1.26.4 and the archived V4 and V5 files. Preserve source bytes, including line endings, for the integrity checks.

```powershell
python -B verify.py
python -B verify_clock.py
```

Each verifier rebuilds six files in its own folder. The files are `calibration.csv`, `sessions.csv`, `seeds.csv`, `summary.csv`, `contrasts.csv` and `growth.csv`. The summaries use milliseconds and absolute bytes. Growth subtracts the uncapped mean from the restricted mean. For each phase its contribution divides that difference by the total elapsed increase. A negative contribution means a phase took less time on average.

New timing runs replace records, so use a separate copy. Follow the V4 library instructions for the archived 20 Newsgroups training set and Python dependencies, including scikit-learn 1.4.2, SciPy 1.13.1, psutil and threadpoolctl. Both launchers require Windows, the listed processor numbers, a trusted local machine and independent fresh processes for the two CPU settings. Prepare the dataset once, before starting both workers. The launchers write per-process console logs and keep the original task data in memory. The verification scripts require the reported versions and processor count.

```powershell
Push-Location ../../v4/library
python -B -c "import news_data; news_data.data()"
Pop-Location
python -B launch.py
python -B verify.py
python -B launch_clock.py
python -B verify_clock.py
```

The TCP exchange uses Python pickle with a per-run local peer check. Treat all peers and input files as trusted. The experiment is not a network service.
