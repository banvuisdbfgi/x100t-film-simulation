# v1.0.1: stock 11 film simulations in original positions + 10 user-selected custom looks
# Baseline: v41 full image (inputs/base_full.bin), SHA-256 checked below.
#      (1 CLASSIC Neg., 2 富士NN, 3 理光正片, 4 理光负片, 5 Fujifilm 400H,
#       6 KODAK 5207, 7 KODAK Gold, 8 Kodak Ektar 100, 9 Kodak Portra 800, 10 HASSELBLAD)
#      Color pipeline for raw14..23 only; stock raw0..13 untouched.
import struct, os, json, hashlib, shutil, sys
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM, KS_MODE_LITTLE_ENDIAN
from paths import INPUTS, BUILD, DATA
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import x100t_make_icons as mi
src=INPUTS/'base_full.bin'
stock=open(INPUTS/'x100t_1.11.flat.bin','rb').read()
base=bytearray(open(src,'rb').read())
assert len(base)==32768000 and hashlib.sha256(base).hexdigest()=='16b9bc5aabedb0b9e5014df1b44fb4c881fc6a442d6ce8023015bc0c8f8c0167'
KS=Ks(KS_ARCH_ARM,KS_MODE_ARM|KS_MODE_LITTLE_ENDIAN)
def asmb(s,a=0):
    e,_=KS.asm(s,a); return bytes(e)
def w32(a,v): struct.pack_into('<I',base,a,v&0xffffffff)
def r32(a): return struct.unpack_from('<I',base,a)[0]
def put(a,d):
    assert all(x==0 for x in base[a:a+len(d)]), ('not zero at',hex(a),len(d))
    base[a:a+len(d)]=d

N=10
FIRST_RAW=14
LAST_RAW=FIRST_RAW+N-1   # 23
COL=json.load(open(DATA/'color.json'))
assert len(COL)==N
NEW_NAMES=['CLASSIC Neg.','富士NN','理光正片','理光负片','Fujifilm 400H',
           'KODAK 5207','KODAK Gold','Kodak Ektar 100','Kodak Portra 800','HASSELBLAD']
NEW_DESCS=['冷调暗部，经典负片','琥珀暖调，浓郁怀旧','浓郁正片，高反差','青绿负片，柔和低饱和',
           '清透冷调，柔和浅蓝','日光电影，爽脆反差','金色暖调，浓郁日常','鲜艳细腻，明快色彩',
           '暖调人像，柔和颗粒','自然中性，均衡色彩']
assert [x['name'] for x in COL]==NEW_NAMES

# ---------------------------------------------------------------------------
# 1) Restore stock tone-curve table; raw5 stock family dispatch.
# ---------------------------------------------------------------------------
TBL=0xb654e8
base[TBL:TBL+42*0x48]=stock[TBL:TBL+42*0x48]
assert r32(0x10a3ce8)==0x10a3d3c
base[0x10a3ce8:0x10a3cec]=stock[0x10a3ce8:0x10a3cec]
assert struct.unpack_from('<I',base,0x10a3ce8)[0]==0x10a3d4c

# ---------------------------------------------------------------------------
# 2) Family table: raw14..23 -> 10 family codes; default thunk bounds 10.
# ---------------------------------------------------------------------------
FAMILY=0x513400
FAMS=[8,6,8,8,5,6,7,4,5,6]
assert len(FAMS)==N
base[FAMILY:FAMILY+32]=b'\0'*32
base[FAMILY:FAMILY+N]=bytes(FAMS)
thunk=f'''
 sub r2, r1, #0xd
 cmp r2, #{N}
 mov r3, #0
 bhs back
 movw r3, #0x3400
 movt r3, #0x51
 ldrb r3, [r3, r2]
back:
 b #0x10a3d50
'''
base[0x510000:0x510020]=b'\0'*0x20
t=asmb(thunk,0x510000); assert len(t)<=0x20,len(t); base[0x510000:0x510000+len(t)]=t

# ---------------------------------------------------------------------------
# 3) Tone curves: 10 custom curves at 0x550000; TH3 copies selected curve to scratch 41.
# ---------------------------------------------------------------------------
CURVES=0x550000
base[CURVES:CURVES+0x500]=b'\0'*0x500
for i,x in enumerate(COL):
    c=x['T']; assert len(c)==28 and all(0<=v<=16383 for v in c)
    assert all(c[j]<=c[j+1] for j in range(27)) and c[0]==0 and c[-1]==16383
    base[CURVES+i*56:CURVES+(i+1)*56]=struct.pack('<28H',*c)
