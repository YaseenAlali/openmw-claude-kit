# Dialogue, topics and journals: how real mods do it

Everything here was derived by converting popular released mods with tes3conv and checked against the
OpenMW source (`apps/openmw/mwdialogue/`, `components/esm3/`). To study another mod the same way, convert
its plugin into a scratch folder (`tes3conv Some.esp /tmp/x/Some.json`) and read it with Python.

## How OpenMW orders infos (`components/esm3/infoorder.hpp`)

An info record is placed **only by its `prev_id`**. `next_id` is ignored by OpenMW.

| `prev_id` of the incoming info | Result |
|---|---|
| `""` | inserted at the **top** of the topic, so it has the highest priority |
| an id that already exists (vanilla or earlier plugin) | inserted directly after it |
| an id that isn't found | appended at the **end** |
| same `id` as an existing info, same `prev_id` | replaces it in place (an override) |
| same `id`, different `prev_id` | replaces it **and moves it** |

For a topic, the engine shows the first info whose conditions all pass. Specific lines therefore
belong near the top and generic fallbacks near the bottom.

## Adding lines to a vanilla topic or greeting

1. Re-declare the Dialogue record with the vanilla id and type, e.g.
   `{"type":"Dialogue","flags":"","id":"Greeting 1","dialogue_type":"Greeting"}`, then list your
   infos right after it. The same applies to `Background`, `my trade`, `work`, `latest rumors` and
   so on. Topic ids are matched case-insensitively.
2. Give each new info a fresh unique numeric `id`.
3. Choose where it goes:
   - `prev_id: ""` puts it at the top. Fine for `Background` and `my trade` lines with a narrow
     speaker filter (e.g. `speaker_class: Smuggler` + `speaker_cell: Bo-muul`).
   - `prev_id: "<vanilla info id>"` puts it after a specific vanilla line, the usual way into
     `Greeting 1` and `Greeting 5`. Look up the vanilla ids with `tools/topic.py Morrowind.esm "Greeting 5" 50 <text>`.
   - Chain your remaining infos to each other through `prev_id`.
4. **Narrow every new line** with speaker fields and filters so it only fires where intended. A
   filterless info at the top of `Greeting 1` would hijack every NPC.
5. **Do not re-include the neighbouring vanilla infos.** The Construction Set does this
   automatically ("dirty" edits: vanilla infos whose only change is `prev_id`/`next_id`). In OpenMW
   a changed `prev_id` moves the vanilla line, which can undo other mods' ordering. Most overrides
   in older mods are this kind.

Greeting lists (`Greeting 0`–`Greeting 9`) are evaluated in number order. Quest mods mostly put
NPC-specific greetings into `Greeting 1` (early, overriding) or `Greeting 5` (the town-quest
area), placed next to related vanilla greetings.

What each vanilla list holds (Morrowind.esm, counted from the filters):

| List | Infos | Used for |
|---|---|---|
| `Greeting 0` | 28 | guards: arrest, crime, Morag Tong writs |
| `Greeting 1` | 519 | NPC-specific quest lines (450 with `speaker_id`), Dreamers, Ashlander kill reactions |
| `Greeting 2` | 68 | the player is a vampire; nudity |
| `Greeting 3` | 1 | expelled from Morag Tong |
| `Greeting 4` | 102 | the player has a disease or blight; crime/notorious-outlaw lines by faction |
| `Greeting 5` | 1409 | NPC-specific quest lines (1390 with `speaker_id`) |
| `Greeting 6` | 70 | faction recruiting pitches, Ashlander camp reactions to main-quest stages |
| `Greeting 7` | 147 | faction-member greetings, publican intros, main-quest milestone greetings (`B8_MeetVivec`, `C3_DestroyDagoth`) |
| `Greeting 8` | 20 | remarks on expensive clothing (`PcClothingModifier`) |
| `Greeting 9` | 661 | generic town greetings by cell, `Random100` variety |

