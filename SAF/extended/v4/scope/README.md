# What the library screen measures

The unit is a method definition in 13 pinned releases, with equal weight for each definition. We do not know the frequency of production calls, the amount of state attached to each receiver, or whether each call is worth offloading.

## Original screen

The audit re-parsed all 3,215 source files. It matched the archived V3 totals of 10,627 eligible definitions and 603 direct matches. All 603 identities and first matching expressions agreed with the archive. We joined the archived compilation outcomes to these records. Of the 603, 484 compiled and 202 of those had a possible read of the entire receiver. The remaining 282 account for 2.65% of eligible definitions. That percentage describes two screening decisions. It gives neither an upper nor a lower bound on the proportion of methods that save traffic.

The original test looks for a positional parameter name anywhere inside the subscript of `self.field[...]`, including a write target. Four of the 603 matched only outside the immediate body when we skipped nested definitions, lambdas and the method signature. In 144 of the 603, a matching subscript was itself an assignment or deletion target in the immediate body. Among the 282 with no root-read flag, 63 had such a target. For example, SciPy's `DisjointSet.add` assigns to `self._indices[x]`. In a wider count, 79 of the 282 contained an explicit indexed target rooted at a receiver field, even if its index did not mention a parameter or the target was nested. These are potential updates in the syntax. They do not establish which paths execute, whether mutation persists, or whether the write-back protocol can handle them.

The procedure preserves the primary Gensim import failures. A separate V3 compatibility scan with SciPy 1.12.0 classified 13 more Gensim definitions as compiled without a root-read flag. This environment change would raise the original count to 295. We kept those 13 out of both headline counts.

## Sensitivity to the choice of syntax

We held the files, definitions, positional parameters and analyzer fixed. For definitions outside the 603, we checked four additional patterns in method bodies. We skipped nested definitions and lambdas. For the first two patterns, we required an earlier assignment in the method's outer block to a local name with one explicit binding and no deletion.

- A local name held a receiver field, as in `a = self.array` followed by `a[indexer]`. We found 6 additional definitions.
- An expression containing a parameter assigned a local name used later in a receiver subscript. We found 66. This includes indices that require substantial computation.
- A parameter indexed a longer chain rooted at a receiver field, as in `self.model.endog_names[variable]`. We found 35.
- A receiver field had a method named `get` whose first positional argument contained a parameter. We found 35. The receiver need not be a dictionary.

Five definitions matched more than one pattern. After deduplication, the four checks added 137 definitions. The original compiler accepted 118 of them, including 68 with a possible root read. Nine fell back and ten could not be resolved. The combined count rose to 740 syntactic candidates and 332 compiled plans without a root-read flag (3.12% of 10,627). We did not benchmark those 137 methods. Parameter shadowing, dead paths and custom indexing can produce false matches. Calls to helpers, indirect mutation and longer chains of local assignments can escape these rules.

## Linking the measured calls

We joined the previous 15 measured queries to definitions by module, defining class and method. For inherited methods, using the receiver's concrete class instead would lose matches. Eleven queries map to the 282 plans without the flag. Ten used selection and one fell back on a loop. The other four probes were outside the original screen.

For each method and seed, we summed both directions over 32 calls and compared FullCached with PlanCached. We took the median of five paired ratios for each method. Among the eleven matched queries, nine used fewer bytes, one tied and one used more. Four took less time over the session. Only the two NLTK queries had lower session times for every seed. When we compared the median call time after the first request, none of these eleven favored selection by the five-seed median. Those results refer to read-only queries chosen for repeatability. They do not estimate expected savings on the 282 definitions.

The fifteen-method medians, including the four probes, reproduce the original byte ratio of 1.649077 and elapsed-time ratio of 0.987609. Ratios above one favor the plan. These are medians across methods, not ratios of pooled elapsed times.

## Do the predicted writes cover real changes?

We selected three unmodified methods for a separate local diagnostic. SciPy's `DisjointSet.add` uses a direct item assignment. NLTK's `MutableProbDist.update` computes an index using a dictionary. NetworkX's `BinaryHeap.insert` binds a field to a local name and passes two other fields to functions. The latter two methods came from the extended screen. We chose these cases after examining the generated plans, including a suspected missed effect in the heap. The sample cannot estimate a failure rate.

