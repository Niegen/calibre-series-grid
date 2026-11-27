# Changelog

## 1.0.2 — Unreleased

- Right-click an enlarged book to return to the expanded collection, without opening a context menu.

- Add a minimum page count for generated spine text (default 60): shorter books retain a solid-colour spine without title/authors. Preserve supplied spine images.

- Add empirical Full book thickness in pages per centimetre (default 200), using comic/PDF page counts or library page metadata and a 200-page fallback.

- Add an installed-font selector for generated book spines, preserving Arial as the default.

- Add optional manga/right-to-left binding detection from calibre tags, ComicInfo, EPUB and Mobipocket hints, with the spine on the right. Colour generated spines from the corresponding cover edge and select contrasting text.

- Extend Full book to PDF, EPUB/KEPUB, MOBI/AZW/AZW3/PRC and FB2/FBZ, with lazy surface readers, encrypted-content detection, bounded PDF rendering and generated surfaces for other formats or missing artwork.

- Animate wheel navigation in enlarged previews: the old book returns to its grid position while the next comes forward. Coalesce rapid wheel requests without interrupting the current exchange; respect animation duration and None mode.

- Browse the expanded grid in an enlarged preview with the mouse wheel, preserving selection, rendering mode and orientation; respect the loop preference.

- Replace Hover modes with Off, Front cover and Full book; make Reflection an independent toggle and migrate previous preferences.
- Render comic volumes with generic page edges, a title/author spine fallback, and lazy last-page/spine image loading for CBZ and non-solid CBR/CB7 archives.

- Keep enlarged hover covers open until Esc or Close; the first back action returns to the expanded grid. Suppress tooltips in expanded stacks.

- Add Hover edge relief (100–300%) to amplify perspective progressively near cover edges and corners.

- Add optional Hover mode in expanded stacks: animated viewport-sized covers, pointer-driven perspective and holographic reflections, with a bounded high-resolution cache and stable book targeting.
- Avoid mouse-tracking timer starvation, cache the dimmed backdrop and holographic texture, and bound preview texture resolution to reduce software rendering costs.
- Add a persistent Fan out mode menu option, enabled by default: double-click a stack to spread its covers into an individual-book grid, and press Esc to restore the previous stack view.
- Fade other stacks out during expansion and back in while covers fold together on Esc; reverse an opening animation seamlessly if Esc is pressed before it finishes.
- Replace the Fan out toggle with Disabled, Standard (default), and Fill display. Fit all books into the viewport, animate cover enlargement or reduction, and refit when the window is resized.
- Preserve the visible stacks' thumbnails and restore layout and cache together to avoid a cold-cache flash at the end of the return animation.
- Prepare the expanded layout and start its animation before reenabling viewport updates; retain existing cover images while new-size thumbnails load to avoid an opening flash.
- Preload all covers in the stack before starting its opening animation, keeping the previous view visible and allowing cancellation while loading.
- Add a top-right close button in the expanded view, with the same animated return as Esc.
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
