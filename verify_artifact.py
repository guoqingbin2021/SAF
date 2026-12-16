"""Validate the archive and reproduce the paired analysis without changing it."""
import argparse
import csv
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent


def verify_files():
    manifest = (ROOT / "SHA256SUMS.txt").read_text(encoding="utf-8")
    files = set()
    for row in manifest.splitlines():
        digest, name = row.split("  ", 1)
        path = ROOT / name
        if name in files or not path.resolve().is_relative_to(ROOT) or not path.is_file():
            raise SystemExit(f"Missing, duplicate or invalid file: {name}")
        with path.open("rb") as data:
            if hashlib.file_digest(data, "sha256").hexdigest() != digest:
                raise SystemExit(f"Hash mismatch: {name}. Check a fresh extraction.")
        files.add(name)
    print(f"Verified {len(files)} file hashes.", flush=True)
    return files


def reproduce(files, work, independent):
    inputs = set((ROOT / "paired/inputs.txt").read_text(encoding="utf-8").splitlines())
    if len(inputs) != 30 or not inputs <= files:
        raise SystemExit("Expected 30 archived inputs.")
    for name in sorted(inputs):
        if PurePosixPath(name).parts[0] != "SAF":
            raise SystemExit(f"Invalid input location: {name}")
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    paired = work / "paired"
    paired.mkdir()
    for path in (ROOT / "paired").glob("*.py"):
        if "paired/" + path.name in files:
            shutil.copyfile(path, paired / path.name)
    subprocess.run([sys.executable, "-B", "paired/analyse.py"], cwd=work, check=True)
    tables = sorted(paired.glob("*.csv"))
    if len(tables) != 6:
        raise SystemExit("Expected six reconstructed tables.")
    for table in tables:
        original = ROOT / "paired" / table.name
        if table.read_bytes() != original.read_bytes():
            raise SystemExit(f"Recomputed table differs: {table.name}")
    with (paired / "statistics.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if len(rows) != 452 or any(int(row["n_pairs"]) != 5 for row in rows):
        raise SystemExit("Unexpected number of comparisons or matched observations.")
    print("All six tables match byte for byte. Each of the 452 comparisons uses five pairs.", flush=True)
    if independent:
        subprocess.run([sys.executable, "-B", "paired/verify.py"], cwd=work, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--independent", action="store_true",
                        help="Also check the estimates with SciPy and statsmodels.")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O or PYTHONOPTIMIZE so that assertions are active.")
    checked = verify_files()
    with tempfile.TemporaryDirectory(prefix="saf-check-") as folder:
        reproduce(checked, Path(folder), args.independent)
    print("Verification passed. The archived files are unchanged.")
