"""Vector figures from the matched primary and follow-up contrasts."""
import sys
from pathlib import Path
import pandas as pd,numpy as np
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
D=Path(__file__).resolve().parent;dst=Path(sys.argv[1]);dst.mkdir(exist_ok=True,parents=True)
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':8.4,'pdf.fonttype':42,'axes.edgecolor':'#50565a','axes.linewidth':.6,'axes.axisbelow':True,'grid.color':'#d8dee2','grid.linewidth':.5,'xtick.major.size':2,'ytick.major.size':2})
B,O,G,K='#1674a9','#c25615','#13816c','#152632'
q=pd.read_csv(D/'tests.csv');q=q[q.metric=='ns']
def title(ax,t):
    ax.add_patch(Rectangle((0,1),1,.13,edgecolor='#626972',facecolor='#eff2f4',lw=.55,clip_on=False,transform=ax.transAxes))
    ax.text(.5,1.065,t,transform=ax.transAxes,color=K,ha='center',va='center',fontsize=8.4)
def save(f,n):
    f.savefig(dst/(n+'.pdf'),bbox_inches='tight',pad_inches=.045,metadata={'CreationDate':None,'ModDate':None});plt.close(f)
def boundary():
    f,axs=plt.subplots(1,3,figsize=(6.45,2.32),sharey=True)
    f.subplots_adjust(left=.09,bottom=.19,top=.75,right=.99,wspace=.095)
    df=q[(q.route=='confirm/sweep')&(q.ref=='Ready')]
    for ax,(labels,values,name,base) in zip(axs,[([1,5,20,50,100],[1,5,20,50,100],'Active',5),([6,32,128,512],[6,32,128,512],'Steps',32),([1,10,50,100],[1024,10240,51200,102400],'KiB',1024)]):
        for arm,color,mark in [('Span',B,'o'),('Pick',O,'^')]:
            keys=['Reference' if v==base else name+str(v) for v in values]
            t=df[df.arm==arm].set_index('app').loc[keys]
            z=np.arange(len(keys))+(-.045 if arm=='Span' else .045)
            ax.vlines(z,t.lo,t.hi,lw=1,color=color)
            ax.plot(z,t.save,marker=mark,mec='white',mew=.45,ms=5.4,color=color,lw=1.1,label='Selected columns' if arm=='Span' else 'Indexed view')
        ax.set_xticks(np.arange(len(keys)),labels);ax.set_xlim(-.42,len(keys)-.58)
        ax.grid(axis='y');ax.axhline(0,color=K,lw=.55)
        title(ax,{'Active':'(a) Active rows (%)','Steps':'(b) Blocks','KiB':'(c) State (MiB)'}[name])
    axs[0].set_ylabel('Time saved (%)')
    axs[0].set_yticks(range(0,101,25));axs[0].set_ylim(min(-10,df.lo.min()-1),104)
    f.legend(*axs[0].get_legend_handles_labels(),frameon=False,ncol=2,loc='upper center',bbox_to_anchor=(.54,1.04))
    save(f,'boundarynew')
def host():
    names=['Retry','Specifier','Choice','River','MNIST','Dense','Graph','Sparse','Pressure','Long']
    f,axs=plt.subplots(1,3,figsize=(6.55,3.35),sharey=True)
    f.subplots_adjust(left=.145,bottom=.13,top=.798,right=.992,wspace=.115)
    for ax,(ref,label) in zip(axs,[('Separate','(a) No grouping'),('Ready','(b) Field mirror'),('Hand','(c) Hand-written')]):
        t=q[(q.ref==ref)&(q.arm=='Span')];ax.set_ylim(9.55,-.55)
        ax.set_yticks(range(10),names);ax.tick_params(axis='y',length=0);ax.grid(axis='x')
        ax.axvline(0,color=K,lw=.65);title(ax,label)
        for j in range(1,10,2):ax.axhspan(j-.5,j+.5,color='#f3f6f8',zorder=-3)
        ax.axhline(6.5,lw=.5,color='#89979d')
        for peer,c,s,offset,l in [('match',B,'o',-.23,'Hangzhou, 2 vCPUs'),('near',O,'^',0,'Hangzhou, 8 vCPUs'),('far',G,'s',.23,'Beijing, 8 vCPUs')]:
            r=t[t.route==(peer if ref=='Separate' else 'confirm/'+peer)].set_index('app').loc[names]
            z=np.arange(10)+offset
            ax.hlines(z,r.lo,r.hi,color=c,lw=1.)
            ax.plot(r.save,z,s,ms=4,mfc=c,mec='white',mew=.42,label=l)
        ax.locator_params(axis='x',nbins=4)
    f.legend(*axs[0].get_legend_handles_labels(),ncol=3,loc='upper center',frameon=False,bbox_to_anchor=(.54,1.025),columnspacing=1,handletextpad=.2)
    f.text(.56,.008,'Time saved relative to each control (%)',ha='center')
    save(f,'spanhost')
boundary()
if 'confirm/far' in set(q.route):host()

