"""Recreate the three new vector figures from the V3 result tables."""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.lines import Line2D
H=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=H/'plots')
O=p.parse_args().out;O.mkdir(parents=True,exist_ok=True)
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.labelsize':9.2,'axes.titlesize':10,
 'xtick.labelsize':8,'ytick.labelsize':8.5,'axes.edgecolor':'#849097','axes.linewidth':.55,
 'axes.axisbelow':True,'xtick.major.size':2.6,'ytick.major.size':2.6,
 'pdf.fonttype':42,'ps.fonttype':42,'grid.color':'#d6dfe3','grid.linewidth':.55,
 'axes.spines.top':False,'axes.spines.right':False,'legend.frameon':False})
B,OCH,T='#2a7299','#c36220','#2a7964'
def save(fig,name):
 fig.savefig(O/(name+'.pdf'),bbox_inches='tight',pad_inches=.045,metadata={'Creator':'Matplotlib','CreationDate':None})
 plt.close(fig)
d=pd.read_csv(H/'live/windows_pooled.csv')
d=d[(d.file=='tcp320.json')&(d.phase=='prefix')&(d.protocol=='CompiledPlan4K')]
fig,axs=plt.subplots(1,2,figsize=(7.6,2.64),sharey=True)
fig.subplots_adjust(wspace=.12,bottom=.21,top=.75)
for ax,ds,title in zip(axs,('optdigits','bikeshare'),('(a) Digit search','(b) Rental demand')):
 a=d[d.dataset==ds]
 for metric,symbol,color,ln,lab in [('total_B','o',B,'-','Frame bytes'),('mean_ms','s',OCH,'--','Time per call'),('with_setup_ms','^',T,'-.','Time including setup')]:
  ax.plot(a.last_call,a[metric+'_reduction_pct_pooled'],lw=1.35,ls=ln,color=color,marker=symbol,markersize=3.6,mfc='white',label=lab)
 ax.set_xscale('log',base=2);ax.set_xticks([1,2,4,8,16,32,64,128,320],labels=['1','2','4','8','16','32','64','128','320'])
 ax.set_ylim(-21,101);ax.set_yticks([-20,0,20,40,60,80,100]);ax.axhline(0,lw=.72,c='#3d4549',zorder=1.8)
 ax.grid();ax.set_title(title,pad=5);ax.set_xlabel('Calls since session start')
axs[0].set_ylabel('Reduction vs. StaticCell (%)')
fig.legend(*axs[0].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.52,1.06),ncol=3,fontsize=9)
save(fig,'session_prefix')
a=pd.read_csv(H/'openapps/by_method.csv')
a['name']=['Coclustering','Bigram score','Trigram score','Graph edge','UCD description','UCD case','Dask layer','xarray indexing','pandas column','Tick formatter']+['SciPy subset','SciPy interpolation','Image transform','Standard scaling','OLS prediction']
assert a.project[:10].tolist()==['sklearn','nltk','nltk','networkx','astropy','astropy','dask','xarray','pandas','matplotlib']
a=pd.concat([a.iloc[:10].sort_values(by='FullCached_over_PlanCached_B',ascending=False),a.iloc[10:]])
fig,axs=plt.subplots(1,2,figsize=(7.5,3.8),sharey=True,gridspec_kw={'width_ratios':[1,1]})
fig.subplots_adjust(left=.21,wspace=.11,top=.84,bottom=.16)
y=np.arange(len(a))
for ax in axs:
 ax.axvline(1,lw=.85,color='#4a545a')
 ax.axhspan(9.5,14.5,color='#f1f4f5',zorder=-5)
 ax.grid(axis='x');ax.set_yticks(y,labels=a.name);ax.tick_params(axis='y',length=0);ax.spines['left'].set_visible(False)
 ax.set_ylim(14.6,-.55)
b=a.FullCached_over_PlanCached_B
axs[0].hlines(y,1,b,lw=1.3,color=B)
axs[0].plot(b,y,'o',ms=4.0,color=B,mfc='white')
axs[0].set_xscale('log',base=2);ticks=[1,2,4,8,16,32,64]
axs[0].set_xticks(ticks,labels=ticks);axs[0].set_xlim(.72,80)
axs[0].set_title('(a) Session bytes');axs[0].set_xlabel('FullCached / PlanCached')
s=a.FullCached_over_PlanCached_us
w=a.FullCached_over_PlanCached_warm_us
axs[1].hlines(y,s,w,lw=.75,color='#9da9ae')
axs[1].plot(s,y,'s',ms=4.1,color=OCH,mfc='white',label='Session time')
axs[1].plot(w,y,'D',ms=3.6,color=T,label='Median time after first call')
axs[1].set_xlabel('FullCached / PlanCached');axs[1].set_title('(b) Elapsed time')
axs[1].set_xticks([.5,.75,1,1.25,1.5,1.75]);axs[1].set_xlim(min(.44,min(s)-.04,min(w)-.04),max(1.8,max(s)+.05,max(w)+.05))
fig.legend(*axs[1].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.57,1.02),ncol=2,fontsize=9)
save(fig,'external_methods')
x=pd.read_csv(H/'grid/slice.csv')
fig,axs=plt.subplots(1,3,figsize=(7.35,2.35),sharey=True)
fig.subplots_adjust(left=.09,wspace=.12,bottom=.26,top=.85,right=.99)
cmap=LinearSegmentedColormap.from_list('page',['#277b6c','#b3d9c5','#faf6e7','#efab6c','#ad4135'])
for ax,cap,label in zip(axs,[5,25,100],'abc'):
 g=x[x.cap_pct==cap].pivot(index='edit_pct',columns='overlap_real',values='ratio')
 v=g.to_numpy()
 norm=TwoSlopeNorm(vmin=-1,vcenter=0,vmax=np.log10(50))
 ax.imshow(np.log10(v),norm=norm,cmap=cmap,aspect='auto')
 for (i,j),n in np.ndenumerate(v):
  ax.text(j,i,(f'{n:.2f}' if n<10 else f'{n:.0f}'),fontsize=8.65,ha='center',va='center',color='white' if norm(np.log10(n))<.16 or norm(np.log10(n))>.84 else '#142826')
 ax.set_title(f'({label}) {cap}% capacity',pad=5)
 ax.set_xticks(range(4),labels=[0,50,90,100]);ax.set_yticks(range(5),labels=g.index)
 ax.tick_params(length=0);ax.set_xlabel('Read overlap (%)')
 for spine in ax.spines.values():spine.set_visible(False)
axs[0].set_ylabel('Local edits (%)')
save(fig,'cache_capacity')

