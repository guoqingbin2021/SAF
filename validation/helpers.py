"""New 20-seed check of the five original manual contracts. No changes to library methods."""
from pathlib import Path
import json,shutil,sys
V=Path(__file__).resolve().parent
A=V.parent/'SAF'/'extended'
D=V/'helpers'
# Fix seed list separately from the five old runs, before any new calls.
SEEDS=list(range(8501,8521))
if __name__=='__main__':
    assert __debug__
    if '--audit' not in sys.argv:
        import tempfile
        sys.path.insert(0,str(A/'v6/effects'))
        import study as driver
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            env=json.loads((A/'v3/openapps/environment.json').read_text())
            env['seeds']=SEEDS
            for p in ['v3/openapps','realworld/workloads/data']:(base/p).mkdir(parents=True)
            (base/'v3/openapps/environment.json').write_text(json.dumps(env),encoding='utf8')
            shutil.copyfile(A/'realworld/workloads/data/bikeshare.zip',base/'realworld/workloads/data/bikeshare.zip')
            D.mkdir(exist_ok=True)
            driver.HERE=D
            driver.EXT=base
            driver.main()
    import audit_helpers
    audit_helpers.check_calls()
