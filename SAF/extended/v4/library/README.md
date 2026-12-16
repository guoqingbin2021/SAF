# Two-process write-back for mutable scikit-learn methods

## Research question

How much time does it cost to return a complete model after every update when the client uses the new model only once every few steps? Two processes exchange sparse batches of text and fitted models over TCP loopback. The worker calls [SGDClassifier.partial_fit](https://github.com/scikit-learn/scikit-learn/blob/1.4.2/sklearn/linear_model/_stochastic_gradient.py) and [MiniBatchKMeans.partial_fit](https://github.com/scikit-learn/scikit-learn/blob/1.4.2/sklearn/cluster/_kmeans.py) from scikit-learn 1.4.2 without modifying either method.

We integrated only these two methods with the whole-model write-back protocol. The developer specifies the model, the method to run on the worker and the local callback. The program extracts the condition for a local read from that callback. It does not infer which parts of the parameter matrix scikit-learn accesses or optimize uploads by page. The worker performs every training update in full. The client only calls `predict` and makes no other changes to the model. This experiment does not cover concurrent edits to the same array at both ends.

## Data and workload

We used the `20news-bydate-train` directory of [20 Newsgroups](https://ndownloader.figshare.com/files/5975967). The archive's SHA-256 digest matches the one in the [scikit-learn downloader](https://github.com/scikit-learn/scikit-learn/blob/1.4.2/sklearn/datasets/_twenty_newsgroups.py). We built a term-frequency matrix with 130,107 columns from 11,314 documents and normalized each row to unit L2 norm. For each seed, we shuffled the files, fitted an initial model on the first 256 documents and took the next 16 batches of 256 documents in sequence. We reserved 64 disjoint documents at the end for prediction probes on the client. Because the vocabulary covers the entire training directory, these probes cannot measure generalization accuracy. The five seeds were 11, 23, 37, 53 and 71. Documents may recur across seeds.

The classifier has 20 classes and the clustering model has 20 centers. Each parameter matrix occupies 20,817,120 bytes. In an independent check over 80 steps per method, the float64 cells whose values changed occupied an average of 1.9835 MB for classification and 0.7163 MB for clustering. They spanned approximately 5,077 and 2,516 pages of 4 KiB, respectively. Here 1 MB equals 1,000,000 bytes. We distinguish the storage occupied by changed cells, the number of individual bytes that differ and the traffic returned over the network.

## Conditional reads on the client

Let `largest` be the number of documents in the most frequent class in the current batch. A simple local monitor calls `model.predict(probe)` only when `largest >= threshold`. We designed this policy for the experiment. After inspecting the class distribution, we chose 22 as the threshold to produce batches both with and without reads. The resulting read frequency does not estimate usage in deployed applications. The client holds the true class labels. The clustering method receives no class labels during training. A threshold of 0 forces a read at every step as a boundary control.

The automatic policy recognizes a callback that predicts under a single condition and otherwise returns `None`. The comparison can use only two integer inputs or constants. The policy extracts the predicate from the callback's abstract syntax tree and evaluates it with the current batch before sending the request. If it cannot recognize the statement structure, it synchronizes by default. In seed order, the callback triggered 4, 3, 4, 2 and 6 reads in 16 steps. The final step must restore the full state even when no read occurs, giving 4, 4, 5, 3 and 7 synchronizations. No schedule of reads was supplied in advance.

- **Local** runs the same updates and callback on the client.
- **Eager** keeps the model on the worker and returns the complete estimator at every step.
- **Delta** keeps the model on the worker, compares the parameter matrix byte by byte and returns every changed 4 KiB page plus all estimator state outside the matrix at each step. The final step uses the same lossless protocol so the client can reconstruct the complete state. The implementation uses the known name of the parameter matrix and requires no application log of dirty rows.
- **Auto** evaluates the extracted condition and returns the complete estimator when the client needs to read it or at the final step.
- **Hand** implements the same predicate by hand without parsing source code. It uses the same transfer protocol as Auto to isolate the cost of extracting the rule.

## Timing and validation

We pinned the client and worker to logical processors 20 and 22, respectively, with one thread each for BLAS and OpenMP. We established the connection before timing. The timer covered the initial transfer of the full estimator, each batch of arguments, serialization, TCP traffic in both directions, model updates, client-side conversion and reads, automatic analysis and final synchronization. It excluded vectorization, preparation of the initial model and batches, service startup, connection setup and subsequent correctness checks. Byte counts include application frame headers and exclude TCP/IP headers.

For each seed, we randomized the order of complete protocol sessions and timed three repetitions. We averaged session times within each seed and then gave each of the five seeds equal weight. A reduction equals one minus the ratio of the two means. We report observed differences and seed-level win counts only.

Of 6,400 method calls, 4,800 ran in 300 timed sessions. Another 1,600 ran in 100 untimed sessions that checked the state after each step. We checked whether each `partial_fit` returned the original worker object and compared the client predictions and final estimators with the reference. The caller uses the updated model and keeps no external alias to the original object across processes.

For the independent checks, we serialized each public and private attribute separately, computed SHA-256 digests and recorded which arrays shared storage. We checked the worker state at every step and the client state whenever the client received an update. This comparison covers serializable model state. It cannot detect arbitrary side effects outside the process.

During development, a check using a single pickle byte string found that rebuilding the model from a delta could change reference numbers across attributes even though all attributes matched. The formal runs therefore used the per-attribute checks above. The older version of threadpoolctl in the default environment failed while reading the OpenBLAS configuration. We retried after installing version 3.6.0 in this directory and left the scikit-learn source unchanged. The single-seed pilot is stored separately and excluded from the formal results.

## Results

With conditional reads, Auto reduced mean time per 16-step SGDClassifier session from 700.042 ms with Eager to 404.548 ms, a 42.21% decrease. Traffic in both directions fell from 361.684 MB to 124.354 MB, a 65.62% decrease. Delta took 786.663 ms and transferred 361.631 MB. Hand took 404.712 ms and Local took 239.061 ms.

For MiniBatchKMeans, Auto reduced mean session time from 660.406 ms to 339.872 ms, a 48.54% decrease. Traffic fell from 361.707 MB to 124.339 MB, a 65.62% decrease. Delta took 622.370 ms and transferred 193.665 MB. Hand took 338.769 ms and Local took 168.628 ms.

For both methods and all five seeds, on-demand write-back was faster than Eager and Delta and slower than Local. Hand and Auto sent identical data, and their mean times differed by less than 0.4%. When every step required a read, Auto and Eager transferred the same total bytes. Relative to Eager, Auto took 0.42% less time for classification and 0.48% more for clustering. In that setting, Delta took 660.759 ms on average for MiniBatchKMeans, faster than the 705.427 ms needed by Auto to return the complete object at every step.

We also used the actual parameter matrices at each step to compute an idealized delta protocol offline, assuming zero cost for detecting differences. Both the immediate and on-demand policies upload the full matrix initially. Each synchronization transfers only the 4 KiB pages that differ from the client's copy, counting the last page at its actual length. Both policies restore the full state at the end. For SGDClassifier, the bidirectional matrix payload fell from 353.511 MB with immediate synchronization to 116.446 MB on demand, a 67.06% reduction. For MiniBatchKMeans, the corresponding figures were 185.686 MB and 75.144 MB, a 59.53% reduction. If both policies instead return the full matrix at the final step, the reductions are 67.06% and 56.58%, respectively. This calculation measures how much repeated updating can be combined. It excludes batches, metadata, state outside the matrix and page inspection costs, so it cannot predict elapsed time.

In a separate local replay, we deliberately changed the synchronization condition from `>= 22` to `> 22`. Each method missed 4 reads, and the state was incorrect every time. For the classifier, 168 labels were wrong across 4 prediction vectors. For clustering, 45 labels were wrong across 3 vectors. In the remaining clustering case, the model was stale but all 64 probe predictions happened to match. This fault injection tests only the predicate boundary and is excluded from the main timings.

## Reproduction

Run the following commands in this directory with Python 3.12.4, NumPy 1.26.4, SciPy 1.13.1, scikit-learn 1.4.2, threadpoolctl 3.6.0 and psutil. You can set `MUTABLE_CLIENT_CPU`, `MUTABLE_WORKER_CPU` and `MUTABLE_CHECK_CPU` to three available processor IDs on your machine. If the original archive is absent, the script downloads it from the URL above and verifies it. The script reads the documents in memory only. Back up the existing `results` directory before rerunning if you want to keep the archived outputs. Use only a trusted local environment for this loopback experiment because it uses pickle.

```text
python mutable.py
python diagnostic.py
python ideal_pages.py
python verify.py
```

`results/calls.csv` contains the raw records for each step. Rows with `repeat=-1` belong to the independent checks. Exclude their costs from the main timings. The 160 steps in `results/diagnostic.csv` record the changed cells, the number of pages touched and the replay with the faulty predicate. After checking matrix states, `ideal_pages.py` generates `ideal_pages.csv` and `ideal_sessions.csv`. The offline protocol checks in `verify.py` produce `sessions.csv`, `by_seed.csv` and `summary.csv`. The file `manifest.json` records the dependencies and source digests for the library methods.