SCRATCH=TBL+41*0x48+0xe
assert SCRATCH==0xb6607e
th3=f'''
 push {{r4, r5, fp}}
 movw r4, #0xb010
 movt r4, #0x177
 ldrb r4, [r4]
 cmp r4, #{FIRST_RAW}
 blo back
 cmp r4, #{LAST_RAW}
 bhi back
 sub r4, r4, #{FIRST_RAW}
 mov r5, #56
 mul r4, r4, r5
 movw r5, #{CURVES&0xffff}
 movt r5, #{CURVES>>16}
 add r4, r5, r4
 movw r5, #{SCRATCH&0xffff}
 movt r5, #{SCRATCH>>16}
 mov r3, #0
copy_loop:
 ldr r12, [r4, r3]
 str r12, [r5, r3]
 add r3, r3, #4
 cmp r3, #56
 blo copy_loop
 mov r0, #41
back:
 b #0x93b38c
'''
assert all(x==0 for x in base[0x510338:0x510500])
base[0x510300:0x510500]=b'\0'*0x200
t=asmb(th3,0x510300); assert len(t)<=0x1a0,len(t); base[0x510300:0x510300+len(t)]=t

# ---------------------------------------------------------------------------
# 4) Color matrix/chroma table 10*32B at 0x513600; readback-verify color stub raw14..23.
# ---------------------------------------------------------------------------
TABLE=0x513600
base[TABLE:TABLE+0x200]=b'\0'*0x200
def s13(v): return v & 0x1fff
for i,x in enumerate(COL):
    m=[v for row in x['M'] for v in row]; c=x['C']; e=b''
    for r in range(3): e+=struct.pack('<4H',s13(m[r*3]),s13(m[r*3+1]),s13(m[r*3+2]),0)
    e+=struct.pack('<4H',s13(c[0]),s13(c[1]),s13(c[3]),s13(c[2]))
    assert len(e)==32
    base[TABLE+i*32:TABLE+(i+1)*32]=e
stub=f'''
 movw r2, #0x51cb
 movt r2, #0xc2
 ldrb r2, [r2]
 cmp r2, #{FIRST_RAW}
 blo done
 cmp r2, #{LAST_RAW}
 bhi done
 sub r2, r2, #{FIRST_RAW}
 movw r3, #0x3600
 movt r3, #0x51
 add r3, r3, r2, lsl #5
 movw r1, #0x27b4
 movt r1, #0x153
 ldr r0, [r3, #0]
 ldr r12, [r1, #0]
 cmp r0, r12
 bne write
 ldr r0, [r3, #4]
 ldr r12, [r1, #4]
 cmp r0, r12
 bne write
 ldr r0, [r3, #8]
 ldr r12, [r1, #8]
 cmp r0, r12
 bne write
 ldr r0, [r3, #0xc]
 ldr r12, [r1, #0xc]
 cmp r0, r12
 bne write
 ldr r0, [r3, #0x10]
 ldr r12, [r1, #0x10]
 cmp r0, r12
 bne write
 ldr r0, [r3, #0x14]
 ldr r12, [r1, #0x14]
 cmp r0, r12
 bne write
 ldr r0, [r3, #0x18]
 ldr r12, [r1, #0x60]
 cmp r0, r12
 bne write
 ldr r0, [r3, #0x1c]
 ldr r12, [r1, #0x64]
 cmp r0, r12
 bne write
 bx lr
write:
 ldr r0, [r3, #0]
 str r0, [r1, #0]
 ldr r0, [r3, #4]
 str r0, [r1, #4]
 ldr r0, [r3, #8]
 str r0, [r1, #8]
 ldr r0, [r3, #0xc]
 str r0, [r1, #0xc]
 ldr r0, [r3, #0x10]
 str r0, [r1, #0x10]
 ldr r0, [r3, #0x14]
 str r0, [r1, #0x14]
 ldr r0, [r3, #0x18]
 str r0, [r1, #0x60]
 ldr r0, [r3, #0x1c]
 str r0, [r1, #0x64]
done:
 bx lr
'''
assert all(x==0 for x in base[0x510690:0x510800])
base[0x510600:0x510800]=b'\0'*0x200
t=asmb(stub,0x510600); assert len(t)<=0x180,len(t); base[0x510600:0x510600+len(t)]=t

