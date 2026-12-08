# Pitfalls: Lua UI windows

Each one was hit or verified in a real mod. Covers widgets, clicks, layout, windows over other modes.

| Pitfall | What happens | Fix / rule |
|---|---|---|
| A `TextEdit` in a window whose buttons call `element:update()` on hover (the MWUI button pattern) | the typed text snaps back to the initial value as soon as the mouse crosses a button: `update()` re-applies the layout, whose `props.text` is still the old string | In `textChanged`, also write the text into the TextEdit's own layout: `edit.props.text = s` |
| A container opened with `obj:activateBy(player)` after a Lua window used `I.UI.addMode('Interface', { windows = {} })` | the container shows **without** the inventory window: `windows = {}` hides every window and `removeMode` doesn't un-hide them | Open it from the player script with `I.UI.setMode('Container', { target = obj })`, which re-runs the hide/unhide logic |
| A clickable list row built from `T.textParagraph` | clicking does nothing; hover still recolours it. textParagraph is a read-only TextEdit, which swallows `mouseClick`. GLOBAL tests can't click, so this ships unnoticed unless someone clicks every row by hand | Fixed-size row + an empty cover widget `relativeSize = v2(1, 1)` laid over the text, carrying the events (`docs/lua-patterns.md`, "List + card window") |
| A button row pinned to a panel's bottom (`relativePosition = v2(0, 1)`, `anchor = v2(0, 1)`) in a plain widget | the buttons never show: a plain widget doesn't grow to its content and clips it to 0 px | Give the wrapper a `size` (`v2(innerWidth, 30)`) |
| `element:update()` in a `focusLoss` handler while a click redraws the window | log warning "DelayedAction is not allowed to create another DelayedAction": the destroy sends focusLoss to the hovered widget | Generation counter: ignore hover callbacks from a window that was already replaced |
| Fixed-height list rows | long titles wrap to 3 lines and run into the next row; event tests pass anyway | Size rows for the longest content (~16 px a line), keep the second line short, and screenshot every tab/state once |
| A mod window (Interface mode) open during a test | the game is paused: `dt` is 0, simulation timers and `onUpdate` timers stop, later checks time out | Close the UI after every event that redraws a window |
