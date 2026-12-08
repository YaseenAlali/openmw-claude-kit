#!/usr/bin/env python3
"""Check a plugin (tes3conv JSON, .omwaddon or .esp) for mistakes that fail silently in game.

usage: lint.py <mod.json|mod.omwaddon> [--prefix alms_] [--quiet]

Checks against the plugin itself + its masters (auto-converted and cached):
  header masters / num_objects, duplicate ids, info placement (prev_id), vanilla overrides and
  dirty edits, filter shapes and referenced ids (quests, globals, items, actors, factions,
  classes, races, cells), speaker fields, Choice consistency, journals, scripts and start
  scripts, and ids used in result scripts (AddTopic, Journal, StartScript, AddItem, factions...).
Exit code: 1 if any ERROR, else 0.
"""
import argparse, base64, re, sys
from pathlib import Path
from tes3lib import (ACTOR_TYPES, COMPARISONS, FUNC_VAR, FUNCTIONS, VAR_FUNC, ITEM_TYPES, Lookup, build_index,
                     cached_json, find_plugin, info_hash, load_json, master_indexes)

try:
    from compression import zstd
except ImportError:
    zstd = None

ANY_OBJECT = None  # sentinel for Lookup.any_record


class Report:
    def __init__(self, quiet):
        self.rows, self.quiet, self.missing_masters = [], quiet, []

    def __call__(self, level, where, msg):
        if self.missing_masters and level == "ERROR" and "does not exist" in msg:
            level, msg = "WARN", msg + f" (unverifiable: {', '.join(self.missing_masters)} missing)"
        self.rows.append((level, where, msg))

    def print(self):
        order = {"ERROR": 0, "WARN": 1, "INFO": 2}
        for lvl, where, msg in sorted(self.rows, key=lambda r: order[r[0]]):
            if self.quiet and lvl == "INFO":
                continue
            print(f"{lvl:5} {where}: {msg}")
        n = {k: sum(1 for r in self.rows if r[0] == k) for k in order}
        print(f"-- {n['ERROR']} errors, {n['WARN']} warnings, {n['INFO']} notes")
        return n["ERROR"]


def script_refs(text):
    """(kind, id, extra) references found in mwscript source (result or Script text)."""
    refs = []
    q = r'"([^"]+)"|([\w\'\-]+)'
    st = r"(?:^|->|\bthen\b|\belse\b)\s*"  # a command starts a statement or follows ->
    for line in text.splitlines():
        code = line.split(";", 1)[0]
        if not code.strip():
            continue
        for m in re.finditer(st + r"addtopic\s*,?\s*(?:" + q + ")", code, re.I):
            refs.append(("topic", m.group(1) or m.group(2), None))
        for m in re.finditer(st + r"journal\s*,?\s*(?:" + q + r")\s*,?\s*(-?\d+)", code, re.I):
            refs.append(("journal", m.group(1) or m.group(2), int(m.group(3))))
        for m in re.finditer(st + r"(?:startscript|stopscript)\s*,?\s*(?:" + q + ")", code, re.I):
            refs.append(("script", m.group(1) or m.group(2), None))
        for m in re.finditer(st + r"(?:additem|removeitem|equip|drop)\s*,?\s*(?:" + q + ")", code, re.I):
            refs.append(("item", m.group(1) or m.group(2), None))
        for m in re.finditer(st + r"(?:modpcfacrep|pcjoinfaction|pcraiserank|pclowerrank|pcexpell|pcclearexpelled|"
                             r"getpcrank|setpcfacrep|getpcfacrep|modfactionreaction|setfactionreaction)\b(.*)", code, re.I):
            for fm in re.finditer(r'"([^"]+)"|\b([A-Za-z_][\w\']*)\b', m.group(1)):
                refs.append(("faction?", fm.group(1) or fm.group(2), None))
        for m in re.finditer(r'(?:"([^"]+)"|([\w\'\-]+))\s*->', code):
            name = m.group(1) or m.group(2)
            if name.lower() != "player":
                refs.append(("object", name, None))
        for m in re.finditer(st + r"choice\b(.*)", code, re.I):
            refs.append(("choice", None, [int(n) for n in re.findall(r'"[^"]*"\s*,?\s*(\d+)', m.group(1))]))
    return refs


