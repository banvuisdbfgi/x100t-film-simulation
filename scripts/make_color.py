import json, sys, numpy as np
from paths import DATA
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import calib_color as cc

# v1.0.1: 10 user-selected custom looks, ordered exactly as requested.
# name, r,g,b gains, sat, contrast, gamma, lift, shoulder, shoulder_s
L=[
 ('CLASSIC Neg.', 1.04,0.98,1.02,1.24,1.34,1.1,0,0.9,0.94),
 ('富士NN', 1.44,1.3,1.12,1.24,1.24,1.02,0.004,0.9,0.97),
 ('理光正片', 1.02,0.99,1,1.42,1.3,1.16,0,0.86,0.82),
 ('理光负片', 1.12,1.13,1.14,0.84,1.26,1.04,0,0.88,0.97),
 ('Fujifilm 400H', 1.56,1.54,1.54,0.92,1.16,0.92,0.004,0.88,0.99),
 ('KODAK 5207', 1.42,1.42,1.44,1.18,1.24,1,0.004,0.9,0.98),
 ('KODAK Gold', 1.5,1.42,1.12,1.34,1.24,1,0.002,0.9,0.96),
 ('Kodak Ektar 100', 1.4,1.34,1.4,1.58,1.28,1,0.003,0.92,0.94),
 ('Kodak Portra 800', 1.52,1.44,1.28,1.16,1.18,0.98,0.002,0.88,0.98),
 ('HASSELBLAD', 1.46,1.42,1.42,1.34,1.24,0.94,0,0.9,0.98),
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
