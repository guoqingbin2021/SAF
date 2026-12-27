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
p=pd.read_csv(D/'summary/effects.csv')
order=['all','large','ordered','warm','loss','cap','medium','four']
labels=['All 15','Large, intact','File order','Warm only','Lost mirror','Capacity','48 messages','4 messages']
f,axs=plt.subplots(1,2,figsize=(6.65,2.98))
f.subplots_adjust(top=.81,bottom=.165,left=.19,right=.98,wspace=.11)
for i,(ax,n) in enumerate(zip(axs,['MultinomialNB','Cache'])):
    ax.set_ylim(7.52,-.57)
    ax.axvspan(-60,0,color='#fbf5f2',zorder=-2)
    ax.axhspan(-.57,.5,color='#e7f0f6',zorder=-1)
    ax.grid(axis='x');ax.axvline(0,lw=.8,color=K)
    q=p[(p.family=='policy')&(p.panel==n)&(p.method=='Budget')&p.subset.isin(order)]
    for name,offset,c,m in [('Closure',-.17,B,'o'),('Keys',.17,O,'s')]:
        z=q[q.ref==name].set_index('subset').loc[order]
        y=np.arange(len(order))+offset
        ax.hlines(y,z.lo,z.hi,color=c,lw=1.12)
        ax.plot(z.saving,y,m,color=c,ms=4.2,mew=.35,mec='white')
    q=q[q.ref.isin(['Closure','Keys'])]
    step=10 if not i else 5
    ax.set_xlim(np.floor(q.lo.min()/step)*step-1,np.ceil(q.hi.max()/step)*step+1)
    ax.set_yticks(np.arange(len(labels)),labels if not i else ['']*len(labels));ax.tick_params(axis='y',length=0)
    ax.xaxis.set_major_locator(mpl.ticker.MultipleLocator(step))
    ax.set_xlabel('Paired time saving (%)')
    title(ax,['(a)  River MultinomialNB','(b)  cachetools Cache'][i])
legends(f,[Line2D([],[],marker=m,color=c,label=l,ms=4,lw=1) for m,c,l in [('o',B,'Online vs. field closure'),('s',O,'Online vs. fixed keys')]])
save(f,'budget')
f,ax=plt.subplots(1,2,figsize=(6.65,2.58));f.subplots_adjust(top=.788,left=.083,right=.98,bottom=.185,wspace=.17)
for i,n in enumerate(['MultinomialNB','Cache']):
    g=pd.read_csv(D/('main_'+n+'.csv'));a=ax[i]
    for scene,c,style in [('pulse',B,'-'),('drift',O,'--'),('reverse',G,'-.')]:
        z=g[(g.arm=='Budget')&(g.scene==scene)].groupby('batch').wide.mean()*100
        a.plot(z.index,z.values,lw=1.55,color=c,ls=style)
    a.grid(axis='y');a.set_xlim(1,32);a.set_ylim(-4,104);a.set_xticks([1,4,8,12,16,20,24,28,32])
    if i==0:a.set_ylabel('Full replies (%)')
    a.set_xlabel('Batch in receiver');title(a,['(a)  River','(b)  Cache'][i])
legends(f,[Line2D([],[],color=c,ls=s,label=l) for l,c,s in [('Alternating',B,'-'),('Concentrated first',O,'--'),('Dispersed first',G,'-.')]])
save(f,'pulse')
u=pd.read_csv(D/'summary/updates.csv')
f,ax=plt.subplots(1,2,figsize=(6.65,2.62),gridspec_kw={'width_ratios':[1.05,1]});f.subplots_adjust(left=.08,right=.99,bottom=.2,top=.78,wspace=.43)
a=ax[0]
ix=np.arange(24)
for k,c in [('exception',O),('different',V),('match',G)]:
    z=u[k].to_numpy();a.bar(ix[z>0],z[z>0],color=c,width=.82)
a.set_xticks([0,3,7,11,15,19,23],[1,4,8,12,16,20,24]);a.set_xlim(-.8,23.8);a.set_ylim(0,24);a.set_yticks([0,5,10,15,20]);a.set_ylabel('Inputs');a.set_xlabel('Revision pair in archive order')
for x in ix[u.indirect==1]:a.scatter(x,22,marker='v',s=12,color=K)
title(a,'(a)  Reusing the old rule')
a=ax[1]
for i,n in enumerate(('Fresh','Incremental','NoChange')):
    z=u[n].to_numpy()/1000;offset=np.linspace(-.13,.13,len(z))
    a.scatter(z,np.full(len(z),i)+offset,c=B if i!=1 else G,s=9,alpha=.58,lw=0)
    a.scatter(np.median(z),i,marker='D',s=25,color=K,edgecolors='white',linewidths=.45,zorder=4)
a.set_xscale('log');a.set_yticks([0,1,2],['Full','Repair','Unchanged']);a.set_ylim(2.53,-.5);a.set_xlabel('Analysis time (µs)');a.grid(axis='x')
title(a,'(b)  Cost per revision')
legends(f,[Patch(color=O,label='Exception'),Patch(color=V,label='Silent difference'),Patch(color=G,label='Match'),Line2D([],[],lw=0,marker='v',color=K,label='Unchanged caller',ms=4)],.53)
save(f,'revisions')

