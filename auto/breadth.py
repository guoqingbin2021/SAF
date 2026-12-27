"""Rebuild all coverage denominators. Only matched passing test IDs enter replay."""
from pathlib import Path
import json,sys,collections,csv,pandas as pd,numpy as np
D=Path(__file__).resolve().parent
routes=['direct_keys','direct','closure_keys','closure','keys_keys']
identity=['file','method','line']
def load(path):return pd.read_csv(path,keep_default_na=False)
def survey(out):
    rows=[];methods=[];versions=[];defs=load(D.parent/'SAF/extended/v4/scope/definitions.csv')
    for name in ['census','outside']:
        for p in sorted((D/name).glob('*_methods.csv')):
            pkg=p.name.removesuffix('_methods.csv');f=p.parent
            observed=json.loads((f/(pkg+'_observed.json')).read_text());original=json.loads((f/(pkg+'_control.json')).read_text())['outcomes']
            agree=set(k for k,v in observed.items() if v=='passed' and original.get(k)=='passed')
            m=load(p);x=load(f/(pkg+'_events.csv'))
            x=x[x.item.isin(agree)].copy()
            tally=collections.Counter()
            tally.update(items=len(observed),baseline=len(original),common=len(agree),discrepant=sum(observed.get(k)!=original.get(k) for k in set(observed)|set(original)),reached=len(m),passed_calls=len(x),any_items=x.loc[x.partial==1,'item'].nunique(),captured=int((m.capture>0).sum()),wrong_attempts=int(m.wrong.sum()),trap_attempts=int(m.trapped.sum()))
            idx=defs[defs.project==pkg]
            keymap=set(zip(idx.path,idx.class_name+'.'+idx.method,idx.line))
            tally['definitions']=len(idx)
            for key,v in x.groupby(identity):
                row=dict(zip(identity,key))
                train=v[v.item.map(lambda t:int(t,16)%3==0)]
                test=v[(~v.item.isin(train.item))&(~v.pre.isin(train.pre))]
                valid=[]
                for a in routes:
                    u=train[a]
                    if (u=='correct').any() and u.isin(['skip','correct']).all():
                        valid.append((int((u=='correct').sum()),-routes.index(a),a))
                chosen=max(valid)[2] if valid else None
                match=int(key in keymap)
                good=bad=wrong=traps=mut=atomic=none=0
                if chosen:
                    verdict=test[chosen]
                    good=sum(verdict=='correct');wrong=sum(verdict=='wrong');traps=sum(verdict=='trap');bad=wrong+traps
                    mut=sum((verdict=='correct')&(test.changed==1));atomic=sum((verdict=='correct')&(test.atom==1));none=sum(verdict=='skip')
                partial=int(v.partial.max());write=int(v.write.max());strict=int(good>0 and bad==0)
                data=dict(full=1,partial=partial,mutable=write,mut_scalar=int(((v.write==1)&(v.atom==1)).any()),matched=match*partial,
                          calibrated=int(bool(chosen)),held=int(len(test)>0 and bool(chosen)),attempt=int(good+bad>0),strict=strict,
                          held_mut=int(mut>0 and strict),held_scalar=int(atomic>0 and strict),held_matched=int(strict and match),
                          correct=good,wrong=wrong,trap=traps,skip=none,wrong_method=int(wrong>0),trap_method=int(traps>0),
                          ten=int(any(v.partial==1) and any(v.before>0)))
                data.pop('ten')
                tally.update(data)
                methods.append(dict(suite=name,package=pkg,**row,overlap=match,calibration_calls=len(train),new_calls=len(test),chosen=chosen or '-',**data))
            rows.append(dict(suite=name,package=pkg,**tally))
    for tag,ds in [('survey',rows),('method_detail',methods)]:
        pd.DataFrame(ds).fillna(0).to_csv(out/(tag+'.csv'),index=False,lineterminator='\n')
    new=load(D/'fixed_slots.csv');ver=load(D/'version_slots.csv')
    for name in ['trial_fixed','fixed','version','held']:
        a=load(D/(name+'_slots.csv'));s=load(D/(name+'_requests.csv'))
        assert a.shape[0]==(22 if name=='held' else 44)
        for _,row in a.iterrows():
            x=s[(s.package==row.package)&(s.cls==row.cls)&(s.op==row.op)]
            ok=int(min(row.correct,row.smaller,row.stress)==20)
            if ok:assert len(x)==x.trace.nunique()==20 and (x.correct==1).all() and (x.stress==1).all() and (x.up<x.full).all()
            versions.append(dict(dataset=name,package=row.package,cls=row.cls,op=row.op,rule=row.rule,success=ok,attempts=row.attempts,
                                 saving=np.median((1-x.up/x.full)*100) if ok else 0))
    v=pd.DataFrame(versions)
    v.to_csv(out/'adapters.csv',index=False,float_format='%.12g',lineterminator='\n')
if __name__=='__main__':
    out=D/'summary';out.mkdir(exist_ok=True);survey(out)
    t=load(out/'survey.csv')
    print(t[['package','common','discrepant','reached','full','partial','mutable','matched','attempt','strict','held_mut','wrong','trap']].to_string(index=False))
    print(t.groupby('suite').sum(numeric_only=True).T)


