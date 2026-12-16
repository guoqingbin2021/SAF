"""Create one actual lifetime page stream without resetting the model or compact IDs."""
import argparse
import hashlib
import json
from pathlib import Path

from train_retail import HERE, PAGE, WIDTH, aligned_copy, encode, np, train_numba, train_numpy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("traces", type=Path)
    args = parser.parse_args()
    with np.load(args.data, allow_pickle=False) as archive:
        data = {k: archive[k] for k in ("buyer","sku","quantity")}
    buyers, _, n_buyers = encode(data["buyer"], [], 0)
    items, _, n_items = encode(data["sku"], [], n_buyers)
    y = np.log1p(data["quantity"].astype(np.float64))
    init = np.random.default_rng(0).normal(0,0.01,(n_buyers+n_items,WIDTH))
    init[:,0] = 0.0
    ref, compiled = aligned_copy(init), aligned_copy(init)
    reads = np.empty(len(y)*2,dtype=np.int64)
    a, x = train_numpy(ref,buyers,items,y,reads)
    b, z = train_numba(compiled,buyers,items,y)
    if not (np.allclose(a,b,rtol=1e-11,atol=1e-12) and np.allclose(ref,compiled,rtol=1e-11,atol=1e-12)
            and np.isclose(x,z,rtol=1e-11,atol=1e-12)):
        raise ValueError("full-history implementation mismatch")
    session=dict(dataset="retail_lifetime", seed=0, block_bytes=PAGE, reads=reads.tolist())
    payload=json.dumps(dict(block_bytes=PAGE,sessions={"lifetime":session}),separators=(",", ":"))+"\n"
    args.traces.write_bytes(payload.encode("ascii"))
    report=dict(eligible_lines=len(y), customers=n_buyers, skus=n_items, pages=len(np.unique(reads)),
                references=len(reads), model_state_bytes=init.nbytes, reset_count=0,
                max_step_prediction_difference=float(np.max(abs(a-b))),max_final_table_difference=float(np.max(abs(ref-compiled))),
                intercept_difference=abs(x-z),traces_sha256=hashlib.sha256(payload.encode("ascii")).hexdigest())
    (HERE/"history_results.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
