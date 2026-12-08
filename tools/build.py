#!/usr/bin/env python3
"""Build an .omwaddon from a short TOML spec: generates ids, links prev_id, fills the header,
lints, converts with tes3conv and verifies the round trip.

usage: build.py <mod.toml> [--out-dir DIR] [--data DIR] [--no-lint] [--json-only]
Writes <name>.json (the tes3conv source) and <name>.omwaddon next to the spec (or --out-dir).
The previous .omwaddon is kept as <name>.omwaddon.bak.

Spec reference: see docs/build-spec.md (and docs/build-example.toml for a working example).
"""
import argparse, hashlib, json, re, shlex, shutil, sys, tomllib
from pathlib import Path
from tes3lib import (COMPARISONS, DEFAULT_MASTERS, EMPTY_BLOB, VAR_FUNC, FUNCTIONS, Lookup, die,
                     find_plugin, load_json, master_indexes, run_tes3conv)
import lint as linter

ID_FILTERS = {"journal": "Journal", "global": "Global", "local": "Local", "notlocal": "NotLocal",
              "item": "Item", "dead": "Dead", "notid": "NotId", "notfaction": "NotFaction",
              "notclass": "NotClass", "notrace": "NotRace", "notcell": "NotCell"}
FIXED_FUNC = {"Journal": "JournalType", "Item": "ItemType", "Dead": "DeadType", "NotId": "NotIdType",
              "NotFaction": "NotFaction", "NotClass": "NotClass", "NotRace": "NotRace", "NotCell": "NotCell"}
FUNC_CI = {f.lower(): f for f in FUNCTIONS}
INFO_KEYS = {"id", "text", "if", "script", "actor", "race", "class", "faction", "cell", "pc_faction",
             "rank", "pc_rank", "sex", "disposition", "sound", "deleted", "after", "quest_state", "comment"}
TIER_KEYS = {"tiers", "tier_ids"}
TIERS = (25, 50, 75, 100, 125)  # % of the base price; the tier global holds the index (3 = 100%)
ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen").split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


class Ctx:
    def __init__(self, spec, lookup):
        self.spec, self.L = spec, lookup
        self.mod = spec["mod"]["name"]
        self.used_ids = set()
        self.local_types = {}

    def new_id(self, *parts):
        """Deterministic 19-digit numeric info id from content; stable across rebuilds."""
        n = 0
        while True:
            h = hashlib.sha1("\x1f".join([self.mod, *map(str, parts), str(n)]).encode()).hexdigest()
            iid = str(int(h, 16) % 10**19).rjust(19, "1")
            if iid not in self.used_ids and not self.L.info(iid):
                self.used_ids.add(iid)
                return iid
            n += 1

    def global_type(self, gid):
        for g in self.spec.get("global", []):
            if g["id"].lower() == gid.lower():
                return g.get("type", "Short")
        return self.L.global_type(gid)


def num(tok):
    try:
        return int(tok), "Integer"
    except ValueError:
        return float(tok), "Float"


