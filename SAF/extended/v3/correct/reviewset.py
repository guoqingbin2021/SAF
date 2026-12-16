"""Counterexamples written after the first 5,100-step evaluation was complete."""
import numpy as np


class Base:
    OFFLOAD = "remote"
    def __init__(self, rng):
        self.buf = rng.standard_normal(512)

    def client_step(self, i, rng):
        return (int(rng.integers(0,128)),)


class SameObject(Base):
    def __init__(self, rng):
        super().__init__(rng)
        self.alt = self.buf

    def remote(self,k):
        self.buf[k] += 2
        return float(self.alt[k])


class OffsetView(Base):
    def __init__(self, rng):
        super().__init__(rng)
        self.alt = self.buf[4:]

    def remote(self,k):
        self.buf[k+4] += 2
        return float(self.alt[k])


class StridedView(Base):
    def __init__(self, rng):
        super().__init__(rng)
        self.alt = self.buf[::2]

    def remote(self,k):
        self.buf[2*k] += 2
        return float(self.alt[k])


class ArgumentView(Base):
    def client_step(self,i,rng):
        return (i%100, self.buf[i%100:i%100+2])

    def remote(self,k,pair):
        self.buf[k] += 1
        return float(pair[0])


class AttrByName(Base):
    def __init__(self,rng):
        super().__init__(rng)
        self.alt = rng.standard_normal(512)

    def client_step(self,i,rng):
        return (("buf","alt")[i%2], int(rng.integers(0,512)))

    def remote(self,label,k):
        values = getattr(self,label)
        values[k] += 1
        return float(values[k])


class ChangedCounter(Base):
    def client_step(self,i,rng):
        i = (3*i+7)%8
        self.buf[i] += 1
        return (float(self.buf[i]),)

    def remote(self,delta):
        self.buf[:8] += delta/5
        return float(self.buf[:8].sum())


def store_index(dst,k):
    dst[0] = k


class HelperIndex(Base):
    def __init__(self,rng):
        super().__init__(rng)
        self.cursor = np.zeros(1,dtype=np.int64)

    def remote(self,k):
        store_index(self.cursor,k)
        return float(self.buf[self.cursor[0]])


class BooleanGate(Base):
    def __init__(self,rng):
        super().__init__(rng)
        self.flag = np.zeros(128,dtype=bool)

    def remote(self,k):
        self.flag[k] = not self.flag[k]
        return float((self.flag[k] and self.buf[k]) or self.buf[k+128])


class BlindGaps(Base):
    def client_step(self,i,rng):
        return (int(rng.integers(8,460)),rng.standard_normal(10),rng.standard_normal(4))

    def remote(self,k,left,right):
        self.buf[k:k+20:2] = left
        self.buf[k+23:k+27] = right
        return float(self.buf[k-4:k+30].sum())


class OptionalWrite(Base):
    def client_step(self,i,rng):
        return (i%3, int(rng.integers(8,460)),rng.standard_normal(16))

    def remote(self,do_write,k,values):
        if do_write:
            self.buf[k:k+16] = values
        return float(self.buf[k-4:k+20].sum())


class HiddenStep(Base):
    def change(self,k):
        self.buf[k] += 0.25
        return float(self.buf[k])

    def client_step(self,i,rng):
        return (self.change(i%16),)

    def remote(self,delta):
        self.buf[:16] += delta/10
        return float(self.buf[:20].sum())


class ScanView(Base):
    def remote(self,k):
        sl = self.buf[k:k+18]
        mid = sl[::2]
        mid *= 0.5
        return float(self.buf[k-2:k+24].sum())


CASES = [SameObject,OffsetView,StridedView,ArgumentView,AttrByName,ChangedCounter,
         HelperIndex,BooleanGate,BlindGaps,OptionalWrite,HiddenStep,ScanView]
