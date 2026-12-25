import json, sys, numpy as np
from paths import DATA
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import calib_color as cc

# v1.0.0: 10 user-selected custom looks, ordered exactly as requested.
# name, r,g,b gains, sat, contrast, gamma, lift, shoulder, shoulder_s
L=[
 ('CLASSIC Neg.',   .93,1.02,1.02, 0.82, 1.26,1.12, .004, .86,.88),
 ('富士NN',        1.08,1.00,.89, 1.06, 1.16,1.08, .006, .82,.90),
 ('理光正片',      1.06,1.02,.98, 1.30, 1.24,1.06, .000, .86,.84),
 ('理光负片',       .92,1.06,.99, 0.88, 1.04,1.00, .006, .80,.94),
 ('Fujifilm 400H',  .96,1.03,1.10,0.90, 0.90,1.05, .006, .78,.98),
 ('KODAK 5207',    1.01,1.02,.99, 1.06, 1.16,1.02, .002, .86,.84),
 ('KODAK Gold',    1.12,1.03,.84, 1.26, 1.12,0.98, .002, .86,.86),
 ('Kodak Ektar 100',1.03,1.02,1.06,1.38,1.25,1.04, .000, .90,.82),
 ('Kodak Portra 800',1.08,1.01,.93,1.00,0.98,1.00, .008, .78,.94),
 ('HASSELBLAD',    1.00,1.00,1.00,1.02, 1.00,1.00, .000, .84,.96),
]
out=[]
for name,r,g,b,sat,contrast,gamma,lift,shoulder,ss in L:
    M=[[round(r*1024),0,0],[0,round(g*1024),0],[0,0,round(b*1024)]]
    c=round(sat*1024); C=[c,0,0,c]
    T=np.round(cc._tone_curve(contrast,gamma,lift,shoulder,ss)*16383).astype(int).tolist()
    T[0]=0; T[-1]=16383
    for i in range(1,28): T[i]=max(T[i],T[i-1])
    for v in [x for row in M for x in row]+C: assert -4096<=v<=4095,(name,v)
    out.append(dict(name=name,M=M,C=C,T=T,p=[r,g,b,sat,contrast,gamma,lift,shoulder,ss]))
DATA.mkdir(parents=True, exist_ok=True)
json.dump(out,open(DATA/'color.json','w'),ensure_ascii=False,indent=1)
print('wrote',len(out))
for x in out:
    rs=[sum(r) for r in x['M']]; print(f"{x['name']:18s} rowsum {rs} C {x['C'][0]:4d} T4 {x['T'][4]:5d} T13 {x['T'][13]:5d} T22 {x['T'][22]:5d}")
