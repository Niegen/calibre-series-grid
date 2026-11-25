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
- **Fan out mode** (plugin menu, on by default): double-click a stack to spread its covers into a grid, fading out other stacks. Click to select individual books, or double-click to open one. Press **Esc** to fold the covers back into their stack as other stacks fade back in, restoring the previous stack selection, displayed books and scroll position. Pressing Esc during expansion reverses the animation from its current frame. With this option off, double-click opens the top book directly. Large stacks remain scrollable and load visible covers progressively; Animation = None skips the spreading animation.

A series starts with the first volume you own, even when earlier volumes are missing. Books without a series are hidden by default and can be included in the settings.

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

**Fair warning:** Vibe coding at its peak — but I'm a real developer, just not a Python one. I provided the concept, requirements, review and hands-on testing. All implementation code was written by ChatGPT/Codex through iterative collaboration.

Distributed under the GNU General Public License v3; see [LICENSE](LICENSE).
