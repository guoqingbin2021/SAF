"""Generate the paired ready-mirror control by applying audited edits to the frozen client."""
from pathlib import Path
import sys,hashlib,json
def build(root):
    root=Path(root)
    s=(root/'runner.py').read_text('utf8')
    assert hashlib.sha256((root/'runner.py').read_bytes()).hexdigest()=='658e31752bdc4c1e3252bc64a2c2c4a690234da22d2315e7290ee2e7e4b403de'
    def swap(a,b):
        nonlocal s
        assert s.count(a)==1
        s=s.replace(a,b)
    swap("Local Full Closure Dirty Keys Immediate Free FreeReply HandFree SAF","Closure EagerMirror ReadyMirror HandFree SAF")
    swap('range(17701,17721)','range(17801,17821)')
    swap("if arm=='HandFree':mask=manual(app,j)","if arm in ('EagerMirror','ReadyMirror'):mask=None\n                elif arm=='HandFree':mask=manual(app,j)")
    swap('            if not wide:\n                for k in visible:',"""            if arm in ('EagerMirror','ReadyMirror'):
                # Every field of every receiver stays valid. No client writes on these streams.
                if first:parts=state
            elif not wide:
                for k in visible:""")
    swap("elif deadline or arm in ('Closure','Immediate'):", "elif deadline or arm in ('Closure','Immediate','EagerMirror'):")
    swap("meta=dict(host=calibrate()", "meta=dict(client_source=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),host=calibrate()")
    return s.replace('\r\n','\n').encode('utf8')
if __name__=='__main__':
    b=build(sys.argv[1]);Path(sys.argv[1],'client2.py').write_bytes(b)
    print(hashlib.sha256(b).hexdigest())
