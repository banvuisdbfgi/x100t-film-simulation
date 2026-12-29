import struct,json,sys,hashlib,os
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from paths import INPUTS, BUILD, DATA
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_MEM_WRITE,UC_HOOK_CODE
from unicorn.arm_const import *
from capstone import *
from keystone import Ks,KS_ARCH_ARM,KS_MODE_ARM,KS_MODE_LITTLE_ENDIAN
from patch_live_badge import apply_live_badge_fix,STARTS,CUSTOM_KEYS
import x100t_make_icons as mi
KS=Ks(KS_ARCH_ARM,KS_MODE_ARM|KS_MODE_LITTLE_ENDIAN)
b=open(BUILD/'v1.0.1'/'ffboot.bin','rb').read()
stock=open(INPUTS/'x100t_1.11.flat.bin','rb').read()
looks=json.load(open(DATA/'color.json')); FAMS=[8,6,8,8,5,6,7,4,5,6]
NEWKEYS=json.load(open(BUILD/'v1.0.1'/'custom_keys.json'))
assert len(looks)==10 and NEWKEYS==list(range(0xc05,0xc0f))

# ---- 1) hooks: colors, TH3, family ----
mu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
for base,size in [(0x500000,0x80000),(0xc20000,0x10000),(0xb65000,0x3000),(0x1530000,0x10000),(0x177b000,0x1000),(0x10a3000,0x1000),(0x93b000,0x1000),(0x40000000,0x100000)]:
 mu.mem_map(base,size)
 if base<len(b): mu.mem_write(base,b[base:min(len(b),base+size)])
sentinel=0x51f000
def call(addr,regs,until):
 for k,v in regs.items(): mu.reg_write(k,v)
 mu.reg_write(UC_ARM_REG_SP,0x400f0000); mu.emu_start(addr,until)
def packed(i):
 x=looks[i]; m=[v for row in x['M'] for v in row]; c=x['C']; e=b''
 for r in range(3): e+=struct.pack('<4H',m[r*3]&0x1fff,m[r*3+1]&0x1fff,m[r*3+2]&0x1fff,0)
 e+=struct.pack('<4H',c[0]&0x1fff,c[1]&0x1fff,c[3]&0x1fff,c[2]&0x1fff)
 return e
def target(i):
 e=packed(i); return e[:8]+e[24:32]
for i in range(10):
 raw=14+i; mu.mem_write(0xc251cb,bytes([raw])); mu.mem_write(0x15327b4,b'\0'*8); mu.mem_write(0x1532814,b'\0'*8)
 call(0x510600,{UC_ARM_REG_LR:sentinel},sentinel)
 assert mu.mem_read(0x15327b4,8)+mu.mem_read(0x1532814,8)==target(i),(raw,i)
print('PASS color stub: raw14..23 -> 10 tables exact')
for raw in [0,1,3,5,7,8,9,10,11,12,13,24,32]:
 mu.mem_write(0xc251cb,bytes([raw])); mu.mem_write(0x15327b4,b'ABCDEFGH'); mu.mem_write(0x1532814,b'IJKLMNOP')
 call(0x510600,{UC_ARM_REG_LR:sentinel},sentinel)
 assert mu.mem_read(0x15327b4,8)==b'ABCDEFGH' and mu.mem_read(0x1532814,8)==b'IJKLMNOP',raw
print('PASS color stub: stock raw0..13 and out-of-range raw24..32 untouched')
# readback behavior
mu.mem_write(0xc251cb,bytes([23])); mu.mem_write(0x15327b4,b'\0'*8); mu.mem_write(0x1532814,b'\0'*8)
call(0x510600,{UC_ARM_REG_LR:sentinel},sentinel); assert mu.mem_read(0x15327b4,8)+mu.mem_read(0x1532814,8)==target(9)
writes=[0]
def mw(uc,access,address,size,value,user_data): writes[0]+=1
h=mu.hook_add(UC_HOOK_MEM_WRITE,mw,begin=0x15327b4,end=0x153281b)
call(0x510600,{UC_ARM_REG_LR:sentinel},sentinel); assert writes[0]==0,('skip',writes[0]); mu.hook_del(h)
mu.mem_write(0xc251cb,bytes([14])); call(0x510600,{UC_ARM_REG_LR:sentinel},sentinel)
assert mu.mem_read(0x15327b4,8)+mu.mem_read(0x1532814,8)==target(0)
mu.mem_write(0xc251cb,bytes([23])); call(0x510600,{UC_ARM_REG_LR:sentinel},sentinel)
assert mu.mem_read(0x15327b4,8)+mu.mem_read(0x1532814,8)==target(9),'overwrite repair failed'
mu.mem_write(0x15327b4+4,b'\x11\x22\x33\x44'); call(0x510600,{UC_ARM_REG_LR:sentinel},sentinel)
assert mu.mem_read(0x15327b4,8)==target(9)[:8]
print('PASS color stub readback: equal skips writes, stock overwrite restores, one-word mismatch rewrites')
# TH3
SCR=b'\0'*56
for i in range(10):
 raw=14+i; mu.mem_write(0x177b010,bytes([raw])); mu.mem_write(0xb6607e,SCR)
 call(0x510300,{UC_ARM_REG_R0:7,UC_ARM_REG_R4:0},0x93b38c)
 assert mu.reg_read(UC_ARM_REG_R0)==41
 assert mu.mem_read(0xb6607e,56)==struct.pack('<28H',*looks[i]['T']),(raw,i)