A mod-wide line that shouldn't beat quests, crime, disease or vampirism goes at the top of
`Greeting 7`. A line placed in Greetings 0–6 would cover those.

**Nothing in `Greeting 8` or `9` shows after the main quest ends.** `Greeting 7` info
`10767237971994314567` ("E-e--e-excuse me, sera… you're the Nerevarine") has no speaker fields,
disposition 0 and only `C3_DestroyDagoth >= 50`, so it matches every NPC that reaches Greeting 7.
Never put mod content in Greeting 8/9 and expect it to show in a finished-main-quest save.

## Companion orders ("travel together")

There is no shared follower class. Vanilla's "travel together" topic (145 infos in the three ESMs) is
written per companion, each info filtered to one speaker, with `AiWander 0 0 0` (wait) or `AiFollow
Player` (follow) in its result. A mod's own companions add their own infos to it. For NPCs made at runtime
(no fixed id to filter on), add infos at the top, filtered only on a global that an activation handler sets
for that NPC (`docs/lua-patterns.md`, "Companion orders for runtime NPCs"). Popular follower frameworks count any actor with an active `Follow` package; none adds Wait/Follow.

## Editing or removing vanilla lines

- **Edit**: include the vanilla info with the same `id` and the same `prev_id`, and change only
  what you need. Well-behaved big mods mostly **add filters** to vanilla lines (e.g. a
  `Journal <their quest> >= 100` gate) instead of rewriting their text.
- **Delete**: `"flags":"DELETED"` on the vanilla id. Some mods also set text to `"EMPTY"`
  (Construction Set convention); the content doesn't matter.
- An override replaces the whole record, and the last loaded plugin wins. Keep overrides rare
  because they conflict with other mods.

## Making a topic known (so it appears in the list)

A topic appears in the list once the player knows it. Ways real mods use, most common first:
1. **Hyperlink in text**: any spoken text containing the topic name reveals it automatically.
   This is how most quest topics get unlocked.
2. **`AddTopic "x"` in a result script**, e.g. a quest giver's `work` line adds the name of the
   person it sends you to. The most used command in quest mods.
3. **StartScript that AddTopics everything**: big quest mods add ~100 topics up front, "so you never
   experience a topic not showing up" (`docs/build-example.toml` does the same for one topic). Start
   scripts run on new game and on every load.

Topics known to the player still only show for NPCs that have at least one matching info
(`mwdialogue/dialoguemanagerimp.cpp:344`, `updateActorKnownTopics` → `filter.search(dialog, true)`).
The same list drives **hyperlinks**: an NPC's text only links topics that NPC has a matching info
for (`mwgui/dialogue.cpp:632` seeds the keyword search from it). So a common word as a topic name
(`shipping`, `shipments`: ~140 TR lines) doesn't make stray links on other NPCs. On NPCs that offer
it, the word in their own lines links to your topic, and a longer master topic (`shipping delays`)
still wins its own text.
Infos that only answer a `Choice` never count: Choice filters fail when no choice is active. Use
this to **hide a topic from unrelated NPCs**:
- Don't add a catch-all info ("What are you talking about?"). An info with no speaker fields and no
  conditions matches everyone, so the topic shows for everyone.
- Give every opener a speaker condition. If a topic's openers all need
  `faction = "Thieves Guild"`, it lists only for Guild NPCs.
- For reasons only Lua knows (merchant's factions, a collapsed racket), have Lua set a global to a
  value no opener matches (e.g. `xx_state 0` means "not for this NPC"). The list is built when
  the dialogue opens, so set those globals in an `I.Activation` handler (`docs/lua.md`), not on
  `UiModeChanged`, which arrives a frame late.
- **Services can't be filtered in dialogue** (Spellmaking, Enchanting, Barter...), and classes don't
  stand in for them: vanilla's 4 Mages Guild spellmakers are class `Mage Service`, but so are 2 guild
  NPCs without Spellmaking, and TR's guild spellmakers use 6+ classes. Non-autocalculated NPCs use
  their own `ai_data.services`; only AUTOCALCULATE NPCs take the class's (`mwclass/npc.cpp`
  `getServices`). Lua's `types.NPC.record(npc).servicesOffered.Spellmaking` applies the same rule, so
  gate on it and set the global in the activation handler.

