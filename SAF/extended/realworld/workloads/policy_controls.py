"""Persistent synchronous control engine; the input/output format matches policy_worker.py."""

from collections import OrderedDict
import json
import sys


def main():
    policy, size = sys.argv[1:]
    capacity = int(size)
    if policy not in ("FIFO", "LRU") or capacity < 1:
        raise ValueError("Expected FIFO or LRU and positive capacity")
    slots = OrderedDict()
    for line in sys.stdin:
        for page in json.loads(line):
            if page in slots:
                if policy == "LRU":
                    slots.move_to_end(page)
            else:
                if len(slots) == capacity:
                    slots.popitem(last=False)
                slots[page] = None
        print(json.dumps(list(slots), separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