def check_blob(rep, where, name, b64):
    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception:
        rep("ERROR", where, f"{name} is not valid base64 (use {'KLUv/QBYIQAAAAAAAA=='} for empty)")
        return
    if zstd:
        try:
            data = zstd.decompress(raw)
            if len(data) < 4:
                rep("ERROR", where, f"{name} must be zstd(u32 length + bytes); empty is KLUv/QBYIQAAAAAAAA==")
        except Exception:
            rep("ERROR", where, f"{name} is not a zstd frame (use KLUv/QBYIQAAAAAAAA== for empty)")


def lint(records, rep, prefix=None, plugin_name="plugin", extra_dirs=()):
    if not records or records[0].get("type") != "Header":
        rep("ERROR", "file", "first record must be the Header")
        return
    hdr = records[0]
    masters = [m[0] for m in hdr.get("masters", [])]
    mix, missing = master_indexes(masters, extra_dirs)
    rep.missing_masters = missing
    for m in missing:
        rep("ERROR", "Header", f"master {m} not found in openmw.cfg data dirs; cannot check against it")
    for (name, size) in hdr.get("masters", []):
        p = find_plugin(name, extra_dirs)
        if p and p.stat().st_size != size:
            rep("WARN", "Header", f"master {name} size {size} != actual {p.stat().st_size} (stale header)")
    if hdr.get("num_objects") != len(records) - 1:
        rep("WARN", "Header", f"num_objects is {hdr.get('num_objects')}, should be {len(records) - 1}")

    own = build_index(records, plugin_name)
    L = Lookup(mix + [own])
    ML = Lookup(mix)

    # duplicate ids
    seen = {}
    for r in records[1:]:
        key = (r["type"], (r.get("id") or r.get("name") or "").lower()) if r["type"] != "Cell" else None
        if key and key[1]:
            if key in seen and r["type"] not in ("Cell", "Landscape", "PathGrid"):
                rep("ERROR", f"{r['type']} {r.get('id')}", "duplicate id in this plugin")
            seen[key] = True

    # scripts
    for r in records:
        if r["type"] == "Script":
            w = f"Script {r['id']}"
            m = re.match(r"\s*begin\s+(\S+)", r.get("text", ""), re.I)
            if not m:
                rep("ERROR", w, "text must start with 'Begin <id>'")
            elif m.group(1).strip('"').lower() != r["id"].lower():
                rep("ERROR", w, f"'Begin {m.group(1)}' does not match record id")
            if not re.search(r"^\s*end\b", r.get("text", ""), re.I | re.M):
                rep("ERROR", w, "missing 'End'")
            for k in ("variables", "bytecode"):
                check_blob(rep, w, k, r.get(k, ""))
            check_script_refs(rep, w, r.get("text", ""), L)
            if prefix and not r["id"].lower().startswith(prefix.lower()):
                rep("INFO", w, f"id not prefixed with '{prefix}'")
        elif r["type"] == "StartScript":
            if not L.has({"Script"}, r["script"]):
                rep("ERROR", f"StartScript {r['id']}", f"script '{r['script']}' does not exist")
        elif r["type"] == "GlobalVariable":
            if r["value"]["type"] not in VAR_FUNC:
                rep("ERROR", f"GlobalVariable {r['id']}", "value.type must be Short, Long or Float")
            if prefix and not r["id"].lower().startswith(prefix.lower()) and not ML.global_type(r["id"]):
                rep("INFO", f"GlobalVariable {r['id']}", f"id not prefixed with '{prefix}'")

    # dialogue
    cur = None
    own_info_ids = set()
    choices_offered, choices_filtered = {}, {}
    journal_names = {}
    for r in records:
        if r["type"] == "Dialogue":
            cur = r
            van = ML.dialogue(r["id"])
            if van and van["type"] != r["dialogue_type"]:
                rep("ERROR", f"Dialogue {r['id']}", f"is {van['type']} in masters, redeclared as {r['dialogue_type']}")
            if not van and prefix and r["dialogue_type"] == "Journal" and not r["id"].lower().startswith(prefix.lower()):
                rep("INFO", f"Journal {r['id']}", f"quest id not prefixed with '{prefix}'")
            continue
        if r["type"] != "DialogueInfo":
            continue
        if cur is None:
            rep("ERROR", f"Info {r['id']}", "info before any Dialogue record")
            continue
        did, dtype = cur["id"], cur["dialogue_type"]
        w = f"{dtype} '{did}' info {r['id']}"
        if r["id"] in own_info_ids:
            rep("ERROR", w, "duplicate info id")
        own_info_ids.add(r["id"])
        if r["data"]["dialogue_type"] != dtype:
            rep("ERROR", w, f"data.dialogue_type {r['data']['dialogue_type']} != parent {dtype}")

        # placement
        van_info = ML.info(r["id"])
        if van_info:
            if van_info[0] != did.lower():
                rep("ERROR", w, f"id collides with a master info in '{van_info[0]}'")
            elif van_info[3] == info_hash(r):
                rep("WARN", w, "dirty edit: identical to master except prev/next; remove it (OpenMW may move the vanilla line)")
            else:
                rep("INFO", w, "overrides a master info")
                if van_info[1] != r["prev_id"]:
                    rep("WARN", w, "override changes prev_id, which MOVES the vanilla line in OpenMW")
        prev = r["prev_id"]
        if prev and prev not in own_info_ids and not L.info(prev):
            rep("WARN", w, f"prev_id {prev} not found: info will be appended at the END of '{did}'")
        elif prev and prev not in own_info_ids and L.info(prev)[0] != did.lower():
            rep("WARN", w, f"prev_id {prev} belongs to dialogue '{L.info(prev)[0]}': info will be appended at the END")
        elif prev and prev in own_info_ids and own["infos"][prev][0] != did.lower():
            rep("ERROR", w, f"prev_id {prev} belongs to another dialogue")

        # speaker fields
        for field, types in (("speaker_id", ACTOR_TYPES), ("speaker_race", {"Race"}),
                             ("speaker_class", {"Class"}), ("speaker_faction", {"Faction"}),
                             ("player_faction", {"Faction"})):
            v = r.get(field)
            if v and not (field == "speaker_faction" and v == "FFFF") and not L.has(types, v):
                rep("ERROR", w, f"{field} '{v}' does not exist")
        if r.get("speaker_cell") and not L.cell_prefix(r["speaker_cell"]):
            rep("WARN", w, f"speaker_cell '{r['speaker_cell']}' matches no cell name prefix")

        # filters
        idxs = [f["index"] for f in r["filters"]]
        if len(idxs) != len(set(idxs)) or any(not 0 <= i <= 5 for i in idxs):
            rep("ERROR", w, f"filter indexes must be unique 0-5, got {idxs}")
        for f in r["filters"]:
            check_filter(rep, w, f, L, dtype)
            if f["filter_type"] == "Function" and f["function"] == "Choice":
                choices_filtered.setdefault(did.lower(), set()).add(f["value"]["data"])

        # journals
        if dtype == "Journal":
            if r.get("quest_state") == "Name":
                journal_names[did.lower()] = journal_names.get(did.lower(), 0) + 1

        # hijack check: unrestricted info in a master dialogue
        if ML.dialogue(did) and dtype in ("Topic", "Greeting") and not r["filters"] and not any(
                r.get(k) for k in ("speaker_id", "speaker_race", "speaker_class", "speaker_faction",
                                   "speaker_cell", "player_faction")) and not van_info:
            rep("WARN", w, "no speaker fields or filters in a vanilla dialogue: matches EVERY NPC")

        # result script
        for kind, rid, extra in check_script_refs(rep, w, r.get("script_text", ""), L):
            if kind == "choice":
                choices_offered.setdefault(did.lower(), set()).update(extra)
                if len(extra) > 24:   # components/compiler/extensions0.cpp:169: 24 label/number pairs
                    rep("ERROR", w, f"Choice with {len(extra)} options: the engine drops all past the 24th")

    for d, vals in choices_filtered.items():
        missing_c = vals - choices_offered.get(d, set())
        if missing_c:
            rep("WARN", f"'{d}'", f"infos filter on Choice {sorted(missing_c)} but no info in this dialogue offers them")
    for d, v in own["dialogues"].items():
        if v["type"] == "Journal" and not ML.dialogue(d):
            if journal_names.get(d, 0) != 1:
                rep("WARN", f"Journal '{v['id']}'", f"needs exactly one info with quest_state Name (has {journal_names.get(d, 0)})")
            ix = own["journal"].get(d, [])
            dup = {i for i in ix if ix.count(i) > 1}
            if dup:
                rep("WARN", f"Journal '{v['id']}'", f"duplicate indexes {sorted(dup)}")


