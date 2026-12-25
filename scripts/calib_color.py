import numpy as np, cv2, json, os, sys
from scipy.interpolate import PchipInterpolator
from scipy.optimize import differential_evolution, minimize
from pathlib import Path
from paths import ROOT, INPUTS
REF=INPUTS/'color_ref'

def srgb_to_linear(x):
    x=np.clip(x,0,1)
    return np.where(x<=0.04045, x/12.92, ((x+0.055)/1.055)**2.4)
def linear_to_srgb(x):
    x=np.clip(x,0,1)
    return np.where(x<=0.0031308, x*12.92, 1.055*np.power(x,1/2.4)-0.055)
# sRGB D65 Lab
M_RGB2XYZ=np.array([[0.4124564,0.3575761,0.1804375],[0.2126729,0.7151522,0.0721750],[0.0193339,0.1191920,0.9503041]])
WHITE=np.array([0.95047,1.0,1.08883])
def linear_to_lab(lin):
    xyz=lin@M_RGB2XYZ.T/WHITE
    f=np.where(xyz>0.008856,np.cbrt(np.maximum(xyz,1e-9)),7.787*xyz+16/116)
    L=116*f[...,1]-16; a=500*(f[...,0]-f[...,1]); b=200*(f[...,1]-f[...,2])
    return np.stack([L,a,b],-1)

def _tone_curve(contrast,gamma,black,shoulder,shoulder_s):
    pts=[]
    for i in range(28):
        x=i/27.0
        y=black+(1-black)*x
        y=0.5+(y-0.5)*contrast
        if y>shoulder:
            k=shoulder; y=k+(y-k)*shoulder_s
        y=np.clip(y,0.0,1.0)**gamma
        y=np.clip(y,0.0,1.0)
        pts.append(y)
    pts[0]=0.0; pts[-1]=1.0
    return np.array(pts)
def tone_from_params(tp):
    return _tone_curve(tp[0],tp[1],tp[2],tp[3],tp[4])
def tone_params_initial():
    return np.array([1.04,1.03,0.015,0.82,0.88])

def pipeline_lin(src_lin,p):
    M=np.asarray(p[0:9]).reshape(3,3)/1024.0
    C=np.asarray(p[9:13]).reshape(2,2)/1024.0
    T=tone_from_params(p[13:22])
    rgb=np.clip(src_lin@M.T,0,1)
    Y=0.299*rgb[:,0]+0.587*rgb[:,1]+0.114*rgb[:,2]
    Cb=-0.168736*rgb[:,0]-0.331264*rgb[:,1]+0.5*rgb[:,2]
    Cr=0.5*rgb[:,0]-0.418688*rgb[:,1]-0.081312*rgb[:,2]
    y2=np.interp(Y,np.linspace(0,1,28),T)
    cb2=C[0,0]*Cb+C[0,1]*Cr
    cr2=C[1,0]*Cb+C[1,1]*Cr
    R=y2+1.402*cr2; G=y2-0.344136*cb2-0.714136*cr2; B=y2+1.772*cb2
    return linear_to_srgb(np.stack([R,G,B],-1))

def sim_lab(src_lin,p):
    return linear_to_lab(srgb_to_linear(pipeline_lin(src_lin,p)))

def sample_pixels_img(path,maxn=900,green_mask=True):
    im=cv2.imread(str(path)); im=cv2.cvtColor(im,cv2.COLOR_BGR2RGB).astype(np.float32)/255
    mask=np.ones(im.shape[:2],bool)
    if green_mask:
        r,g,b=im[...,0],im[...,1],im[...,2]
        # bright green overlay text in grid
        gm=(g>0.45)&(g>r*1.35)&(g>b*1.35)
        gm=cv2.dilate(gm.astype(np.uint8),np.ones((3,3),np.uint8))>0
        mask&=~gm
        mask&=~(im.min(2)>0.92)
    pix=im[mask]
    if len(pix)>maxn: pix=pix[np.random.default_rng(1).choice(len(pix),maxn,replace=False)]
    return srgb_to_linear(pix)

def cell_img(name):
    grid=cv2.cvtColor(cv2.imread(str(REF/'yellow_grid2.png')),cv2.COLOR_BGR2RGB).astype(np.float32)/255
    cells={'original':(1,4),'s67':(0,1),'s67b':(0,3),'cpm35':(0,4),'ccd':(0,6),'dclassic':(0,8),'classicu':(2,2),'grd':(2,6),'dfuns':(2,1),'fxn':(2,8),'grf':(2,7)}
    r,c=cells[name]; x0=round(c*1500/9); x1=round((c+1)*1500/9); y0=round(r*610/3); y1=round((r+1)*610/3)
    return grid[y0:y1,x0:x1]
