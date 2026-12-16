"""One CPU-bound job per helper, only on the selected test logical processor.
The pipe is a lease. Parent failure or the independent timeout ends this job.
"""
from time import monotonic
import hashlib,os,sys,psutil,threading
def main():
    psutil.Process().cpu_affinity([int(sys.argv[1])])
    done=threading.Event()
    def monitor():
        try: sys.stdin.buffer.read(1)
        finally:done.set()
    threading.Thread(target=monitor,daemon=True).start()
    x=bytes(16384);end=monotonic()+180
    print('ready',flush=True)
    while not done.is_set() and monotonic()<end:
        for _ in range(100):hashlib.sha256(x).digest()
if __name__=='__main__':main()