def words(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return ONES[n // 100] + " hundred" + (" " + words(n % 100) if n % 100 else "")
    return words(n // 1000) + " thousand" + (" " + words(n % 1000) if n % 1000 else "")


def tier_price(base, pct):
    return max(1, int(base * pct / 100 + 0.5))


def expand_tiers(i, where):
    """An info with tiers = "<global>" becomes one copy per tier: {25} in text/if/script is the
    scaled price, {25:words} / {25:Words} the price in words; each copy gets 'Global <g> == k'."""
    if "tiers" not in i:
        return [i]
    ids = i.get("tier_ids") or [None] * len(TIERS)
    if len(ids) != len(TIERS):
        die(f"{where}: tier_ids needs {len(TIERS)} ids")
    if i.get("id") and not i.get("tier_ids"):
        ids = list(ids)
        ids[TIERS.index(100)] = i["id"]

    def fill(text, pct):
        def sub(m):
            p = tier_price(int(m.group(1)), pct)
            if not m.group(2):
                return str(p)
            w = words(p)
            return w[0].upper() + w[1:] if m.group(2) == ":Words" else w
        return re.sub(r"\{(\d+)(:words|:Words)?\}", sub, text)

    out = []
    for k, pct in enumerate(TIERS):
        c = {key: v for key, v in i.items() if key not in TIER_KEYS and key != "id"}
        conds = c.get("if", [])
        conds = [conds] if isinstance(conds, str) else conds
        c["if"] = [fill(x, pct) for x in conds] + [f"Global {i['tiers']} == {k}"]
        for key in ("text", "script"):
            if key in c:
                c[key] = fill(c[key], pct)
        if ids[k]:
            c["id"] = ids[k]
        out.append(c)
    return out


def parse_filter(expr, index, ctx, where):
    """'Choice == 1', 'Journal my_quest >= 10', 'Item Gold_001 >= 100', 'NotId "larrius varro"',
    'Global my_glob != 0', 'Local timer > 10.0', 'PcLevel >= 5', 'Dead some_npc > 0'."""
    try:
        t = shlex.split(expr)
    except ValueError as e:
        die(f"{where}: bad condition {expr!r}: {e}")
    if not t:
        die(f"{where}: empty condition")
    kind = t[0].lower()
    if kind in ID_FILTERS:
        ft = ID_FILTERS[kind]
        if len(t) == 2 and ft.startswith("Not") and ft != "NotLocal":
            t += ["==", "1"]
        if len(t) != 4:
            die(f"{where}: expected '{t[0]} <id> <op> <value>', got {expr!r}")
        rid, op, v = t[1], t[2], t[3]
        val, vt = num(v)
        if ft == "Global":
            gtype = ctx.global_type(rid) or die(f"{where}: global '{rid}' not defined in spec or masters")
            fn = VAR_FUNC[gtype]
        elif ft in ("Local", "NotLocal"):
            fn = VAR_FUNC["Float" if vt == "Float" else ctx.local_types.get(rid.lower(), "Short")]
        else:
            fn = FIXED_FUNC[ft]
        if fn == "Global":
            val, vt = float(val), "Float"
        elif vt == "Float":
            die(f"{where}: {expr!r} needs an integer value")
    else:
        if len(t) != 3:
            die(f"{where}: expected '<Function> <op> <value>', got {expr!r}")
        fn = FUNC_CI.get(kind) or die(f"{where}: unknown condition function '{t[0]}'")
        ft, rid, op = "Function", "", t[1]
        val, vt = num(t[2])
    if op not in COMPARISONS:
        die(f"{where}: bad operator {op!r} (use {' '.join(COMPARISONS)})")
    return {"index": index, "filter_type": ft, "function": fn, "comparison": COMPARISONS[op],
            "id": rid, "value": {"type": vt, "data": val}}


def make_info(i, dial_id, dtype, ctx, where, prev_id):
    unknown = set(i) - INFO_KEYS - TIER_KEYS
    if unknown:
        die(f"{where}: unknown keys {sorted(unknown)} (allowed: {sorted(INFO_KEYS)})")
    conds = i.get("if", [])
    if isinstance(conds, str):
        conds = [conds]
    if len(conds) > 6:
        die(f"{where}: at most 6 conditions")
    filters = [parse_filter(c, n, ctx, where) for n, c in enumerate(conds)]
    script = i.get("script", "").strip("\n")
    sex = i.get("sex", "Any").capitalize()
    if sex not in ("Any", "Male", "Female"):
        die(f"{where}: sex must be Any/Male/Female")
    iid = i.get("id") or ctx.new_id(dial_id.lower(), i.get("text", ""), json.dumps(filters),
                                    i.get("actor", ""), i.get("faction", ""), i.get("class", ""),
                                    i.get("cell", ""), script)
    ctx.used_ids.add(iid)
    r = {"type": "DialogueInfo", "flags": "DELETED" if i.get("deleted") else "", "id": iid,
         "prev_id": prev_id, "next_id": "",
         "data": {"dialogue_type": dtype, "disposition": i.get("disposition", 0),
                  "speaker_rank": i.get("rank", -1), "speaker_sex": sex, "player_rank": i.get("pc_rank", -1)},
         "speaker_id": i.get("actor", ""), "speaker_race": i.get("race", ""),
         "speaker_class": i.get("class", ""), "speaker_faction": i.get("faction", ""),
         "speaker_cell": i.get("cell", ""), "player_faction": i.get("pc_faction", ""),
         "sound_path": i.get("sound", ""), "text": i.get("text", ""), "filters": filters,
         "script_text": script}
    if i.get("quest_state"):
        r["quest_state"] = i["quest_state"]
    return r


def resolve_after(after, dial_id, ctx, where):
    """'' / 'top' -> top of list; 'end' -> after the last master info; else a master info id."""
    if after in ("", "top", None):
        return ""
    if after == "end":
        return ctx.L.last_info(dial_id) or ""
    inf = ctx.L.info(after)
    if not inf:
        die(f"{where}: after={after} is not an info id in the masters")
    if inf[0] != dial_id.lower():
        die(f"{where}: after={after} belongs to dialogue '{inf[0]}', not '{dial_id}'")
    return after


def build_records(spec, ctx):
    m = spec["mod"]
    masters = m.get("masters", DEFAULT_MASTERS)
    hdr_masters = []
    for name in masters:
        p = find_plugin(name, spec["_data"]) or die(f"master {name} not found in openmw.cfg data dirs")
        hdr_masters.append([p.name, p.stat().st_size])
    recs = [{"type": "Header", "flags": "", "version": 1.3, "file_type": "Esp",
             "author": m.get("author", ""), "description": m.get("description", ""),
             "num_objects": 0, "masters": hdr_masters}]

    for g in spec.get("global", []):
        gt = g.get("type", "Short")
        if gt not in VAR_FUNC:
            die(f"global {g['id']}: type must be Short/Long/Float")
        recs.append({"type": "GlobalVariable", "flags": "", "id": g["id"],
                     "value": {"type": gt, "data": float(g.get("value", 0)) if gt == "Float" else int(g.get("value", 0))}})

    for s in spec.get("script", []):
        text = s["text"].strip("\n")
        if not re.match(r"\s*begin\s", text, re.I):
            text = f"Begin {s['id']}\n\n{text}\n\nEnd"
        for typ, var in re.findall(r"^\s*(short|long|float)\s+(\w+)", text, re.I | re.M):
            ctx.local_types[var.lower()] = typ.capitalize()
        recs.append({"type": "Script", "flags": "", "id": s["id"],
                     "header": {"num_shorts": 0, "num_longs": 0, "num_floats": 0,
                                "bytecode_length": 0, "variables_length": 0},
                     "variables": EMPTY_BLOB, "bytecode": EMPTY_BLOB,
                     "text": text.replace("\r\n", "\n").replace("\n", "\r\n")})
        if s.get("start"):
            recs.append({"type": "StartScript", "flags": "", "id": s["id"], "script": s["id"]})

    recs.extend(spec.get("record", []))
    for inc in m.get("include", []):
        recs.extend(load_json(Path(spec["_dir"]) / inc))

    # dialogues: group blocks by id, keep first-seen order
    blocks = {}
    for d in spec.get("dialogue", []):
        blocks.setdefault(d["id"].lower(), []).append(("dialogue", d))
    for q in spec.get("quest", []):
        blocks.setdefault(q["id"].lower(), []).append(("quest", q))

    for key, items in blocks.items():
        first_kind, first = items[0]
        dtype = "Journal" if first_kind == "quest" else first.get("type", "Topic").capitalize()
        did = first["id"]
        master = ctx.L.dialogue(did)
        if master and master["type"] != dtype:
            die(f"dialogue '{did}' is a {master['type']} in the masters, not {dtype}")
        if master:
            did = master["id"]  # keep the master's capitalisation
        recs.append({"type": "Dialogue", "flags": "", "id": did, "dialogue_type": dtype})
        infos = []
        for kind, blk in items:
            where = f"{dtype} '{did}'"
            prev = resolve_after(blk.get("after"), did, ctx, where)
            if kind == "quest":
                entries = []
                if blk.get("name"):
                    entries.append({"text": blk["name"], "disposition": 0, "quest_state": "Name"})
                for st in blk.get("stage", []):
                    e = {"text": st["text"], "disposition": st["index"]}
                    if st.get("finished"):
                        e["quest_state"] = "Finished"
                    elif st.get("restart"):
                        e["quest_state"] = "Restart"
                    if st.get("id"):
                        e["id"] = st["id"]
                    entries.append(e)
            else:
                entries = blk.get("info", [])
            for n, entry in enumerate(entries):
                for e in expand_tiers(entry, f"{where} info #{n + 1}"):
                    info = make_info(e, did, dtype, ctx, f"{where} info #{n + 1}", prev)
                    infos.append(info)
                    prev = info["id"]
        for a, b in zip(infos, infos[1:]):
            if b["prev_id"] == a["id"]:
                a["next_id"] = b["id"]
        recs.extend(infos)

    recs[0]["num_objects"] = len(recs) - 1
    return recs


def canon(records):
    def one(r):
        if r.get("type") == "PathGrid" and isinstance(r.get("connections"), str):
            # zstd blob: tes3conv re-compresses it with its own settings, so compare the decoded bytes
            import base64
            from compression import zstd
            r = dict(r, connections=zstd.decompress(base64.b64decode(r["connections"])).hex())
        return json.dumps(r, sort_keys=True)
    return sorted(one(r) for r in records)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out-dir")
    ap.add_argument("--data", action="append", default=[], type=Path,
                    help="extra dir to search for masters, e.g. a mod that isn't in openmw.cfg (repeatable)")
    ap.add_argument("--no-lint", action="store_true")
    ap.add_argument("--json-only", action="store_true", help="write the JSON, skip tes3conv")
    a = ap.parse_args()
    sp = Path(a.spec)
    spec = tomllib.loads(sp.read_text())
    spec["_dir"] = str(sp.resolve().parent)
    spec["_data"] = a.data
    if "mod" not in spec or "name" not in spec["mod"]:
        die("spec needs [mod] name = \"...\"")
    mix, missing = master_indexes(spec["mod"].get("masters", DEFAULT_MASTERS), a.data)
    if missing:
        die(f"masters not found: {missing}")
    ctx = Ctx(spec, Lookup(mix))
    records = build_records(spec, ctx)

    out = Path(a.out_dir or sp.parent)
    out.mkdir(parents=True, exist_ok=True)
    name = spec["mod"]["name"]
    js, addon = out / f"{name}.json", out / f"{name}.omwaddon"
    js.write_text(json.dumps(records, indent=2, ensure_ascii=False))
    print(f"wrote {js} ({len(records) - 1} records)")

    errors = 0
    if not a.no_lint:
        rep = linter.Report(quiet=True)
        linter.lint(records, rep, spec["mod"].get("prefix"), js.name, a.data)
        errors = rep.print()
        sys.stdout.flush()
    if a.json_only:
        sys.exit(1 if errors else 0)
    if errors:
        die("lint errors: not converting (fix them or use --no-lint)")

    if addon.exists():
        shutil.copy2(addon, addon.with_suffix(".omwaddon.bak"))
    run_tes3conv(js, addon)
    back = out / f".{name}.roundtrip.json"
    run_tes3conv(addon, back)
    same = canon(load_json(back)) == canon(records)
    back.unlink()
    if not same:
        die(f"round trip mismatch: {addon} does not decode back to {js}")
    print(f"built {addon} (round trip OK)")


if __name__ == "__main__":
    main()
