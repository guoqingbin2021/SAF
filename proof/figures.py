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
def panel(ax,labels,limits,ticks,ttl,xlab):
    ax.set_xlim(*limits);ax.set_xticks(ticks);ax.set_ylim(len(labels)-.5,-.5)
    ax.set_yticks(range(len(labels)),labels)
    ax.tick_params(axis='y',length=0,pad=5);ax.tick_params(axis='x',length=2.6,pad=3)
    ax.grid(axis='x');ax.set_xlabel(xlab,labelpad=3)
    ax.axvline(0,color='#485056',lw=.7)
    title(ax,ttl)
    for i in range(len(labels)):
        if i%2:ax.axhspan(i-.5,i+.5,color='#f5f7f8',zorder=-3)
def dot(ax,i,d,c=B,m='o'):
    ax.plot([d.low,d.high],[i,i],lw=1.25,color=c)
    ax.plot(d.save,i,m,ms=5.3,mec='white',mew=.55,mfc=c)
s=D/'summary'
a=pd.read_csv(s/'binding.csv')
f,ax=plt.subplots(1,2,figsize=(6.65,2.15))
f.subplots_adjust(wspace=.09,left=.2,right=.985,bottom=.245,top=.88)
labels=['River','Cache']*3
names=[l+' / '+r for l in ('Python','Native','Scoped') for r in ('River','Cache')]
panel(ax[0],names,(-3,70),[0,15,30,45,60],'(a) Binding vs. Free','Time saved (%)')
panel(ax[1],['']*6,(-5.7,4.15),[-4,-2,0,2,4],'(b) Session vs. HandFree','Time saved (%)')
for i,k in enumerate(['Quick','Fast','Lease']):
    for j,task in enumerate(['MultinomialNB','Cache']):
        for l,ref in enumerate(['Free','HandFree']):
            d=a.query('arm==@k and scope==@task and ref==@ref and metric==@metric',local_dict={'metric':['bind','ns'][l]}).iloc[0]
            dot(ax[l],2*i+j,d,[B,O][j],['o','s'][j])
save(f,'scoped')
a=pd.read_csv(s/'routes.csv').query("family=='loop' and ref=='Closure'").set_index('scope')
order=['Retry','Specifier','Choice','River','MNIST','Dense','Graph']
f,ax=plt.subplots(1,2,figsize=(6.65,2.32))
f.subplots_adjust(wspace=.085,left=.21,right=.985,bottom=.235,top=.88)
labels=['urllib3','Packaging','Click','River','Image, sparse','Image, dense','Graph']
panel(ax[0],labels,(-5,78),[0,15,30,45,60,75],'(a) Application frames','Bytes saved (%)')
panel(ax[1],['']*7,(-8,37),[-5,0,5,10,15,20,25,30,35],'(b) Six batches','Time saved (%)')
for i,k in enumerate(order):
    d=a.loc[k]
    ax[0].barh(i,d.bytes,height=.51,color=G if d.bytes>0 else O)
    ax[0].text(max(0,d.bytes)+1,i,f'{d.bytes:.1f}',ha='left',va='center',fontsize=7.3,color=K)
    dot(ax[1],i,d,B if d.holm<.05 else O,'o' if d.holm<.05 else 'D')
save(f,'portable')
a=pd.read_csv(s/'versions.csv');m=a.query('wire==1').copy()
m['bytes']=100*(1-m.Repair_bytes/m.Full_bytes);m['time']=m.Repair_us/m.Full_us
f,ax=plt.subplots(1,2,figsize=(6.6,2.38),gridspec_kw={'width_ratios':[1,1.09]})
f.subplots_adjust(wspace=.29,left=.207,right=.98,bottom=.23,top=.88)
t=a.query('ok1Frozen==0');r=t.query('strict1==1')
v=[len(a),len(t),len(r),r.rev.nunique()]
panel(ax[0],['Valid before edit','Frozen fails','Fewer fields','Distinct commits'],(-.3,42),[0,10,20,30,40],'(a) Same analysis at both ends','Count')
for i,x in enumerate(v):
    ax[0].barh(i,x,.48,color=[B,O,G,V][i]);ax[0].text(x+.7,i,str(x),va='center')
b=ax[1];title(b,'(b) Matched socket runs')
b.set(xlabel='Bytes saved vs. Full (%)',ylabel='Time / Full',xlim=(-7,101),xticks=[0,25,50,75,100],yscale='log')
b.axhline(1,color=K,linewidth=.85,linestyle='--')
for z,c,t,h in [(1,B,'o','Still valid'),(0,O,'D','Frozen fails')]:
    d=m[m.ok1Frozen==z];b.scatter(d.bytes,d.time,marker=t,c=c,s=22,edgecolors='white',lw=.48,label=h,zorder=3)
b.set_ylim(.78,max(m.time)*2.2);b.set_yticks([1,2,5,10,20],['1','2','5','10','20']);b.minorticks_off();b.grid()
b.legend(frameon=False,ncol=2,loc='upper center',columnspacing=.7,handletextpad=.18,fontsize=7)
save(f,'frozen')


routes=pd.read_csv(s/'routes.csv')
if 'far' in set(routes.family):
    f,ax=plt.subplots(1,3,figsize=(6.67,2.72))
    f.subplots_adjust(wspace=.10,left=.18,right=.99,bottom=.20,top=.775)
    labels=['urllib3','Packaging','Click','River','Image, sparse','Image, dense','Graph']
    variants=[('Closure','Persistent fields',B,'o'),('HandFree','Hand-written',O,'D')]
    paths=['match','near','far']
    headers=['(a) Hangzhou, 2 vCPU','(b) Hangzhou, 8 vCPU','(c) Beijing, 8 vCPU']
    from types import SimpleNamespace
    xvals={}
    for route in paths:
        x=pd.read_csv(D/'route'/route/'sessions.csv')
        for k,m in x.groupby('app'):
            v=m.groupby(['seed','arm']).ns.median().unstack()
            for ref,label,c,marker in variants:
                g=np.sort((v[ref]-v.SAF)/1e6)
                xvals[route,k,ref]=SimpleNamespace(low=g[5],high=g[14],save=np.median(g))
    lo=min(v.low for v in xvals.values());hi=max(v.high for v in xvals.values())
    limits=np.floor(lo-.16),np.ceil(hi+.16)
    for j,(key,ttl) in enumerate(zip(paths,headers)):
        ticks=np.arange(limits[0]+1,limits[1],1.)
        panel(ax[j],labels if j==0 else ['']*7,limits,ticks,ttl,'Time saved (ms)')
        ax[j].tick_params(axis='x',labelsize=7.5)
        for i,app in enumerate(order):
            for n,(ref,label,c,m) in enumerate(variants):
                dot(ax[j],i+[-.16,.16][n],xvals[key,app,ref],c,m)
    legends(f,[Line2D([0],[0],marker=m,color=c,markersize=5,linewidth=1.15,label=label) for ref,label,c,m in variants],.57)
    save(f,'hostcheck')

