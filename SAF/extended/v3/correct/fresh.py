"""Second challenge set, authored after freezing region.py at 93db9003cf73."""
import numpy as np


class ArrayCase:
    OFFLOAD = "calculate"

    def __init__(self,rng):
        self.buf = rng.standard_normal((17,73))

    def client_step(self,i,rng):
        return (int(rng.integers(0,14)),int(rng.integers(2,55)))


class InterleavedRows(ArrayCase):
    def client_step(self,i,rng):
        self.buf[(i//2)%7,1:13:2] += 0.125
        return (i%7,float(self.buf[(i//2)%7,3]))

    def calculate(self,r,value):
        self.buf[r:r+3,1:13:2] += value/16
        return float(self.buf[:10,:15].sum())


class RectangleHalo(ArrayCase):
    def client_step(self,i,rng):
        return (i%12, int(rng.integers(4,48)), rng.standard_normal((3,15)))

    def calculate(self,r,c,tile):
        self.buf[r:r+3,c:c+15] = tile
        return float(self.buf[r:r+5,c-2:c+17].mean())


class CrossedSlices(ArrayCase):
    def calculate(self,r,c):
        self.buf[r:r+2,c:c+9] = self.buf[r+1:r+3,c-1:c+8]
        return float(self.buf[r:r+3,c-1:c+11].sum())


class MirrorCopy(ArrayCase):
    def __init__(self,rng):
        super().__init__(rng)
        self.alt = self.buf.copy()

    def calculate(self,r,c):
        self.alt[r,c] -= self.buf[r,c]
        return float(self.alt[r,c] + self.buf[r,c])


class Transposed(ArrayCase):
    def __init__(self,rng):
        super().__init__(rng)
        self.alt = self.buf.T

    def calculate(self,r,c):
        self.alt[c,r] += 1.0
        return float(self.buf[r,c])


class PackedArgument(ArrayCase):
    def client_step(self,i,rng):
        return (i%10,[self.buf[i%10,4:10]])

    def calculate(self,r,payload):
        self.buf[r,5] *= -1
        return float(payload[0][1])


class IndirectAccess(ArrayCase):
    def choose(self,r,c):
        self.buf[r,c] -= 0.5
        return float(self.buf[r,c])

    def calculate(self,r,c):
        return self.choose(r,c)


class ChainedIndex(ArrayCase):
    def __init__(self,rng):
        super().__init__(rng)
        self.cols = np.zeros(17,dtype=np.int64)

    def calculate(self,r,c):
        mapping = self.cols
        mapping[r] = (c+7)%73
        idx = mapping[r]
        return float(self.buf[r,idx])


class BitChoice(ArrayCase):
    def __init__(self,rng):
        super().__init__(rng)
        self.active = rng.random(17) < 0.5

    def calculate(self,r,c):
        self.active[r] = not self.active[r]
        return float(self.buf[r,c] if self.active[r] else self.buf[r,c+16])


class MovingTail(ArrayCase):
    def client_step(self,i,rng):
        self.buf[-1,-(i%5+1)] += 0.25
        return (i%6,float(self.buf[-1,-(i%5+1)]))

    def calculate(self,c,value):
        self.buf[-1,65+c:73] += value/8
        return float(self.buf[-1,64:].sum())


CASES = [InterleavedRows,RectangleHalo,CrossedSlices,MirrorCopy,Transposed,
         PackedArgument,IndirectAccess,ChainedIndex,BitChoice,MovingTail]
