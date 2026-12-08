# mwscript reference pointers

Don't guess command syntax. OpenMW's compiler defines every command (315 of them) and its
arguments here, in a checkout of the OpenMW source (`git clone https://gitlab.com/OpenMW/openmw`,
then check out the tag that matches your installed engine, e.g. `openmw-0.51.0`):

```
<openmw source>/components/compiler/extensions0.cpp
    extensions.registerInstruction("additem", "clX", opcodeAddItem, opcodeAddItemExplicit);
    extensions.registerFunction("getjournalindex", 'l', "c", opcodeGetJournalIndex);
```
- `registerInstruction(name, args, …)` is a command. `registerFunction(name, returnType, args, …)`
  is something usable in expressions.
- A second opcode ("Explicit") means the command accepts an `"id"->Command` reference.
- Argument legend (`components/compiler/extensions.hpp`): `c` string (case-insensitive id),
  `S` string (case-preserved), `l` integer, `s` short, `f` float, `/` everything after it is
  optional, `x`/`X`/`z` ignored junk args (warns), `j` junk keyword.
- A numeric argument (`l`/`s`/`f`) takes an expression, so a global works in its place:
  `player->ModReputation xx_rep_amount` (compilecheck clean). This lets Lua set an amount
  in a dialogue result without one info per value.

Quick lookup: `grep -n '"additem"' <openmw source>/components/compiler/extensions0.cpp`.
The runtime behaviour of each command is in `apps/openmw/mwscript/*extensions.cpp` (e.g.
`dialogueextensions.cpp` for Journal, AddTopic, Choice, ClearInfoActor…).

## Syntax essentials
```
Begin my_script
short doOnce          ; locals: short / long / float, declared at the top
float timer

if ( doOnce == 0 )    ; spaces around parens and operators are the safe style
    set doOnce to 1
    "some_npc"->Disable
elseif ( GetJournalIndex "my_quest" >= 10 )
    Journal "my_quest" 20
endif

set timer to ( timer + GetSecondsPassed )
End
```
- Comments start with `;`. Commas between arguments are optional (vanilla uses both styles).
- `Player->X` / `"id"->X` target another object. Without a target, a command acts on the object
  the script runs on (or the speaker, in dialogue result scripts).
- Object scripts run **every frame** while their cell is active. Always gate one-time work with
  a `doOnce` local, and use `GetSecondsPassed` timers for delays.
  So a `CellChanged` check on an object (TR's arena beasts: `if ( CellChanged ) SetDelete 1`) only
  fires when the player **comes back** to that cell, not as they leave it.
- Global scripts keep running until `StopScript`. Start scripts run on new game and every load.
- **Result scripts** (the dialogue `script`) run once when the line is shown, in the speaker's
  context, so they can read and write the speaker's locals directly. `Goodbye` ends the
  conversation. `Choice "a" 1 "b" 2` offers answers.
- Text macros inside dialogue text (`components/interpreter/defines.cpp`): `%PCName`, `%PCRace`,
  `%PCClass`, `%PCRank`, `%PCNextRank`/`%NextPCRank`, `%PCCrimeLevel`, `%Name`, `%Race`,
  `%Class`, `%Faction`, `%Rank`, `%Cell`, plus `%Action*` key names (e.g. `%ActionActivate`).

## Test setups (console / `script-run`)
- `player->SetHealth N` sets base health **and refills current to N**. A fresh skip-menu character has
  under 40 health, so `ModCurrentHealth -40` kills it. For "hurt": `player->SetHealth 100` then
  `player->ModCurrentHealth -50`.
- Vampire PC: `StartScript Vampire_Quarra_PC` (or `Vampire_Aundae_PC` / `Vampire_Berne_PC`), the
  script the disease runs at its end: the 6 vampirism spells + clan specials, `PCVampire 1`, `VampClan`.
- Werewolf PC: `player->addspell "werewolf blood"`, `set PCWerewolf to 1`, `startscript WereChangeScript`;
  Bloodmoon's nightly change fires after 21:00 (`set GameHour to 20.8` makes it soon; plays a bink).
  `player->becomewerewolf` / `player->undowerewolf` switch instantly.

## Checking scripts
- `tools/lint.py`: static checks. Referenced topics, quests, scripts, items and factions exist,
  and each script has Begin/End with the right id.
- `tools/compilecheck.py mod.json`: compiles all scripts with the real engine. **It opens the
  game briefly, so ask the user first.**
- In game: `openmw.log` (next to `openmw.cfg`; a throwaway profile writes its own), plus the console (`ShowVars` on a clicked NPC,
  `StartScript x`, `Journal x 10`, `AddTopic "x"`).
