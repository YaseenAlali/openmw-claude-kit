"""Shared helpers for the OpenMW modding tools: paths, tes3conv, cached plugin indexes.

Cache lives in ~/.cache/openmw-modding/, keyed by plugin name + size + mtime, so it
rebuilds automatically when a plugin changes. Pure stdlib (Python 3.11+).
"""
import json, os, re, shutil, subprocess, sys, zlib
from pathlib import Path

# tes3conv (https://github.com/Greatness7/tes3conv/releases): $TES3CONV, else the one on PATH.
TES3CONV = os.environ.get("TES3CONV") or shutil.which("tes3conv") or "tes3conv"
OPENMW_CFG = Path(os.environ.get("OPENMW_CFG", Path.home() / ".config/openmw/openmw.cfg"))
CACHE = Path(os.environ.get("OPENMW_MOD_CACHE", Path.home() / ".cache/openmw-modding"))
DEFAULT_MASTERS = ["Morrowind.esm", "Tribunal.esm", "Bloodmoon.esm"]
INDEX_VERSION = 2

# tes3conv "function" names valid for filter_type "Function" (verified against tes3conv).
FUNCTIONS = set("""Alarm Alarmed Attacked Choice CreatureTarget Detected FactionRankDifference Fight Flee
FriendHit Hello Level PcAcrobatics PcAgility PcAlchemy PcAlteration PcArmorer PcAthletics PcAxe
PcBlightDisease PcBlock PcBluntWeapon PcClothingModifier PcCommonDisease PcConjuration PcCorprus
PcCrimeLevel PcDestruction PcEnchant PcEndurance PcExpelled PcFatigue PcSex PcHandToHand PcHealth
PcHealthPercent PcHeavyArmor PcIllusion PcIntelligence PcLevel PcLightArmor PcLongBlade PcLuck
PcMagicka PcMarksman PcMediumArmor PcMercantile PcMysticism PcPersonality PcReputation PcRestoration
PcSecurity PcShortBlade PcSneak PcSpear PcSpeechcraft PcSpeed PcStrength PcUnarmored PcVampire
PcWillpower RankRequirement Reputation SameFaction SameRace SameSex ShouldAttack TalkedToPc Weather
Werewolf ReactionLow ReactionHigh HealthPercent PcGold""".split())
# For Global/Local filters tes3conv stores the variable type in "function":
VAR_FUNC = {"Short": "VariableCompare", "Long": "PcGold", "Float": "Global"}
FUNC_VAR = {v: k for k, v in VAR_FUNC.items()}
COMPARISONS = {"==": "Equal", "!=": "NotEqual", ">": "Greater", ">=": "GreaterEqual",
               "<": "Less", "<=": "LessEqual"}
ITEM_TYPES = {"Weapon", "Armor", "Clothing", "Book", "MiscItem", "Alchemy", "Ingredient", "Light",
              "Apparatus", "Lockpick", "Probe", "RepairItem", "LeveledItem"}
ACTOR_TYPES = {"Npc", "Creature", "LeveledCreature"}
EMPTY_BLOB = "KLUv/QBYIQAAAAAAAA=="  # zstd(u32 0): empty Script variables/bytecode


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(2)


def data_dirs():
    """data= directories from openmw.cfg, lowest priority first."""
    dirs = []
    for cfg in (Path("/etc/openmw/openmw.cfg"), OPENMW_CFG):
        if cfg.exists():
            for line in cfg.read_text(errors="replace").splitlines():
                m = re.match(r'\s*data\s*=\s*"?(.*?)"?\s*$', line)
                if m:
                    dirs.append(Path(m.group(1).replace("&&", "&").replace('&"', '"')))
    return dirs


def content_files():
    if not OPENMW_CFG.exists():
        return []
    return [m.group(1).strip() for l in OPENMW_CFG.read_text(errors="replace").splitlines()
            if (m := re.match(r"\s*content\s*=\s*(.+)", l))]


def find_plugin(name, extra_dirs=()):
    """Locate a plugin by file name (case-insensitive), highest-priority data dir wins."""
    p = Path(name)
    if p.is_file():
        return p
    for d in list(extra_dirs) + list(reversed(data_dirs())):
        if d.is_dir():
            for f in d.iterdir():
                if f.name.lower() == p.name.lower():
                    return f
    return None


def run_tes3conv(src, dst):
    if not shutil.which(TES3CONV) and not Path(TES3CONV).is_file():
        die("tes3conv not found: put it on PATH or set TES3CONV=/path/to/tes3conv "
            "(download: https://github.com/Greatness7/tes3conv/releases)")
    r = subprocess.run([TES3CONV, str(src), str(dst), "-o"], capture_output=True, text=True)
    if r.returncode != 0:
        die(f"tes3conv {src} -> {dst} failed: {(r.stderr or r.stdout).strip()}")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def cached_json(plugin):
    """tes3conv JSON of a plugin, converted once and cached."""
    plugin = Path(plugin)
    st = plugin.stat()
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"{plugin.stem}-{st.st_size}-{int(st.st_mtime)}.json"
    if not out.exists():
        for old in CACHE.glob(f"{glob_escape(plugin.stem)}-*.json"):
            if not old.name.endswith(".index.json"):
                old.unlink()
        print(f"[cache] converting {plugin.name} ...", file=sys.stderr)
        run_tes3conv(plugin, out)
    return out


