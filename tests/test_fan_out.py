import os
import tempfile
from pathlib import Path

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
        from calibre_plugins.niegen_series_grid.prefs import history, prefs
        action = main.iactions['Series Grid']
        view, model = action.view, action.view.series_model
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
            check(action.fan_out_action.isChecked(), 'Fan out must default to enabled')
            action.fan_out_action.trigger()
            check(not prefs['series_grid_fan_out'], 'Explicitly disabling fan out must override the default')
            view.double_clicked(index)
            check(opened == [alpha[2]] and not view.fan_out.active, 'Disabled double-click must open the top book')
            opened.clear()
            other = model.index(1, 0)
            view.selectionModel().select(other, QItemSelectionModel.SelectionFlag.Select)
            wait()
            action.fan_out_action.trigger()
            check(prefs['series_grid_fan_out'], 'Menu toggle not persisted')
            selected, positions = set(main.library_view.get_selected_ids()), dict(model.positions)
            scroll = view.verticalScrollBar().value()
            prefs['series_grid_opening_book'], prefs['series_grid_animation_duration'] = 'last', 1000
            original_scene = view.viewport().grab().toImage()
            other_center = view.visualRect(other).center()
            view.double_clicked(index)
            check(view.fan_out.active and model.rowCount() == len(alpha), 'Stack did not expand')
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
            check(view.grab().save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'fan-out-preview.png')), 'Screenshot failed')
            model.save_positions()
            saved = history['libraries'][str(db.new_api.library_id)]
            check(saved.get('["series", "Alpha"]') == alpha[2], 'Fan out changed persisted stack position')
            view.selectionModel().setCurrentIndex(model.index(5, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect)
            check(main.library_view.get_selected_ids() == [alpha[5]], 'Expanded selection must target individual books')
            view.double_clicked(model.index(5, 0))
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
            # Filtering can leave only one book in a group. It must open
            # directly even though the fan-out option remains enabled.
            source.search('title:"=Alpha 1"')
            wait(250)
            opened.clear()
            view.double_clicked(model.index(0, 0))
            check(opened == [alpha[0]] and not view.fan_out.active, 'Single-book stack must open directly')
            source.search('')
            wait(250)
            view.selectionModel().setCurrentIndex(model.index(model.book_to_group[alpha[0]], 0),
                                                  QItemSelectionModel.SelectionFlag.ClearAndSelect)
            # Escape during the opening must reverse at the same frame.
            view.double_clicked(view.currentIndex())
            view.fan_out.animation.setCurrentTime(400)
            before_reverse = view.grab().toImage()
            app.sendEvent(view, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
            check(view.grab().toImage() == before_reverse, 'Reversing opening caused a visual jump')
            view.fan_out.animation.setCurrentTime(0)
            wait()
            for grouping in ('authors', 'tags'):
                prefs['series_grid_group_by'] = grouping
                action.apply_settings()
                view.double_clicked(model.index(model.book_to_group[alpha[0]], 0))
                check(view.fan_out.active and model.rowCount() == len(alpha), 'Grouping failed: ' + grouping)
                action.fan_out_action.trigger()
                check(not view.fan_out.active, 'Disabling the option must close expansion')
                action.fan_out_action.trigger()
            prefs['series_grid_group_by'] = 'series'
            action.apply_settings()
            large = next(row for row, (key, books) in enumerate(model.groups) if key == ('series', 'Large'))
            view.double_clicked(model.index(large, 0))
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
            source.search('series:Large')
            wait(250)
            check(not view.fan_out.active and model.rowCount() == 1, 'Filter must close an absent expanded stack')
            source.search('')
            wait()
            prefs['series_grid_animation'] = 'none'
            view.double_clicked(model.index(model.book_to_group[alpha[0]], 0))
            check(view.fan_out.active and view.fan_out.animation.state() != view.fan_out.animation.State.Running,
                  'None mode must expand immediately')
            action.qaction.trigger()
            check(not view.fan_out.active, 'Layout switch left expansion active')
            action.qaction.trigger()
            view.double_clicked(model.index(model.book_to_group[alpha[0]], 0))
            saved_positions = dict(view.fan_out.saved_positions)
            # A DB change must stop expansion without persisting temporary
            # singleton rows as remembered stack positions.
            view.set_database(db, stage=0)
            check(not view.fan_out.active and model.positions == saved_positions, 'DB switch lost remembered stack positions')
            view.set_database(db, stage=1)
            print('PASS: fan-out menu, double-click, animated frames, Esc restoration, persistence, groupings, large stacks, filters, None and layout exit')
        finally:
            viewer._view_calibre_books = original_open
    finally:
        main.shutdown(write_settings=False)
