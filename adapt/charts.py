"""Two figures for the policy and binding experiments."""
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
import numpy as np,pandas as pd,sys
D=Path(__file__).resolve().parent
T=Path(sys.argv[1]);T.mkdir(exist_ok=True,parents=True)
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':8.3,'pdf.fonttype':42,'axes.edgecolor':'#50565a','axes.linewidth':.6,'xtick.major.width':.5,'ytick.major.width':.5,'axes.axisbelow':True,'grid.color':'#d8dee2','grid.linewidth':.48})
B,O,G='#1674a9','#c25615','#13816c'
def title(ax,txt):
    ax.add_patch(Rectangle((0,1),1,.1,edgecolor='#606469',facecolor='#f0f1f2',lw=.55,clip_on=False,transform=ax.transAxes))
    ax.text(.5,1.05,txt,transform=ax.transAxes,fontsize=8.5,ha='center',va='center',color='#152632')
def save(f,name):
    f.savefig(T/(name+'.pdf'),bbox_inches='tight',pad_inches=.04,metadata={'CreationDate':None,'ModDate':None})
    plt.close(f)
a=pd.read_csv(D/'summary/effects.csv')
f,axs=plt.subplots(1,2,figsize=(6.65,3.52))
f.subplots_adjust(top=.835,bottom=.136,left=.18,right=.98,wspace=.12)
order=['all','keep','warm','hot','edit','cap','reload','churn','small','dense','drift','reverse']
labels=['All ten','Intact','Intact, 2–32','Hot set','Edit','Capacity','Reload','Churn','Small','Dense','Drift','Reverse']
for i,(ax,app) in enumerate(zip(axs,['MultinomialNB','Cache'])):
    d=a[(a.app==app)&(a.study=='cohort')&(a.method=='Gate')]
    ax.set_ylim(len(order)-.4,-.6)
    ax.axvspan(-60,0,color='#f8f4ef',zorder=-2);ax.grid(axis='x')
    ax.axhspan(-.57,.49,color='#e5eef4');ax.axhline(.5,lw=.5,color='#74858e')
    ax.axvline(0,lw=.8,color='#323b42')
    for name,offset,c,mark in [('Closure',-.17,B,'o'),('Keys',.17,O,'s')]:
        y=np.arange(len(order))+offset
        z=d[d.ref==name].set_index('block').loc[order]
        ax.hlines(y,z.lo,z.hi,color=c,linewidth=1.1)
        ax.plot(z.saving,y,mark,color=c,ms=3.9,mec='white',mew=.35)
    ax.set_yticks(np.arange(len(order)),labels if i==0 else ['']*len(order));ax.tick_params(axis='y',length=0)
    z=d[d.block.isin(order)&d.ref.isin(['Closure','Keys'])]
    step=10 if i==0 else 5
    ax.set_xlim(np.floor(z.lo.min()/step)*step-1,np.ceil(z.hi.max()/step)*step+1)
    ax.xaxis.set_major_locator(mpl.ticker.MultipleLocator(step))
    ax.set_xlabel('Paired time saving (%)')
    title(ax,['(a)  River MultinomialNB','(b)  cachetools Cache'][i])
f.legend(handles=[Line2D([],[],marker=m,color=c,label=l,ms=4,lw=1) for m,c,l in [('o',B,'Gate vs. persistent field closure'),('s',O,'Gate vs. fixed keys')]],loc='upper center',ncol=2,frameon=False,bbox_to_anchor=(.55,1.006))
save(f,'gate')
s=pd.read_csv(D/'summary/costs.csv')
f,axs=plt.subplots(1,3,figsize=(6.65,2.17))
f.subplots_adjust(top=.74,bottom=.22,left=.098,right=.98,wspace=.12)
for j,(ax,app) in enumerate(zip(axs,['MultinomialNB','Cache','panel'])):
    g=s[(s.app==app)&(s.study==('cohort' if j<2 else 'methods'))]
    ix=np.arange(3)
    vals=[]
    for arm in (['Prior','Gate'] if j<2 else ['Source','Compact']):
        vals.append(g[g.arm==arm].set_index('kind').loc[['build','hit','edit']].bind_us.values)
    ax.set_xscale('log');ax.set_xlim(3,13000);ax.set_xticks([10,100,1000,10000],['10','100','1k','10k'])
    ax.set_yticks(ix,['Build','Hit','Edit'] if j==0 else ['']*3);ax.tick_params(axis='y',length=0)
    ax.set_ylim(2.48,-.55);ax.grid(axis='x')
    ax.hlines(ix,*vals,color='#9babb3',linewidth=2)
    for k,(v,m,c) in enumerate(zip(vals,['o','D'],[O,B])):
        ax.plot(v,ix,m,color=c,ms=4.4,mec='white',mew=.35)
        for x,y in zip(v,ix):
            ax.annotate(f'{x:.0f}' if x>=100 else f'{x:.1f}',(x,y),xytext=(0,4.5 if k==0 else -10),textcoords='offset points',ha='center',color=c,fontsize=7.5)
    ax.set_xlabel('Binding time (µs)')
    title(ax,['(a)  River','(b)  Cache','(c)  Eight setters'][j])
f.legend(handles=[Line2D([],[],marker=m,color=c,label=l,ms=4,lw=0) for m,c,l in [('o',O,'Source binding'),('D',B,'Reusable descriptor')]],loc='upper center',frameon=False,ncol=2,bbox_to_anchor=(.54,1.02))
save(f,'descriptor')
