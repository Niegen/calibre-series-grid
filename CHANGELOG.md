# Changelog

## 1.0.2 — Unreleased

- Add a persistent Fan out mode menu option, enabled by default: double-click a stack to spread its covers into an individual-book grid, and press Esc to restore the previous stack view.
- Fade other stacks out during expansion and back in while covers fold together on Esc; reverse an opening animation seamlessly if Esc is pressed before it finishes.
- Open single-book stacks directly instead of expanding them.
- Keep large expanded stacks virtualized and scrollable, with bounded cover loading. Respect the None animation setting.

- Make View (`V`) and View with calibre E-book viewer open only the displayed book in the current stack, while preserving full-stack selection for batch operations.

## 1.0.0 — 2026-10-21

- Add a separate Series Grid view with stacks grouped by series, author or tag.
- Browse stack covers with the mouse wheel; select entire stacks with click and Ctrl+click.
- Add Neat, Messy and Hybrid rendering, configurable stack size and optional animations.
- Support overlapping page curls and reversal of an active page turn.
- Add configurable wheel controls, animation duration, looping and persistent stack positions.
- Add a layout action, Ctrl+Shift+G shortcut, configuration dialog and position reset action.
- Load front covers before background covers and limit animation repainting to the active stack.
