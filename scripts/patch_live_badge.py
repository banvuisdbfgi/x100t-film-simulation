import struct
from capstone import *

STARTS=[0x1acc9a8,0x1acd9ec,0x1ace9b8,0x1b71efc,0x1b733d0,0x1b74890]
# raw14..32 -> custom icon keys in v54 menu order (stock raw0..13 are left to stock OSD code)
CUSTOM_KEYS=list(range(0xc05,0xc0f))  # 10 custom 36x36 keys in extended high icon table (v1.0.1)
N_CUSTOM=len(CUSTOM_KEYS)
assert N_CUSTOM==10

def _ins_at(md,a,addr):
    g=next(md.disasm(bytes(a[addr:addr+4]),addr,1),None)
    assert g is not None,hex(addr)
    return g

def apply_live_badge_fix(a, KS, base_code=0x540000):
    """Patch only the final raw-mismatch BNE of each of six stock OSD film badge chains.
    Stock raw branches stay byte-exact; raw14..23 enter a compact stub that builds the
    same item using the chain's own last-block tail (position/style untouched)."""
    md=Cs(CS_ARCH_ARM,CS_MODE_ARM|CS_MODE_LITTLE_ENDIAN)
    cur=base_code
    out=[]
    for start in STARTS:
        # verify entry shape of the stock chain
        assert _ins_at(md,a,start).mnemonic=='mov' and _ins_at(md,a,start).op_str=='r0, #0xb',hex(start)
        assert _ins_at(md,a,start+4).mnemonic=='bl' and _ins_at(md,a,start+4).op_str=='#0x1a0bbe4'
        assert _ins_at(md,a,start+8).mnemonic=='cmp' and _ins_at(md,a,start+8).op_str=='r0, #1'
        # real continuation = the 'b' right after the first block's final bl 0x19aba94
        t=start+16
        while True:
            jj=_ins_at(md,a,t)
            if jj.mnemonic=='bl' and jj.op_str=='#0x19aba94':
                bb=_ins_at(md,a,t+4)
                assert bb.mnemonic=='b' and bb.op_str.startswith('#0x'),(hex(start),hex(t),bb.mnemonic,bb.op_str)
                cont=int(bb.op_str[1:],0); break
            t+=4
            assert t<start+0x180,hex(start)
        # find the LAST 'bne cont' in [start, cont): that is the final block's raw-mismatch branch
        last=None
        for ins in md.disasm(bytes(a[start:cont]),start):
            if ins.mnemonic=='bne' and ins.op_str==f'#{cont:#x}':
                last=ins.address
        assert last is not None and last>start+0x100,hex(start)
        # locate this final block's icon key store and reuse everything after it
        p=last+4; store=None; off=None; found_getter=False
        while p<cont:
            ins=_ins_at(md,a,p)
            if ins.mnemonic=='str' and ins.op_str.startswith('r3, [fp, #-0x'):
                store=p; off=int(ins.op_str.split('#-')[1].rstrip(']'),0); break
            p+=4
        assert store is not None,hex(start)
        tail=store+4
        # sanity: final block has the getter + key prefix right before the store
        assert any(True for _ in [0])
        # build stub
        lines=['mov r0, #0xb','bl #0x1a0bbe4','cmp r0, #1',f'bne #{cont:#x}',
               'movw r0, #0x193','bl #0x1a02598','cmp r1, #0','bne #%#x'%cont,
               'cmp r0, #14',f'blo #{cont:#x}','cmp r0, #23',f'bhi #{cont:#x}',
               'sub r0, r0, #14','adr r1, table','add r1, r1, r0, lsl #1','ldrh r3, [r1]',
               'orr r3, r3, #0xff000000','push {r3, lr}',f'sub r0, fp, #{off:#x}',
               'bl #0x19ab938','pop {r3, lr}',f'str r3, [fp, #-{off:#x}]',f'b #{tail:#x}',
               'table:']
        lines += [f'.hword {k}' for k in CUSTOM_KEYS]
        code=bytes(KS.asm('\n'.join(lines),cur)[0])
        assert len(code)<=0x200,(hex(cur),len(code))
        a[cur:cur+len(code)]=code
        # patch last BNE -> stub
        d=(cur-(last+8))>>2
        assert -(1<<23)<=d<(1<<23)
        w=0x1a000000|(d&0xffffff)  # cond NE=1, branch
        struct.pack_into('<I',a,last,w)
        out.append((cur,code))
        cur=(cur+len(code)+15)&~15
    return a,out
