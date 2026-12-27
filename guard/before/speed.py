"""Matched replication, using compact decoding. Run each suite in an isolated process."""
import sys
from pathlib import Path
import packed
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"flow"))
import channel
if __name__=='__main__':
    assert __debug__
    packed.enable()
    if sys.argv[1]=='key':
        import keys2
        keys2.D=Path(__file__).resolve().parent/'compact'
        keys2.D.mkdir(exist_ok=True)
        keys2.main()
    elif len(sys.argv)==3:
        import subprocess
        jobs=[subprocess.Popen([sys.executable,'-B',__file__,'row',sys.argv[2],str(i)]) for i in range(4)]
        assert [j.wait() for j in jobs]==[0]*4
    else:
        import rows2
        rows2.D=Path(__file__).resolve().parent/'compact'
        rows2.D.mkdir(exist_ok=True)
        rows2.run(sys.argv[2],int(sys.argv[3]),4)
