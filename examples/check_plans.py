"""Small local checks of the shipped implementations. No network or timed runs."""
import argparse
from pathlib import Path
import random
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "auto"))
import lower as keys


def check(value, message):
    if not value:
        raise AssertionError(message)


def refuse(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError("unexpected acceptance of an unsupported form")


def check_blocks():
    """Compare summaries with sequential old values and the final mapping."""
    count = 0
    for seed in range(20):
        rng = random.Random(seed)
        batch = tuple((rng.randrange(4), rng.randrange(-8, 9)) for _ in range(32))
        for update in (keys.add, keys.sub, keys.low, keys.high, keys.reordered):
            args = batch if update != keys.reordered else tuple((v, k) for k, v in batch)
            initial = {k: rng.randrange(100) for k in range(4)}
            ref = initial.copy()
            old = [update(ref, *pair) for pair in args]
            for use in (keys.all_values, keys.each_eighth, keys.last, keys.gone):
                op, pos, wanted = keys.plan(update, use, len(args))
                pairs = keys.canonical(args, pos)
                request = keys.combine(op, pairs)
                server = initial.copy()
                names, offsets = keys.prefix(op, pairs, wanted)
                starts = [server[name] for name in names]
                for name, delta in request.items():
                    server[name] = keys.apply(op, server[name], delta)
                got = keys.expand(op, starts, offsets)
                expected = use(old)
                if use == keys.gone:
                    expected = []
                elif use == keys.last:
                    expected = [expected]
                check(got == expected and server == ref, (seed, update, use))
                count += 1
    for bad in (keys.reject1, keys.reject2, keys.reject3):
        refuse(keys.lower, bad)
    refuse(keys.demand, keys.reject4, 32)
    print(f"Keyed updates: {count} sequential comparisons passed, 4 forms refused.")


class Receiver:
    def gather(self, rows, slot):
        self.tally[slot] += 1
        return self.samples[rows]


def check_pages():
    import numpy as np
    sys.path[:0] = [str(ROOT / "SAF"), str(ROOT / "SAF/extended/oracle")]
    from footprint import Analyzer
    from direct_guard import DirectGuard
    import importlib.util
    spec = importlib.util.spec_from_file_location("pages", ROOT / "SAF/extended/v3/live/lower.py")
    pages = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pages)
    guard = DirectGuard(Receiver.gather, Analyzer(Receiver.gather))
    for n in (128, 1024):
        obj = Receiver()
        obj.samples = np.arange(n, dtype=np.int64).reshape(n, 1)
        obj.tally = np.zeros(1027, dtype=np.int64)
        # Deliberately reserve two pages even for the short samples array.
        layout = SimpleNamespace(shape={k: (v.shape, v.dtype.str) for k,v in vars(obj).items()},
                                 bases={"samples": 0, "tally": 2})
        selector = pages.PageSelector(obj, guard, layout)
        for row in [np.uint64(min(n-1, 775)), -1, np.int32(0), np.array([0, -1])]:
            selected, dirty = selector(obj, (row, 1), layout)
            expected = {2} | {int(i) * 8 // pages.PAGE for i in obj.samples[row].reshape(-1)}
            check(set(selected) == expected and dirty == [("tally", 1)], (n, row, selected, dirty))
        for bad in [(True, 1), (1, True), (np.array(1), 1), (np.array([0, n]), 1), (-n-1, 1)]:
            refuse(selector, obj, bad, layout)
    print("Page selection: 8 valid cases passed, 10 invalid or unsupported cases refused.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pages", action="store_true", help="also check the NumPy page selector")
    opt = ap.parse_args()
    check_blocks()
    if opt.pages:
        check_pages()