print('PASS TH3: raw14..23 copies 10 curves to scratch 41')
mu.mem_write(0xb6607e,SCR)
for raw,init in [(0,0),(1,16),(3,13),(5,9),(7,7),(8,8),(9,9),(10,10),(11,19),(12,22),(13,25),(24,31)]:
 mu.mem_write(0x177b010,bytes([raw])); mu.mem_write(0xb6607e,SCR)
 call(0x510300,{UC_ARM_REG_R0:init,UC_ARM_REG_R4:0},0x93b38c)
 assert mu.reg_read(UC_ARM_REG_R0)==init and mu.mem_read(0xb6607e,56)==SCR,(raw,mu.reg_read(UC_ARM_REG_R0))
print('PASS TH3: stock raw and out-of-range untouched')
mu.mem_write(0x177b010,bytes([22])); mu.mem_write(0xb6607e,SCR); call(0x510300,{UC_ARM_REG_R0:7,UC_ARM_REG_R4:0},0x93b38c)
exp=struct.pack('<28H',*looks[8]['T']); assert mu.mem_read(0xb6607e,56)==exp
mu.mem_write(0xb6607e,b'Z'*56); call(0x510300,{UC_ARM_REG_R0:7,UC_ARM_REG_R4:0},0x93b38c)
assert mu.mem_read(0xb6607e,56)==exp and mu.reg_read(UC_ARM_REG_R0)==41
print('PASS TH3: every call recopy 56B (no stale curve cache)')
# family
scratch=0x40001000
def fam(raw):
 mu.mem_write(scratch,b'\0'*4)
 call(0x10a3cc0,{UC_ARM_REG_R0:scratch,UC_ARM_REG_R1:raw,UC_ARM_REG_LR:0x10a3d60},0x10a3d60)
 return struct.unpack('<I',mu.mem_read(scratch,4))[0]
for i in range(10): assert fam(14+i)==FAMS[i],(14+i,fam(14+i),FAMS[i])
for raw in [14+10,24,25,32]: assert fam(raw)==0,(raw,fam(raw))
for raw,want in [(0,0),(5,3),(13,8)]: assert fam(raw)==want,(raw,fam(raw),want)
print('PASS family mapper: raw14..23 + stock raw0/5/13; raw>=24 -> 0')
assert b[0xb654e8:0xb654e8+42*0x48]==stock[0xb654e8:0xb654e8+42*0x48]
assert b[0x10a3ce8:0x10a3cec]==stock[0x10a3ce8:0x10a3cec]
print('PASS stock curve table + raw5 dispatch restored')

# ---- 2) image structure: icons, menus, text, Q records ----
ITAB=0x2c0910; HITAB=0x52a000
STOCK_KEYS=[0x3e0,0x3e3,0x3cf,0x3d7,0x3dc,0x3de,0x3d9,0x3d5,0x3d3,0x3d1,0x3e1]
STOCK_OSD_KEYS=[0x3e4,0x3d0,0x3dd,0x3df,0x3da,0x3d6,0x3d4,0x3d2,0x3d8,0x3e2]
for k in STOCK_KEYS+STOCK_OSD_KEYS:
 assert b[ITAB+12*k:ITAB+12*k+12]==stock[ITAB+12*k:ITAB+12*k+12],hex(k)
