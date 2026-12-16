"""Two stateful application kernels driven by the published UCI records."""

from datetime import date
from functools import lru_cache
import csv
import hashlib
import io
from pathlib import Path
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
PAGE = 4096
SEEDS = tuple(range(5))
CALLS = 96
DATASETS = {
    "optdigits": (
        "80/optical+recognition+of+handwritten+digits",
        "0d7b054fea010270e9b3f06411c654c5e59547732ad626381980baffe0a23fb0",
    ),
    "bikeshare": (
        "275/bike+sharing+dataset",
        "b70182d0d0508e9abbb79306ce5c0cec34869000f8220175ac83d11dbe845401",
    ),
}


class DigitSearch:
    """Nearest neighbor in an ink-density bucket plus the last labeled image in that bucket."""

    def query(self, pixels, target, group, start, stop):
        delta = self.templates[start:stop].astype(np.int32) - pixels
        distance = (delta * delta).sum(axis=1)
        nearest = int(np.argmin(distance))
        guess = int(self.labels[start + nearest])
        recent_delta = self.recent_images[group].astype(np.int32) - pixels
        if int(recent_delta @ recent_delta) < int(distance[nearest]):
            guess = int(self.recent_labels[group])
        self.errors[group] += int(guess != target)
        self.seen[group] += 1
        return guess, int(self.errors[group]), int(self.seen[group])


class HourlyDemand:
    """Forecast rentals by the median of available nearby daily and weekly seasonal lags."""

    def query(self, lags, target, hour):
        history = self.counts[lags]
        guess = float(np.nanmedian(history))
        self.errors[hour] += abs(guess - target)
        self.seen[hour] += 1
        return guess, float(self.errors[hour]), int(self.seen[hour])


CLASSES = {"optdigits": DigitSearch, "bikeshare": HourlyDemand}


@lru_cache()
def data(dataset):
    archive = (HERE / "data" / (dataset + ".zip")).read_bytes()
    if hashlib.sha256(archive).hexdigest() != DATASETS[dataset][1]:
        raise ValueError("UCI archive SHA-256 mismatch")
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        if dataset == "optdigits":
            train, test = [
                np.loadtxt(io.BytesIO(z.read("optdigits." + suffix)), delimiter=",", dtype=np.uint8)
                for suffix in ("tra", "tes")
            ]
            order = np.argsort(train[:, :64].sum(axis=1), kind="stable")
            ink = train[order, :64].sum(axis=1)
            edges = np.unique(np.quantile(ink, np.arange(1, 32) / 32, method="nearest"))
            boundaries = np.r_[0, np.searchsorted(ink, edges, side="left"), len(train)]
            return train[order], test, edges, boundaries
        with z.open("hour.csv") as raw:
            rows = list(csv.DictReader(io.TextIOWrapper(raw, encoding="ascii")))
        epoch = date(2011, 1, 1)
        slots = np.array(
            [(date.fromisoformat(r["dteday"]) - epoch).days * 24 + int(r["hr"]) for r in rows]
        )
        values = np.array([int(r["cnt"]) for r in rows])
        assert np.all(np.diff(slots) > 0)
        return slots, values, rows


def make_session(dataset, seed, calls=CALLS):
    """Return the entry state and an ordered list of (source key, local edits, call args)."""
    rng = np.random.default_rng(seed)
    obj = CLASSES[dataset]()
    if dataset == "optdigits":
        train, test, edges, breaks = data(dataset)
        low = 0
        size = len(test)
    else:
        slots, values, rows = data(dataset)
        low = int(np.searchsorted(slots, 365 * 24))
        size = len(slots) - low
    begin, end = low + seed * size // 5, low + (seed + 1) * size // 5
    start = int(rng.integers(begin, end - calls + 1))
    events = []
    if dataset == "optdigits":
        obj.templates = np.ascontiguousarray(train[:, :64])
        obj.labels = np.ascontiguousarray(train[:, 64])
        centers = (breaks[:-1] + breaks[1:]) // 2
        obj.recent_images = obj.templates[centers].copy()
        obj.recent_labels = obj.labels[centers].copy()
        groups = len(centers)
        for idx in range(start, start + calls):
            pixels = test[idx, :64].astype(np.int32)
            group = int(np.searchsorted(edges, pixels.sum(), side="right"))
            prev = test[idx - 1] if idx else None
            edits = []
            if prev is not None:
                previous_group = int(np.searchsorted(edges, prev[:64].sum(), side="right"))
                edits = [
                    ("recent_images", previous_group, prev[:64].copy()),
                    ("recent_labels", previous_group, prev[64]),
                ]
            args = (pixels, int(test[idx, 64]), group, int(breaks[group]), int(breaks[group + 1]))
            events.append((f"optdigits.tes:{idx+1}", edits, args))
    else:
        groups = 24
        obj.counts = np.full(slots[-1] + 1, np.nan, dtype=np.float64)
        obj.counts[slots[:start]] = values[:start]
        offsets = np.array([1, 24, 48, 72, 96, 120, 144, 168, 336, 504, 672, 840, 1008, 1176, 1344])
        for idx in range(start, start + calls):
            slot = int(slots[idx])
            args = (slot - offsets, int(values[idx]), slot % 24)
            edits = [("counts", int(slots[idx - 1]), int(values[idx - 1]))]
            events.append((rows[idx]["dteday"] + f"T{slot%24:02d}:00", edits, args))
    obj.errors = np.zeros(groups, dtype=np.float64)
    obj.seen = np.zeros(groups, dtype=np.int64)
    return obj, events


def apply_edits(obj, edits):
    for field, index, value in edits:
        getattr(obj, field)[index] = value


def schema(obj):
    return {name: (arr.shape, arr.dtype.str) for name, arr in sorted(vars(obj).items())}
