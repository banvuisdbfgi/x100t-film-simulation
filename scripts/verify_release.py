#!/usr/bin/env python3
"""Verify build outputs and the packaged SD-card zip against v1.0.0 known-good hashes."""
import hashlib, json, sys, zipfile
from pathlib import Path
from paths import ROOT, BUILD

EXPECT = {
    "build/v1.0.0/ffboot.bin": (32768000, "e57494a536ce402c3c8355d5a4404f74c6007d2509b219321419e21ceb79ad80"),
    "build/v1.0.0/stage3_payload.bin": (116768, "5d10ef0cab58ee0f9438399607fcd1434aaffa9f4d2fb890f8566b7c26b8de9f"),
    "vendor/sd-boot-0.3.1/ffboot.bin": (1488, "a74569eb3ca2a8b58ba4ac023c8b39707c25619cc10a4ef30c70acf59114ea3e"),
    "vendor/sd-boot-0.3.1/ffsys.bin": (1024, "385b6ae154b9b805802f52ee9c2ee7291bcdcb752a57ed40e7cda1d5f73c3765"),
    "vendor/sd-boot-0.3.1/FM_EXR2.BIN": (56476, "8a73a2988c83d6940d37d3174412a00df1e3493650c42fed271427ca2a0fc500"),
    "docs/说明.txt": (1792, "93c5801ff880f823a58f6adfb3735c30d13a087df18bcff7746e3a129f317752"),
}
ZIP_NAME = "X100T_v1.0.0.zip"
ZIP_FILES = {
    "ffboot.bin": EXPECT["vendor/sd-boot-0.3.1/ffboot.bin"][1],
    "ffsys.bin": EXPECT["vendor/sd-boot-0.3.1/ffsys.bin"][1],
    "FM_EXR2.BIN": EXPECT["vendor/sd-boot-0.3.1/FM_EXR2.BIN"][1],
    "说明.txt": EXPECT["docs/说明.txt"][1],
    "FUJIMOD/SYSTEM/STORE/5D10EF0C.AB5": EXPECT["build/v1.0.0/stage3_payload.bin"][1],
    "FUJIMOD/SYSTEM/X100T111/A.JSN": "3403786419f1336df3a8c2994e0998e47bf30a60ada25c3ec73e734f2c155170",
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
