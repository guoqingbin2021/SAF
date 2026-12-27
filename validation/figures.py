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
E=Path(__file__).resolve().parents[1];S=E/'validation/summary'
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
def lib():
    d=pd.read_csv(S/'membership.csv')
    groups=d.groupby(['package','plan']).size().unstack(fill_value=0)
    groups.loc['nltk']=0
    order=groups.sum(axis=1).sort_values(ascending=True).index
    f,ax=layout(2,3.38,[1,1],top=.84,left=.135,bot=.14,gap=.15)
    y=np.arange(12)
    for a,t,col in zip(ax,['(a) Methods','(b) Snapshots'],['counts','states']):
        title(a,t);a.grid(axis='x');bottom=np.zeros(len(y))
        for i,k in enumerate(['direct','closure','key']):
            v=(d[d.plan==k].groupby('package').size() if col=='counts' else d[d.plan==k].groupby('package').states.sum()).reindex(order,fill_value=0).to_numpy()
            a.barh(y,v,left=bottom,height=.67,color=fills[i],edgecolor=cols[i],lw=.7,hatch=['','////','xx'][i]);bottom+=v
        a.set_xlim(0,max(bottom)*1.20)
        for yy,v in enumerate(bottom):a.text(v+max(bottom)*.024,yy,str(int(v)),va='center',fontsize=7.5)
        a.set_yticks(y,labels=[{'sklearn':'scikit-learn','skimage':'scikit-image'}.get(t,t) for t in order] if a==ax[0] else [])
        a.set_ylim(-.67,len(y)-.35)
        a.set_xlabel('Passing methods' if a==ax[0] else 'Recorded inputs')
    legend(f,[Patch(fc=fills[i],ec=cols[i],hatch=['','////','xx'][i],label=k) for i,k in enumerate(['Direct fields','Field closure','Key filtering'])])
    save(f,'library')
def paired():
    d=pd.read_csv(E/'confirm/analysis/pairs.csv')
    d=d[d['case']=='Joint']
    f,ax=layout(2,2.52,[1,1.20],top=.86,left=.139,bot=.20,gap=.56)
    for a,tag,sets in zip(ax,['(a) Protocol changes','(b) Other controls'],[[('Repeat','Repeat'),('FullCache','Scan'),('NoCache','No reuse'),('Eager','Eager')],[('Hand','Hand'),('Logged','Edit log'),('WholeStats','All counters')]]):
        title(a,tag);a.axvline(0,lw=.9,ls='--',color=ink);a.grid(axis='x')
        for j,(key,label) in enumerate(sets):
            v=d[d.control==key];x=100*(1-v.x_ms/v.y_ms).to_numpy()
            a.scatter(x,j+np.random.default_rng(j).uniform(-.135,.135,len(x)),s=9,c=blue,alpha=.5,lw=.15,ec=ink)
            a.plot(np.sort(x)[[5,14]],[j,j],lw=1.55,c=ink)
            a.plot(np.median(x),j,'D',ms=5,markeredgecolor=ink,markeredgewidth=.5,color='#ffc34b')
        a.set_yticks(range(len(sets)),[t[1] for t in sets]);a.set_ylim(len(sets)-.55,-.45)
        a.set_xlabel('Time saved by SAF (%)');a.margins(x=.09)
    save(f,'classifier')
