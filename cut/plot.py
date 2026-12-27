"""Reconstruct the two figures from recorded seed-wise effects."""
from pathlib import Path
import sys
import numpy as np,pandas as pd
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
D=Path(__file__).resolve().parent
dst=Path(sys.argv[1]);dst.mkdir(exist_ok=True,parents=True)
B,O,G,K='#126c9d','#ba4e16','#087c64','#1b3043'
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':8.7,'pdf.fonttype':42,'axes.edgecolor':'#87939b','axes.linewidth':.55,'axes.axisbelow':True,'grid.color':'#dbe1e5','grid.linewidth':.6,'xtick.major.size':2,'ytick.major.size':0,'text.color':K,'axes.labelcolor':K,'xtick.color':K,'ytick.color':K,'axes.spines.top':False,'axes.spines.right':False})
def head(ax,s):
    ax.set_title(s,loc='left',fontweight='bold',fontsize=9.0,pad=6)
def legend(fig,labs,colors,markers,y):
    handles=[Line2D([0],[0],color=c,marker=m,markersize=4,lw=1.2) for c,m in zip(colors,markers)]
    fig.legend(handles,labs,loc='upper center',ncol=len(labs),bbox_to_anchor=(.5,y),frameon=False,columnspacing=2.1,handletextpad=.6)
def routes(src):
    fig,axs=plt.subplots(1,3,figsize=(7.15,3.13))
    fig.subplots_adjust(left=.113,right=.975,top=.773,bottom=.156,wspace=.245)
    apps=['Retry','Specifier','Choice','River','Graph','MNIST','Dense','Sparse']
    y=np.arange(8)
    for i,(ax,ref,title) in enumerate(zip(axs,['Separate','Row','Hand'],['(a)  vs. Separate','(b)  vs. LazyRow','(c)  vs. Hand'])):
        a=src[(src.metric=='ns') & (src.ref==ref) & (src.route!='loop')]
        if not len(a):a=src[(src.metric=='ns') & (src.ref==ref)]
        head(ax,title)
        ax.axvspan(-400,400,ymin=0,ymax=3/8,color='#eff6f6',lw=0,zorder=-4)
        for j in range(1,8):ax.axhline(j-.5,color='#e3e9eb',lw=.46,zorder=-1)
        ax.axvline(0,c='#435463',lw=.7)
        ax.set_yticks(y,apps if not i else ['']*8);ax.set_ylim(7.5,-.5);ax.grid(axis='x')
        span=max(.25,a.hi.max()-min(0,a.lo.min()))
        ax.set_xlim(min(0,a.lo.min())-.08*span,max(0,a.hi.max())+.08*span)
        ax.xaxis.set_major_locator(mpl.ticker.MaxNLocator(4))
        for v,(route,c,m) in enumerate(zip(['near','far'] if 'far' in set(a.route) else ['loop'],[B,O],['o','s'])):
            b=a[a.route==route].set_index('app').loc[apps]
            yy=y-.145+v*.29
            ax.hlines(yy,b.lo,b.hi,lw=1.25,color=c,zorder=3)
            ax.scatter(b.save,yy,marker=m,s=15,edgecolors=c,lw=.95,facecolors=[c if p<.05 else 'white' for p in b.holm],zorder=4)
    legend(fig,['Hangzhou','Beijing'],[B,O],['o','s'],1.012)
    fig.text(.54,.013,'Session time saved (%)',ha='center')
    fig.savefig(dst/'cutroutes.pdf');plt.close(fig)
def cost():
    q=pd.read_csv(D/'prefix.csv')
    fig,axs=plt.subplots(1,3,figsize=(7.15,2.75))
    fig.subplots_adjust(left=.086,right=.98,top=.742,bottom=.23,wspace=.14)
    for i,(app,ax) in enumerate(zip(['Retry','Specifier','Choice'],axs)):
        head(ax,'('+chr(97+i)+')  '+app)
        ax.set_xscale('log',base=2);ax.set_yscale('log',base=2);ax.set_ylim(.68,16)
        ax.set_yticks([1,2,4,8,16],['1','2','4','8','16'] if not i else ['']*5)
        ax.grid(axis='y')
        ax.axhline(1,lw=.85,dashes=(3,2),c=K);ax.set_xlim(.85,650)
        ax.set_xticks([1,4,16,64,512],['1','4','16','64','512']);ax.tick_params(axis='x',labelsize=7.8)
        for c,ref,m in zip([O,B,G],['Row','Hand','Ready'],['o','s','^']):
            t=q[(q.app==app)&(q.ref==ref)].sort_values('N')
            ax.fill_between(t.N.to_numpy(),1-t.hi.to_numpy()/100,1-t.lo.to_numpy()/100,color=c,alpha=.12,lw=0)
            ax.plot(t.N,1-t.save/100,c=c,marker=m,lw=1.15,ms=3.25,markeredgewidth=.6)
    axs[0].set_ylabel('SAF / control time')
    legend(fig,['LazyRow','Hand','Ready'],[O,B,G],['o','s','^'],1.018)
    fig.text(.53,.031,'Sessions since the first build',ha='center')
    fig.savefig(dst/'cutlife.pdf');plt.close(fig)
routes(pd.read_csv(D/'effects.csv'));cost()
