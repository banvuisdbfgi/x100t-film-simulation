import struct

# ---- GVFF helpers ----
def split_subpaths(seg_bytes, pairs):
    subs=[]; cur=None; ci=0
    for s in seg_bytes:
        if s==2:
            if cur is not None: subs.append(cur)
            cur=[(2,[pairs[ci]])]; ci+=1
        elif s==4:
            cur.append((4,[pairs[ci]])); ci+=1
        elif s==12:
            cur.append((12,list(pairs[ci:ci+3]))); ci+=3
        elif s==0:
            continue
        else:
            raise ValueError(s)
    if cur is not None: subs.append(cur)
    return subs

def flatten_sub(sub):
    pts=[]
    for s,d in sub:
        if s==2: pts.append(d[0])
        elif s==4: pts.append(d[0])
        else: pts.extend(d)
    return pts

def sub_bbox(sub):
    pts=flatten_sub(sub)
    xs=[x for x,y in pts]; ys=[y for x,y in pts]
    return min(xs),max(xs),min(ys),max(ys)

def parse_gvff_blob(data):
    assert data[:4]==b'GVFF'
    np=struct.unpack_from('<I',data,0x14)[0]
    # find first path record: header word 0x29a at +0x14
    S=None
    for off in range(0,0x200,4):
        if struct.unpack_from('<I',data,off)[0]==0x29a:
            S=off-0x14; break
    assert S is not None
    paths=[]
    for i in range(np):
        sc,cb=struct.unpack_from('<II',data,S+0x2c)
        seg=list(data[S+0x34:S+0x34+sc])
        cs=((S+0x34+sc)//4+1)*4
        vals=struct.unpack_from(f'<{cb//4}f',data,cs)
        pairs=list(zip(vals[0::2],vals[1::2]))
        paths.append({'S':S,'header':bytes(data[S:S+0x34]),'seg':seg,'pairs':pairs,'subs':split_subpaths(seg,pairs),'end':cs+cb})
        S=cs+cb
    return {'np':np,'paths':paths,'size':S}

def encode_subpath(points):
    # points: [(x,y),...] closed polygon; use move + lines, last point can repeat first? use 4 lines incl close
    assert len(points)>=3
    # emit close point explicitly like stock (5 cmds for rect)
    pts=list(points)
    if pts[0]!=pts[-1]: pts.append(pts[0])
    return [(2,[pts[0]])]+[(4,[p]) for p in pts[1:]]

def encode_path2(header, subpaths):
    segs=[]; pairs=[]
    for sub in subpaths:
        for cmd,pts in sub:
            segs.append(cmd); pairs.extend(pts)
    seg=bytes(segs); cb=len(pairs)*8
    h=bytearray(header)
    struct.pack_into('<II',h,0x2c,len(seg),cb)
    S=0x100
    pre=bytes(h)+seg
    cs=((S+len(pre)-len(h))//4+1)*4  # relative to path start same as abs because S%4=0
    # simplify: path starts at 0x100; header 0x34; seg starts 0x134
    segend=0x100+0x34+len(seg)
    cs=(segend//4+1)*4
    pad=cs-segend
    assert pad>=1 and pad<=4
    out=bytearray(bytes(h)+seg+b'\x00'*pad)
    for x,y in pairs: out += struct.pack('<ff',x,y)
    return bytes(out)

# ---- Letter shapes in normalized u(0..1), v(0..1 top->bottom) ----
def rect(u0,v0,u1,v1):
    return [(u0,v0),(u1,v0),(u1,v1),(u0,v1)]

def letter_E():
    t=0.26
    return [rect(0,0,t,1), rect(t,0,1,t), rect(t,0.37,0.94,0.37+t), rect(t,1-t,1,1)]

def letter_C():
    t=0.26
    return [rect(0,0,t,1), rect(t,0,1,t), rect(t,1-t,1,1)]

def letter_G():
    t=0.26
    return [rect(0,0,t,1), rect(t,0,1,t), rect(t,1-t,1,1),
            rect(1-t,0.50,1,1-t), rect(0.50,0.44,1-t,0.44+t)]

def letter_I():
    return [rect(0.37,0,0.63,1)]

def letter_N():
    t=0.24
    # left vertical, right vertical, diagonal strip wholly inside gap
    left=rect(0,0,t,1); right=rect(1-t,0,1,1)
    # diagonal from top-left to bottom-right, width t*0.85 horizontally
    dw=t*0.85
    diag=[(t,0),(t+dw,0),(1-t,1),(1-t-dw,1)]
    return [left,right,diag]

def letter_R():
    t=0.26
    shapes=[rect(0,0,t,1), rect(t,0,1-t,t), rect(1-t,0,1,0.52),
            rect(t,0.46,1-t,0.72)]
    leg=[(0.44,0.72),(0.70,0.72),(0.97,1.0),(0.71,1.0)]
    shapes.append(leg)
    return shapes

def letter_B():
    t=0.26
    return [rect(0,0,t,1), rect(1-t,0,1,1), rect(t,0,1-t,t),
            rect(t,0.37,1-t,0.63), rect(t,1-t,1-t,1)]

def letter_A():
    # two slanted legs + crossbar, no overlap
    tw=0.24
    left=[(0.0,1.0),(0.39,0.0),(0.50,0.0),(0.22,1.0)]
    right=[(1.0,1.0),(0.61,0.0),(0.50,0.0),(0.78,1.0)]
    # inner gap at v=0.60: left inner = 0.22+0.28*(1-0.60)=0.332, right 0.668
    # trapezoid crossbar exactly bridging the inner edges of both legs (v .58 -> .82)
    vt,vb=0.58,0.82
    xl_t=0.39-0.17*vt; xr_t=1-xl_t
    xl_b=0.39-0.17*vb; xr_b=1-xl_b
    cross=[(xl_t,vt),(xr_t,vt),(xr_b,vb),(xl_b,vb)]
    return [left,right,cross]

def letter_Y():
    tw=0.24
    # left/right upper arms meet lower stem
    left=[(0.0,0.0),(0.0,tw),(0.46,0.56),(0.54,0.56)]
    # mirrored properly: top-left arm to center bottom
    left=[(0.0,0.0),(tw,0.0),(0.56,0.54),(0.44,0.54)]
    right=[(1.0,0.0),(1.0-tw,0.0),(0.44,0.54),(0.56,0.54)]
    stem=rect(0.38,0.54,0.62,1.0)
    return [left,right,stem]

def letter_K():
    t=0.26
    stem=rect(0,0,t,1)
    upper=[(t,0.44),(0.56,0.0),(0.96,0.0),(t,0.50)]
    lower=[(t,0.50),(0.96,1.0),(0.56,1.0),(t,0.56)]
    return [stem,upper,lower]

def letter_P():
    t=0.26
    return [rect(0,0,t,1), rect(t,0,1-t,t), rect(1-t,t,1,0.46), rect(t,0.46,1-t,0.46+t)]

def letter_F():
    t=0.26
    return [rect(0,0,t,1), rect(t,0,1,t), rect(t,0.37,0.92,0.37+t)]

def letter_H():
    t=0.20
    return [rect(0,0,t,1), rect(1-t,0,1,1), rect(t,0.41,1-t,0.59)]

def letter_W():
    t=0.20
    a=[(0.0,0.0),(0.26,0.0),(0.5,0.62),(0.42,0.0),(0.58,0.0),(0.5,0.62),(0.74,0.0),(1.0,0.0),(0.78,1.0),(0.56,1.0),(0.5,0.55),(0.44,1.0),(0.22,1.0)]
    return [a]

LETTERS={'E':letter_E,'R':letter_R,'A':letter_A,'B':letter_B,'N':letter_N,'C':letter_C,'G':letter_G,'Y':letter_Y,'I':letter_I,'K':letter_K,'P':letter_P,'F':letter_F,'H':letter_H,'W':letter_W}

def transform(shapes, x0,x1,ytop,ybot):
    out=[]
    for poly in shapes:
        pts=[(x0+u*(x1-x0), ytop+v*(ybot-ytop)) for u,v in poly]
        out.append(encode_subpath(pts))
    return out

# ---- extract template from stock flat ----
def make_icon_blob(template_flat, template_ptr, target_header, glyph_fn, layout, canister=None, path2_header=None):
    # parse template PROVIA blob
    t=parse_gvff_blob(template_flat[template_ptr:template_ptr+0x800])
    p2=t['paths'][1]
    if path2_header is not None:
        p2={'header':path2_header}
    # find canister subpath: bbox ~2..34,-32..-4 and >20 cmds
    if canister is None:
        can=None
        for sub in p2.get('subs',[]):
            bb=sub_bbox(sub)
            if 1.5<=bb[0]<=2.5 and 33.5<=bb[1]<=34.5 and -32.5<=bb[2]<=-31.5 and -4.5<=bb[3]<=-3.5:
                can=sub; break
        assert can is not None
    else:
        can=canister
    subs=[]
    # canister first or last doesn't matter; push canister
    subs.append(can)
    # perforation squares
    def sq(x,y): # 2x2 square top-left? stock x..x+2, y..y+2 with y -12..-10 => y lower? use y0 to y0+2
        pts=[(x,y),(x+2,y),(x+2,y+2),(x,y+2)]
        return encode_subpath(pts)
    for x in (22.0,26.0,30.0):
        subs.append(sq(x,-12.0))  # y -12..-10 top row
    if layout=='single':
        for x in (22.0,26.0):
            subs.append(sq(x,-28.0)) # y -28..-26 bottom row
    # glyph(s)
    if layout=='single':
        subs.extend(transform(LETTERS[glyph_fn](), 5.5, 19.5, -10.5, -27.5))
    elif layout=='double':
        left,right=glyph_fn
        subs.extend(transform(LETTERS[left](), 6.0,18.0,-10.0,-28.0))
        subs.extend(transform(LETTERS[right](), 23.0,33.8,-18.0,-31.5))
    # header for path2 from template PROVIA path2
    blob=bytearray(target_header)  # 0..0xff target header + path1
    blob += encode_path2(p2['header'], subs)
    return bytes(blob)

if __name__=='__main__':
    pass