print('PASS stock 11 menu icons + 10 OSD badge descriptors exact')
for i,k in enumerate(NEWKEYS):
 w,h,f,p=struct.unpack_from('<HHII',b,HITAB+12*(k-0xbf1))
 assert (w,h,f)==(36,36,1) and p>0
 blob=b[p:p+0x800]; assert blob[:4]==b'GVFF'
 assert mi.parse_gvff_blob(blob)['np']==2
 qw,qh,qf,qp=struct.unpack_from('<HHII',b,HITAB+12*((0xbf2+i)-0xbf1))
 assert (qw,qh,qf)==(80,48,1) and qp>0
 qblob=b[qp:qp+0x800]; assert qblob[:4]==b'GVFF'
 assert mi.parse_gvff_blob(qblob)['np']==2
print('PASS 10 fresh 36x36 icons + 10 fresh 80x48 Q big icons parse valid')
# getter bounds
mu2=Uc(UC_ARCH_ARM,UC_MODE_ARM)
for base,size in [(0x1c79000,0x1000),(0x52a000,0x2000),(0x2c0000,0x40000),(0x40000000,0x100000)]: mu2.mem_map(base,size)
mu2.mem_write(0x1c79000,b[0x1c79000:0x1c7a000]); mu2.mem_write(0x52a000,b[0x52a000:0x52c000]); mu2.mem_write(0x2c0000,b[0x2c0000:0x300000])
SENT=0x400f0000
def get(k):
 vals=[]
 for addr in (0x1c7916c,0x1c791c8,0x1c79224,0x1c79280):
  mu2.reg_write(UC_ARM_REG_SP,0x400f8000); mu2.reg_write(UC_ARM_REG_R0,0xff000000|k); mu2.reg_write(UC_ARM_REG_LR,SENT)
  mu2.emu_start(addr,SENT,count=100000); vals.append(mu2.reg_read(UC_ARM_REG_R0))
 return vals
for k in NEWKEYS:
 got=get(k); desc=struct.unpack_from('<HHII',b,HITAB+12*(k-0xbf1))
 assert got[:3]==[36,36,1] and got[3]==desc[3],(hex(k),got)
assert get(0xc0f)==[0,0,0,0] and get(0xc0e)[:3]==[36,36,1]
assert get(0xc04)[:3]==[80,48,1] and get(0xbf2)[:3]==[80,48,1]
assert get(0x3e0)[:3]==[36,36,1]
print('PASS 14 getter paths: 0xc05..0xc0e resolve 36x36; 0xc04/0xbf2 Q 80x48; 0xc0f rejected; stock key works')
# menus
sv=[0,3,1,13,12,11,7,9,8,10,5]
assert len(b[0x551000:0x551000+21*8])==21*8
for nd in [0xa8d094,0xa8675c,0xa904ec,0xaa5698]:
 ch,rec=struct.unpack_from('<II',b,nd+32)
 vals=[]; i=0
 while True:
  v=struct.unpack_from('<I',b,ch+i*8)[0]
  if v==0x7ffffffe: break
  vals.append(v); i+=1
 assert vals==sv+list(range(14,24)),(hex(nd),vals)
 assert struct.unpack_from('<I',b,ch+i*8+4)[0]==0
 if nd in (0xa8d094,0xa8675c):
  for i in range(11): assert b[rec+i*32:rec+(i+1)*32]==stock[0xaa8ef0+i*32:0xaa8ef0+(i+1)*32]
  for i in range(10):
   row=struct.unpack_from('<8I',b,rec+(11+i)*32)
   assert (row[5]&0xffffff)==NEWKEYS[i]
 elif nd==0xa904ec:
  for i in range(11): assert b[rec+i*32:rec+(i+1)*32]==stock[0xaa5100+i*32:0xaa5100+(i+1)*32]
  for i in range(10):
   row=struct.unpack_from('<8I',b,rec+(11+i)*32); assert row[0]==0x501+11+i and (row[5]&0xffffff)==NEWKEYS[i]
 else:
  for i in range(11): assert struct.unpack_from('<8I',b,rec+i*32)==struct.unpack_from('<8I',stock,0xaa3224+i*32)
  for i in range(10): assert struct.unpack_from('<I',b,rec+(11+i)*32)[0]==0xff000000|(0xbf2+i)
