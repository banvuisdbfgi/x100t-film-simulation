import struct
from capstone import *

# c64 prototype: playback info page shows the real film for custom raw14..23.
# 1) Capture: FilmMode selector caller hook. Stock selector returns 0 (PROVIA)
#    for custom raw; rewrite to private 0xf100..0xf109 when current raw is 14..23.
# 2) Playback metadata parse: remember custom index in scratch. No reset:
#    stock/mono photos match earlier chain blocks, so a stale index only
#    matters for tag-less non-Fuji JPEGs viewed after a custom photo.
# 3) Playback info FILM tile chains (LCD+EVF): final mismatch branch -> stub
#    that builds the tile with the custom 36x36 icon key 0xc05..0xc0e,
#    reusing the final block's geometry/style tail.
SCRATCH=0x541f00
BASE=0x541000
CUSTOM_KEYS=list(range(0xc05,0xc0f))
Q_KEYS=list(range(0xbf2,0xbfc))
CHAINS=[  # (final bne site, continuation, tail after key store, item base off, keys)
    ((0x1be6df8,0x1be6e08),0x1be6ea0,0x1be6e20,0x74,CUSTOM_KEYS),   # shooting info LCD
    ((0x1bec604,0x1bec614),0x1bec6a0,0x1bec62c,0x74,CUSTOM_KEYS),   # shooting info EVF
    ((0x1bf9784,0x1bf9794),0x1bf9810,0x1bf97ac,0x94,Q_KEYS),        # playback info LCD
    ((0x1c01658,0x1c01668),0x1c016e4,0x1c01680,0x94,Q_KEYS),        # playback info EVF
]

def _ins(md,a,addr):
    g=next(md.disasm(bytes(a[addr:addr+4]),addr,1),None)
    assert g is not None,hex(addr)
    return g

def _branch(a,site,target,cond=0xe,link=False):
    d=(target-(site+8))>>2
    assert -(1<<23)<=d<(1<<23)
    # bits27-24: 1010 = B, 1011 = BL. (c64 bug: cond=0xb gave BLT, no link,
    # selector call skipped/misreturned -> capture hang with red LED.)
    struct.pack_into('<I',a,site,(cond<<28)|((0xb if link else 0xa)<<24)|(d&0xffffff))

def apply_playback_fix(a,KS):
    md=Cs(CS_ARCH_ARM,CS_MODE_ARM|CS_MODE_LITTLE_ENDIAN)
    cur=BASE
    out=[]
    def emit(lines):
        nonlocal cur
        code=bytes(KS.asm('\n'.join(lines),cur)[0])
        assert all(x==0 for x in a[cur:cur+len(code)]),hex(cur)
        a[cur:cur+len(code)]=code
        addr=cur; cur=(cur+len(code)+15)&~15
        out.append((addr,code)); return addr
    # --- 1) capture selector caller hook: bl 0x11c4e70 at 0x11c4f9c -> stub
    site=0x11c4f9c
    assert _ins(md,a,site).mnemonic=='bl' and _ins(md,a,site).op_str=='#0x11c4e70'
    stub=emit(['push {r1, r2, lr}',
               'bl #0x11c4e70',
               'cmp r0, #0','bne done',
               'movw r1, #0xb010','movt r1, #0x177','ldrb r1, [r1]',
               'sub r1, r1, #14','cmp r1, #9','bhi done',
               'movw r0, #0xf100','add r0, r0, r1',
               'done:','pop {r1, r2, pc}'])
    _branch(a,site,stub,link=True)  # BL (unconditional, with link)
    assert _ins(md,a,site).mnemonic=='bl' and _ins(md,a,site).op_str==f'#{stub:#x}'
    # --- 2b) tag site A: movw r2,#0x1401 / cmp r3,r2 at 0x1ca4ecc, value [fp,-0x28]
    site=0x1ca4ecc
    assert _ins(md,a,site).op_str=='r2, #0x1401'
    stub=emit(['movw r2, #0x1401','cmp r3, r2','bne back',
               'push {r0, r1}','ldr r0, [fp, #-0x28]',
               'movw r1, #0xf100','sub r0, r0, r1','cmp r0, #9',
               'movhi r0, #-1',
               f'movw r1, #{SCRATCH&0xffff}',f'movt r1, #{SCRATCH>>16}',
               'str r0, [r1]','pop {r0, r1}',
               'back:','b #0x1ca4ed0'])
    _branch(a,site,stub)
    assert _ins(md,a,site).mnemonic=='b'
    # --- 2c) tag site B: movw r7,#0x1401 / cmp r1,r7 at 0x1ca6510, value [fp,-0x28]
    site=0x1ca6510
    assert _ins(md,a,site).op_str=='r7, #0x1401'
    stub=emit(['movw r7, #0x1401','cmp r1, r7','bne back',
               'push {r0, r2}','ldr r0, [fp, #-0x28]',
               'movw r2, #0xf100','sub r0, r0, r2','cmp r0, #9',
               'movhi r0, #-1',
               f'movw r2, #{SCRATCH&0xffff}',f'movt r2, #{SCRATCH>>16}',
               'str r0, [r2]','pop {r0, r2}',
               'back:','b #0x1ca6514'])
    _branch(a,site,stub)
    assert _ins(md,a,site).mnemonic=='b'
    # --- 3) playback FILM tile chains
    for sites,cont,tail,base_off,keys in CHAINS:
        for site in sites:
            ins=_ins(md,a,site)
            assert ins.mnemonic=='bne' and ins.op_str==f'#{cont:#x}',(hex(site),ins.mnemonic,ins.op_str)
        lines=[f'movw r0, #{SCRATCH&0xffff}',f'movt r0, #{SCRATCH>>16}',
               'ldr r0, [r0]','cmp r0, #9',f'bhi #{cont:#x}',
               'adr r1, table','add r1, r1, r0, lsl #1','ldrh r3, [r1]',
               'orr r3, r3, #0xff000000','push {r3, lr}',
               f'sub r0, fp, #{base_off:#x}','bl #0x19ab938','pop {r3, lr}',
               f'str r3, [fp, #-{base_off:#x}]',f'b #{tail:#x}','table:']
        lines+=[f'.hword {k}' for k in keys]
        stub=emit(lines)
        for site in sites:
            _branch(a,site,stub,cond=0x1)  # BNE
            assert _ins(md,a,site).mnemonic=='bne'
    return a,out
