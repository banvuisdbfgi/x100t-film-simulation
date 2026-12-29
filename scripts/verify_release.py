#!/usr/bin/env python3
"""Verify build outputs and the packaged SD-card zip against v1.0.1 known-good hashes."""
import hashlib, json, sys, zipfile
from pathlib import Path
from paths import ROOT, BUILD

EXPECT = {
    "build/v1.0.1/ffboot.bin": (32768000, "37b8f3b4b456808bea600d8c4f1dad31f40500891e3a7349a179d436a3186736"),
    "build/v1.0.1/stage3_payload.bin": (117324, "b7b609b5bdd8836195af68765008c3a0251201b0c8239f8fbdda7a2b5b263a64"),
    "vendor/sd-boot-0.3.1/ffboot.bin": (1488, "a74569eb3ca2a8b58ba4ac023c8b39707c25619cc10a4ef30c70acf59114ea3e"),
    "vendor/sd-boot-0.3.1/ffsys.bin": (1024, "385b6ae154b9b805802f52ee9c2ee7291bcdcb752a57ed40e7cda1d5f73c3765"),
    "vendor/sd-boot-0.3.1/FM_EXR2.BIN": (56476, "8a73a2988c83d6940d37d3174412a00df1e3493650c42fed271427ca2a0fc500"),
    "docs/说明.txt": (1664, "b2cc2fc5450c0faa749d45030ebccd3c5a113ccf25bfd8055621f75f8ac297f9"),
}
ZIP_NAME = "X100T_v1.0.1.zip"
ZIP_FILES = {
    "ffboot.bin": EXPECT["vendor/sd-boot-0.3.1/ffboot.bin"][1],
    "ffsys.bin": EXPECT["vendor/sd-boot-0.3.1/ffsys.bin"][1],
    "FM_EXR2.BIN": EXPECT["vendor/sd-boot-0.3.1/FM_EXR2.BIN"][1],
    "说明.txt": EXPECT["docs/说明.txt"][1],
    "FUJIMOD/SYSTEM/STORE/B7B609B5.BDD": EXPECT["build/v1.0.1/stage3_payload.bin"][1],
    "FUJIMOD/SYSTEM/X100T111/A.JSN": "fdbc712abefdb2b167c27962cc5352abf40c950a941d009312b45fa069b38322",
    "FUJIMOD/SYSTEM/X100T111/STATE.JSN": "c2e6072c0c6f5a5cded374cc16ad125d48da57d364c9d1126702361f99971053",
}

def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    ok = True
    for rel, (size, sha) in EXPECT.items():
        p = ROOT / rel
        if not p.exists():
            print("MISSING", rel); ok = False; continue
        data = p.read_bytes()
        good = len(data) == size and hashlib.sha256(data).hexdigest() == sha
        print("PASS" if good else "FAIL", rel, len(data))
        ok &= good
    zpath = BUILD / "dist" / ZIP_NAME
    if not zpath.exists():
        print("MISSING", zpath); ok = False
    else:
        with zipfile.ZipFile(zpath) as z:
            names = z.namelist()
            for name, sha in ZIP_FILES.items():
                if name not in names:
                    print("FAIL zip missing", name); ok = False; continue
                got = hashlib.sha256(z.read(name)).hexdigest()
                good = got == sha
                print("PASS" if good else "FAIL", "zip:" + name, len(z.read(name)))
                ok &= good
            if any(x in names for x in ("FUJIMOD/SYSTEM/STORE/ED00EF01.228","FUJIMOD/SYSTEM/STORE/32889F02.140","FUJIMOD/SYSTEM/STORE/FA3C3898.FD6")):
                print("FAIL old payload present in zip"); ok = False
        print("zip", zpath.stat().st_size, sha_file(zpath))
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
