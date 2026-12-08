# Known pitfalls (each one was hit or verified while building real mods)

Split by topic. **Skim the files your task touches before starting:**

- [`pitfalls/dialogue-records.md`](pitfalls/dialogue-records.md): infos, filters, topics, journals, globals, record fields, cell headers vs overhauls, TOML specs, player-facing text from records, start scripts
- [`pitfalls/lua.md`](pitfalls/lua.md): contexts, events, handlers, stats, spells, objects, timing within a frame, ids
- [`pitfalls/ui.md`](pitfalls/ui.md): widgets, clicks, layout, windows over other modes
- [`pitfalls/actors-placement.md`](pitfalls/actors-placement.md): NPC/creature placement, NPC drafts, items placed with mwscript
- [`pitfalls/testing-tools.md`](pitfalls/testing-tools.md): test runners, kits, play.py, the tool shell, openmw.cfg, screenshots

Add a new pitfall to the file of its topic, as a row of its table, as soon as you hit it. When a pitfall
turns up in one mod, grep every other mod in `mods/` for the same pattern and fix them in the same session.
