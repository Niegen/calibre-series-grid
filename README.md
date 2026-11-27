# Series Grid for calibre

Browse your library as compact, interactive stacks of book covers. Group books by series, author or tag, then use the mouse wheel to browse the books within each stack.

**Development version:** 1.0.2 (unreleased) · **Requires:** calibre 9.16 or later · **License:** GPLv3

## Install

1. Download the installable `Series-Grid-1.0.0.zip` from [the latest release](https://github.com/Niegen/calibre-series-grid/releases/latest), or build it using the instructions below. GitHub's source-code ZIP is not an installable plugin.
2. In calibre, open **Preferences → Plugins → Load plugin from file** and select the ZIP.
3. Restart calibre, then enable **Series Grid** from the **Layout** menu or press **Ctrl+Shift+G**.

You can also add Series Grid to a toolbar through **Preferences → Toolbars & menus**. Open its menu to configure it.

To update, load the newer plugin ZIP in the same way and restart calibre. Uninstalling first is unnecessary; your settings are preserved.

## Browse and select

- **Grouping:** series by default, or authors and tags. Stacks are sorted alphabetically. A book with multiple authors or tags can appear in several stacks.
- **Click:** select all books in a stack. **Ctrl+click:** add or remove a stack from the selection. Shared books are deduplicated.
- **Preview:** Book Details displays the book currently on top of the active stack.
- **View (`V`):** open only the displayed book in the current stack, keeping every selected stack selected for batch operations.
- **Mouse wheel:** browse the current stack. **Shift+wheel:** scroll the grid. Alternatively, require Ctrl or Alt for stack browsing.
- **Ctrl+Shift+G:** toggle Series Grid.
- **Book thickness** (plugin settings): empirical pages per centimetre, default **200 pages/cm**. A 200-page book is therefore 1 cm thick relative to a reference cover width of 15 cm. Higher values make books thinner. Comic/PDF page counts take priority, followed by calibre's `pages`, `#pages` or `#page_count` field when present; unknown counts use 200 pages. Extreme thickness is bounded to 0.1–10 cm for usable rendering.
- **Minimum pages for spine text** (plugin settings): default **60 pages**. Below this threshold, generated spines keep their sampled solid colour without title or author text; at or above it, text is shown. Set to 0 to always show text. Existing spine images are unaffected.
- **Generated spine font** (plugin settings): choose an installed font for title and author text on generated spines. Arial preserves the previous appearance; existing spine images are unaffected.
- **Hover edge relief** (plugin settings): 100–300%. Higher values progressively amplify perspective near cover edges and corners; 100% keeps the original effect. Applies with or without reflection.
- **Hover mode** (plugin submenu): **Off**, **Front cover**, or **Full book**. **Reflection** is an independent toggle that adds iridescent highlights to either preview. Pause over a book in an expanded stack to enlarge it. The preview stays open when the pointer leaves the cover: Right-click, Esc or Close returns to the expanded grid, and a second action returns to stacks. Use the mouse wheel to browse books in expanded-grid order without closing the preview (down: next, up: previous). The outgoing book returns to its place while the next grows into the foreground. Rapid wheel input is coalesced after the current exchange; Animation = None switches immediately. The loop preference controls wrapping at either end. Double-click to read; hovering and wheel browsing preserve batch selection. Tooltips are disabled in expanded stacks. Earlier Normal/With reflection settings migrate to Front cover while retaining the reflection choice.
- **Full book** renders comics and ebooks as textured 3D volumes. Move horizontally to turn the book all the way to its back; vertical movement reveals page edges. The front appears immediately; one background worker loads other surfaces lazily. **CBZ / non-solid CBR and CB7:** last naturally sorted page and optional spine image. **PDF:** only the last page is rasterized, using calibre's bundled tools, at bounded resolution. **EPUB / KEPUB:** named back-cover image or a suitable image referenced by the last reading-order document; this does not pick an arbitrary last image from the ZIP. **MOBI / AZW / AZW3 / PRC:** best-effort last portrait image from a bounded scan of image records, excluding identified covers/thumbnails; this is a heuristic, not guaranteed back-cover metadata. **FB2 / FBZ:** a suitable image referenced at the end of the last body. **Other formats or missing artwork:** generated back and spine using title and authors. Detected encrypted PDF, EPUB and Mobipocket content falls back to the front cover; nothing is decrypted. EPUB font obfuscation alone is allowed. Filename aliases for the spine include `side`, `spine`, `tranche`, `book-spine`, `cover-spine`, and `spine-cover`; they are heuristics rather than a standard. Page edges use a generic paper texture; thickness follows the configurable pages-per-centimetre estimate. Solid or unreadable archives retain generated surfaces. Decoded surfaces are bounded in resolution and released when the preview closes.
- **Detect manga / right-to-left binding** (Hover mode submenu, enabled by default): place the spine on the right when the calibre tag `manga` is present (case-insensitive), ComicInfo identifies a manga/right-to-left comic, or EPUB/Mobipocket metadata indicates right-to-left progression. Disable it to keep the spine on the left for all books. Optional file metadata is read in the background. Generated spines sample the dominant colour of the appropriate cover edge (left normally, right for manga/RTL), with contrasting title/author text. Existing spine images are preserved.
- **Fan out** (plugin submenu): **Disabled** opens the top book directly; **Standard** (default) spreads covers at their normal size in a scrollable grid; **Fill display** adjusts cover size to fit the entire stack into the available viewport. Covers grow or shrink progressively during the animation, and Fill display recalculates the layout when the window is resized. Other stacks fade out during expansion. Click to select individual books, or double-click to open one; single-book stacks always open directly. Press **Esc** or click the top-right close icon to fold the books back into their stack, restoring its size, selection and scroll position while other stacks fade back in. Animation = None skips these effects.

A series starts with the first volume you own, even when earlier volumes are missing. Books without a series are hidden by default and can be included in the settings.

Before an animated expansion, all covers in the selected stack are loaded in the background. The previous view stays visible until they are ready; press Esc or click the close icon to cancel the wait. The extra preload memory is released after the animation. Animation = None still opens the expanded view immediately.

## Customize

- **Stack rendering:** Neat keeps covers aligned; Messy gives each book a stable tilt and offset; Hybrid keeps the front cover straight.
- **Stack size:** display 1–10 covers per stack, limited to the number of books available. Larger stacks require more image loading and rendering.
- **Animation:** horizontal page curl (default), vertical or random page curl, horizontal/vertical/random slide, or None.
- **Animation duration:** 50–1500 ms, with 240 ms as the default.
- **Messy/Hybrid intensity:** 0–200%.
- **Looping:** wrap at the ends of a stack or stop there.
- **Opening book:** start with the first book or remember the last displayed book for each library, grouping and stack across restarts.

The menu action **Reset all remembered stack positions** clears this history for all libraries and groupings and returns stacks to their first available book.

Page curls can overlap when browsing quickly. Reversing the wheel reverses an active turn without restarting it. Very rapid input is compacted into a bounded number of animation layers to limit rendering and memory costs.

## Compatibility and scope

The plugin runs with a standard calibre installation and has been tested on **Windows with calibre 9.16**. Linux and macOS are declared supported but have not yet been validated here.

Series Grid adapts internal calibre view components; compatibility should be checked after significant calibre updates. View activation is not saved in calibre's named layouts.

Bulk actions use the selected books. There is no separate “edit this entire stack” command. Progress-dialog changes and global missing-volume warnings from the earlier integrated prototype are not included.

## Development

```text
plugin/       Installable plugin sources and images
tests/        Integration tests against an installed calibre
scripts/      ZIP build and isolated test runner
LICENSE       GNU General Public License v3
CHANGELOG.md  Release history
```

Build with Python 3.14 or later; no third-party Python packages are needed:

```sh
python scripts/build.py
```

The result is `dist/Series-Grid-1.0.2.zip`. The plugin's version is read from `plugin/__init__.py`; the ZIP contains the plugin files at its root, without tests or build tools.

To run the integration tests, install calibre and make `calibre-debug` and `calibre-customize` available on PATH:

```sh
python scripts/test.py
```

The runner builds the ZIP, installs it in a temporary calibre configuration and runs the integration test scripts against that installation. It does not install into your personal calibre configuration or use your library. Screenshots are written to `artifacts/`.

Optional static checks with Ruff:

```sh
ruff check plugin scripts tests
```

Generated archives, screenshots and caches are excluded from version control.

## Credits

Developed from calibre components by Kovid Goyal and contributors. Stack rendering is inspired by ComicRack.

The optional hover effect is inspired by [Konstantin Denerz's Holo Card](https://codepen.io/konstantindenerz/pen/XWPpvpg), implemented here with Qt painting and perspective transforms rather than a browser or external web assets.

**Fair warning:** Vibe coding at its peak — but I'm a real developer, just not a Python one. I provided the concept, requirements, review and hands-on testing. All implementation code was written by ChatGPT/Codex through iterative collaboration.

Distributed under the GNU General Public License v3; see [LICENSE](LICENSE).
