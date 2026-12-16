"""Apply CPU controls only to the calling process. Launch workers BEFORE calling.
Win32 CPU rate units are 1/100% of aggregate system CPU time. Calibrate at runtime.
An uncapped worker must not be a child launched after applying this limit.
"""
import os,time,ctypes as ct,psutil
from ctypes import wintypes as w
_job=None
def bind_cap(cpu,units):
    global _job
    if _job:raise RuntimeError('Use a fresh process for each cap')
    self=psutil.Process()
    self.cpu_affinity([int(cpu)])
    assert self.cpu_affinity()==[int(cpu)]
    if not units:return 0
    assert 1<=units<=10000
    dll=ct.WinDLL('kernel32',use_last_error=True)
    def fun(name,restype,*args):
        f=getattr(dll,name);f.argtypes=args;f.restype=restype
        return f
    def ok(r):
        if not r:raise ct.WinError(ct.get_last_error())
        return r
    job=ok(fun('CreateJobObjectW',w.HANDLE,w.LPVOID,w.LPCWSTR)(None,None))
    settings=(w.DWORD*2)(1|4,int(units))  # ENABLE | HARD_CAP
    ok(fun('SetInformationJobObject',w.BOOL,w.HANDLE,ct.c_int,w.LPVOID,w.DWORD)(job,15,ct.byref(settings),ct.sizeof(settings)))
    here=fun('GetCurrentProcess',w.HANDLE)()
    ok(fun('AssignProcessToJobObject',w.BOOL,w.HANDLE,w.HANDLE)(job,here))
    _job=job
    reread=(w.DWORD*2)()
    ok(fun('QueryInformationJobObject',w.BOOL,w.HANDLE,ct.c_int,w.LPVOID,w.DWORD,ct.c_void_p)(job,15,ct.byref(reread),ct.sizeof(reread),None))
    assert list(reread)==list(settings)
    return reread[1]
def calibrate(duration=2.0):
    import hashlib
    buf=bytes(32768)
    ct0=time.process_time();t=time.perf_counter();n=0
    while time.perf_counter()-t<duration:
        for _ in range(30):hashlib.sha256(buf).digest()
        n+=30
    wall=time.perf_counter()-t
    return dict(cpu_fraction=(time.process_time()-ct0)/wall,orders_per_s=n/wall,wall_s=wall)
if __name__=='__main__':
    import sys
    u=int(sys.argv[1]);bind_cap(14,u);print(u,calibrate(1.2))
