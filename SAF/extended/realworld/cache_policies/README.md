# Bounded, equal-page policy replay

The runtime passes each planned 4 KiB page identifier to its resident-set policy. Every policy starts cold with the same payload budget. The worker calls the upstream C API once per reference. At the end of a batch, a non-mutating lookup returns the resident pages available to the TCP adapter. The TCP adapter separately tracks which copies are current. A resident stale page still requires transmission.

## Build and replay

On x86-64 Linux or WSL with CMake, GCC/G++, pkg-config, libglib2.0-dev, curl and Python 3, use the following commands from the directory containing `SAF`. The build downloads and verifies the pinned upstream source and numerical runtime. It writes the executable to the user cache. The replay writes the two CSV files in this directory. Run in a copy to preserve the supplied results.

```sh
bash SAF/extended/realworld/cache_policies/build_policy.sh
python3 SAF/extended/revision/cloud_read_trace.py --output /tmp/saf-cloud.json
python3 -B SAF/extended/realworld/cache_policies/replay_policies.py /tmp/saf-cloud.json
```

For a live session launch `python policy_worker.py SIEVE 16` and send one JSON array of unsigned page IDs per line. Each reply is the sorted array of all resident page IDs after that batch. `--counts` returns the number of misses in the batch instead. The Windows launcher uses the default WSL distribution. The environment variable `SAF_CACHE_POLICY_BINARY` can specify another path inside Linux.

## Source provenance

All eight policies run from the Apache-2.0 libCacheSim checkout at [9fb64eff](https://github.com/1a1a11a/libCacheSim/tree/9fb64effd98517b3939f64b1da806be0ade518fa). The adapters use its integration of each paper's policy. The original artifact repositories listed below give their own license terms. The source distribution here contains the adapter and build recipe.

| Paper and artifact | Code used in this experiment |
|---|---|
| Zhang et al., *SIEVE is Simpler than LRU*, [NSDI 2024](https://www.usenix.org/conference/nsdi24/presentation/zhang-yazhuo), [project](https://sievecache.com/) | [Sieve.c](https://github.com/1a1a11a/libCacheSim/blob/9fb64effd98517b3939f64b1da806be0ade518fa/libCacheSim/cache/eviction/Sieve.c). The visited bit and FIFO-order scan run on equal-size pages. |
| Zhou et al., *3L-Cache*, [FAST 2025](https://www.usenix.org/conference/fast25/presentation/zhou-wenbin), [author repository, GPL-3.0](https://github.com/optiq-lab/3L-Cache/tree/134cd159b635cdab75419a4281bed1a330fef31f) | [Integrated 3L-Cache](https://github.com/1a1a11a/libCacheSim/tree/9fb64effd98517b3939f64b1da806be0ade518fa/libCacheSim/cache/eviction/3LCache), with its object-miss objective and native LightGBM training path. |
| Xia et al., *Learning-Augmented Heuristics*, [OSDI 2026](https://www.usenix.org/conference/osdi26/presentation/xia), [author fork, Apache-2.0](https://github.com/haochengxia/libCacheSim/tree/1f62efcf33e04b03a3e2ccaf2c40fb5ead918b4d) | [Integrated S4-FIFO and predictor](https://github.com/1a1a11a/libCacheSim/tree/9fb64effd98517b3939f64b1da806be0ade518fa/libCacheSim/cache/eviction/S4FIFO). The shipped embedded model contains one booster, 1,460 trees and 73 features. The upstream package also supports larger external models. |

FIFO, LRU, CLOCK, LFU and ARC use the same engine. Each page has size 4,096 bytes and request cost one. The payload capacity excludes metadata. Every simulated request advances a logical clock by one. The upstream 3L pseudo-random generator retains its fixed default initialization. The data seed selects the session. The worker passes no future stream length to S4-FIFO, which collects its default 10,000 post-warm-up references. It requires at least 100 hits to predict. S4-FIFO's initial small queue is 10% of capacity and normal admission requires the page to be strictly smaller than that queue. The first integer capacity admitting a 4 KiB page is 11 frames. A repeated-page probe returned three misses in three requests at capacities 8, 9 and 10, and one miss at capacities 11 and 12.

## Results and checks

`policy_sessions.csv` records each workload, seed, capacity, policy, reference count, sequence digest, misses, rank and the exact offline minimum for equal-size pages with optional admission. On a miss at capacity the offline comparator discards the page whose next use is latest among the current residents and the incoming page. Discarding the incoming page bypasses admission. `python check_min.py` tests this implementation against exhaustive resident-set optimization on 9,840 small trace/capacity pairs. The digest covers the ASCII JSON array with compact separators and one trailing newline. `policy_ranks.csv` reports the arithmetic mean of the five session miss fractions. Lower is better. Ties receive the average of the occupied positions. The aggregate rank orders the mean fractions for one workload and capacity.

The two UCI kernels deduplicate reads within each invocation. Their traces track demand and exclude writes, updates and version checks. The CloudPhysics input comes from a demonstration file in libCacheSim. The five disjoint windows exercise longer streams and the models' switching behavior. The source [warns against comparing algorithms from these demonstration traces](https://github.com/1a1a11a/libCacheSim/blob/9fb64effd98517b3939f64b1da806be0ade518fa/README.md#L385). Its ranks are descriptive diagnostics for these selected windows.

The GNU link wrappers count calls to the S4-FIFO predictor and successful predictions, and count successful 3L LightGBM booster creations. They delegate all calls and return the upstream values. None of the Optdigits or Bike sessions produced a prediction or created a booster. S4-FIFO applied one prediction in each of the 20 CloudPhysics policy sessions. 3L created a booster on the longest window at capacities of 128, 512 and 2,048 pages. All 400 miss counts met the independent offline lower bound. The online resident-set protocol also agreed with native miss counts for each of the eight policies on a 360-reference, 16-page diagnostic. The [Online Retail experiment](../retail/README.md) supplies separate measurements from the full UCI workbook.

The measurement binary was built with GCC 11.4.0 and CMake 3.22.1 on Ubuntu 22.04 under WSL. Its SHA-256 was `5a7856557e8756c5b07d387b0dfab766a90ebd385779bd91ebd10d69d05dc59b`. The embedded model header SHA-256 was `01dc171257f33c69319a8d24569d8da7452c0613fea0e11322e8ee4228840f5f`. The build checksums pin downloaded inputs. Compiler paths and library search paths can affect binary hashes on another host.
