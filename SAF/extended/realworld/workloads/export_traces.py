"""Trace first-read page IDs from actual application subscriptions, independently of SAF."""

import copy
import json

import numpy as np
from workloads import CALLS, DATASETS, HERE, PAGE, SEEDS, apply_edits, make_session


class ReadLog:
    def __init__(self, arr, base, order):
        self.array = arr
        self.coordinates = np.arange(arr.size).reshape(arr.shape)
        self.base = base
        self.order = order

    def __getitem__(self, key):
        # Every subscription in these two source kernels consumes the full selection.
        elements = np.asarray(self.coordinates[key]).ravel()
        pages = self.base + elements * self.array.itemsize // PAGE
        for page in pages:
            self.order.setdefault(int(page), None)
        return self.array[key]

    def __setitem__(self, key, value):
        self.array[key] = value


def trace(dataset, seed):
    obj, events = make_session(dataset, seed)
    reference = copy.deepcopy(obj)
    fields, lookups = [], {}
    base = 0
    for name, arr in sorted(vars(obj).items()):
        pages = (arr.nbytes + PAGE - 1) // PAGE
        fields.append(dict(name=name, base_block=base, pages=pages, nbytes=arr.nbytes))
        setattr(obj, name, ReadLog(arr, base, lookups))
        base += pages
    calls, reads = [], []
    for i, (source_row, edits, args) in enumerate(events):
        apply_edits(reference, edits)
        apply_edits(obj, edits)
        lookups.clear()
        result = obj.query(*args)
        if result != reference.query(*args):
            raise ValueError("Observed and plain execution diverged")
        order = list(lookups)
        calls.append(dict(call=i, source_row=source_row, reads=order))
        reads.extend(order)
    for name in vars(reference):
        if not np.array_equal(getattr(obj, name).array, getattr(reference, name), equal_nan=True):
            raise ValueError("Final state divergence")
    return dict(
        dataset=dataset,
        seed=seed,
        block_bytes=PAGE,
        fields=fields,
        reads=reads,
        calls=calls,
        unique_read_pages=len(set(reads)),
        unlimited_cache_compulsory_misses=len(set(reads)),
    )


if __name__ == "__main__":
    sessions = {f"{d}_s{s}": trace(d, s) for d in DATASETS for s in SEEDS}
    result = dict(
        block_bytes=PAGE,
        calls_per_session=CALLS,
        sessions=sessions,
        scope="First occurrence of each receiver input-read page per invocation, in executed subscript order; excludes arguments, metadata, writes, local edits and cross-field packing.",
    )
    (HERE / "demand_traces.json").write_text(
        json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    print({key: (len(x["reads"]), x["unique_read_pages"]) for key, x in sessions.items()})