# ---------------------------------------------------------------------------
# 4b) Film-choice validity tables for raw14..23 (stock 14 rows + 10 custom).
#     Without these tables the firmware only accepts raw<=21, so the last two
#     new films (raw22 Kodak Portra 800, raw23 HASSELBLAD) cannot be selected.
# ---------------------------------------------------------------------------
END=0x7ffffffe
def su32(a): return struct.unpack_from('<I',stock,a)[0]
def srows(ptr,n,stride): return [list(struct.unpack_from(f'<{stride}I',stock,ptr+i*4*stride)) for i in range(n)]
VALID_BASE=0x512000
VALID_LIMIT=0x513400   # FAMILY table starts here
# The v41 baseline has its old raw14..21 tables here; clear them and rebuild.
base[VALID_BASE:VALID_LIMIT]=b'\0'*(VALID_LIMIT-VALID_BASE)
vc_addr=VALID_BASE
def vplace(ws):
    global vc_addr
    d=struct.pack(f'<{len(ws)}I',*ws)
    assert all(x==0 for x in base[vc_addr:vc_addr+len(d)]),hex(vc_addr)
    base[vc_addr:vc_addr+len(d)]=d
    a=vc_addr; vc_addr=(vc_addr+len(d)+7)&~7; return a
CUSTOM_VALS=list(range(FIRST_RAW,FIRST_RAW+N))
# 4b.1 main conversion slot (14 rows x 4 words)
stock_conv=srows(su32(0xb58bcc),14,4)
assert [r[0] for r in stock_conv]==list(range(14))
rows=[w for r in stock_conv for w in r]
for v in CUSTOM_VALS: rows += [v,v-3,v,END]
new_conv=vplace(rows+[0xffff]*4); w32(0xb58bcc,new_conv)
# 4b.2 three bracket conversion slots
for slot in (0xb58bd4,0xb58bd8,0xb58bdc):
    stock_b=srows(su32(slot),14,4)
    assert [r[0] for r in stock_b]==list(range(14))
    rows=[w for r in stock_b for w in r]
    for v in CUSTOM_VALS: rows += [v,END,v,END]
    w32(slot,vplace(rows+[0xffff]*4))
# 4b.3 four availability tables (9 words per row; same flags as raw13 row)
for entry in (0xab7684,0xab7a5c,0xab7a68,0xab7a74):
    ptr=su32(entry); rows=[]
    for i in range(14):
        row=list(struct.unpack_from('<9I',stock,ptr+i*36)); rows.append(row)
        if row[0]==END: break
    assert rows[-1][0]==END and [r[0] for r in rows[:-1]].count(13)==1,hex(entry)
    flags=next(r[1:] for r in rows if r[0]==13)
    body=rows[:-1]+[[v]+flags for v in CUSTOM_VALS]+rows[-1:]
    w32(entry,vplace([x for r in body for x in r]))
# 4b.4 compatibility keys/rules and column count 12 -> 12+N
keys=list(struct.unpack_from('<12I',stock,0xa750d4)); rules=list(struct.unpack_from('<12I',stock,0xa752a8))
assert keys[:2]==[0,0x24] and keys[-1]==13
new_keys=vplace(keys+CUSTOM_VALS)
new_rules=vplace(rules+[rules[-1]]*N)
assert r32(0x8a1e00) in (0xe3a0300c,0xe3a03014)
w32(0x8a1e00,0xe3a03000|(12+N))
def with_imm(word,val): return (word & 0xfff0f000)|((val&0xf000)<<4)|(val&0xfff)
assert (r32(0x8a1e1c)&0x0ff0f000)==0x03002000 and (r32(0x8a1e24)&0x0ff0f000)==0x03003000
for site,val in ((0x8a1e1c,new_keys),(0x8a1e20,new_keys>>16),(0x8a1e24,new_rules),(0x8a1e28,new_rules>>16)):
    w32(site,with_imm(r32(site),val))
# 4b.5 validity sentinel in the three film checks: 22 -> 14+N (24)
assert r32(0x1088268)==0xe3560016
w32(0x1088268,0xe3560000|(14+N))
for site in (0x1087100,0x1088488):
    assert r32(site)==0xe3a01016
    w32(site,0xe3a01000|(14+N))
