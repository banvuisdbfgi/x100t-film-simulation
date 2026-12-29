#!/usr/bin/env python3
"""Assemble the v1.0.1 SD-card folder and zip from build outputs + vendor files."""
import hashlib, json, shutil, zipfile
from pathlib import Path
from paths import ROOT, BUILD

VENDOR = ROOT / "vendor" / "sd-boot-0.3.1"
DOC = ROOT / "docs" / "说明.txt"
STATE = '{"a":{"gen":1,"attempts":0,"confirmed":false},"b":{"gen":-1,"attempts":0,"confirmed":false},"stage2":{"attempts":0,"confirmed":false}}'

def main():
    payload = (BUILD / "v1.0.1" / "stage3_payload.bin").read_bytes()
    sha = hashlib.sha256(payload).hexdigest()
    store_name = sha[:8].upper() + "." + sha[8:11].upper()
    out = BUILD / "dist" / "X100T_v1.0.1"
    if out.exists():
        shutil.rmtree(out)
    (out / "FUJIMOD" / "SYSTEM" / "STORE").mkdir(parents=True)
    (out / "FUJIMOD" / "SYSTEM" / "X100T111").mkdir(parents=True)
    for name in ("ffboot.bin", "ffsys.bin", "FM_EXR2.BIN"):
        shutil.copyfile(VENDOR / name, out / name)
    shutil.copyfile(DOC, out / "说明.txt")
    (out / "FUJIMOD" / "SYSTEM" / "STORE" / store_name).write_bytes(payload)
    a_jsn = json.dumps({"gen": 1, "version": "0.1.0",
                        "fs": {"/boot/fujimod.bin": sha}}, separators=(",", ":"))
    (out / "FUJIMOD" / "SYSTEM" / "X100T111" / "A.JSN").write_text(a_jsn, encoding="utf-8")
    (out / "FUJIMOD" / "SYSTEM" / "X100T111" / "STATE.JSN").write_text(STATE, encoding="utf-8")

    zpath = BUILD / "dist" / "X100T_v1.0.1.zip"
    dirs = ["FUJIMOD/", "FUJIMOD/SYSTEM/", "FUJIMOD/SYSTEM/STORE/",
            "FUJIMOD/SYSTEM/X100T111/"]
    files = ["ffboot.bin", "ffsys.bin", "FM_EXR2.BIN", "说明.txt",
             f"FUJIMOD/SYSTEM/STORE/{store_name}",
             "FUJIMOD/SYSTEM/X100T111/A.JSN",
             "FUJIMOD/SYSTEM/X100T111/STATE.JSN"]
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for d in dirs:
            zi = zipfile.ZipInfo(d, date_time=(2026, 12, 25, 0, 0, 0)); z.writestr(zi, b"")
        for f in files:
            z.write(out / f, arcname=f)
    print("payload", len(payload), "sha256", sha)
    print("store", store_name)
    print("outdir", out)
    print("zip", zpath, zpath.stat().st_size,
          hashlib.sha256(zpath.read_bytes()).hexdigest())

if __name__ == "__main__":
    main()
