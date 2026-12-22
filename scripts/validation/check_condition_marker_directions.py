#!/usr/bin/env python3
r"""
Exploratory / post-submission: do the 14 LUNAR markers move in the expected direction
when a self-reported healthy NHANES subgroup is compared with disease subgroups?
(Question from Steve Blattnig, 22 December 2026.)

The expected directions in EXPECT were fixed before the comparison was run. Shifts are in
healthy-group SD units (LUNAR log transform), adjusted for sex, age and cycle, unweighted,
with confidence intervals clustered by survey PSU. Not a clinical tool.

Usage:
    python scripts/validation/check_condition_marker_directions.py \
        --reference output/exploratory/nhanes_reference/nhanes_reference_linked.csv.gz \
        --out output/exploratory/nhanes_condition_check
"""
import argparse, json, sys
import numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import rankdata, norm
ap = argparse.ArgumentParser()
ap.add_argument('--reference', type=Path, required=True); ap.add_argument('--out', type=Path, required=True)
args = ap.parse_args(); out = args.out; out.mkdir(exist_ok=True, parents=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'NHANES'))
import nhanes_reference_builder as B, reference_population as R
M=R.DIRECT_14
EXPECT={'diabetes':{'GLUCOSE':1},
 'kidney_disease':{'CREATININE':1,'BUN':1,'POTASSIUM':1,'CARBON DIOXIDE':-1,'ALBUMIN':-1},
 'liver_condition':{'ALT':1,'AST':1,'ALKALINE PHOSPHATASE':1,'BILIRUBIN; TOTAL':1,'ALBUMIN':-1},
 'heart_failure':{'BUN':1,'CREATININE':1,'SODIUM':-1,'ALBUMIN':-1}}
