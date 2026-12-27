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
E=Path(__file__).resolve().parents[1];S=E/'guard/summary'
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


def resident():
    f,axes=plt.subplots(2,2,figsize=(6.6,3.76),sharex=True)
    f.subplots_adjust(top=.84,bottom=.12,left=.10,right=.99,wspace=.18,hspace=.16)
    handles=[]
    for j,name in enumerate(['MultinomialNB','Cache']):
        title(axes[0,j],['(a) River MultinomialNB','(b) cachetools Cache'][j])
        for row,metric in enumerate(['saving','pct_B']):
            a=axes[row,j];a.grid(axis='y')
            a.axhline(0,color=ink,lw=.72)
            a.set_xlim(-.22,5.22)
            if j==0:a.set_ylabel(['Time saved (%)','Bytes saved (%)'][row])
            if row:a.set(xticks=range(6),xticklabels=['1','2','4','8','16','32'],xlabel='Cumulative sessions',ylim=(-3,103),yticks=[0,25,50,75,100])
            elif not j:a.set(ylim=(-10,60),yticks=[0,15,30,45,60])
            else:a.set(ylim=(-110,12),yticks=[-100,-75,-50,-25,0])
            for key,n,c,m,ls in [('policykeep','Keep mirror',blue,'o','-'),('policycap','Retain 256 keys',green,'^','--'),('policyreload','Reopen every 8',orange,'s',':')]:
                z=d[(d.study=='resident')&(d.app==name)&(d.ref=='Closure')&(d.condition==key)&(d.prefix!=31)]
                assert len(z)==6
                hh,=a.plot(range(6),z[metric],label=n,color=c,marker=m,ls=ls,ms=4.1,mfc='white',mew=1.07)
                if j==row==0:handles.append(hh)
    legend(f,handles);save(f,'resident')
def field():
    order=['DomainWithDefaultDict','TrackTableEntry','MutableSortedMap','SchemaBase','KernTable_format_0','LocaleDataDict','Tag','TrackData','LocaleDataDict','KernTable_format_0']
    labs=['Twisted · domains','fontTools · track entry','Numba · sorted map','Altair · schema','fontTools · kerning','Babel · locale','Beautiful Soup · tag','fontTools · track data','Babel · English labels','fontTools · font file']
    f,aa=layout(2,3.46,[.8,1.35],top=.84,left=.223,bot=.14,gap=.08)
    title(aa[0],'(a) Traffic');title(aa[1],'(b) Elapsed time')
    for j,a in enumerate(aa):
        a.set(ylim=(-.65,9.62),yticks=range(10),yticklabels=labs[::-1] if not j else ['']*10,xlabel=['Bytes saved (%)','Time saved (%)'][j])
        a.grid(axis='x');a.axhspan(-.65,1.48,facecolor='#e8edf0',zorder=-4)
        a.axhline(1.5,lw=.56,color=ink,ls=':')
        if not j:a.set(xticks=[0,20,40,60],xlim=(0,77))
        else:a.set(xticks=[-15,-10,-5,0,5,10],xlim=(-19.5,13));a.axvline(0,color=ink,lw=.8)
        for k,app in enumerate(order):
            t='native' if k>=8 else 'independent'
            for lab,dy,c,m in [('Closure',.172,blue,'o'),('Hand',-.172,orange,'s')]:
                z=d[(d.study==t)&(d.app==app)&(d.ref==lab)&(d.prefix==8)].iloc[0]
                if not j:
                    if lab=='Hand':continue
                    a.barh(9-k,z.pct_B,height=.52,color=fills[0],edgecolor=blue,lw=.6)
                    a.text(z.pct_B+1.2,9-k,f'{z.pct_B:.1f}',fontsize=7.3,va='center',color=ink)
                else:
                    a.errorbar(z.saving,9-k+dy,xerr=[[z.saving-z.lo],[z.hi-z.saving]],fmt=m,color=c,ms=3.7,elinewidth=1,capsize=2)
    legend(f,[Line2D([],[],marker=m,color=c,label=l,ms=4) for l,m,c in [('vs. field closure','o',blue),('vs. supplied keys','s',orange)]],2)
    save(f,'independent')
resident();field()

