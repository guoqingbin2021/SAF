"""Create the vector large-state comparison, using the seed as the unit."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
H=Path(__file__).resolve().parent
dest=Path(sys.argv[1]) if len(sys.argv)>1 else H/'large_state.pdf'
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':8.5,'axes.labelsize':9,'axes.titlesize':9.8,
 'xtick.labelsize':8,'ytick.labelsize':8.5,'axes.edgecolor':'#849097','axes.linewidth':.55,
 'axes.axisbelow':True,'xtick.major.size':2.6,'ytick.major.size':2.6,
 'pdf.fonttype':42,'ps.fonttype':42,'grid.color':'#d6dfe3','grid.linewidth':.55,
 'axes.spines.top':False,'axes.spines.right':False,'legend.frameon':False})
colors=['#2a7299','#c36220','#2a7964']
data=pd.read_csv(H/'resident-by_seed.csv').pivot(index=['case','seed'],columns='method',values='ms')
scenarios=['short','reuse','deep','inspect','stream']
labs=['4 sweeps','48 sweeps','128 sweeps','Read each call','No batch reuse']
fig,axs=plt.subplots(1,2,figsize=(7.45,2.97),sharey=True,gridspec_kw={'width_ratios':[1,1]})
fig.subplots_adjust(left=.158,bottom=.2,right=.975,top=.80,wspace=.12)
for ax,cols,title in zip(axs,[['DirtyDueKeep','SAFnow'],['Jit4','Hand']],['(a) Remote protocols','(b) Local CPU and hand-written plan']):
    ax.axvline(1,color='#42505a',lw=.92)
    for y in [1,3]:ax.axhspan(y-.46,y+.46,color='#eef2f4',zorder=-1)
    for i,method in enumerate(cols):
        y=np.arange(5)+(-.145 if i==0 else .145)
        v=(data[method]/data.SAF).unstack(level='seed').loc[scenarios]
        col=colors[i if method!='Hand' else 2]
        ax.hlines(y,v.min(axis=1),v.max(axis=1),lw=1.15,color=col)
        for xx,yy in zip(v.to_numpy(),y):
            ax.scatter(xx,[yy]*len(xx),color=col,s=8,zorder=4,edgecolor='none')
        label=dict(DirtyDueKeep='Full input, deferred',SAFnow='Sparse, immediate',Jit4='Local CPU (4)',Hand='Hand-written')[method]
        ax.plot(v.median(axis=1),y,ls='none',marker='os'[i],color=col,mew=1.25,ms=5.2,mfc='white',zorder=5,label=label)
    ax.set_yticks(range(5),labels=labs);ax.set_ylim(4.55,-.55);ax.set_xscale('log',base=2);ax.set_xlim(.25,4)
    ax.set_xticks([.25,.5,1,2,4],labels=['0.25','0.5','1','2','4'])
    ax.grid(axis='x');ax.set_title(title,pad=20)
    ax.set_xlabel('Reference time / SAF time',labelpad=2)
    ax.legend(loc='lower center',bbox_to_anchor=(.50,.987),ncol=2,fontsize=7.4,columnspacing=.85,handlelength=1,handletextpad=.35,borderpad=0)
fig.savefig(dest,bbox_inches='tight',pad_inches=.045,metadata={'Creator':'Matplotlib','CreationDate':None})
plt.close(fig)
print(data.div(data.SAF,axis=0)[['Jit4','Hand','DirtyDueKeep','SAFnow']].agg(['min','max']))
