"""Derive five chronological read-reference windows from libCacheSim's CloudPhysics sample."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np


HERE = Path(__file__).resolve().parent
COMMIT = "9fb64effd98517b3939f64b1da806be0ade518fa"
URL = f"https://raw.githubusercontent.com/1a1a11a/libCacheSim/{COMMIT}/data/cloudPhysicsIO.csv"


def make_windows(raw):
    records = list(csv.DictReader(io.StringIO(raw.decode("ascii"))))
    samples = {}
    for seed in range(5):
        left = seed * len(records) // 5
        right = (seed + 1) * len(records) // 5
        n = (right-left) * 4 // 5
        start = int(np.random.default_rng(seed).integers(left, right-n+1))
        selected = records[start:start+n]
        reads, operations = [], 0
        for row in selected:
            if row["op"].lower() != "28":
                continue
            first_byte = 512 * int(row["lbn"])
            length = int(row["size"])
            if length <= 0:
                continue
            reads.extend(range(first_byte // 4096, (first_byte + length-1)//4096 + 1))
            operations += 1
        samples[f"cloud_s{seed}"] = dict(dataset="cloud", seed=seed, block_bytes=4096,
            start_record=start, stop_record=start+n, read_operations=operations,
            reads=reads, unique_read_pages=len(set(reads)))
    return samples


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Use a previously downloaded pinned CSV")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = args.source.read_bytes() if args.source else urlopen(URL,timeout=60).read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != "987ff2213050e47d24e8ba6e010d4b3127e51aafef6a76a8a6d43d13b9156fa1":
        raise ValueError("The input differs from the pinned CloudPhysics trace")
    sessions = make_windows(raw)
    args.output.write_text(json.dumps(dict(url=URL,sha256=digest,block_bytes=4096,sessions=sessions),
                                      separators=(",",":")), encoding="utf-8")
    print(digest, [(k,len(v["reads"]),v["unique_read_pages"]) for k,v in sessions.items()])