We used the same five seeds as the V3 library study. For each seed we drew 32 rows without replacement from the UCI Bike Sharing hourly file. SciPy received the hour as the item to add. NetworkX received the hour as the key and its trip count as the priority, allowing priority increases on every other call. For NLTK we normalized historical trip counts by hour and exchanged the selected hour's probability with the next hour's probability using two updates. Each pair restored a normalized distribution. These are controlled uses of library methods with data-derived inputs. They do not reproduce application traffic.

For every call, we checked that evaluating the generated plan left the observed state unchanged, invoked the library method, then recorded changes to instance fields. We tracked dictionary entries and numeric array positions separately. We treated lists and the iterator counter as whole fields. Starting from the true pre-call state, we copied back just the post-call values at predicted write paths and compared the reconstructed state with the observed post-call state. Every call started with the correct input, so an omission could not affect later calls. This checks coverage of observed value changes. It cannot validate read coverage, alias identity, transient writes, or a TCP implementation.

All 320 NLTK updates changed a value, and the plan covered each change. In SciPy, 90 of 160 calls changed state. The plan covered all 90 and overpredicted changes on 70 repeat additions. For NetworkX, 141 of 160 calls changed state. Every one of those 141 had two omitted fields. The plan recorded the dictionary write but treated the list passed to `heappush` and the iterator passed to `next` as reads. Its write set sufficed only for the 19 calls with no change.

After finding the heap failure, we tested a deliberately restrictive exclusion rule. Leave a method local if any call in its immediate body passes a direct `self.field` expression as a positional or keyword argument. This excludes 51 of the 332 plans. It rejects all 160 NetworkX calls and all 160 SciPy calls, including cases that only invoke `len(self._indices)`. It retains 320 NLTK calls. Rejections receive no credit as correct predictions. The rule can miss effects through aliases or implicit receivers. The remaining 281 plans are unverified. The exclusion is a post hoc sensitivity test, separate from the measured TCP protocols.

## Reproduction

Keep this directory at `SAF/extended/v4/scope`. The source scan uses Python 3.12.4 and the installed releases in `../../v3/openapps/requirements.txt`. The only additional package needed for the optional CPU affinity flag is psutil. Run the following commands in a working copy. The scripts replace the result files in this directory.

~~~powershell
python -B audit.py --compile-extra
python -B link_traces.py
python -B effects.py
python -B direct_guard.py
~~~

The first command checks the original V3 census, runs ten syntax tests, and uses `../../corpus/survey.py` and `../../../footprint.py` to analyze the additional methods. It sets the BLAS and OpenMP thread counts to one. The archived run added `--cpus 26,27,28,29`. Omitting `--compile-extra` produces a syntax-only run with empty compilation fields on the additional rows. The trace join needs only Python's standard library and the original files under `../../v3/openapps`.

- `manifest.csv` gives the SHA-256 of each installed source file. Differences across builds can affect counts.
- `definitions.csv` lists every eligible definition. `additional.csv` filters to new hits. The screen column gives the first match in the order above. Each extra-pattern column preserves overlapping hits.
- `projects.csv` stratifies results by package. `audit.json` contains all counts, including the separate compatibility check. An empty compilation field means the method was outside the tested set.
- `observed.csv` and `observed.json` link the read-only results to the original screen. B, us and warm_us are FullCached-to-PlanCached ratios for total bytes, total time and median time on calls 2 through 32. Columns ending in wins count seeds with ratios above one.
- `effects.py` checks the SHA-256 of `../../realworld/workloads/data/bikeshare.zip` against the V3 environment record. The input source and license are in `../../realworld/workloads/DATA.md`. The output includes each plan in `effects_plans.json`, each call in `effects.csv` and totals in `effects.json`. The archived run used `--cpus 26,27,28,29`.
- `direct_guard.py` checks the source hashes for the 332 definitions before replaying the exclusion. `guard.csv` gives the affected call sites and `guard.json` gives the resulting counts.
