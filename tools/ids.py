#!/usr/bin/env python3
"""Find record IDs in the base game (or any plugin) without reading huge JSON.

usage:
  ids.py build [plugin ...]            convert + index plugins (default: Morrowind/Tribunal/Bloodmoon)
  ids.py find REGEX [-t TYPE] [-p PLUGIN ...]   search ids and names (case-insensitive)
  ids.py path [plugin]                 print the cached JSON path (for topic.py or ad-hoc python)

TYPE matches the tes3conv record type (Npc, Faction, Class, Race, MiscItem, Book, Script,
GlobalVariable, Cell, ...) or "Dialogue" / "Dialogue:Journal" / "Dialogue:Topic" / "Dialogue:Greeting".
Examples:
  ids.py find '^gold_' -t MiscItem
  ids.py find 'imperial cult|temple' -t Faction
  ids.py find caius -t Npc
  ids.py find '^balmora' -t Cell
"""
import argparse, re, sys
from tes3lib import DEFAULT_MASTERS, cached_json, die, find_plugin, plugin_index


def indexes(plugins):
    out = []
    for name in plugins or DEFAULT_MASTERS:
        p = find_plugin(name)
        if p is None:
            die(f"plugin not found in openmw.cfg data dirs: {name}")
        out.append((p.name, plugin_index(p)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("plugins", nargs="*")
    f = sub.add_parser("find"); f.add_argument("regex"); f.add_argument("-t", "--type")
    f.add_argument("-p", "--plugin", action="append"); f.add_argument("-n", type=int, default=60)
    pa = sub.add_parser("path"); pa.add_argument("plugin", nargs="?", default="Morrowind.esm")
    a = ap.parse_args()

    if a.cmd == "build":
        for name, idx in indexes(a.plugins):
            n = sum(len(v) for v in idx["records"].values())
            print(f"{name}: {n} records, {len(idx['dialogues'])} dialogues, {len(idx['infos'])} infos")
        return
    if a.cmd == "path":
        p = find_plugin(a.plugin) or die(f"not found: {a.plugin}")
        print(cached_json(p))
        return

    rx = re.compile(a.regex, re.I)
    want = a.type.lower() if a.type else None
    hits = 0
    for name, idx in indexes(a.plugin):
        rows = []
        for t, ids in idx["records"].items():
            if want and t.lower() != want:
                continue
            rows += [(t, i, n) for i, n in ids.items() if rx.search(i) or rx.search(n)]
        for d, v in idx["dialogues"].items():
            t = f"Dialogue:{v['type']}"
            if want and want not in ("dialogue", t.lower()):
                continue
            if rx.search(d):
                rows.append((t, v["id"], f"{len(idx['order'][d])} infos"))
        if not want or want == "cell":
            rows += [("Cell", c, "") for c in sorted(set(idx["cells"])) if rx.search(c)]
        for t, i, n in sorted(rows):
            if hits >= a.n:
                print(f"... more results, narrow the regex or raise -n", file=sys.stderr)
                return
            print(f"{name}\t{t}\t{i}\t{n if n != i else ''}")
            hits += 1
    if not hits:
        print("no matches", file=sys.stderr)


if __name__ == "__main__":
    main()
