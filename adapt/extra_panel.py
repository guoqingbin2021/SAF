"""Reuse the locked harness and the same arm ordering rule on new bindings."""
import api_trials as a
from extension import cases
a.EXTRA.update({n:v[1] for n,v in cases.items() if n not in ('NodeKeywords','Properties','Spines')})
if __name__=='__main__':a.main(True)
