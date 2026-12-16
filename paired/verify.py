"""Independent checks using SciPy and statsmodels (optional)."""
from collect import *
import scipy,statsmodels,numpy as np
from scipy.stats import wilcoxon,mannwhitneyu
from statsmodels.stats.multitest import multipletests
data=list(csv.DictReader((H/'pairs.csv').open()))
s=list(csv.DictReader((H/'statistics.csv').open()))
for (key,b),r in zip(by(data,'study case method control'),s,strict=True):
 assert key==tuple(r[k] for k in ('study','case','method','control'))
 x=[float(t['method_ms']) for t in b];y=[float(t['control_ms']) for t in b]
 stat,p=wilcoxon(y,x,alternative='two-sided',method='exact')
 assert p==float(r['p_two']) and stat==float(r['W'])
 assert mannwhitneyu(y,x).statistic/25==float(r['A12'])
for _,group in by(s,'family'):
 assert np.allclose(multipletests([float(r['p_two']) for r in group],method='holm')[1],[float(r['p_holm']) for r in group])
print(len(s),'passed. SciPy',scipy.__version__,'statsmodels',statsmodels.__version__)