assert vc_addr<=VALID_LIMIT,hex(vc_addr)
print('validity tables',hex(VALID_BASE),'..',hex(vc_addr),'conv',hex(new_conv),'compat',hex(new_keys),hex(new_rules))

# ---------------------------------------------------------------------------
# 5) Icons: stock 11 main + 10 live badges restored; 10 new 36x36 high keys 0xc05..0xc0e,
#    and 10 matching Q 80x48 big icons in keys 0xbf2..0xbfb.
# ---------------------------------------------------------------------------
ITAB=0x2c0910
HITAB=0x52a000
STOCK_KEYS=[0x3e0,0x3e3,0x3cf,0x3d7,0x3dc,0x3de,0x3d9,0x3d5,0x3d3,0x3d1,0x3e1]
STOCK_OSD_KEYS=[0x3e4,0x3d0,0x3dd,0x3df,0x3da,0x3d6,0x3d4,0x3d2,0x3d8,0x3e2]
HIGHKEYS=list(range(0xc05,0xc05+N))
NEWKEYS=HIGHKEYS
GLYPHS=[('N','C'),('N','N'),('R','G'),('R','N'),('F','H'),
        ('K','C'),('K','G'),('K','E'),('K','P'),('H','A')]
assert len(GLYPHS)==N
for k in HIGHKEYS:
    ha=HITAB+12*(k-0xbf1)
    assert all(x==0 for x in base[ha:ha+12]) and all(x==0 for x in stock[ha:ha+12]),hex(k)
# fresh icons start in zero free space after menus
ICON_FREE=0x552000
assert all(x==0 for x in base[ICON_FREE:ICON_FREE+0x10000])
ptr_cur=ICON_FREE
# stock film template (PROVIA canister) for 36x36 icons
TKEY=0x3d7  # v41 custom smooth-canister template (same template family as all v60 custom icons)
tptr=struct.unpack_from('<I',base,ITAB+12*TKEY+8)[0]
thead=base[tptr:tptr+0x100]
blobs36=[]
for i,(a,b) in enumerate(GLYPHS):
    blob=mi.make_icon_blob(base,tptr,thead,(a,b),'double')
    assert len(blob)<0x800
    put(ptr_cur,blob)
    blobs36.append(blob)
    ha=HITAB+12*(HIGHKEYS[i]-0xbf1)
    base[ha:ha+12]=struct.pack('<HHII',36,36,1,ptr_cur)
    ptr_cur=(ptr_cur+len(blob)+15)&~15
# Q 80x48 big icons derived from each 36x36 icon
QPTR=0x1ac1d8
qstock=stock[QPTR:QPTR+0x800]
qtpl=mi.parse_gvff_blob(qstock)
qprefix=stock[QPTR:QPTR+0x100]
qpath1_header=qtpl['paths'][1]['header']
def tf_sub(sub):
    return [(cmd,[(3.0+(x-2.0)*73.0/32.0, -46.0+(y+32.0)*44.0/28.0) for x,y in pts]) for cmd,pts in sub]
for i,blob36 in enumerate(blobs36):
    ot=mi.parse_gvff_blob(blob36+b'\0'*(0x800-len(blob36)))
    subs=[tf_sub(sub) for sub in ot['paths'][1]['subs']]
    qblob=qprefix+mi.encode_path2(qpath1_header,subs)
    assert len(qblob)<0x800
    put(ptr_cur,qblob)
    ha=HITAB+12*((0xbf2+i)-0xbf1)
    base[ha:ha+12]=struct.pack('<HHII',80,48,1,ptr_cur)
    ptr_cur=(ptr_cur+len(qblob)+15)&~15
print('icon fresh area end',hex(ptr_cur))
# restore stock main + OSD icon descriptors
for k in STOCK_KEYS+STOCK_OSD_KEYS:
    a=ITAB+12*k
    base[a:a+12]=stock[a:a+12]
# extend all 14 icon getter high-bound checks 0xc04 -> 0xc0e
BOUND_SITES=[0x1c79178,0x1c791d4,0x1c79230,0x1c7928c,
             0x19aa0d8,0x19aa8d8,0x19aabd0,0x19aaf9c,0x19ab23c,
             0x1c745a4,0x1c7461c,0x1c793dc,0x1c794d4,0x1c78dcc]
for a in BOUND_SITES:
    hit=False
    for rd in ('r2','r3'):
        oldw=struct.unpack('<I',asmb(f'movw {rd}, #0xc04',a))[0]
        if r32(a)==oldw:
            w32(a,struct.unpack('<I',asmb(f'movw {rd}, #0xc0e',a))[0]); hit=True; break
    assert hit,hex(a)