def changes():
    table=pd.read_csv(E/'validation/versions.csv')
    labels=['FastAPI · add write','FastAPI · drop write','Pillow · membership','pluggy · mapping','Werkzeug · index','Werkzeug · helper','Werkzeug · refusal','datasets · epoch','Poetry · property','scikit-learn · callback']
    f,axes=layout(2,3.17,[1.16,1],top=.856,left=.259,bot=.16,gap=.30)
    ax,b=axes
    title(ax,'(a) Stale declarations')
    ax.grid(axis='x');start=np.zeros(10);handles=[]
    for i,(key,name) in enumerate([('ok','Matched'),('guard','Guarded'),('trap','Exception'),('wrong','Wrong state')]):
        n=table[(table.arm=='Stale')&(table.outcome==key)].groupby('case').size().reindex(range(10),fill_value=0)
        ax.barh(np.arange(10),n,left=start,fc=fills[i],ec=cols[i],hatch=['','///','xx','...'][i],height=.68,lw=.6)
        handles.append(Patch(fc=fills[i],ec=cols[i],hatch=['','///','xx','...'][i],label=name));start+=n
    legend(f,handles,4)
    ax.set_yticks(np.arange(10),labels,fontsize=7.7);ax.set_xlim(0,20);ax.set_ylim(9.64,-.64);ax.set_xlabel('Inputs per change')
    t=pd.read_csv(E/'delta/summary/projects.csv');t=t[t.part=='held'].copy()
    t['front']=100*(1-t.SAF/t.Dependency);t['after']=100*(1-t.SAF_ns/t.Dependency_ns)
    t=t.sort_values('front');y=np.arange(len(t))
    title(b,'(b) Repair time saved')
    b.grid(axis='x')
    b.hlines(y,t.front,t.after,color='#94a4ac',lw=1)
    b.scatter(t.front,y,s=18,c=blue,label='With parsing',zorder=3);b.scatter(t.after,y,s=18,c=orange,marker='^',label='Pass only',zorder=3)
    b.set_ylim(-.5,14.4);b.set_yticks([0,5,11],['1','6','12']);b.set_xlabel('Time saved (%)');b.set_ylabel('Project rank');b.legend(loc='upper left',handlelength=.9,borderpad=0,fontsize=7.4)
    save(f,'changes')
def intervals(y):
    z=np.sort(y,axis=0)
    return np.median(z,axis=0),z[5],z[14]
def sweep():
    d=pd.read_csv(S/'image_med.csv')
    f,axes=layout(3,2.53,top=.78,bot=.205,left=.077,gap=.29)
    handles=[]
    order=['SAF','Hand','Full','Now']
    for j,(ax,(value,factor,label)) in enumerate(zip(axes,[('bytes',1e6,'(a) Traffic (MB)'),('ns',1e6,'(b) Session time (ms)'),('plan',1e6,'(c) Planning (ms)')])):
        title(ax,label);ax.grid()
        for i,tag in enumerate(order):
            part=d[d.arm==tag].groupby(['seed','rows'])[value].mean().unstack()/factor
            y,lo,hi=intervals(part.to_numpy())
            x=part.columns
            ax.fill_between(x,lo,hi,color=cols[i],alpha=.13,lw=0)
            ln,=ax.plot(x,y,linestyle=['-','--','-.',':'][i],marker=['o','s','^','D'][i],ms=4,markerfacecolor='white' if i in (1,2) else cols[i],markeredgewidth=.9,c=cols[i],label=['SAF','Supplied rows','Full cache','Immediate rows'][i])
            if not j:handles.append(ln)
        ax.set_xticks([2,4,8,12,16]);ax.set_xlabel('Active rows');ax.set_ylim(bottom=0)
    legend(f,handles,4);save(f,'active')
