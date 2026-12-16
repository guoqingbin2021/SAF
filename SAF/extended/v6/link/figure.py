"""Local/remote time per seed. Each vertical segment spans the five values."""
from pathlib import Path
import sys
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np,pandas as pd
h=Path(__file__).resolve().parent
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':8.6,'axes.labelsize':9.1,'axes.titlesize':9.8,
 'xtick.labelsize':8,'ytick.labelsize':8.4,'axes.edgecolor':'#849097','axes.linewidth':.55,
 'axes.axisbelow':True,'xtick.major.size':2.6,'ytick.major.size':2.6,
 'pdf.fonttype':42,'ps.fonttype':42,'grid.color':'#d6dfe3','grid.linewidth':.55,
 'axes.spines.top':False,'axes.spines.right':False,'legend.frameon':False})
colors=['#2a7299','#c36220']
z=pd.read_csv(h/'image_seeds.csv')
fig,axes=plt.subplots(1,2,figsize=(7.5,3.02),sharey=True)
fig.subplots_adjust(left=.076,right=.98,bottom=.237,top=.786,wspace=.12)
legend=[]
for j,ax in enumerate(axes):
    ax.set_yscale('log',base=2)
    ax.set_ylim(.245,9.6)
    ax.set_yticks([.25,.5,1,2,4,8],labels=['0.25','0.5','1','2','4','8'])
    ax.grid(axis='y')
    ax.axhline(1,color='#49535d',ls='--',dashes=(4,2.5),lw=.9)
    ax.set_xticks(range(4),labels=['1,000 / 1','300 / 10','200 / 20','100 / 30'])
    ax.set_xlim(-.45,3.45)
    ax.set_title(['(a) Two competing jobs','(b) Three competing jobs'][j],pad=6)
    for m,(name,marker) in enumerate([('Row','o'),('Tile','s')]):
        a=z[(z.jobs==j+2)&(z.method==name)].pivot(index='mbps',columns='seed',values='speed').loc[[1000,300,200,100]].to_numpy()
        x=np.arange(4)+(-.11 if m==0 else .11)
        color=colors[m]
        ax.vlines(x,a.min(axis=1),a.max(axis=1),color=color,lw=1.35)
        for xx,v in zip(x,a):ax.scatter(xx+np.linspace(-.043,.043,5),v,marker='o',c=color,s=6,zorder=3)
        ax.plot(x,np.median(a,axis=1),linestyle='none',marker=marker,ms=5.4,mec=color,mfc='white',mew=1.35,zorder=4)
        if not j:legend.append(Line2D([],[],ls='none',marker=marker,mfc='white',mec=color,mew=1.35,ms=5.4))
axes[0].set_ylabel('Local time / offload time')
fig.text(.53,.066,'Assumed rate (Mb/s) / round trip (ms)',ha='center',va='center',fontsize=9)
fig.legend(legend,['Selected rows','Selected rectangles'],ncol=2,loc='upper center',bbox_to_anchor=(.525,1.025),columnspacing=2.1,handletextpad=.35)
fig.savefig(sys.argv[1] if len(sys.argv)>1 else 'link_limits.pdf',bbox_inches='tight',pad_inches=.04,metadata={'Creator':'Matplotlib','CreationDate':None})