def glob_escape(s):
    return re.sub(r"([\[\]*?])", r"[\1]", s)


def build_index(records, name=""):
    """Compact lookup tables for one plugin's records (works on any tes3conv JSON list)."""
    idx = {"version": INDEX_VERSION, "file": name, "records": {}, "dialogues": {}, "infos": {},
           "order": {}, "journal": {}, "globals": {}, "cells": [], "script_vars": {}}
    cur = None
    for r in records:
        t = r["type"]
        if t == "Header":
            idx["masters"] = [m[0] for m in r.get("masters", [])]
            continue
        if t == "Cell":
            if r.get("name"):
                idx["cells"].append(r["name"])
            continue
        if t == "Dialogue":
            cur = r["id"].lower()
            idx["dialogues"][cur] = {"id": r["id"], "type": r["dialogue_type"]}
            idx["order"].setdefault(cur, [])
            continue
        if t == "DialogueInfo":
            idx["infos"][r["id"]] = [cur, r["prev_id"], r["next_id"], info_hash(r)]
            idx["order"][cur].append(r["id"])
            if r["data"]["dialogue_type"] == "Journal":
                idx["journal"].setdefault(cur, []).append(r["data"]["disposition"])
            continue
        rid = r.get("id")
        if rid is None:
            continue
        idx["records"].setdefault(t, {})[rid.lower()] = r.get("name") or rid
        if t == "GlobalVariable":
            idx["globals"][rid.lower()] = r["value"]["type"]
        elif t == "Script":
            idx["script_vars"][rid.lower()] = sorted(set(
                v.lower() for v in re.findall(r"^\s*(?:short|long|float)\s+(\w+)", r.get("text", ""),
                                              re.I | re.M)))
    return idx


def plugin_index(plugin):
    """Cached index (+ ids TSV) for a plugin file on disk."""
    plugin = Path(plugin)
    js = cached_json(plugin)
    ipath = js.with_name(js.stem + ".index.json")
    if ipath.exists():
        idx = load_json(ipath)
        if idx.get("version") == INDEX_VERSION:
            return idx
    idx = build_index(load_json(js), plugin.name)
    ipath.write_text(json.dumps(idx))
    with open(js.with_name(js.stem + ".ids.tsv"), "w", encoding="utf-8") as f:
        f.write("type\tid\tname\n")
        for t, ids in sorted(idx["records"].items()):
            for i, n in sorted(ids.items()):
                f.write(f"{t}\t{i}\t{n}\n")
        for d, v in sorted(idx["dialogues"].items()):
            f.write(f"Dialogue:{v['type']}\t{v['id']}\t{len(idx['order'][d])} infos\n")
        for c in sorted(set(idx["cells"])):
            f.write(f"Cell\t{c}\t{c}\n")
    return idx


def info_hash(r):
    """Content hash of an info ignoring its position (used to spot dirty vanilla edits)."""
    body = {k: v for k, v in r.items() if k not in ("prev_id", "next_id")}
    return zlib.crc32(json.dumps(body, sort_keys=True).encode())


def master_indexes(masters, extra_dirs=()):
    """Indexes for a list of master names; missing masters are reported, not fatal."""
    out, missing = [], []
    for m in masters:
        p = find_plugin(m, extra_dirs)
        if p is None:
            missing.append(m)
        else:
            out.append(plugin_index(p))
    return out, missing


class Lookup:
    """Union view over several indexes (masters first, the plugin being checked last)."""

    def __init__(self, indexes):
        self.ix = indexes

    def has(self, types, rid):
        rid = rid.lower()
        return any(rid in i["records"].get(t, {}) for i in self.ix for t in types)

    def any_record(self, rid):
        rid = rid.lower()
        return any(rid in recs for i in self.ix for recs in i["records"].values())

    def dialogue(self, did):
        for i in reversed(self.ix):
            if did.lower() in i["dialogues"]:
                return i["dialogues"][did.lower()]
        return None

    def info(self, iid):
        for i in reversed(self.ix):
            if iid in i["infos"]:
                return i["infos"][iid]
        return None

    def global_type(self, gid):
        for i in reversed(self.ix):
            if gid.lower() in i["globals"]:
                return i["globals"][gid.lower()]
        return None

    def journal_indexes(self, qid):
        s = set()
        for i in self.ix:
            s.update(i["journal"].get(qid.lower(), []))
        return s

    def cell_prefix(self, name):
        n = name.lower()
        return any(c.lower().startswith(n) for i in self.ix for c in i["cells"])

    def last_info(self, did):
        for i in reversed(self.ix):
            if i["order"].get(did.lower()):
                return i["order"][did.lower()][-1]
        return None

    def local_declared(self, var):
        v = var.lower()
        return any(v in vs for i in self.ix for vs in i["script_vars"].values())