print('PASS all 4 menu nodes: 11 stock original rows + 10 custom in requested order, no extra entries')
# Q direct records
for i in range(10): assert struct.unpack_from('<I',b,0x50e040+i*32)[0]==0xff000000|(0xbf2+i)
assert struct.unpack_from('<I',b,0x50e040+10*32)[0]==0xffffffff
for i in range(11,20): assert b[0x50e040+i*32:0x50e040+(i+1)*32]==b'\0'*32
print('PASS Q direct tile records: 10 entries + terminator')
# film validity tables: raw14..23 (last two raw22/raw23 must be accepted)
END=0x7ffffffe
def su32(a): return struct.unpack_from('<I',stock,a)[0]
def bu32(a): return struct.unpack_from('<I',b,a)[0]
def srows(ptr,n,stride): return [list(struct.unpack_from(f'<{stride}I',stock,ptr+i*4*stride)) for i in range(n)]
# main + three bracket conversion slots
for slot,vals_row in [(0xb58bcc,None)]+[(s,1) for s in (0xb58bd4,0xb58bd8,0xb58bdc)]:
 old_rows=srows(su32(slot),14,4); ptr=bu32(slot)
 rows=[list(struct.unpack_from('<4I',b,ptr+i*16)) for i in range(14+10)]
 assert rows[:14]==old_rows,(hex(slot),rows[:14])
 for i,v in enumerate(range(14,24)):
  want=[v,v-3,v,END] if vals_row is None else [v,END,v,END]
  assert rows[14+i]==want,(hex(slot),v,rows[14+i],want)
 assert struct.unpack_from('<4I',b,ptr+(14+10)*16)==(0xffff,)*4,hex(slot)
print('PASS film conversion slots: 14 stock rows + raw14..23 custom rows + terminator')
# four availability tables
for entry in (0xab7684,0xab7a5c,0xab7a68,0xab7a74):
 ptr=bu32(entry); oldp=su32(entry); old_rows=[]
 for i in range(14):
  row=list(struct.unpack_from('<9I',stock,oldp+i*36)); old_rows.append(row)
  if row[0]==END: break
 new_rows=[]
 for i in range(24):
  row=list(struct.unpack_from('<9I',b,ptr+i*36)); new_rows.append(row)
  if row[0]==END: break
 old_data=old_rows[:-1]
 assert new_rows[:len(old_data)]==old_data,(hex(entry),old_rows,new_rows[:len(old_data)])
 flags=next(r[1:] for r in old_data if r[0]==13)
 assert new_rows[len(old_data):len(old_data)+10]==[[v]+flags for v in range(14,24)],hex(entry)
 assert new_rows[-1][0]==END and len(new_rows)==len(old_data)+10+1,hex(entry)
print('PASS film availability tables: raw14..23 rows present before sentinel')
# compatibility keys/rules + column count
def imm16(site):
 lo,hi=struct.unpack_from('<II',b,site)
 return (((hi>>4)&0xf000|(hi&0xfff))<<16)|((lo>>4)&0xf000|(lo&0xfff))
assert bu32(0x8a1e00)==0xe3a03016             # mov r3, #22 columns (12 stock + 10 custom)
nk=imm16(0x8a1e1c); nr=imm16(0x8a1e24)
assert struct.unpack_from('<22I',b,nk)==tuple(list(struct.unpack_from('<12I',stock,0xa750d4))+list(range(14,24)))
assert struct.unpack_from('<22I',b,nr)==tuple(list(struct.unpack_from('<12I',stock,0xa752a8))+[0]*10)
print('PASS compatibility: 22 columns, keys/rules include raw14..23')
# sentinel bounds: 22 -> 24
assert bu32(0x1088268)==0xe3560018
assert bu32(0x1087100)==0xe3a01018 and bu32(0x1088488)==0xe3a01018
print('PASS validity sentinel: 24 (raw14..23 valid, raw24 rejected)')
# text
TXT=0x514000; FIRST=0xcca; STR=66
def dec(tid):
 o=TXT+(tid-FIRST)*STR; out=''
 for j in range(0,56,2):
  c=struct.unpack_from('<H',b,o+j)[0]
  if c==0: break
  out+=chr(c-0xe100 if 0xe100<=c<=0xe1ff else c)
 return out
