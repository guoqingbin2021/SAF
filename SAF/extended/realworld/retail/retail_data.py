"""Read the original UCI Online Retail workbook into chronological transaction lines."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
import argparse
import hashlib
import json
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
from openpyxl import load_workbook

SOURCE = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
SHA256 = "f5385cbb54bbebf7196389109c6b0621faab0c304e3702548165e71c84aede8b"
EPOCH = datetime(2010, 1, 1)


def extract(archive, output):
    raw = archive.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Source archive hash mismatch")
    with ZipFile(BytesIO(raw)) as z:
        workbook_bytes = z.read("Online Retail.xlsx")
    wb = load_workbook(BytesIO(workbook_bytes), read_only=True, data_only=True)
    it = wb.active.values
    header = next(it)
    assert header[:7] == ("InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "CustomerID")
    customers, products = {}, {}
    timestamps, buyers, items, quantities, raw_rows = [], [], [], [], []
    reasons = dict(cancellation=0, missing_customer=0, nonpositive_quantity=0)
    n_raw = 0
    for n_raw, row in enumerate(it, start=1):
        invoice, sku, _, quantity, dt, _, customer, *_ = row
        if str(invoice).strip().upper().startswith("C"):
            reasons["cancellation"] += 1
        elif customer is None:
            reasons["missing_customer"] += 1
        elif quantity <= 0:
            reasons["nonpositive_quantity"] += 1
        else:
            if not isinstance(dt, datetime) or sku is None:
                raise ValueError(f"Missing timestamp or stock code on workbook row {n_raw+1}")
            stamps = int((dt - EPOCH).total_seconds())
            buyers.append(customers.setdefault(int(customer), len(customers)))
            items.append(products.setdefault(str(sku).strip(), len(products)))
            timestamps.append(stamps)
            quantities.append(int(quantity))
            raw_rows.append(n_raw + 1)
    wb.close()
    ids = np.argsort(timestamps, kind="stable")
    fields = dict(timestamp=timestamps, buyer=buyers, sku=items, quantity=quantities,
                  workbook_row=raw_rows)
    columns = {name: np.asarray(values, dtype=np.int64)[ids] for name, values in fields.items()}
    metadata = dict(raw_lines=n_raw, eligible=len(ids), excluded_first_reason=reasons,
                    distinct_customers=len(customers), distinct_skus=len(products),
                    url=SOURCE, sha256=SHA256, workbook_sha256=hashlib.sha256(workbook_bytes).hexdigest())
    assert n_raw == len(ids) + sum(reasons.values())
    np.savez_compressed(output, **columns, metadata=json.dumps(metadata))
    print(json.dumps(metadata))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    archive = args.archive or args.output.with_name("online-retail.zip")
    if not archive.exists():
        archive.write_bytes(urlopen(SOURCE, timeout=180).read())
    extract(archive, args.output)
