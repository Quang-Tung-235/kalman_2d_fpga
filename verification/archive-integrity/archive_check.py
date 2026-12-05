#!/usr/bin/env python3
"""Archive integrity (GATE-00). READ-ONLY on archive/.

  generate : write manifest (only if it does not exist, unless --force-new is given
             and the old manifest is kept as evidence)
  verify   : compare archive/ with manifest, exit 1 on any difference
"""
import hashlib, json, os, stat, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCH = ROOT / "archive" / "v1_baseline"
MAN = Path(__file__).resolve().parent / "manifest_v1_baseline.json"


def scan():
    out = {}
    for dp, dns, fns in os.walk(ARCH, followlinks=False):
        dns.sort()
        for name in sorted(dns + fns):
            p = Path(dp) / name
            rel = str(p.relative_to(ROOT))
            st = p.lstat()
            if stat.S_ISLNK(st.st_mode):
                out[rel] = {"type": "symlink", "target": os.readlink(p)}
            elif stat.S_ISDIR(st.st_mode):
                out[rel] = {"type": "dir", "mode": oct(st.st_mode & 0o7777)}
            else:
                h = hashlib.sha256()
                with open(p, "rb") as f:
                    for b in iter(lambda: f.read(1 << 20), b""):
                        h.update(b)
                out[rel] = {"type": "file", "size": st.st_size,
                            "mode": oct(st.st_mode & 0o7777), "sha256": h.hexdigest()}
    return out


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "verify"
    if cmd == "generate":
        if MAN.exists():
            print(f"manifest exists: {MAN} (refusing to overwrite)"); return 2
        data = scan()
        MAN.write_text(json.dumps({"generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                   "root": str(ARCH.relative_to(ROOT)),
                                   "entries": data}, indent=1, sort_keys=True))
        n = sum(1 for v in data.values() if v["type"] == "file")
        print(f"manifest written: {len(data)} entries, {n} files"); return 0
    ref = json.loads(MAN.read_text())["entries"]
    cur = scan()
    missing = sorted(set(ref) - set(cur)); added = sorted(set(cur) - set(ref))
    changed = sorted(k for k in set(ref) & set(cur) if ref[k] != cur[k])
    ok = not (missing or added or changed)
    print(f"GATE-00 archive integrity: {'PASS' if ok else 'FAIL'} "
          f"({len(cur)} entries; missing={len(missing)} added={len(added)} changed={len(changed)})")
    for tag, lst in (("MISSING", missing), ("ADDED", added), ("CHANGED", changed)):
        for k in lst[:50]:
            print(f"  {tag}: {k}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