## Showing numbers in dialogue text
`%GlobalName` in info text prints that global's current value (`components/interpreter/defines.cpp`;
`^GlobalName` works too). The name match ignores case. Builtins (`%Name`, `%Faction`, `%PCRank`...)
are tried first, so use a prefix that doesn't start with a builtin's name (`XX_` is fine;
`FACT_` would hit `%Faction`). E.g. `"You owe me %xx_owed gold."`, with Lua setting
`xx_owed` before the line shows.

## Journals (quests)

A `Dialogue` with `"dialogue_type":"Journal"`; its id is the quest id used by `Journal` and
`GetJournalIndex`. The infos are the stages:
```json
{"type":"DialogueInfo", "id":"...", "prev_id":"", "data":{"dialogue_type":"Journal","disposition":0, ...},
 "text":"Larrius Varro Gives a Little Bounty", "quest_state":"Name"}          // quest title, index 0
{"... "data":{"dialogue_type":"Journal","disposition":10, ...}, "text":"Larrius Varro told me ..."}
{"... "data":{"dialogue_type":"Journal","disposition":100, ...}, "text":"...paid me 300 gold", "quest_state":"Finished"}
```
- **`data.disposition` is the journal index** for Journal infos.
- `quest_state`: `Name` (title entry), `Finished`, `Restart`. Omit the key for normal stages.
  Several `Finished` stages are allowed, e.g. alternative endings (100 and 1000).
- Advance a quest from a result script with `Journal xx_quest 10`, and gate on it
  with the filter `Journal/JournalType:<quest> <cmp> <index>`.
- Prefix every id (quest, topic, global, script) with a mod tag such as `xx_` (big projects use
  `Sky_`, `T_`, `TR_`) to avoid collisions.

## Service Refusal: refusing one service only

When you click a service button (Barter, Spells, Travel, ...), the engine checks the `Service Refusal`
dialogue twice (`mwgui/dialogue.cpp:441`, `mwdialogue/dialoguemanagerimp.cpp:595`): once with the
service `Any` (-1), then with the clicked service, which it passes **as the Choice**. `ServiceType`:
Barter 1, Repair 2, Spells 3, Training 4, Travel 5, Spellmaking 6, Enchanting 7. Choice filters fail in
the `Any` pass, so an info with `Choice == 1` refuses **only Barter** (travel, training and the rest stay
open). TR's 196 refusal infos never use this; they refuse every service while you carry, e.g., moon
sugar (`ItemType ingred_moon_sugar_01 > 0`).

## Filters seen in practice

Counts are across a dozen large released mods plus Morrowind.esm. The JSON shape is
`{"index":N,"filter_type":T,"function":F,"comparison":C,"id":X,"value":{"type":"Integer","data":V}}`.

| filter_type / function | id field | Use |
|---|---|---|
| `Journal/JournalType` | quest id | quest gating, by far the most common |
| `Global/VariableCompare` | global name | mod state flags, `Random100` for line variety, `PCRace` |
| `Local/VariableCompare`, `NotLocal/VariableCompare` | NPC-script local | per-NPC state (`nolore`, `noidle`) |
| `Function/Choice` | "" | answers to `Choice` menus |
| `Dead/DeadType` | NPC/creature id | how many are dead |
| `Item/ItemType` | item id | player has N of an item (`Gold_001` for gold) |
| `Global/PcGold` | "" | player gold (alternative to Item Gold_001) |
| `NotId/NotIdType`, `NotFaction`, `NotClass`, `NotRace`, `NotCell` | id | exclusions; value 1 = "is not" |
| `Function/SameFaction`, `PcExpelled`, `TalkedToPc`, `RankRequirement`, `FactionRankDifference` | "" | faction/greeting logic |
| `Function/SameSex`, `PcSex`, `SameRace`, `PcLevel`, `PcReputation`, `Reputation`, `PcVampire`, `PcCrimeLevel`, `HealthPercent`, `Weather`, `PcSpeechcraft`… | "" | misc |