print('icon getter bounds patched',len(BOUND_SITES),'high keys',hex(NEWKEYS[0]),hex(NEWKEYS[-1]))

# ---------------------------------------------------------------------------
# 6) Text table: clear old 19 custom names/descs, write new 10 names/descs at 0x514000.
# ---------------------------------------------------------------------------
TXT=0x514000; FIRST=0xcca; STR=66
def enc(s):
    out=bytearray()
    for ch in s:
        c=ord(ch)
        out+=struct.pack('<H', c if c>=0x80 else 0xe100+c)
    assert len(out)<=56,(s,len(out))
    out+=b'\x00'*(56-len(out))+bytes.fromhex('280090001e0024003000')
    return bytes(out)
# clear old custom name/desc IDs and stale HASSELBLAD duplicate at d39; keep aspect labels d36-38,d40-45
for tid in list(range(0xcca,0xd36))+[0xd39]:
    o=TXT+(tid-FIRST)*STR
    base[o:o+STR]=b'\0'*STR
NAME_IDS=[0xd1e+i for i in range(N)]
DESC_IDS=[0xd2a+i for i in range(N)]
for tid,s in list(zip(NAME_IDS,NEW_NAMES))+list(zip(DESC_IDS,NEW_DESCS)):
    o=TXT+(tid-FIRST)*STR
    base[o:o+STR]=enc(s)
print('text names/descs written', [hex(x) for x in NAME_IDS],[hex(x) for x in DESC_IDS])

# ---------------------------------------------------------------------------
# 7) Film menus: 11 stock rows + 10 custom rows = 21 entries on all 4 list nodes.
# ---------------------------------------------------------------------------
node_stock_info=[([0xa8d094,0xa8675c],0xaa8ef0,False),([0xa904ec],0xaa5100,True),([0xaa5698],0xaa3224,None)]
nd=0xa8d094
ch=struct.unpack_from('<I',stock,nd+32)[0]; recstock=struct.unpack_from('<I',stock,nd+36)[0]
assert recstock==0xaa8ef0
sv=[struct.unpack_from('<II',stock,ch+i*8)[0] for i in range(11)]
assert sv==[0,3,1,13,12,11,7,9,8,10,5],sv
custom_vals=list(range(FIRST_RAW,FIRST_RAW+N))
vals=sv+custom_vals
assert len(vals)==11+N
free=0x551000
CHILD_END=0x7ffffffe
for nodes,rec_stock,keep0 in node_stock_info:
    chB=bytearray()
    for v in vals: chB+=struct.pack('<II',v,0)
    chB+=struct.pack('<II',CHILD_END,0)
    chA=free; put(chA,bytes(chB)); free+=len(chB)
    recB=bytearray()
    for i in range(11):
        if keep0 is None:
            row=[struct.unpack_from('<8I',stock,rec_stock+i*32)[0],0,0,0,0,0,0,0]
        else:
            row=list(struct.unpack_from('<8I',stock,rec_stock+i*32))
        recB+=struct.pack('<8I',*row)
    for i in range(N):
        j=11+i
        if keep0 is None:
            row=[0xff000000|(0xbf2+i),0,0,0,0,0,0,0]
        else:
            nm=NAME_IDS[i]; ds=DESC_IDS[i]; ky=0xff000000|NEWKEYS[i]
            row=[nm,nm,ds,nm,0,ky,nm,ds]
            if keep0: row[0]=0x501+j
        recB+=struct.pack('<8I',*row)
    recB+=struct.pack('<8I',*([0xffffffff]*8))
    recA=free; put(recA,bytes(recB)); free+=len(recB)
    for n in nodes:
        w32(n+32,chA); w32(n+36,recA)
    print('menu group',[hex(x) for x in nodes],'child',hex(chA),'rec',hex(recA),'n',len(vals),'end',hex(free))
assert free<0x552000,hex(free)
# Q direct film tile records 0x50e040: 10 entries + terminator
base[0x50e040:0x50e040+20*32]=b'\0'*(20*32)
for i in range(N):
    w32(0x50e040+i*32,0xff000000|(0xbf2+i))
w32(0x50e040+N*32,0xffffffff)

