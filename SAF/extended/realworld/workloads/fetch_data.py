"""Recover the original UCI zip files using their pinned digests; no credentials required."""

import hashlib
from pathlib import Path
import urllib.request

from workloads import DATASETS, HERE

for key, (slug, expected) in DATASETS.items():
    target = HERE / "data" / (key + ".zip")
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
        print(key, "bundled archive verified")
        continue
    source = f"https://archive.ics.uci.edu/static/public/{slug}.zip"
    with urllib.request.urlopen(source, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected SHA-256 for {source}")
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(data)
    print(key, "downloaded and verified")
