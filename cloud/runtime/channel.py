"""MessagePack length-delimited frames over stdio of a private child or SSH.
No public application socket. No object deserialization or remote bytecode.
"""
from time import perf_counter_ns as ns
from pathlib import Path
import msgpack,struct,sys,hashlib
def send(s,msg):
    b=msgpack.packb(msg,use_bin_type=True)
    if len(b)>64000000:raise ValueError('frame too large')
    s[1].write(struct.pack('!I',len(b))+b);s[1].flush()
    return len(b)+4
def read(s,n):
    a=bytearray()
    while len(a)<n:
        q=s[0].read(n-len(a))
        if not q:raise EOFError('worker closed')
        a.extend(q)
    return a
def recv(s):
    n=struct.unpack('!I',read(s,4))[0]
    if n>64000000:raise ValueError('invalid frame')
    return msgpack.unpackb(read(s,n),raw=False,strict_map_key=True),4+n