COND=[c for c in B.HEALTH_CONDITIONS if c!='current_smoker']
ref=pd.read_csv(args.reference,low_memory=False)
info={'rows':len(ref)}
info['known_by_cycle']={c:ref[ref.AGE>=20].groupby('nhanes_cycle')[c].apply(lambda s:round(float((s!='unknown').mean()),3)).to_dict() for c in COND}
a=ref[(ref.AGE>=20)&~ref.PREGNANT.astype(bool)].copy()
asked=[cy for cy in a.nhanes_cycle.unique() if all(info['known_by_cycle'][c][cy]>.8 for c in COND)]
info['cycles_with_all_conditions']=asked
a=a[a.nhanes_cycle.isin(asked)].copy(); info['adults_20plus_nonpregnant_in_those_cycles']=len(a)
a['healthy']=(a[COND]=='no').all(axis=1)
T=R.transform(a,M)
hs=T[a.healthy]; mu,sd=hs.mean(),hs.std(ddof=1); Z=(T-mu)/sd
info['n_healthy']=int(a.healthy.sum())
def design(d):
    g=np.minimum(((d.AGE-20)//10).astype(int),6)
    key=d.SEX.astype(str)+'_'+g.astype(str)
    X=pd.concat([pd.get_dummies(key,drop_first=True),pd.get_dummies(d.nhanes_cycle,drop_first=True)],axis=1).astype(float)
    within=(d.AGE-20-10*g)/10
    X['agew']=within; X['c']=1.; return X
def fit(Y,X,cl):
    X=X.to_numpy(float); keep=X.std(0)>0; keep[-1]=True; keep[0]=True; X=X[:,keep]
    P=np.linalg.pinv(X.T@X); b=P@X.T@Y; e=Y-X@b
    codes,u=pd.factorize(cl); G=len(u); V=[]
    for k in range(Y.shape[1]):
        S=np.zeros((G,X.shape[1])); np.add.at(S,codes,X*e[:,[k]])
        V.append((P@(S.T@S)@P)[0,0]*G/(G-1))
    return b[0],np.sqrt(V)
rows=[]
for c in ['diabetes','kidney_disease','liver_condition','heart_failure','coronary_heart_disease','heart_attack','stroke','hypertension','cancer']:
    s=a.healthy|(a[c]=='yes')
    d=a[s]; y=(d[c]=='yes').astype(float)
    X=design(d); X.insert(0,'dis',y)
    b,se=fit(Z[s].to_numpy(),X,d.nhanes_cycle.astype(str)+'_'+d.SDMVSTRA.astype(str)+'_'+d.SDMVPSU.astype(str))
    for k,m in enumerate(M):
        e=EXPECT.get(c,{}).get(m,0)
        rows.append(dict(condition=c,n_condition=int(y.sum()),n_healthy=int((1-y).sum()),marker=m,expected=e,
          raw_diff_sd=Z.loc[s,m][y==1].mean()-Z.loc[s,m][y==0].mean(),adj_diff_sd=b[k],lo=b[k]-1.96*se[k],hi=b[k]+1.96*se[k],
          p=2*norm.sf(abs(b[k]/se[k])), median_condition=d.loc[y==1,m].median(),median_healthy=d.loc[y==0,m].median()))
r=pd.DataFrame(rows)
def verdict(x):
    if not x.expected: return ''
    if x.lo*x.expected>0 or x.hi*x.expected>0 and min(x.lo*x.expected,x.hi*x.expected)>0: return 'as expected'
    if max(x.lo*x.expected,x.hi*x.expected)<0: return 'opposite'
    return 'not resolved'
r['verdict']=r.apply(verdict,axis=1); 
sens=[]
for c in ['kidney_disease','liver_condition','heart_failure']:
    s=a.healthy|((a[c]=='yes')&(a.diabetes=='no')); d=a[s]; y=(d[c]=='yes').astype(float); X=design(d); X.insert(0,'dis',y)
    b,se=fit(Z[s].to_numpy(),X,d.nhanes_cycle.astype(str)+'_'+d.SDMVSTRA.astype(str)+'_'+d.SDMVPSU.astype(str))
    for k,m in enumerate(M): sens.append(dict(condition=c+' (no diabetes)',n_condition=int(y.sum()),marker=m,expected=EXPECT[c].get(m,0),adj_diff_sd=b[k],lo=b[k]-1.96*se[k],hi=b[k]+1.96*se[k]))
sens=pd.DataFrame(sens); sens.to_csv(out/'sensitivity_without_diabetes.csv',index=False); print(sens[(sens.expected!=0)|(sens.marker=='GLUCOSE')].round(3).to_string())
r.to_csv(out/'marker_shifts_by_condition.csv',index=False)
# distance: healthy split 50 fit / 25 P95 / 25 test
def auc(p,n):
    q=rankdata(np.r_[p,n]); return (q[:len(p)].sum()-len(p)*(len(p)+1)/2)/(len(p)*len(n))
H=T[a.healthy]; res={}
for seed in range(20):
    ix=np.random.default_rng(seed).permutation(len(H)); q=len(H)//4
    tr,ca,te=H.iloc[ix[:2*q]],H.iloc[ix[2*q:3*q]],H.iloc[ix[3*q:]]
    m0,s0=tr.mean(),tr.std(ddof=1); Pm=np.linalg.inv(np.corrcoef(((tr-m0)/s0).to_numpy().T))
    D=lambda x:np.sqrt(np.einsum('ij,jk,ik->i',z:=((x-m0)/s0).to_numpy(),Pm,z))
    p95=np.percentile(D(ca),95); dt=D(te)
    res.setdefault(('healthy (held out)',''),[]).append((np.mean(dt>p95)*100,np.nan,np.nan))
    # age-matched healthy test set is approximated by age-sex-stratified AUC below
    tm=a.loc[te.index]; st=lambda f:f.SEX.astype(str)+(f.AGE//10).astype(int).astype(str)
    for c,key in [('diabetes','GLUCOSE'),('kidney_disease','CREATININE'),('liver_condition','ALT'),('heart_failure','BUN')]:
        dd=a[a[c]=='yes']; Dc=D(T.loc[dd.index])
        num=np.zeros(2);den=0
        sd_,sh=st(dd),st(tm)
        for g in sd_.unique():
            i=(sd_==g).to_numpy(); k=(sh==g).to_numpy()
            if k.sum()<5: continue
            w=i.sum(); num+=w*np.array([auc(Dc[i],dt[k]),auc(T.loc[dd.index,key].to_numpy()[i],T.loc[te.index,key].to_numpy()[k])]);den+=w
        res.setdefault((c,key),[]).append((np.mean(Dc>p95)*100,*(num/den)))
ds=pd.DataFrame([dict(group=k[0],key_marker=k[1],pct_above_healthy_P95=np.mean([v[0] for v in V]),auc_distance_age_sex_strat=np.mean([v[1] for v in V]),auc_key_marker_age_sex_strat=np.mean([v[2] for v in V])) for k,V in res.items()])
ds.to_csv(out/'distance_vs_single_marker.csv',index=False)
json.dump(info,open(out/'run_info.json','w'),indent=1)
print(json.dumps(info,indent=0)); pd.set_option('display.width',220); print(r[r.expected!=0].drop(columns=['p']).round(3).to_string()); print(ds.round(3).to_string())
print(r.pivot(index='marker',columns='condition',values='adj_diff_sd').round(2).to_string())