# ---------------------------------------------------------------------------
# 8) EXIF Software (0x0131): FUJIFILM + custom film name
#    Hook at 0x529600 runs after stock IFD0 writer 0x1ca170c.
#    Stock films -> "FUJIFILM"; custom raw 14..23 -> "FUJIFILM - <name>".
# ---------------------------------------------------------------------------
EXIF_CODE=0x529600
EXIF_DEFAULT=0x529800
EXIF_PTRS=0x529880
EXIF_STRS=0x529900
assert all(x==0 for x in stock[EXIF_CODE:0x529f80]), 'EXIF scratch area not free in stock'
EXIF_LABELS=[
    'FUJIFILM - CLASSIC Neg.',
    'FUJIFILM - FUJI NN',
    'FUJIFILM - RICOH POSITIVE',
    'FUJIFILM - RICOH NEGATIVE',
    'FUJIFILM - 400H',
    'FUJIFILM - KODAK 5207',
    'FUJIFILM - KODAK Gold',
    'FUJIFILM - Kodak Ektar 100',
    'FUJIFILM - Kodak Portra 800',
    'FUJIFILM - HASSELBLAD',
]
assert len(EXIF_LABELS)==N
base[EXIF_CODE:0x529f80]=b'\0'*(0x529f80-EXIF_CODE)
base[EXIF_DEFAULT:EXIF_DEFAULT+9]=b'FUJIFILM\0'
exif_ptrs=[]
o=EXIF_STRS
for lab in EXIF_LABELS:
    bs=lab.encode('ascii')+b'\0'
    assert len(bs)<=64
    assert o+len(bs)<0x529f80
    base[o:o+len(bs)]=bs
    exif_ptrs.append(o)
    o=(o+len(bs)+3)&~3
for i,a in enumerate(exif_ptrs):
    w32(EXIF_PTRS+i*4,a)
exif_asm=f'''
push {{r4, r5, r6, r7, fp, lr}}
mov r4, r1
bl #0x1ca170c
mov r5, r0
ldrh r2, [r4]
add r3, r4, #2
find_loop:
 cmp r2, #0
 beq done
 ldrh r1, [r3]
 movw ip, #0x131
 cmp r1, ip
 beq found
 add r3, r3, #12
 sub r2, r2, #1
 b find_loop
found:
 ldr r1, [r3, #8]
 add r1, r4, r1
 sub r1, r1, #8
 mov r6, r1
 movw r2, #{EXIF_DEFAULT&0xffff}
 movt r2, #{EXIF_DEFAULT>>16}
 movw r0, #0xb010
 movt r0, #0x177
 ldrb r0, [r0]
 sub r0, r0, #{FIRST_RAW}
 cmp r0, #{N}
 bhs have_str
 movw r1, #{EXIF_PTRS&0xffff}
 movt r1, #{EXIF_PTRS>>16}
 ldr r2, [r1, r0, lsl #2]
have_str:
 mov r0, #0
 mov r1, #0
zero_loop:
 str r1, [r6, r0]
 add r0, r0, #4
 cmp r0, #64
 blo zero_loop
 mov r0, #0
copy_loop:
 ldrb r12, [r2, r0]
 strb r12, [r6, r0]
 add r0, r0, #1
 cmp r12, #0
 bne copy_loop
 str r0, [r3, #4]
done:
 mov r0, r5
 pop {{r4, r5, r6, r7, fp, pc}}
'''
exif_code=asmb(exif_asm,EXIF_CODE)
assert len(exif_code)<=EXIF_DEFAULT-EXIF_CODE,(len(exif_code),hex(EXIF_DEFAULT-EXIF_CODE))
assert EXIF_CODE+len(exif_code)<=0x529700,len(exif_code)  # don't even reach old string zone
base[EXIF_CODE:EXIF_CODE+len(exif_code)]=exif_code
print('exif hook',len(exif_code),'B at',hex(EXIF_CODE),'default',hex(EXIF_DEFAULT),'ptrs',hex(EXIF_PTRS),'strings end',hex(o))

out=BUILD/'v1.0.1'; os.makedirs(out,exist_ok=True)
open(out/'ffboot.bin','wb').write(base)
open(out/'custom_keys.json','w').write(json.dumps(NEWKEYS))
print('v1.0.1 raw sha',hashlib.sha256(base).hexdigest(),len(base))
print('stock keys',[hex(x) for x in STOCK_KEYS])
print('new keys ',[hex(x) for x in NEWKEYS])