NAMES=['CLASSIC Neg.','富士NN','理光正片','理光负片','Fujifilm 400H','KODAK 5207','KODAK Gold','Kodak Ektar 100','Kodak Portra 800','HASSELBLAD']
DESCS=['冷调暗部，经典负片','琥珀暖调，浓郁怀旧','浓郁正片，高反差','青绿负片，柔和低饱和','清透冷调，柔和浅蓝','日光电影，爽脆反差','金色暖调，浓郁日常','鲜艳细腻，明快色彩','暖调人像，柔和颗粒','自然中性，均衡色彩']
for i in range(10):
 assert dec(0xd1e+i)==NAMES[i],(i,dec(0xd1e+i)); assert dec(0xd2a+i)==DESCS[i],(i,dec(0xd2a+i))
# all active menu rows resolve to exact names/descs
for nd in [0xa8d094,0xa8675c,0xa904ec]:
 rec=struct.unpack_from('<I',b,nd+36)[0]
 for i in range(10):
  r=struct.unpack_from('<8I',b,rec+(11+i)*32)
  nmid=r[1] if nd==0xa904ec else r[0]
  assert dec(nmid)==NAMES[i] and dec(r[2])==DESCS[i],(hex(nd),i,dec(nmid),dec(r[2]))
# old custom slots are cleared; aspect ratio labels kept
for tid in list(range(0xcca,0xd1e)):
 assert dec(tid)==''
for tid in [0xd28,0xd29,0xd34,0xd35,0xd39]: assert dec(tid)==''
for tid,w in [(0xd36,'L 4:3'),(0xd37,'L 2.39:1'),(0xd38,'L 65:24'),(0xd40,'M 4:3'),(0xd45,'S 65:24')]:
 assert dec(tid)==w,(hex(tid),dec(tid),w)
assert b'RICOH' not in b[TXT:TXT+(0xd46-FIRST)*STR]
print('PASS text: 10 names/descs exact; old 19 custom slots cleared (no RICOH B&W); aspect labels intact')

# ---- 3) live badge stubs ----
bb=bytearray(b); bb,res=apply_live_badge_fix(bb,KS)
md=Cs(CS_ARCH_ARM,CS_MODE_ARM|CS_MODE_LITTLE_ENDIAN)
for ci,st in enumerate(STARTS):
 t=st+16
 while True:
  ins=next(md.disasm(stock[t:t+4],t,1))
  if ins.mnemonic=='bl' and ins.op_str=='#0x19aba94':
   cont=int(next(md.disasm(stock[t+4:t+8],t+4,1)).op_str[1:],0); break
  t+=4
 diffs=[a for a in range(st,cont,4) if bb[a:a+4]!=stock[a:a+4]]
 assert len(diffs)==1,(ci,[hex(x) for x in diffs])
 assert next(md.disasm(bytes(bb[diffs[0]:diffs[0]+4]),diffs[0],1)).mnemonic=='bne'
 target=int(next(md.disasm(bytes(bb[diffs[0]:diffs[0]+4]),diffs[0],1)).op_str[1:],0)
 assert target==res[ci][0],(ci,hex(target),hex(res[ci][0]))
print('PASS 6 live badge chains: only final BNE changed -> custom stub; stock branches byte-exact')
# stub emulation
mu3=Uc(UC_ARCH_ARM,UC_MODE_ARM)
for base,size in [(0x540000,0x2000),(0x19a0000,0x20000),(0x1a00000,0x200000),(0x40000000,0x100000)]: mu3.mem_map(base,size)
mu3.mem_write(0x540000,bytes(bb)[0x540000:0x540800])
mu3.mem_write(0x1a0bbe4,b'\x01\x00\xa0\xe3\x1e\xff\x2f\xe1'); mu3.mem_write(0x19ab938,b'\x1e\xff\x2f\xe1')
for raw in [0,1,3,5,7,8,9,10,11,12,13,14,15,20,23,24,25,32]:
 for ci,(st,stub,tail,cont) in enumerate([(x[0]+0, x[1], 0, 0) for x in []]): pass
 # compute tail/cont per chain from original disasm
 t=st+16
 while True:
  ins=next(md.disasm(stock[t:t+4],t,1))
  if ins.mnemonic=='bl' and ins.op_str=='#0x19aba94':
   cont=int(next(md.disasm(stock[t+4:t+8],t+4,1)).op_str[1:],0); break
  t+=4
 last=None
 for ins in md.disasm(stock[st:cont],st):
  if ins.mnemonic=='bne' and ins.op_str==f'#{cont:#x}': last=ins.address
 tail=None
 for ins in md.disasm(stock[last+4:cont],last+4):
  if ins.mnemonic=='str' and ins.op_str.startswith('r3, [fp, #-0x'): tail=ins.address+4; break
 mu3.mem_write(0x1a02598,bytes(KS.asm(f'mov r1, #0\nmov r0, #{raw}\nbx lr',0)[0]))
 sp=0x400f0000; fp=0x400f0100; mu3.reg_write(UC_ARM_REG_SP,sp); mu3.reg_write(UC_ARM_REG_FP,fp); mu3.mem_write(fp-0x7c,b'\0'*4)
 until=tail if 14<=raw<=23 else cont
 def stop(uc,addr,size,ud):
  if addr==until: uc.emu_stop()
 h=mu3.hook_add(UC_HOOK_CODE,stop); mu3.emu_start(res[ci][0],0); mu3.hook_del(h)
 assert mu3.reg_read(UC_ARM_REG_PC)==until,(raw,ci,hex(mu3.reg_read(UC_ARM_REG_PC)),hex(until))
 got=struct.unpack('<I',mu3.mem_read(fp-0x7c,4))[0]
 if 14<=raw<=23: assert got==(0xff000000|CUSTOM_KEYS[raw-14]),(raw,ci,hex(got))
 else: assert got==0,(raw,ci,hex(got))
