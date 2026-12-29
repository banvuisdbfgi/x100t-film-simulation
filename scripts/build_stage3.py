#!/usr/bin/env python3
import json,struct,sys,hashlib,os
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM, KS_MODE_LITTLE_ENDIAN
from paths import INPUTS, BUILD, DATA
from patch_live_badge import apply_live_badge_fix
from patch_playback import apply_playback_fix
SRC=0x1d020000
DST=0x1e000000
HOOK1_SITE=0x1d84; HOOK2_SITE=0x94d46c; HOOK3_SITE=0x94d558; HOOK4_SITE=0x94e240
MAIN_OFF=0x100; COPY_OFF=0x200; FLUSH_OFF=0x300; CLEAN_OFF=0x3d0; H1_OFF=0x400; H2_OFF=0x520; H3_OFF=0x600; H4_OFF=0x780; TAB_OFF=0x800
TR1=0x90000; TR2=0x90120; TR3=0x90300; TR4=0x90480
ZERO_OFF=0x340; ZTAB=0x380; ZERO_RANGES=[(0x4dba0,0xd0000),(0xddb80,0x130000),(0x4c3a98,0x640000),(0x6c0e54,0x8a0000),(0xbde520,0xf52b00),(0x1526160,0x1980000),(0x1c92400,0x1ca0000),(0x1cbd360,0x1cc0000),(0x1f3a1e0,0x1f40000)]
KS=Ks(KS_ARCH_ARM,KS_MODE_ARM|KS_MODE_LITTLE_ENDIAN)
def asm(code,addr):
    k=Ks(KS_ARCH_ARM,KS_MODE_ARM|KS_MODE_LITTLE_ENDIAN)
    enc,_=k.asm(code,addr)
    return bytearray(enc)
def mov_const(reg,val,lines):
    lines.append(f'movw {reg}, #{val & 0xffff}')
    lines.append(f'movt {reg}, #{(val>>16)&0xffff}')
def call_const(lines,reg,val):
    mov_const(reg,val,lines); lines.append(f'blx {reg}')
def jump_const(lines,reg,val):
    mov_const(reg,val,lines); lines.append(f'bx {reg}')
def b_word(src,target):
    off=(target-(src+8))>>2
    assert -(1<<23)<=off<(1<<23)
    return 0xea000000 | (off & 0xffffff)

