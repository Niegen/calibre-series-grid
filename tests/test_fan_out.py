import os
import tempfile
from pathlib import Path
from time import monotonic

from calibre.db.legacy import LibraryDatabase
from calibre.ebooks.metadata.book.base import Metadata
from calibre.gui2 import Application, gprefs
from calibre.gui2.main import option_parser
from calibre.gui2.ui import Main
from qt.core import QAction, QBuffer, QByteArray, QColor, QEvent, QEventLoop, QFont, QFontDatabase, QImage, QIODevice, QItemSelectionModel, QKeyEvent, QTimer, Qt


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def wait(ms=100):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


gprefs['quick_start_guide_added'] = True
app = Application([])
font_id = QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
if font_id >= 0:
    app.setFont(QFont(QFontDatabase.applicationFontFamilies(font_id)[0], 11))
opts, args = option_parser().parse_args([])
opts.ignore_plugins, opts.no_update_check = False, True
with tempfile.TemporaryDirectory() as folder:
    db = LibraryDatabase(folder)
    alpha = []
    for series, count, author, tag in (('Alpha', 8, 'Writer A', 'Adventure'), ('Large', 120, 'Writer B', 'Large tag')):
        for number in range(count):
            mi = Metadata(f'{series} {number + 1}', [author])
            mi.series, mi.series_index, mi.tags = series, number + 1, [tag]
            bid = db.new_api.create_book_entry(mi)
            if series == 'Alpha':
                alpha.append(bid)
            if series == 'Alpha' or number < 3 or number > count - 4:
                image = QImage(220, 320, QImage.Format.Format_RGB32)
                image.fill(QColor.fromHsv((number * 43) % 360, 160, 190))
                data = QByteArray()
                buffer = QBuffer(data)
                buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                image.save(buffer, 'PNG')
                db.new_api.set_cover({bid: bytes(data)})
    db.data.refresh()
    main = Main(opts)
    main.initialize(folder, db, (QAction(main), QAction(main)), show_gui=False)
    try:
        from calibre_plugins.niegen_series_grid.prefs import fan_out_mode, history, prefs
        action = main.iactions['Series Grid']

        def toggle_fan_out():
            action.fan_out_actions['disabled' if fan_out_mode() != 'disabled' else 'standard'].trigger()

        check(list(action.fan_out_actions) == ['disabled', 'standard', 'fill'], 'Incorrect Fan out submenu order')
        check(fan_out_mode() == 'standard', 'Default mode must remain Standard')
        prefs['series_grid_fan_out'] = False
        check(fan_out_mode() == 'disabled', 'Legacy disabled preference was not migrated')
        prefs['series_grid_fan_out'] = True

        view, model = action.view, action.view.series_model

        def wait_for_open():
            deadline = monotonic() + 10
            while view.fan_out.loading and monotonic() < deadline:
                wait(20)
            check(not view.fan_out.loading, 'Cover preload did not complete')

        source = main.library_view.model()
        prefs['series_grid_group_by'] = 'series'
        prefs['series_grid_animation'] = 'curl_horizontal'
        action.apply_settings()
        action.qaction.trigger()
        main.resize(1600, 900)
        main.show()
        wait(300)
        viewer = main.iactions['View']
        original_open, opened = viewer._view_calibre_books, []
        viewer._view_calibre_books = lambda ids: opened.extend(ids)
        try:
            index = model.index(model.book_to_group[alpha[0]], 0)
            view.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.ClearAndSelect)
            model.show_book(alpha[2], index.row())
            wait()
            check(action.fan_out_actions['standard'].isChecked(), 'Fan out must default to enabled')
            toggle_fan_out()
            check(not prefs['series_grid_fan_out'], 'Explicitly disabling fan out must override the default')
            view.double_clicked(index)
            wait_for_open()
            check(opened == [alpha[2]] and not view.fan_out.active, 'Disabled double-click must open the top book')
            opened.clear()
            other = model.index(1, 0)
            view.selectionModel().select(other, QItemSelectionModel.SelectionFlag.Select)
            wait()
            toggle_fan_out()
            check(prefs['series_grid_fan_out'], 'Menu toggle not persisted')
            selected, positions = set(main.library_view.get_selected_ids()), dict(model.positions)
            scroll = view.verticalScrollBar().value()
            prefs['series_grid_opening_book'], prefs['series_grid_animation_duration'] = 'last', 1000
            original_scene = view.viewport().grab().toImage()
            other_center = view.visualRect(other).center()
            reset_updates = []

            def record_reset():
                reset_updates.append(view.updatesEnabled())

            model.modelReset.connect(record_reset)
            try:
                view.double_clicked(index)
                wait_for_open()
            finally:
                model.modelReset.disconnect(record_reset)
            check(reset_updates and not any(reset_updates), 'Opening repainted the intermediate model before animation started')
            check(view.updatesEnabled(), 'Opening left viewport updates disabled')
            check(view.fan_out.active and model.rowCount() == len(alpha), 'Stack did not expand')
            check(view.fan_out.close_button.isVisible(), 'Expanded view must show its close button')
            wait(100)
            check([model.book_id(row) for row in range(model.rowCount())] == alpha, 'Expanded series order changed')
            check(not opened, 'Expanding launched a viewer')
            check(view.fan_out.animation.state() == view.fan_out.animation.State.Running, 'Animation did not start')
            view.fan_out.animation.setCurrentTime(0)
            first_frame = view.grab().toImage()
            check(view.fan_out.backdrop is not None and view.fan_out.stack_image is not None, 'Missing fade snapshots')
            check(view.viewport().grab().toImage().pixelColor(other_center) == original_scene.pixelColor(other_center),
                  'Other stacks disappeared at the start instead of fading')
            check(view.fan_out.backdrop.hasAlphaChannel(), 'Fade snapshot must retain transparency')
            opening = view.viewport().grab().toImage()
            background = view.viewport().palette().color(view.viewport().backgroundRole())
            check(opening.pixelColor(view.fan_out.origin.center()) == background, 'Original stack must disappear immediately on expansion')
            first_frame.save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'fan-out-start.png'))
            view.fan_out.animation.setCurrentTime(500)
            middle_frame = view.grab().toImage()
            middle_frame.save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'fan-out-middle.png'))
            check(first_frame != middle_frame, 'Covers did not move during expansion')
            view.fan_out.animation.setCurrentTime(1000)
            wait()
            check(view.fan_out.close_button.x() == view.viewport().width() - view.fan_out.close_button.width() - 8,
                  'Close button must remain anchored inside the top-right of the viewport')
            check(view.grab().save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'fan-out-preview.png')), 'Screenshot failed')
            model.save_positions()
            saved = history['libraries'][str(db.new_api.library_id)]
            check(saved.get('["series", "Alpha"]') == alpha[2], 'Fan out changed persisted stack position')
            view.selectionModel().setCurrentIndex(model.index(5, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect)
            check(main.library_view.get_selected_ids() == [alpha[5]], 'Expanded selection must target individual books')
            view.double_clicked(model.index(5, 0))
            wait_for_open()
            check(opened == [alpha[5]], 'Expanded double-click did not open the individual book')
            app.sendEvent(view, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
            check(view.fan_out.closing and view.fan_out.active, 'Esc must animate the collapse before restoring the model')
            check(view.fan_out.animation.direction() == view.fan_out.animation.Direction.Backward, 'Collapse did not reverse the animation')
            view.fan_out.animation.setCurrentTime(500)
            collapsing_frame = view.grab().toImage()
            collapsing_frame.save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'fan-out-collapse.png'))
            view.fan_out.animation.setCurrentTime(0)
            wait()
            check(not view.fan_out.active and model.rowCount() == 2,
                  f'Esc did not return to stacks: active={view.fan_out.active}, groups={model.groups!r}')
            check(model.positions == positions, 'Esc changed stack positions')
            check(set(main.library_view.get_selected_ids()) == selected, 'Esc did not restore selection')
            check(view.current_book == alpha[2], 'Esc did not restore the displayed cover')
            check(view.verticalScrollBar().value() == scroll, 'Esc did not restore scrolling')
            check(view.fan_out.backdrop is None and view.fan_out.stack_image is None, 'Collapse retained snapshot memory')
            check(view.fan_out.close_button.isHidden(), 'Normal stack view must hide the close button')
            # Filtering can leave only one book in a group. It must open
            # directly even though the fan-out option remains enabled.
            source.search('title:"=Alpha 1"')
            wait(250)
            opened.clear()
            view.double_clicked(model.index(0, 0))
            wait_for_open()
            check(opened == [alpha[0]] and not view.fan_out.active, 'Single-book stack must open directly')
            source.search('')
            wait(250)
            view.selectionModel().setCurrentIndex(model.index(model.book_to_group[alpha[0]], 0),
                                                  QItemSelectionModel.SelectionFlag.ClearAndSelect)
            # Escape during the opening must reverse at the same frame.
            view.double_clicked(view.currentIndex())
            wait_for_open()
            view.fan_out.animation.setCurrentTime(400)
            before_reverse = view.grab().toImage()
            view.fan_out.close_button.click()
            check(view.fan_out.closing, 'Close button must trigger the same animated return as Esc')
            check(view.grab().toImage() == before_reverse, 'Reversing opening caused a visual jump')
            view.fan_out.animation.setCurrentTime(0)
            wait()
            for grouping in ('authors', 'tags'):
                prefs['series_grid_group_by'] = grouping
                action.apply_settings()
                view.double_clicked(model.index(model.book_to_group[alpha[0]], 0))
                wait_for_open()
                check(view.fan_out.active and model.rowCount() == len(alpha), 'Grouping failed: ' + grouping)
                toggle_fan_out()
                check(not view.fan_out.active, 'Disabling the option must close expansion')
                toggle_fan_out()
            prefs['series_grid_group_by'] = 'series'
            action.apply_settings()
            large = next(row for row, (key, books) in enumerate(model.groups) if key == ('series', 'Large'))
            view.double_clicked(model.index(large, 0))
            wait_for_open()
            wait(1200)
            check(model.rowCount() == 120 and view.verticalScrollBar().maximum() > 0, 'Large stack not scrollable')
            view.verticalScrollBar().setValue(view.verticalScrollBar().maximum())
            wait()
            check(len(view.visible_rows) < 40, 'Fan out paints the entire stack')
            check(len(view.delegate.cover_cache.renderer.wanted_ids) < 40, 'Fan out requested the entire stack')
            app.sendEvent(view, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
            check(view.fan_out.closing, 'Scrolled stack must collapse with animation')
            view.fan_out.animation.setCurrentTime(0)
            wait()
            view.double_clicked(model.index(model.book_to_group[alpha[0]], 0))
            wait_for_open()
            source.search('series:Large')
            wait(250)
            check(not view.fan_out.active and model.rowCount() == 1, 'Filter must close an absent expanded stack')
            source.search('')
            wait()
            # Fill display enlarges small stacks and shrinks large ones.
            source.search('title:"=Alpha 1" or title:"=Alpha 2"')
            wait(250)
            action.fan_out_actions['fill'].trigger()
            check(fan_out_mode() == 'fill' and prefs['series_grid_fan_out_mode'] == 'fill', 'Fill mode not persisted')
            normal_size, normal_spacing = view.delegate.item_size, view.spacing()
            view.grab()
            wait(200)
            cached_before_open = {book for book in alpha[:2] if view.delegate.cover_cache.peek(book) is not None}
            check(cached_before_open, 'Opening-cache regression needs existing cover thumbnails')
            view.double_clicked(model.index(0, 0))
            wait_for_open()
            view.grab()
            check(all(view.delegate.cover_cache.peek(book) is not None for book in cached_before_open),
                  'Fill display discarded drawable covers on the first animation frame')
            wait(100)
            check(view.fan_out.fit_size.width() > normal_size.width(), 'Small stacks must grow to fill the display')
            original_paint, painted_sizes = view.delegate.paint, []

            def record_paint(painter, option, index):
                painted_sizes.append(option.rect.width())
                return original_paint(painter, option, index)

            view.delegate.paint = record_paint
            try:
                view.fan_out.animation.setCurrentTime(0)
                view.grab()
                start_width = painted_sizes[-1]
                painted_sizes.clear()
                view.fan_out.animation.setCurrentTime(500)
                view.grab()
                middle_width = painted_sizes[-1]
                check(start_width < middle_width < view.fan_out.fit_size.width(), 'Cover growth must be animated, not applied instantly')
            finally:
                view.delegate.paint = original_paint
            view.fan_out.animation.setCurrentTime(1000)
            wait(250)

            def check_fitted():
                bounds = view.viewport().rect()
                for row in range(model.rowCount()):
                    rect = view.visualRect(model.index(row, 0))
                    check(bounds.contains(rect), f'Book {row} falls outside Fill display: {rect!r} in {bounds!r}; fit={view.fan_out.fit_size!r}, spacing={view.spacing()}, timer={view.fan_out.fit_timer.isActive()}')
                check(view.verticalScrollBar().maximum() == 0 and view.horizontalScrollBar().maximum() == 0,
                      'Fill display must not need scrolling')

            check_fitted()
            check(view.grab().save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'fan-out-fill-large-covers.png')), 'Fill screenshot failed')
            main.resize(1050, 680)
            wait(250)
            check_fitted()
            main.resize(1600, 900)
            wait(250)
            check_fitted()
            action.fan_out_actions['standard'].trigger()
            check(view.fan_out.fit_size is None and view.spacing() == normal_spacing, 'Standard mode must restore normal cover sizing')
            check(sum(a.isChecked() for a in action.fan_out_actions.values()) == 1, 'Modes must be mutually exclusive')
            action.fan_out_actions['fill'].trigger()
            view.fan_out.leave()
            check(view.fan_out.fit_size is None and view.spacing() == normal_spacing, 'Returning to stacks must restore cover sizing')
            source.search('')
            wait(250)
            large = next(row for row, (key, books) in enumerate(model.groups) if key == ('series', 'Large'))
            view.double_clicked(model.index(large, 0))
            wait_for_open()
            wait(100)
            check(view.fan_out.fit_size.width() < normal_size.width(), 'Large stacks must shrink to fit')
            pinned_covers = dict(view.fan_out.saved_covers)
            original_thumbnail_size = view.fan_out.saved_thumbnail_size
            check(pinned_covers, 'Return-cache regression requires previously loaded stack covers')
            check(len(pinned_covers) < 40, 'Return cache must pin visible stacks, not the expanded group')
            painted_sizes.clear()
            view.delegate.paint = record_paint
            try:
                view.fan_out.animation.setCurrentTime(0)
                view.grab()
                start_width = painted_sizes[-1]
                painted_sizes.clear()
                view.fan_out.animation.setCurrentTime(500)
                view.grab()
                check(view.fan_out.fit_size.width() < painted_sizes[-1] < start_width,
                      'Cover shrinking must be animated, not applied instantly')
            finally:
                view.delegate.paint = original_paint
            view.fan_out.animation.setCurrentTime(1000)
            wait(250)
            check_fitted()
            image = view.grab().toImage()
            rect = view.visualRect(model.index(0, 0))
            cover_color = QColor.fromHsv(0, 160, 190)
            # The disk thumbnail cache can use JPEG, so allow minor color
            # differences while checking that the cover fills its own area.
            cover_pixels = sum(all(abs(actual - expected) <= 5 for actual, expected in zip(
                image.pixelColor(x, rect.top() + rect.height() // 3).getRgb()[:3], cover_color.getRgb()[:3]))
                for x in range(rect.left(), rect.right() + 1))
            expected_cover_width = view.delegate.cover_size.width() * rect.width() / view.delegate.item_size.width()
            check(cover_pixels > expected_cover_width * 0.7, 'Small thumbnails were scaled down twice instead of filling their tile')
            check(view.grab().save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'fan-out-fill-120-books.png')), 'Dense fill screenshot failed')
            view.fan_out.close_button.click()
            check(view.fan_out.closing, 'Fill mode must animate returning to stacks')
            view.fan_out.animation.setCurrentTime(1)
            last_animation_frame = view.viewport().grab().toImage()
            stack_center = view.fan_out.origin.center()
            view.fan_out.animation.setCurrentTime(0)
            check(view.fan_out.fit_size is None, 'Fill sizing leaked into the stack view')
            cache = view.delegate.cover_cache
            check(cache.thumbnail_size == original_thumbnail_size, 'Original thumbnail size must be restored before repainting')
            check(all(cache.peek(book) is not None for book in pinned_covers),
                  'Returning to stacks must not display a cold thumbnail cache')
            check(view.updatesEnabled(), 'Returning to stacks left updates disabled')
            check(view.last_scroll_at == 0, 'Cached rear covers must not be delayed by the restored scroll position')
            check(not view.fan_out.saved_covers, 'Pinned covers were not released after restoring the live cache')
            first_live_frame = view.viewport().grab().toImage()
            check(first_live_frame.pixelColor(stack_center) == last_animation_frame.pixelColor(stack_center),
                  'The visible cover flickered between the final animation frame and the live stack view')
            wait()
            action.fan_out_actions['standard'].trigger()
            prefs['series_grid_animation'] = 'none'
            view.double_clicked(model.index(model.book_to_group[alpha[0]], 0))
            wait_for_open()
            check(view.fan_out.active and view.fan_out.animation.state() != view.fan_out.animation.State.Running,
                  'None mode must expand immediately')
            action.qaction.trigger()
            check(not view.fan_out.active, 'Layout switch left expansion active')
            action.qaction.trigger()
            view.double_clicked(model.index(model.book_to_group[alpha[0]], 0))
            wait_for_open()
            saved_positions = dict(view.fan_out.saved_positions)
            # A DB change must stop expansion without persisting temporary
            # singleton rows as remembered stack positions.
            view.set_database(db, stage=0)
            check(not view.fan_out.active and model.positions == saved_positions, 'DB switch lost remembered stack positions')
            view.set_database(db, stage=1)
            # Hold back thumbnail rendering to prove that animation cannot
            # start early, and that waiting remains cancellable.
            prefs['series_grid_animation'] = 'curl_horizontal'
            action.fan_out_actions['standard'].trigger()
            renderer = view.delegate.cover_cache.renderer
            wait(200)
            renderer.ram_cache.clear()
            original_request, requested = renderer.request_render, set()
            renderer.request_render = lambda book: requested.add(book)
            try:
                view.fan_out.enter(model.index(model.book_to_group[alpha[0]], 0))
                wait(100)
                check(view.fan_out.loading and view.fan_out.animation.state() == view.fan_out.animation.State.Stopped,
                      'Animation started before covers were loaded')
                check(set(alpha).issubset(requested) and view.fan_out.preload_ids == frozenset(alpha),
                      'Preloading must request the entire stack')
                app.sendEvent(view, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
                check(not view.fan_out.active and not view.fan_out.preload_timer.isActive(), 'Esc did not cancel pending loading')
            finally:
                renderer.request_render = original_request
            starts = []

            def record_start(state, previous):
                if state == view.fan_out.animation.State.Running:
                    starts.append(set(view.fan_out.preloaded) == set(alpha)
                                  and all(view.delegate.cover_cache.peek(book) is not None for book in alpha))

            view.fan_out.animation.stateChanged.connect(record_start)
            view.fan_out.enter(model.index(model.book_to_group[alpha[0]], 0))
            wait_for_open()
            view.fan_out.animation.stateChanged.disconnect(record_start)
            check(starts == [True], 'Animation must start only with every stack cover ready')
            view.fan_out.leave()
            print('PASS: fan-out menu, double-click, animated frames, Esc restoration, persistence, groupings, large stacks, filters, None and layout exit')
        finally:
            viewer._view_calibre_books = original_open
    finally:
        main.shutdown(write_settings=False)
