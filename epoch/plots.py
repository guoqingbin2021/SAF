"""Rebuild the result figures from study records. No source image is embedded."""
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch,Rectangle
from matplotlib.lines import Line2D
from matplotlib.colors import LinearSegmentedColormap,TwoSlopeNorm
from matplotlib.ticker import ScalarFormatter,FixedLocator
from pathlib import Path
import numpy as np,pandas as pd,sys
E=Path(__file__).resolve().parents[1];S=E/'epoch/summary'
T=Path(sys.argv[1]);T.mkdir(exist_ok=True,parents=True)
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':8.4,'axes.labelsize':8.5,'legend.fontsize':8.0,
    'pdf.fonttype':42,'ps.fonttype':42,'axes.linewidth':.6,'axes.edgecolor':'#50565a','axes.labelcolor':'#161e26',
    'xtick.color':'#28353e','ytick.color':'#28353e','xtick.major.width':.6,'ytick.major.width':.6,
    'xtick.major.size':2.6,'ytick.major.size':2.6,'hatch.linewidth':.5,'axes.axisbelow':True,
    'lines.linewidth':1.35,'legend.frameon':False,'grid.color':'#d8dee2','grid.linewidth':.42})
blue,orange,green,purple,ink='#1674a9','#c25615','#13816c','#7756a3','#152632'
cols=[blue,orange,green,purple,ink]
fills=['#b2d7eb','#f6c79b','#a8daca','#d0c2e4']
def title(ax,txt):
    ax.add_patch(Rectangle((0,1),1,.112,edgecolor='#606469',facecolor='#f0f1f2',lw=.55,clip_on=False,transform=ax.transAxes))
    ax.text(.5,1.055,txt,transform=ax.transAxes,fontsize=8.5,ha='center',va='center',color=ink)
def legend(fig,handles,n=3):
    fig.legend(handles=handles,ncol=n,loc='upper center',bbox_to_anchor=(.5,1.01),columnspacing=1.45,handlelength=2.1,handletextpad=.53)
def save(f,name):
    f.savefig(T/(name+'.pdf'),bbox_inches='tight',pad_inches=.035,metadata={'CreationDate':None,'ModDate':None})
    plt.close(f)
def layout(n,h,rat=None,top=.80,left=.07,bot=.18,gap=.30):
    f,ax=plt.subplots(1,n,figsize=(6.65,h),gridspec_kw=dict(width_ratios=rat))
    f.subplots_adjust(top=top,bottom=bot,left=left,right=.984,wspace=gap)
    return f,ax


d=pd.read_csv(S/'effects.csv')
def chart(filename,labels,panels,mode,xlim,ticks,refs,legend_names):
    f,aa=layout(2,2.52,top=.764,left=.12,bot=.194,gap=.10)
    for j,(ax,(work,head)) in enumerate(zip(aa,panels)):
        title(ax,head)
        ax.grid(axis='x')
        ax.axvline(0,lw=.85,color=ink,ls=(0,(3,2)),zorder=1)
        ax.set(xlim=xlim,xticks=ticks,ylim=(-.5,2.5),yticks=(2,1,0),yticklabels=labels if not j else ['']*3)
        ax.set_xlabel('Elapsed time saved (%)',labelpad=2.5)
        for i,v in enumerate(mode):
            fam,st=v
            for ref,dy,c,m in zip(refs,[.145,-.145],[blue,orange],['o','s']):
                sub=d[(d.family==fam)&(d.stage==st)&(d.work==work)&(d.ref==ref)]
                assert len(sub)==1
                z=sub.iloc[0];x=z.saving;y=2-i+dy
                ax.errorbar(x,y,xerr=[[x-z.lo],[z.hi-x]],color=c,marker=m,markersize=4.3,capsize=2.7,elinewidth=1.3,markeredgewidth=.85)
                left=z.hi>xlim[1]-.21*(xlim[1]-xlim[0])
                ax.annotate(f'{x:+.1f}'.replace('-','−'),(z.lo if left else z.hi,y),xytext=(-5 if left else 5,0),textcoords='offset points',va='center',ha='right' if left else 'left',fontsize=7.7,color=c,bbox=dict(facecolor='white',edgecolor='none',pad=.45))
    legend(f,[Line2D([],[],color=c,marker=m,markersize=4.2,label=n) for c,m,n in zip([blue,orange],['o','s'],legend_names)],2)
    save(f,filename)
chart('bindings',['Source','Stream','Packed'],[('Image','(a) Image repair'),('Maps','(b) Mapping updates')],[(k,'total') for k in ['Source','Stream','Packed']],(-47,34),[-40,-20,0,20,30],['Prior','Hand'],['vs. previous automatic plan','vs. supplied plan'])
chart('upstream',['First','Next three','All four'],[('MultinomialNB','(a) River MultinomialNB'),('Cache','(b) cachetools Cache')],[('Bound',s) for s in ['cold','hot','total']],(-178,97),[-150,-100,-50,0,50],['Closure','Hand'],['vs. supplied field closure','vs. supplied key plan'])