def check_filter(rep, w, f, L, dtype):
    ft, fn, cmp_, idv, val = f["filter_type"], f["function"], f["comparison"], f.get("id", ""), f["value"]
    if cmp_ not in COMPARISONS.values():
        rep("ERROR", w, f"bad comparison {cmp_}")
    if val["type"] not in ("Integer", "Float"):
        rep("ERROR", w, f"bad value type {val['type']}")
    desc = f"filter {ft}/{fn} '{idv}'"
    if ft == "Function":
        if fn not in FUNCTIONS:
            rep("ERROR", w, f"unknown function '{fn}' (see FUNCTIONS in tes3lib.py)")
        if fn == "Choice" and dtype != "Topic" and dtype != "Greeting":
            rep("WARN", w, "Choice filter outside Topic/Greeting")
    elif ft in ("Global", "Local", "NotLocal"):
        if fn not in FUNC_VAR:
            rep("ERROR", w, f"{desc}: function must be VariableCompare(short)/PcGold(long)/Global(float)")
        if ft == "Global":
            gt = L.global_type(idv)
            if gt is None:
                rep("ERROR", w, f"{desc}: global does not exist")
            elif FUNC_VAR.get(fn) != gt:
                rep("INFO", w, f"{desc}: global is {gt} but filter encodes {FUNC_VAR.get(fn)} (harmless in OpenMW)")
        elif not L.local_declared(idv):
            rep("WARN", w, f"{desc}: no script declares a local named '{idv}'")
        if (val["type"] == "Float") != (fn == "Global"):
            rep("WARN", w, f"{desc}: value type {val['type']} vs variable type {FUNC_VAR.get(fn)}")
    elif ft == "Journal":
        if not (L.dialogue(idv) or {}).get("type") == "Journal":
            rep("ERROR", w, f"{desc}: quest does not exist")
        elif cmp_ == "Equal" and val["data"] not in L.journal_indexes(idv) and val["data"] != 0:
            rep("WARN", w, f"{desc}: quest has no index {val['data']}")
    elif ft == "Item":
        if not L.has(ITEM_TYPES, idv):
            rep("ERROR", w, f"{desc}: item does not exist")
    elif ft in ("Dead", "NotId"):
        if not L.has(ACTOR_TYPES, idv):
            rep("ERROR", w, f"{desc}: actor does not exist")
    elif ft == "NotFaction":
        if not L.has({"Faction"}, idv):
            rep("ERROR", w, f"{desc}: faction does not exist")
    elif ft == "NotClass":
        if not L.has({"Class"}, idv):
            rep("ERROR", w, f"{desc}: class does not exist")
    elif ft == "NotRace":
        if not L.has({"Race"}, idv):
            rep("ERROR", w, f"{desc}: race does not exist")
    elif ft == "NotCell":
        if not L.cell_prefix(idv):
            rep("WARN", w, f"{desc}: matches no cell name prefix")
    else:
        rep("ERROR", w, f"unknown filter_type {ft}")


