"""Observed five-seed distributions for the matched client and local conditions."""
from pathlib import Path
import sys
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
import matplotlib as mpl
import pandas as pd, numpy as np
h=Path(__file__).resolve().parent
p=Path(sys.argv[1]) if len(sys.argv)>1 else h/'client_budget.pdf'
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':8.6,'axes.labelsize':9.1,'axes.titlesize':9.8,
 'xtick.labelsize':8,'ytick.labelsize':8.4,'axes.edgecolor':'#849097','axes.linewidth':.55,
 'axes.axisbelow':True,'xtick.major.size':2.6,'ytick.major.size':2.6,
 'pdf.fonttype':42,'ps.fonttype':42,'grid.color':'#d6dfe3','grid.linewidth':.6,
 'axes.spines.top':False,'axes.spines.right':False,'legend.frameon':False})
blue,orange='#2a7299','#c36220'
a=pd.read_csv(h/'seeds.csv')
a=a[(a.case=='deep')&a.arm.isin(['Local','SAF'])].pivot(index=['sharing','seed'],columns='arm',values='ms')
b=pd.read_csv(h.parent/'library'/'results'/'seed_pairs.csv')
fig,axs=plt.subplots(1,3,figsize=(7.7,2.95),gridspec_kw={'width_ratios':[1.14,1,1]})
fig.subplots_adjust(left=.074,right=.985,top=.776,bottom=.228,wspace=.33)
for n,(ax,title) in enumerate(zip(axs,['(a) Image repair','(b) Classification','(c) Clustering'])):
    if not n:
        df=a.copy();k=[0,1,2,3,4];labs=['4T','1T','+1','+2','+3']
        ax.set(ylim=(0,980),yticks=[0,200,400,600,800],xlabel='Threads and competing jobs')
        ax.set_ylabel('Time for 16 calls (ms)')
    else:
        df=b[b.method==['','SGDClassifier','MiniBatchKMeans'][n]].set_index(['units','seed']).rename(columns={'Auto1G':'SAF'})
        k=[0,156,78,39];labs=['Open','50','25','12.5']
        ax.set(ylim=(0,2490),yticks=[0,500,1000,1500,2000],xlabel='Nominal CPU limit (%)')
    for col,off,color,mark in [('Local',-.104,blue,'o'),('SAF',.104,orange,'s')]:
        z=df[col].unstack('seed').loc[k]
        x=np.arange(len(z))+off
        center=z.median(axis=1) if n==0 else z.mean(axis=1)
        ax.vlines(x,z.min(axis=1),z.max(axis=1),lw=1.2,color=color,alpha=.85)
        for i,row in enumerate(z.to_numpy()):
            ax.scatter([x[i]]*len(row),row,s=8,color=color,edgecolors='none',zorder=4)
        ax.plot(x,center,ls='none',mec=color,mew=1.4,mfc='white',marker=mark,ms=5.2,zorder=5)
    ax.set_title(title,pad=5)
    ax.set_xticks(range(len(k)),labels=labs)
    ax.set_xlim(-.55,len(k)-.45)
    ax.grid(axis='y')
fig.legend([Line2D([],[],ls='',marker=m,mew=1.4,mfc='white',mec=c) for m,c in [('o',blue),('s',orange)]],
           ['Local execution','Offload with added link delay'],loc='upper center',ncol=2,bbox_to_anchor=(.51,1.025),columnspacing=2,handletextpad=.35)
fig.savefig(p,bbox_inches='tight',pad_inches=.05,metadata={'Creator':'Matplotlib','CreationDate':None})
plt.close(fig)