- **Player-stat gates without Lua:** `Function/PcHealthPercent`, `PcHealth`, `PcFatigue`, `PcMagicka`, and
  the attribute and skill functions (`PcStrength`, `PcSpeechcraft`…) all test the player (e.g. a topic that lists
  only below 75% health). There is **no encumbrance function**, so a weight gate needs Lua.
- **Region dialogue without Lua:** an unnamed exterior cell's name is its region's *display name*, so
  `cell = "Ashlands Region"` matches that wilderness. Add the towns in the region by prefix (`"Ald-ruhn"`,
  `"Maar Gan"`…). Display names differ from some ids: id `Molag Mar Region` is named "Molag Amur Region",
  and id `Sheogorad` is named "Sheogorad Region".
- **A random chance without Lua:** `Global Random100 < N`. Vanilla's `Main` start script sets
  `Random100` to `Random 101` every frame outside menus, so it gets a new value for each conversation
  and keeps it while the dialogue window is open (asking the topic twice gives the same result).
- **Tamriel_Data newspaper state** sits in bitmask longs `T_Glob_News_<Paper>_Tracker1/2` (24 stories
  each); filters can't test single bits, and the bits for vanilla events are only set when a TR paper
  spawner runs. To react to the same news, copy the conditions from `T_ScNews_<Paper>_Picker1/2`
  instead.
- **Service class ids** (vanilla): travel is `caravaner` (silt striders), `shipmaster` and `gondolier`.
  There's no Outfitter class: outfitters are `trader service`. Healers are `healer` or `healer service`.
  Some Scouts are hostile vampires in tombs (`aundae vampire 5`), which is harmless for topics.
- Class and faction filters compare record ids, so TD/PT classes need their own filters
  (`docs/records.md`, Patches). Translations normally rename display names, not ids; not verified
  for every translated edition.

Speaker field quirk: `speaker_faction: "FFFF"` means "only NPCs with **no** faction". Sample
dialogue uses Speaker fields `speaker_id`, `speaker_race`, `speaker_class`, `speaker_faction`,
`speaker_cell` and `player_faction`, plus `data.speaker_rank`, `data.player_rank`,
`data.speaker_sex` and `data.disposition`, which is the minimum disposition for Topic infos.

## Result-script commands seen in practice (most used first)

`Journal`, `Choice`, `AddItem`, `ModDisposition`, `Goodbye`, `Set`, `RemoveItem`, `AddTopic`,
`ModPCFacRep`, `ShowMap`, `SetFight`, `StartScript`, `if/elseif/else/endif`, `StartCombat`,
`ClearInfoActor`, `ModReputation`, `SetDisposition`, `PCRaiseRank`, `AIFollow`, `AIWander`,
`Disable`/`Enable`, `AddSpell`, `PCClearExpelled`, `MessageBox`, `PCJoinFaction`, `PositionCell`,
`ForceGreeting`, `PlaySound`.

Useful idioms:
- `ClearInfoActor` removes the line just spoken from the player's journal topic log
  (`dialoguemanagerimp.cpp:756`). Use it on menu prompts and filler so they don't clutter the
  Topics journal.
- `Player->AddItem "x" 1` and `"npc_id"->StartCombat Player` target other objects.
- Put `;comments` after code in result scripts. Vanilla stores notes there, e.g. `;enchanter`.
- `%PCName`, `%PCRace`, `%Name` and similar are text macros inside `text`.
- Text uses `\r\n` in scripts (Construction Set style); `\n` also works.