def check_script_refs(rep, w, text, L):
    refs = script_refs(text or "")
    for kind, rid, extra in refs:
        if kind == "topic" and not (L.dialogue(rid) or {}).get("type") == "Topic":
            rep("ERROR", w, f"AddTopic '{rid}': topic does not exist")
        elif kind == "journal":
            if not (L.dialogue(rid) or {}).get("type") == "Journal":
                rep("ERROR", w, f"Journal '{rid}': quest does not exist")
            elif extra not in L.journal_indexes(rid):
                rep("WARN", w, f"Journal '{rid}' {extra}: quest has no such index")
        elif kind == "script" and not L.has({"Script"}, rid):
            rep("ERROR", w, f"StartScript/StopScript '{rid}': script does not exist")
        elif kind == "item" and not L.has(ITEM_TYPES, rid):
            rep("ERROR", w, f"'{rid}': item does not exist")
        elif kind == "faction?" and not rid.isdigit() and not L.has({"Faction"}, rid) \
                and not L.global_type(rid) and rid.lower() not in ("player",):
            rep("WARN", w, f"'{rid}' in a faction command is not a known faction")
        elif kind == "object" and not L.any_record(rid):
            rep("ERROR", w, f"'{rid}->...': object does not exist")
    return refs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plugin")
    ap.add_argument("--prefix", help="expected id prefix for new scripts/globals/quests")
    ap.add_argument("--quiet", action="store_true", help="hide INFO notes")
    ap.add_argument("--data", action="append", default=[], help="extra dir to search for masters (repeatable)")
    a = ap.parse_args()
    p = Path(a.plugin)
    records = load_json(p if p.suffix.lower() == ".json" else cached_json(p))
    rep = Report(a.quiet)
    lint(records, rep, a.prefix, p.name, [Path(d) for d in a.data] + [p.resolve().parent])
    sys.exit(1 if rep.print() else 0)


if __name__ == "__main__":
    main()
