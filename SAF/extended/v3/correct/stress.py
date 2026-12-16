"""Small independent counterexamples for serial, mixed-source array state."""
import numpy as np


class Vector:
    OFFLOAD = 'remote'

    def __init__(self, rng):
        self.buf = rng.standard_normal(4096)


class SplitBlock(Vector):
    """A client and server write separate cells of one 64-byte block."""
    def client_step(self, i, rng):
        self.buf[1+i%4] = rng.normal()
        return (rng.normal(),)

    def remote(self, delta):
        self.buf[0] += delta
        return float(self.buf[:5].sum())


class CrossFrame(Vector):
    """Owner alternates on a sliding window of shared cells."""
    def client_step(self, i, rng):
        self.buf[i%8] += 0.5
        return (i%8, float(self.buf[i%8]), rng.normal())

    def remote(self, a, old, delta):
        self.buf[a:a+5] += delta + old
        return float(self.buf[:13].sum())


class FarBlock(Vector):
    """A pending block and a separate new block are needed together."""
    def client_step(self, i, rng):
        self.buf[128:136] = rng.standard_normal(8)
        return (rng.normal(),)

    def remote(self, delta):
        self.buf[0:8] += delta
        return float(self.buf[128:136].sum() - self.buf[:8].sum())


class OverwriteHalo(Vector):
    """A complete overwrite precedes a read that needs an old halo."""
    def client_step(self, i, rng):
        return (int(rng.integers(8,4016)),rng.standard_normal(64))

    def remote(self, a, value):
        self.buf[a:a+64] = value
        return float(self.buf[a-4:a+68].sum())


class OverwriteMoved(Vector):
    """First compute from old contents, then assign to a shifted region."""
    def client_step(self, i, rng):
        return (int(rng.integers(8,4016)),)

    def remote(self, a):
        self.buf[a:a+64] = self.buf[a-4:a+60]
        return float(self.buf[a-4:a+68].sum())


class AliasCondition(Vector):
    """The write and control depend on a field via different aliases."""
    def __init__(self, rng):
        super().__init__(rng)
        self.flag = rng.random(128)<0.5

    def client_step(self, i, rng):
        return (int(rng.integers(0,128)),)

    def remote(self, k):
        pointer = self.flag
        flags = pointer
        flags[k] = not flags[k]
        active = flags[k]
        if active:
            return float(self.buf[k])
        else:
            return float(self.buf[k+2048])


class IndexSwitch(Vector):
    """An assignment decides the next array index without a branch."""
    def __init__(self, rng):
        super().__init__(rng)
        self.lookup = np.zeros(1,dtype=np.int64)

    def client_step(self, i, rng):
        return (int(rng.integers(16,4096)),)

    def remote(self, k):
        self.lookup[0] = k
        return float(self.buf[self.lookup[0]])


class ImageRows:
    """A client edits a tile next to pending pixels in two dimensions."""
    OFFLOAD = 'remote'

    def __init__(self, rng):
        self.buf = rng.standard_normal((95,131))

    def client_step(self, i, rng):
        self.buf[i%16,2:10] += 1.0
        return (i%16, rng.normal())

    def remote(self, i, delta):
        self.buf[i:i+5,0:4] += delta
        return float(self.buf[0:21,:10].sum())


class RandomTouch(Vector):
    """A local index unavailable at the last reply forces full visibility."""
    def client_step(self, i, rng):
        self.buf[int(rng.integers(0,24))] += 1
        return (i%10,)

    def remote(self, i):
        self.buf[i:i+16] += 1.0
        return float(self.buf[:26].sum())


class Remainder(Vector):
    """Negative scalar indices and the final short transmission block."""
    def __init__(self, rng):
        self.buf = rng.standard_normal(4099)

    def client_step(self, i, rng):
        self.buf[-(1+i%3)] += 1.0
        return (float(self.buf[-(1+i%3)]),)

    def remote(self, value):
        self.buf[-2:] += value*0.1
        return float(self.buf[-5:].sum())


CASES = [SplitBlock, CrossFrame, FarBlock, OverwriteHalo, OverwriteMoved,
         AliasCondition, IndexSwitch, ImageRows, RandomTouch, Remainder]
