"""Plots from measured data. No bitmap dependencies."""
from pathlib import Path
import sys
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Patch
from matplotlib.lines import Line2D
import numpy as np,pandas as pd
D=Path(__file__).resolve().parent;T=Path(sys.argv[1]);T.mkdir(exist_ok=True,parents=True)
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':8.3,'pdf.fonttype':42,'axes.edgecolor':'#50565a','axes.linewidth':.6,'xtick.major.width':.5,'ytick.major.width':.5,'axes.axisbelow':True,'grid.color':'#d8dee2','grid.linewidth':.48})
B,O,G,V,K='#1674a9','#c25615','#13816c','#7756a3','#152632'
def title(ax,txt):
    ax.add_patch(Rectangle((0,1),1,.115,edgecolor='#606469',facecolor='#f0f1f2',lw=.55,clip_on=False,transform=ax.transAxes))
    ax.text(.5,1.057,txt,transform=ax.transAxes,fontsize=8.5,ha='center',va='center',color=K)
def save(f,name):
    f.savefig(T/(name+'.pdf'),bbox_inches='tight',pad_inches=.045,metadata={'CreationDate':None,'ModDate':None})
    plt.close(f)
def legends(f,handles,x=.54):
    f.legend(handles=handles,loc='upper center',frameon=False,ncol=len(handles),columnspacing=1.25,handletextpad=.52,bbox_to_anchor=(x,1.02))

f,axes=plt.subplots(1,2,figsize=(6.65,3.28),sharey=True)
f.subplots_adjust(top=.81,bottom=.15,left=.17,right=.986,wspace=.12)
names=['Closure','Keys','Free','FreeReply','HandFree','Budget','Best']
for j,(ax,app) in enumerate(zip(axes,['MultinomialNB','Cache'])):
    ax.axvspan(-100,0,color='#faf5f2');ax.axvline(0,color=K,lw=.75)
    ax.axhspan(1.5,3.5,color='#e5f1f6',alpha=.76)
    ax.set_xlim((-6,11) if j==0 else (-6,5))
    ax.set_xticks([-5,0,5,10] if not j else [-4,-2,0,2,4])
    ax.grid(axis='x');ax.set_ylim(6.55,-.6)
    ax.set_yticks(range(7),['Closure','Keys','Free','Free + reply','Hand + free','Budget','Hindsight'])
    if j:ax.tick_params(axis='y',length=0)
    for prefix,ct,dy,m in [('main_',B,-.16,'o'),('test_',O,.16,'s')]:
        d=pd.read_csv(D/'summary'/(prefix+'effects.csv'))
        g=d[(d.subset=='all')&(d.arm=='Scout')&(d.app==app)].set_index('ref').loc[names]
        ax.errorbar(g.saving,np.arange(7)+dy,xerr=[g.saving-g.lo,g.hi-g.saving],color=ct,fmt=m,ms=3.7,lw=1,capsize=2,mec='white',mew=.52)
    title(ax,['(a)  River','(b)  cachetools'][j]);ax.set_xlabel('Time saved vs. control (%)')
legends(f,[Line2D([],[],lw=1,marker=m,ms=4,color=c,label=n) for n,c,m in [('Scout',B,'o'),('Meter',O,'s')]])
save(f,'free')
d=pd.read_csv(D/'summary/native_summary.csv')
f,ax=plt.subplots(1,2,figsize=(6.65,2.66),gridspec_kw={'width_ratios':[1.0,1.1]})
f.subplots_adjust(top=.79,bottom=.19,left=.135,right=.99,wspace=.47)
a=ax[0]
for j,(label,good,full) in enumerate([('Old',int((d.Old==20).sum()),0),('Direct',int((d.Generated==20).sum()),0),('Linked',len(d)-d.full.sum(),d.full.sum())]):
    left=0
    for v,c in zip([good,full,len(d)-good-full],[B,G,O]):
        if v:a.barh(j,v,color=c,height=.6,left=left);a.text(left+v*.5,j,str(v),color='white',va='center',ha='center',weight='bold')
        left+=v
a.set_yticks(range(3),['Old','Direct','Linked']);a.set_ylim(2.6,-.62);a.set_xticks([0,12,24,36]);a.set_xlim(0,36);a.set_xlabel('Method transitions')
title(a,'(a)  Successor calls')
a=ax[1]
for j,x in enumerate(['Linked','Repair','Unchanged']):
    z=d[x+'_us']/1000
    a.scatter(z,j+np.linspace(-.18,.18,len(z)),s=8,color=B if j!=1 else G,alpha=.56,edgecolors='none')
    a.scatter(z.median(),j,marker='D',color=K,edgecolors='white',linewidths=.55,s=23,zorder=3)
a.set_xscale('log');a.set_yticks(range(3),['Fresh','Repair','Same']);a.set_ylim(2.6,-.62);a.set_xlabel('Analysis time (ms)');a.grid(axis='x')
title(a,'(b)  Source checks')
legends(f,[Patch(color=c,label=n) for c,n in [(B,'Projected match'),(G,'Full state'),(O,'Exception')]])
save(f,'native')