print('PASS live stub emulation: raw14..23 -> 10 custom icon keys; stock raw + raw24..32 -> stock continuation')

# ---- 4) EXIF Software hook ----
mu.mem_map(0x1ca1000,0x1000)
mu.mem_write(0x1ca170c,struct.pack('<I',0xe12fff1e))  # bx lr: stock IFD0 writer returns
EXIF_LABELS=['FUJIFILM - CLASSIC Neg.','FUJIFILM - FUJI NN','FUJIFILM - RICOH POSITIVE',
             'FUJIFILM - RICOH NEGATIVE','FUJIFILM - 400H','FUJIFILM - KODAK 5207',
             'FUJIFILM - KODAK Gold','FUJIFILM - Kodak Ektar 100',
             'FUJIFILM - Kodak Portra 800','FUJIFILM - HASSELBLAD']
def run_exif(raw,entries):
    buf=0x40000000
    mu.mem_write(buf,b'\0'*0x300)
    mu.mem_write(buf,struct.pack('<H',len(entries)))
    for i,(tag,cnt) in enumerate(entries):
        mu.mem_write(buf+2+i*12,struct.pack('<HHI',tag,2,cnt))
        mu.mem_write(buf+2+i*12+8,struct.pack('<I',0x108+i*0x40))
        mu.mem_write(buf+0x100+i*0x40,b'X'*64)
    mu.mem_write(0x177b010,bytes([raw]))
    call(0x529600,{UC_ARM_REG_LR:sentinel,UC_ARM_REG_R0:0x1234,UC_ARM_REG_R1:buf},sentinel)
    assert mu.reg_read(UC_ARM_REG_R0)==0x1234
    out=[]
    for i,(tag,cnt) in enumerate(entries):
        c=struct.unpack('<I',mu.mem_read(buf+2+i*12+4,4))[0]
        rawbuf=bytes(mu.mem_read(buf+0x100+i*0x40,64))
        out.append((c,rawbuf.split(b'\0')[0].decode('ascii'),rawbuf))
    return out
for raw in [0,1,3,5,7,8,9,10,11,12,13,24,32]:
    r=run_exif(raw,[(0x0131,13)])
    c,s,rawbuf=r[0]
    assert s=='FUJIFILM' and c==9 and rawbuf[9:]==b'\0'*55,(raw,r)
for raw in range(14,24):
    r=run_exif(raw,[(0x0131,13)])
    exp=EXIF_LABELS[raw-14]; c,s,rawbuf=r[0]
    assert s==exp and c==len(exp)+1 and rawbuf[c:]==b'\0'*(64-c),(raw,s)
# Software can be second IFD0 entry; unrelated entry stays untouched
r=run_exif(16,[(0x010f,20),(0x0131,13)])
assert r[0][0]==20 and r[0][2]==b'X'*64 and r[1][1]==EXIF_LABELS[2],r
# no Software tag -> no write, return path preserved
r=run_exif(14,[(0x010f,20)])
assert r[0][0]==20 and r[0][2]==b'X'*64,r
r=run_exif(14,[])
assert r==[]
print('PASS EXIF Software hook: FUJIFILM default, 10 custom film labels, 64B zeroing, count exact, multi/absent tag safe')
print('ALL TESTS PASSED')