def cell_pixels(name,maxn=900):
    im=cell_img(name); r,g,b=im[...,0],im[...,1],im[...,2]
    gm=(g>0.40)&(g>r*1.30)&(g>b*1.25)
    gm=cv2.dilate(gm.astype(np.uint8),np.ones((5,5),np.uint8))>0
    mask=(~gm)&(im.min(2)<0.90)&(im.max(2)-im.min(2)>0.015)
    # exclude frame pixels of instant tiles not relevant
    pix=im[mask]
    if len(pix)>maxn: pix=pix[np.random.default_rng(2).choice(len(pix),maxn,replace=False)]
    return srgb_to_linear(pix)

# sliced wasserstein distance in Lab with precomputed projection quantiles target
class DistLoss:
    def __init__(self,target_lab,nproj=16,nq=36,seed=0):
        rng=np.random.default_rng(seed)
        V=rng.normal(size=(3,nproj)); V/=np.linalg.norm(V,axis=0,keepdims=True)
        # emphasize L? raw std across axes already Lab scale similar 100 vs a/b100
        self.V=V; self.qs=np.linspace(0,1,nq)
        self.tq=np.quantile(target_lab@V,self.qs,axis=0) # nq,nproj
        self.mean=target_lab.mean(0); self.std=target_lab.std(0)
    def __call__(self,pred_lab):
        proj=pred_lab@self.V
        pq=np.quantile(proj,self.qs,axis=0)
        w=((pq-self.tq)**2).mean()
        m=((pred_lab.mean(0)-self.mean)**2).sum()
        return w + 0.15*m

def fit_look(datasets,init=None,seed=0,verbose=True):
    """datasets: list of (src_lin,target_lab,weight)"""
    losses=[(DistLoss(tl),src,w) for src,tl,w in datasets]
    def obj(p):
        if p[13]<0.5 or p[14]<0.5: return 1e6
        tot=0
        for dl,src,w in losses:
            try: lab=sim_lab(src,p)
            except Exception: return 1e6
            if not np.all(np.isfinite(lab)): return 1e6
            tot+=w*dl(lab)
        M=np.asarray(p[0:9]).reshape(3,3); rs=M.sum(1)
        pen=0.03*float(((rs-1024)**2).sum())
        return tot+pen
    if init is None:
        init=np.r_[[1024,0,0,0,1024,0,0,0,1024],[1295,-6,218,1565],tone_params_initial()]
    bounds=[(850,1300),( -600,250),(-300,300),( -350,250),(850,1300),(-350,250),(-300,300),(-600,300),(850,1300)] + [(650,1950),(-160,160),(-160,160),(650,1950)] + [(0.75,1.35),(0.75,1.35),(0.0,0.055),(0.68,0.96),(0.65,1.0)]
    lo=np.array([b[0] for b in bounds]); hi=np.array([b[1] for b in bounds]); init=np.clip(init,lo+1e-4,hi-1e-4)
    res=differential_evolution(obj,bounds,x0=init,seed=seed,maxiter=70,popsize=6,tol=0.005,polish=False,workers=1,updating='immediate')
    r2=minimize(obj,res.x,method='Powell',bounds=bounds,options={'maxiter':3,'xtol':0.002,'ftol':0.003})
    p=r2.x if r2.fun<res.fun else res.x
    if verbose: print('loss',obj(p))
    return p

def p_to_regs(p):
    M=np.round(np.clip(p[0:9],-2047,2047)).astype(int).tolist()
    C=np.round(np.clip(p[9:13],0,4095)).astype(int).tolist()
    T=np.round(tone_from_params(p[13:22])*16383).astype(int)
    # enforce monotonic endpoints within
    for i in range(1,28): T[i]=max(T[i],T[i-1])
    return dict(M=M,C=C,T=T.tolist(),p=[float(x) for x in p])

if __name__=='__main__':
    import itertools
    name=sys.argv[1]
    ds=[]
    # grid paired target
    gridmap={'s67':'s67','cpm35':'cpm35','ccd':'ccd','dclassic':'dclassic','classicu':'classicu','grd':'grd','dfuns':'dfuns','fxn':'fxn'}
    if name in gridmap:
        s=cell_pixels('original'); t=cell_pixels(gridmap[name]); ds.append((s,linear_to_lab(t),1.0))
    # smallworks pairs (source Original vs filter sample) - use full distribution only if same broad scene
    sw={'cpm35':'CPM35','dclassic':'D_Classic','fqsr':'FQS_R','grd':'GRD_R','s67':'S67','classicu':'Classic_U','fxn':'FXN_R','ccdr':'CCD_R'}
    if name in ('fqsr',):
        sp=sample_pixels_img(REF/'dazz/Original.jpg')
        tp=sample_pixels_img(REF/'dazz'/f'{sw[name]}.jpg')
        ds.append((sp,linear_to_lab(tp),0.5))
    p=fit_look(ds,seed=3)
    out=p_to_regs(p); print(json.dumps(out))
