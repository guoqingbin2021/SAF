"""Check the offline admission bound against exhaustive optimal resident-set transitions."""
from functools import lru_cache
from itertools import product
from replay_policies import optimal_misses


def exhaustive(reads, capacity):
    @lru_cache(None)
    def minimum(index, residents):
        if index == len(reads):
            return 0
        page = reads[index]
        if page in residents:
            return minimum(index + 1, residents)
        choices = [residents]
        if len(residents) < capacity:
            choices.append(residents | {page})
        else:
            choices.extend((residents - {old}) | {page} for old in residents)
        return 1 + min(minimum(index + 1, state) for state in choices)
    return minimum(0, frozenset())


if __name__ == "__main__":
    assert optimal_misses((0,1,0),1) == 2
    n = 0
    for length in range(8):
        for trace in product(range(3), repeat=length):
            for capacity in (1,2,3):
                actual = optimal_misses(trace,capacity)
                expected = exhaustive(trace,capacity)
                assert actual == expected, (trace, capacity, actual, expected)
                n += 1
    print(f"{n} equal-page trace/capacity pairs matched exhaustive optimal admission.")