def make_payload(table_data):
    def mark(L,val):
        if os.environ.get('DEBUG_MARKS'):
            mov_const('r0',0x1d03ff00,L); mov_const('r1',val,L); L.append('str r1, [r0]')
    def call_abs(lines,reg,target): mov_const(reg,target,lines); lines.append(f'blx {reg}')
    # table_data: [bytes4] for groups 0..4, each aligned
    tabs=[]; off=TAB_OFF
    for tb in table_data:
        tb=(tb+b'\0'*((-len(tb))%4))
        tabs.append((DST+off,tb)); off+=len(tb)
    payload_size=off
    assert payload_size%4==0 and payload_size<=0x20000, payload_size  # FM_EXR2 loader hard limit
    print('table addresses',[(hex(a),len(b)) for a,b in tabs],'payload_size',payload_size,'words',payload_size//4)
    code=bytearray(payload_size)
    def put(offv,b):
        assert offv+len(b)<=TAB_OFF, (hex(offv),len(b))
        code[offv:offv+len(b)]=b
    # relocation stub at source
    lines=['movw r0, #0x0000','movt r0, #0x1d02','movw r1, #0x0000','movt r1, #0x1e00',
           f'movw r2, #{payload_size//4}','movt r2, #0','copy_loop:','ldr r3, [r0], #4','str r3, [r1], #4','subs r2, r2, #1','bne copy_loop',
           'mov r0, #0','mcr p15, 0, r0, c7, c5, 0','mcr p15, 0, r0, c7, c5, 6','mcr p15, 0, r0, c7, c10, 4','mcr p15, 0, r0, c7, c5, 4']
    jump_const(lines,'r12',DST+MAIN_OFF)
    put(0,asm('\n'.join(lines),SRC))
    # main
    L=['mov r0, #0'] # align safety
    call_abs(L,'r12',DST+ZERO_OFF)
    mov_const('r0',tabs[0][0],L); mov_const('r12',DST+COPY_OFF,L); L.append('blx r12')
    if os.environ.get('EMU_RESET_PATCH'):
        mov_const('r0',0x103018,L); mov_const('r1',0xe1a00000,L); L.append('str r1, [r0]')
        mov_const('r0',0x10302c,L); L.append('str r1, [r0]')
    L.append(f'add r4, pc, #4') if False else None
    # call copy_group at fixed address
    def call_fixed(lines,target):
        rel=(target-(DST+MAIN_OFF+len(bytes(asm('\n'.join(lines),DST+MAIN_OFF))))-8) if False else None
    # easier use mov_const r12 and blx
    # install hook1
    # copy relocated hook blocks to trampoline_space 0x90000
    mov_const('r0',DST+H1_OFF,L); mov_const('r1',TR1,L); mov_const('r2',0x80,L)
    L+=['copy_tr:','ldr r3, [r0], #4','str r3, [r1], #4','subs r2, r2, #1','bne copy_tr']
    mov_const('r0',DST+H3_OFF,L); mov_const('r1',TR3,L); mov_const('r2',0x80,L)
    L+=['copy_tr3:','ldr r3, [r0], #4','str r3, [r1], #4','subs r2, r2, #1','bne copy_tr3']
    # Clean D-cache for both copied trampoline blocks before they can be executed.
    mov_const('r0',TR1,L); mov_const('r1',TR1+0x200,L); call_abs(L,'r12',DST+CLEAN_OFF)
    mov_const('r0',TR3,L); mov_const('r1',TR3+0x200,L); call_abs(L,'r12',DST+CLEAN_OFF)
    if not os.environ.get('NO_HOOK'):
        mov_const('r0',HOOK1_SITE,L); mov_const('r1',TR1,L); L+=['sub r1, r1, r0','sub r1, r1, #8','asr r1, r1, #2']
        mov_const('r2',0x00ffffff,L); L+=['and r1, r1, r2']; mov_const('r2',0xea000000,L); L+=['orr r1, r1, r2','str r1, [r0]','mcr p15, 0, r0, c7, c14, 1']
    call_abs(L,'r12',DST+FLUSH_OFF)
    # Enter the original reset path at 0 so the v41 reset trampoline (installed at vector 0x20 -> 0x103000) runs and restores its hardware configuration before jumping to 0x1800.
    jump_const(L,'r12',0)
    bm=asm('\n'.join(L),DST+MAIN_OFF); print('main len',len(bm)); assert len(bm)<=0x100, len(bm)
    put(MAIN_OFF,bm)
    # copy_group (packed delta table: count u32; entries gap u16/escape + len u8 + data)
    L=['push {r4-r11,lr}','ldr r10, [r0], #4','mov r9, #0','movw r7, #0xffff','cg_loop:','cmp r10, #0','beq cg_done',
       'ldrb r4, [r0], #1','ldrb r5, [r0], #1','orr r4, r4, r5, lsl #8','ldrb r5, [r0], #1','cmp r5, #0','bne cg_len_ok','ldrb r5, [r0], #1','ldrb r6, [r0], #1','orr r5, r5, r6, lsl #8','cg_len_ok:',
       'cmp r4, r7','bne cg_rel',
       'ldrb r4, [r0], #1','ldrb r6, [r0], #1','orr r4, r4, r6, lsl #8','ldrb r6, [r0], #1','orr r4, r4, r6, lsl #16','ldrb r6, [r0], #1','orr r4, r4, r6, lsl #24','mov r9, r4','b cg_have',
       'cg_rel:','add r9, r9, r4','cg_have:','mov r4, r9','add r11, r9, r5',
       'cg_copy:','ldrb r6, [r0], #1','strb r6, [r4], #1','subs r5, r5, #1','bne cg_copy',
       # Writes may hit live D-cache lines on real hardware; clean each touched line after writing.
       'bic r8, r9, #31','cg_clean:','mcr p15, 0, r8, c7, c14, 1','add r8, r8, #32','cmp r8, r11','blo cg_clean',
       'mov r9, r4','sub r10, r10, #1','b cg_loop','cg_done:','pop {r4-r11,pc}']
    bc=asm('\n'.join(L),DST+COPY_OFF); print('copy len',len(bc)); assert len(bc)<=0x100, len(bc)
    put(COPY_OFF,bc)
    # flush
    L=['mov r0, #0','dsb sy','mcr p15, 0, r0, c7, c5, 0','mcr p15, 0, r0, c7, c5, 6','mcr p15, 0, r0, c7, c5, 4','isb sy','bx lr']
    put(FLUSH_OFF,asm('\n'.join(L),DST+FLUSH_OFF))
    # clean_range(r0=start, r1=end_exclusive): clean+invalidate every touched D-cache line (32 B stride)
    L=['sub r1, r1, #1','bic r0, r0, #31','cr_loop:','mcr p15, 0, r0, c7, c14, 1','add r0, r0, #32','cmp r0, r1','bls cr_loop','bx lr']
    bc_clean=asm('\n'.join(L),DST+CLEAN_OFF)
    print('clean len',len(bc_clean)); assert len(bc_clean)<=0x30, len(bc_clean)
    put(CLEAN_OFF,bc_clean)
    # hook1: first execute the original BL 0x2278 that loads/decodes section4
    L=['push {r0-r3,r12,lr}']
    mov_const('r12',0x2278,L); L.append('blx r12'); L.append('str r0, [sp]')
    mark(L,0x11111111) if not os.environ.get('NO_H1_MARK') else None
    mov_const('r0',HOOK2_SITE,L); mov_const('r1',TR2,L); L+=['sub r1, r1, r0','sub r1, r1, #8','asr r1, r1, #2']; mov_const('r2',0x00ffffff,L); L+=['and r1, r1, r2']; mov_const('r2',0xea000000,L); L+=['orr r1, r1, r2','str r1, [r0]','mcr p15, 0, r0, c7, c14, 1']
    mov_const('r0',HOOK3_SITE,L); mov_const('r1',TR3,L); L+=['sub r1, r1, r0','sub r1, r1, #8','asr r1, r1, #2']; mov_const('r2',0x00ffffff,L); L+=['and r1, r1, r2']; mov_const('r2',0xea000000,L); L+=['orr r1, r1, r2','str r1, [r0]','mcr p15, 0, r0, c7, c14, 1']
    mov_const('r0',HOOK4_SITE,L); mov_const('r1',TR4,L); L+=['sub r1, r1, r0','sub r1, r1, #8','asr r1, r1, #2']; mov_const('r2',0x00ffffff,L); L+=['and r1, r1, r2']; mov_const('r2',0xea000000,L); L+=['orr r1, r1, r2','str r1, [r0]','mcr p15, 0, r0, c7, c14, 1']
    if not os.environ.get('SKIP_HOOK_PATCH'):
        mov_const('r0',tabs[1][0],L); call_abs(L,'r12',DST+COPY_OFF)
        call_abs(L,'r12',DST+FLUSH_OFF)
    mark(L,0x22222222) if not os.environ.get('NO_H1_MARK') else None
    L+=['pop {r0-r3,r12,lr}']; jump_const(L,'r12',HOOK1_SITE+4)
    bh1=asm('\n'.join(L),DST+H1_OFF); print('hook1 len',len(bh1)); assert len(bh1)<=0x120, len(bh1)
    put(H1_OFF,bh1)
    # hook2: install at 0x94d46c AFTER the async section5 decompression/BSS-clear wait completes (0x94d424..0x94d468).
    # v57: no group4 replay here; resources2 data is applied by hook4 after its own flash load.
    # The old site 0x94d3f0 ran immediately after starting hardware decompression; on real hardware it patched section5 before decompression finished, so the stock decompressor overwrote the patches afterward. Emulator completes too fast to expose this.
    L=['push {r0-r3,r12,lr}']; mark(L,0x33333333)
    mov_const('r0',tabs[2][0],L); call_abs(L,'r12',DST+COPY_OFF)
    call_abs(L,'r12',DST+FLUSH_OFF)
    mark(L,0x44444444)
    L+=['pop {r0-r3,r12,lr}','mov r0, r4']; jump_const(L,'r12',HOOK2_SITE+4)
    bh2=asm('\n'.join(L),DST+H2_OFF); print('hook2 len',len(bh2)); assert len(bh2)<=0x100, len(bh2)
    put(H2_OFF,bh2)
    # hook3: section6 raw loader 0x94d478 finishes copying flash offset 0x660000 size 0x5c0000 to 0x1980000
    # v57: no group4 replay here; hook4 already handles resources2 after load.
    # (overlay48/4a/4b) and returns through 0x94d558. Apply the overlay delta group here, after the load.
    # v45-v51 wrongly hooked 0x9b35b8 (an audio decoder loop), so the stock section6 load overwrote all overlay patches on real hardware.
    L=['push {r0-r3,r12,lr}']; mark(L,0x55555555)
    mov_const('r0',tabs[3][0],L); call_abs(L,'r12',DST+COPY_OFF)
    call_abs(L,'r12',DST+FLUSH_OFF)
    mark(L,0x5a17c0de)
    L+=['pop {r0-r3,r12,lr}','ldr r0, [r5, #0x18]']; jump_const(L,'r12',HOOK3_SITE+4)
    b3=asm('\n'.join(L),DST+H3_OFF)
    print('hook3 len',len(b3)); assert len(b3)<=0x80, len(b3)
    put(H3_OFF,b3)
    # hook4: after stock runtime reloads resources2 (section descriptor 2) from flash, re-apply the resources2 delta before returning.
    # v57: group4 is UI data only, so no full I-cache invalidate here; copy_group already cleaned dirty D-cache lines.
    L=['push {r0-r3,r12,lr}']; mark(L,0x486f6f6b)
    mov_const('r0',tabs[4][0],L); call_abs(L,'r12',DST+COPY_OFF)
    L+=['dsb sy','isb sy']  # resources2 is data only: no global I-cache invalidation
    L+=['pop {r0-r3,r12,lr}','sub sp, fp, #4','pop {fp, pc}']
    b4=asm('\n'.join(L),DST+H4_OFF)
    print('hook4 len',len(b4)); assert len(b4)<=0x80, len(b4)
    put(H4_OFF,b4)
    # zero v41-modified gap ranges before patching (gap RAM may be uninitialised)
    L=['movw r0, #0x380','movt r0, #0x1e00',f'mov r2, #{len(ZERO_RANGES)}','zg_next:','ldr r1, [r0], #4','ldr r3, [r0], #4','mov r12, #0','zg_loop:','cmp r1, r3','bhs zg_done','str r12, [r1], #4','b zg_loop','zg_done:','subs r2, r2, #1','bne zg_next','bx lr']
    put(ZERO_OFF,asm('\n'.join(L),DST+ZERO_OFF))
    zt=b''.join(struct.pack('<II',*r) for r in ZERO_RANGES)
    code[ZTAB:ZTAB+len(zt)]=zt

    # tables
    for (addr,tb) in tabs:
        off=addr-DST; code[off:off+len(tb)]=tb
    return bytes(code),tabs

def build():
    c=json.load(open(DATA/'boot-patch.generated.json'))
    units={u['name']:u for u in c['units']}
    a=open(INPUTS/'x100t_1.11.flat.bin','rb').read(); b=bytearray(open(BUILD/'v1.0.1'/'ffboot.bin','rb').read())
    b,lb_res=apply_live_badge_fix(b,KS)
    print('live badge patch stubs:',[(hex(x),len(y)) for x,y in lb_res])
    b,pb_res=apply_playback_fix(b,KS)
    print('playback patch stubs:',[(hex(x),len(y)) for x,y in pb_res])
    b=bytes(b)
    runs=[];i=0
    while i<len(a):
        if a[i]!=b[i]:
            j=i
            while j<len(a) and a[j]!=b[j]: j+=1
            runs.append((i,j-i,b[i:j])); i=j
        else:i+=1
    # Delta packing: merge runs separated by only 1-2 unchanged bytes.
    # The delta table costs 3 bytes of header per run (u16 gap + u8 len), so
    # carrying 1-2 literal bytes inside a run is cheaper and shrinks the
    # payload well under the X100T SD-boot loader's 0x20000 stage-3 limit.
    merged=[]
    for addr,length,data in runs:
        if merged:
            pa,pl,_=merged[-1]
            gap=addr-(pa+pl)
            if 0 < gap <= 2:
                end=addr+length
                merged[-1]=(pa,end-pa,b[pa:end])
                continue
        merged.append((addr,length,data))
    runs=merged
    entries=[[] for _ in range(5)]
    entries[0].append((0x20000,32,a[0x20000:0x20020]))
    for addr,length,data in runs:
        # v41 sets section_table[8]=1 because its full image is preloaded; on the small-card path that flag makes stock boot skip loading section5. Keep it 0 until hook2 fires after section5 is loaded.
        if addr==0x8a0008: continue
        if units['section4']['address']<=addr<units['section4']['address']+units['section4']['size']: g=1
        elif units['section5']['address']<=addr<units['section5']['address']+units['section5']['size']: g=2
        elif any(units[n]['address']<=addr<units[n]['address']+units[n]['size'] for n in ['overlay48','overlay4a','overlay4b']): g=3
        else: g=0
        entries[g].append((addr,length,data))
        # v41 appends its custom film/UI strings immediately after resources2 (0x4c3a98..0x4c40dd).
        # The stock raw resources2 loader loads full 0x20000 flash blocks through 0x4d0000, so those appended
        # strings are overwritten with stock zero padding on real hardware; replay them with the resources2
        # delta in hook4 (and the other hook sites) after every resources2 load.
        if (units['resources2']['address']<=addr<units['resources2']['address']+units['resources2']['size']
            or 0x4c3a98<=addr<0x4d0000
            or units['section_table']['address']<=addr<units['section_table']['address']+units['section_table']['size']): entries[4].append((addr,length,data))
    global STOCK_KEEP
    STOCK_KEEP={0x1d74:0xeb000172,0x1d80:0xeb00016f,0x1f84:0xebffff98}
    for addr,w in STOCK_KEEP.items(): entries[0].append((addr,4,struct.pack('<I',w)))
    # v41 NOPed the runtime resources2 loader call at 0x94e23c because its full flat image was preloaded. The small-card
    # path must restore stock `bl 0x94cc64` so section descriptor 2 is really read from flash into 0x130000; hook4 then
    # re-applies the resources2 delta after the load returns.
    entries[1].append((0x94e23c,4,b'\x88\xfa\xff\xeb'))
    entries[1].sort(key=lambda x:x[0])
    groups=[]
    for ent in entries:
        assert len(ent)<0x100000000
        tb=bytearray(struct.pack('<I',len(ent))); prev=0
        for addr,length,data in ent:
            assert len(data)<65536
            gap=addr-prev
            if 0<=gap<=0xfffe: tb+=struct.pack('<H',gap)
            else: tb+=struct.pack('<H',0xffff)
            if len(data)<=255: tb+=bytes([len(data)])
            else: tb+=b'\0'+struct.pack('<H',len(data))
            if not 0<=gap<=0xfffe: tb+=struct.pack('<I',addr)
            tb+=data; prev=addr+length
        groups.append(bytes(tb))
    payload,tabs=make_payload([bytes(g) for g in groups])
    open(BUILD/'v1.0.1'/'stage3_payload.bin','wb').write(payload)
    print('payload',len(payload),'sha256',hashlib.sha256(payload).hexdigest())
    # verify simulated table patching yields v41
    mem=bytearray(a)
    for zs,ze in ZERO_RANGES: mem[zs:ze]=b'\0'*(ze-zs)
    for tb_bytes in groups[:4]:
        cnt=struct.unpack_from('<I',tb_bytes,0)[0]; p=4; cur=0
        for _ in range(cnt):
            gap=struct.unpack_from('<H',tb_bytes,p)[0]; p+=2
            ln=tb_bytes[p]; p+=1
            if ln==0: ln=struct.unpack_from('<H',tb_bytes,p)[0]; p+=2
            if gap==0xffff: cur=struct.unpack_from('<I',tb_bytes,p)[0]; p+=4
            else: cur+=gap
            mem[cur:cur+ln]=tb_bytes[p:p+ln]; p+=ln; cur+=ln
        assert p==len(tb_bytes)
    expected=bytearray(b)
    expected[0x8a0008]=a[0x8a0008]  # kept stock 0 so stock boot still loads section5/overlays on demand
    for addr,w in STOCK_KEEP.items(): expected[addr:addr+4]=struct.pack('<I',w)
    expected[0x94e23c:0x94e240]=a[0x94e23c:0x94e240]  # restore stock resources2 runtime load call
    assert bytes(mem)==expected
    print('simulated apply all groups -> v1.0.1 (+ stock loader calls kept): OK')
    return payload,tabs
if __name__=='__main__':
    build(); sys.stdout.flush(); os._exit(0)
