#!/usr/bin/env python3
"""Mesh sizes of vanilla objects, read from Morrowind.bsa: the vertex bounds (x, y, z, in the object's own
frame, origin at 0) of every NiTriShapeData in the record's mesh. Shape transforms inside the NIF are ignored,
so a mesh built from moved sub-shapes reads only roughly, and heights are unreliable (barrel_01 reads
z 0..67 but stands 38 below its origin): check clearances in plan (x, y). Use it to space furniture and check clearances.

  python3 tools/meshbounds.py ex_h_trapdoor_01 furn_de_p_shelf_02 [more ids...]
"""
import glob, json, os, struct, sys

from tes3lib import CACHE, data_dirs, die


def find_bsa():
    """$MORROWIND_BSA, else Morrowind.bsa in one of openmw.cfg's data= folders."""
    if os.environ.get("MORROWIND_BSA"):
        return os.environ["MORROWIND_BSA"]
    for d in reversed(data_dirs()):
        if d.is_dir():
            for f in d.iterdir():
                if f.name.lower() == "morrowind.bsa":
                    return str(f)
    die("Morrowind.bsa not found in openmw.cfg's data= folders; set MORROWIND_BSA=/path/to/Morrowind.bsa")


def bsa_files(path=None):
    """{lower-case path inside the archive: bytes} of a TES3 BSA."""
    d = open(path or find_bsa(), "rb").read()
    _, hash_off, n = struct.unpack_from("<III", d, 0)
    sizes = [struct.unpack_from("<II", d, 12 + 8 * i) for i in range(n)]
    names = [struct.unpack_from("<I", d, 12 + 8 * n + 4 * i)[0] for i in range(n)]
    nbase, data = 12 + 12 * n, 12 + hash_off + 8 * n
    out = {}
    for i, (size, off) in enumerate(sizes):
        s = nbase + names[i]
        out[d[s:d.index(b"\0", s)].decode("latin1").lower()] = d[data + off:data + off + size]
    return out


def bounds(nif):
    """((x0, y0, z0), (x1, y1, z1)) over the NIF's vertices, or None."""
    lo, hi, tag, i = [1e9] * 3, [-1e9] * 3, struct.pack("<I", 14) + b"NiTriShapeData", 0
    while (i := nif.find(tag, i)) >= 0:
        p = i + len(tag)
        nv, has = struct.unpack_from("<HI", nif, p)
        for k in range(nv if has else 0):
            v = struct.unpack_from("<3f", nif, p + 6 + 12 * k)
            lo, hi = [min(a, b) for a, b in zip(lo, v)], [max(a, b) for a, b in zip(hi, v)]
        i = p
    return (tuple(lo), tuple(hi)) if lo[0] < 1e9 else None


def main():
    found = glob.glob(str(CACHE / "Morrowind-*.json"))
    if not found:
        die("Morrowind.esm isn't converted yet: run `python3 tools/ids.py build` first")
    masters = json.load(open(found[0]))
    by = {r["id"].lower(): r for r in masters if "id" in r}
    files = bsa_files()
    for rid in sys.argv[1:]:
        rec = by.get(rid.lower())
        mesh = rec and rec.get("mesh")
        nif = mesh and files.get("meshes\\" + mesh.lower())
        b = nif and bounds(nif)
        if not b:
            print(f"{rid}: no mesh found ({mesh})")
            continue
        (x0, y0, z0), (x1, y1, z1) = b
        print(f"{rid:32s} {x1 - x0:5.0f} x {y1 - y0:5.0f} x {z1 - z0:5.0f}   x {x0:.0f}..{x1:.0f}  y {y0:.0f}..{y1:.0f}"
              f"  z {z0:.0f}..{z1:.0f}   ({mesh})")


if __name__ == "__main__":
    main()