def heat():
    d=pd.read_csv(S/'image_med.csv')
    f,axes=layout(2,2.25,top=.88,bot=.25,left=.094,gap=.22)
    cmap=LinearSegmentedColormap.from_list('effect',['#933e17','#f6bf8d','#f9faf9','#95cbda','#12638a'])
    matrices=[]
    for col in ['bytes','ns']:
        p=d.groupby(['seed','rows','period','arm'])[col].sum().unstack()
        v=(100*(1-p.SAF/p.Now)).groupby(['period','rows']).median().unstack()
        matrices.append(v)
    m=max(abs(z.values).max() for z in matrices)
    for ax,t,v in zip(axes,['(a) Bytes saved (%)','(b) Time saved (%)'],matrices):
        title(ax,t);ax.set_xlim(-.5,4.5);ax.set_ylim(2.5,-.5)
        for j,i in np.ndindex(v.shape):
            z=v.values[j,i];ax.add_patch(Rectangle((i-.5,j-.5),1,1,fc=cmap(.5+.5*z/m),ec='white',lw=.65,zorder=0));txt=f'{z:.1f}' if abs(z)>=.05 else '0.0'
            ax.text(i,j,txt,ha='center',va='center',fontsize=8.3,color='white' if abs(z)>m*.73 else ink)
        ax.set_xticks(range(5),v.columns);ax.set_yticks(range(3),v.index);ax.set_xlabel('Active rows')
        ax.set_xticks(np.arange(.5,4.6,1),minor=True);ax.set_yticks([.5,1.5],minor=True);ax.grid(which='minor',color='white',lw=1.3)
        ax.tick_params(which='minor',length=0)
    axes[0].set_ylabel('Preview interval')
    save(f,'boundary')
def routes():
    v=pd.read_csv(E/'cloud/results/seed.csv')
    f,axes=layout(3,2.68,top=.80,bot=.20,left=.092,gap=.48)
    for ax,t,key,am in zip(axes,['(a) Repeated keys','(b) Mixed keys','(c) Images'],['repeat','mixed','images'],[['Auto','Same','Old','All','Local'],['Switch','ManualSwitch','Old','Auto','Local'],['SAF','Hand','Now','Full','Local']]):
        title(ax,t);ax.set_xscale('log');ax.set_xlim(.45,4300);ax.set_xticks([1,10,100,1000],['1','10','100','1k']);ax.grid(axis='x')
        ax.set_yticks(range(5),['SAF','Hand','Worker','All' if key=='repeat' else 'Always','Local'] if key!='images' else ['SAF','Hand','Eager','Full','Local'],fontsize=7.6)
        ax.set_ylim(4.55,-.55)
        for i,arm in enumerate(am):
            for j,site in enumerate(['near','far']):
                x=v[(v.regime==key)&(v.arm==arm)&(v.site==site)].ns.values/1e6
                y=i-.12+j*.24
                ax.hlines(y,x.min(),x.max(),lw=1.4,color=cols[j])
                ax.plot(np.median(x),y,['o','s'][j],ms=4.1,mec=cols[j],mfc=['white',cols[j]][j],mew=1.1)
        ax.set_xlabel('Time (ms, log scale)')
    legend(f,[Line2D([],[],marker=m,ms=4.3,label=t,color=c,mfc=fc) for m,c,fc,t in [('o',blue,'white','Hangzhou, private'),('s',orange,orange,'Hangzhou to Beijing, public')]],2)
    save(f,'routes')
def maps():
    d=pd.read_csv(S/'map_med.csv')
    f,ax=layout(2,2.65,top=.79,bot=.20,left=.097,gap=.23)
    for j,(a,t,metric) in enumerate(zip(ax,['(a) Traffic (kB)','(b) Time (ms)'],['bytes','ns'])):
        title(a,t);a.grid(axis='y');x=np.arange(5)
        for i,tag in enumerate(['Switch','ManualSwitch','Old','Auto']):
            y,lo,hi=intervals(d[d.arm==tag].groupby(['seed','reuse'])[metric].mean().unstack().values/(1000 if not j else 1e6))
            a.bar(x+(i-1.5)*.20,y,.194,yerr=[y-lo,hi-y],fc=fills[i],ec=cols[i],hatch=['','////','xx','...'][i],lw=.62,error_kw={'elinewidth':.65,'capsize':1.2,'capthick':.6,'ecolor':ink})
        a.set_xticks(x,[0,25,50,75,100]);a.set_xlabel('Keys retained across blocks (%)')
    legend(f,[Patch(fc=fills[i],ec=cols[i],hatch=['','////','xx','...'][i],label=t) for i,t in enumerate(['Switch','Matched switch','Worker only','Always combine'])],4)
    save(f,'reuse')
for fn in (lib,paired,changes,sweep,heat,routes,maps):fn()

