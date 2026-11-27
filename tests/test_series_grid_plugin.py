import os
import tempfile
from pathlib import Path
from qt.core import QAction, QEventLoop, QTimer, QImage, QColor, Qt, QPoint, QPointF, QWheelEvent, QEvent, QMouseEvent, QFont, QFontDatabase
from calibre.db.legacy import LibraryDatabase
from calibre.ebooks.metadata.book.base import Metadata
from calibre.gui2 import Application, gprefs
from calibre.gui2.main import option_parser
from calibre.gui2.ui import Main


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def wait(ms=250):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


gprefs['quick_start_guide_added'] = True
app = Application([])
font_id = QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
if font_id >= 0:
    app.setFont(QFont(QFontDatabase.applicationFontFamilies(font_id)[0], 11))
check(not os.environ.get('CALIBRE_DEVELOP_FROM'), 'Must use installed, unmodified calibre')
opts, args = option_parser().parse_args([])
opts.ignore_plugins = False
opts.no_update_check = True
with tempfile.TemporaryDirectory() as folder:
    db = LibraryDatabase(folder)
    ids = []
    for title, series, number, authors, tags in (
        ('Alpha 3', 'Alpha', 3, ['Writer A', 'Writer B'], ['Adventure', 'Fantasy']),
        ('Alpha 5', 'Alpha', 5, ['Writer A'], ['Fantasy']),
        ('Beta 1', 'Beta', 1, ['Writer B'], ['Adventure']),
        ('Standalone', None, 1, ['Writer C'], []),
    ):
        mi = Metadata(title, authors)
        mi.series, mi.series_index, mi.tags = series, number, tags
        bid = db.new_api.create_book_entry(mi)
        ids.append(bid)
        image = QImage(220, 320, QImage.Format.Format_RGB32)
        image.fill(QColor('#267a97'))
        from qt.core import QBuffer, QByteArray, QIODevice
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, 'PNG')
        db.new_api.set_cover({bid: bytes(data)})
    db.data.refresh()
    main = Main(opts)
    main.initialize(folder, db, (QAction(main), QAction(main)), show_gui=False)
    try:
        check(not hasattr(main, 'series_grid'), 'Built-in development view must be absent')
        action = main.iactions['Series Grid']
        check(action.view is not None, 'Plugin view not installed')
        main.keyboard.finalize()
        check(any(s.toString() == 'Ctrl+Shift+G' for s in action.menuless_qaction.shortcuts()), 'Missing shortcut')
        view = action.view
        from calibre_plugins.niegen_series_grid.prefs import prefs
        prefs['series_grid_group_by'] = 'series'
        prefs['series_grid_show_standalone'] = False
        action.apply_settings()
        action.qaction.trigger()
        wait()
        av = main.library_view.alternate_views
        check(av.current_view is view, 'Toggle did not show plugin')
        check(view.model().rowCount() == 2, 'Incorrect series grouping')
        from qt.core import QHelpEvent, QModelIndex, QStyleOptionViewItem
        empty_help = QHelpEvent(QEvent.Type.ToolTip, QPoint(-1, -1), QPoint(-1, -1))
        check(view.delegate.helpEvent(empty_help, view, QStyleOptionViewItem(), QModelIndex()) is False,
              'Tooltip on empty space should be ignored')
        index = view.model().index(0, 0)
        from qt.core import QItemSelectionModel
        view.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        wait()
        check(set(main.library_view.get_selected_ids()) == set(ids[:2]), 'Stack selection not propagated')
        check(main.library_view.current_book == ids[0], 'Preview target is not top cover')
        main.resize(1100, 750)
        main.show()
        wait(750)
        point = view.visualRect(index).center()
        wheel = QWheelEvent(QPointF(point), QPointF(point), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        view.wheelEvent(wheel)
        wait(350)
        check(view.current_book == ids[1], 'Wheel did not navigate')
        check(main.library_view.current_book == ids[1], 'Preview not synchronized')
        check(set(main.library_view.get_selected_ids()) == set(ids[:2]), 'Wheel lost stack membership')
        check(main.book_details.last_data.get('book_id') == ids[1], 'Book Details wrong book')

        def check_view_action(expected, internal=False):
            viewer = main.iactions['View']
            original_open = viewer._view_calibre_books
            selected = set(main.library_view.get_selected_ids())
            opened = []
            viewer._view_calibre_books = lambda book_ids: opened.append((list(book_ids), viewer.force_internal_viewer))
            try:
                (viewer.internal_view_action if internal else viewer.menuless_qaction).trigger()
                check(opened == [(expected, internal)], f'Wrong books opened: {opened!r}, expected {expected!r}')
                check(set(main.library_view.get_selected_ids()) == selected, 'Viewing changed batch selection')
                check(not viewer.force_internal_viewer, 'Internal viewer flag was not restored')
            finally:
                viewer._view_calibre_books = original_open

        check_view_action([ids[1]])
        check_view_action([ids[1]], internal=True)
        action.qaction.trigger()
        wait()
        native_selection = [main.library_view.model().id(row) for row in main.library_view.selectionModel().selectedRows()]
        check(len(native_selection) > 1, 'Native view fallback requires multiple selected books')
        check_view_action(native_selection)
        action.qaction.trigger()
        wait()
        # An explicit single-book request must retain its own target.
        viewer = main.iactions['View']
        original_open = viewer._view_calibre_books
        opened = []
        viewer._view_calibre_books = lambda book_ids: opened.extend(book_ids)
        try:
            source = main.library_view.model()
            other = source.index(view.series_model.book_to_source[ids[2]], 0)
            viewer.view_triggered(other)
            check(opened == [ids[2]], 'Explicit book opening was redirected to the active stack')
        finally:
            viewer._view_calibre_books = original_open

        second = view.model().index(1, 0)
        second_point = view.visualRect(second).center()
        for expected in (set(ids[:3]), set(ids[:2])):
            for kind, buttons in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton), (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
                app.sendEvent(view.viewport(), QMouseEvent(kind, QPointF(second_point), QPointF(second_point), Qt.MouseButton.LeftButton,
                                                       buttons, Qt.KeyboardModifier.ControlModifier))
            wait()
            check(set(main.library_view.get_selected_ids()) == expected, 'Ctrl-click did not toggle complete stack')
            check_view_action([view.current_book])
            check_view_action([view.current_book], internal=True)
        for mode in ('neat', 'messy', 'hybrid'):
            prefs['series_grid_stack_rendering'] = mode
            prefs['series_grid_stack_size'] = 10
            action.apply_settings()
            wait(100)
            check(not view.grab().isNull(), 'Stack rendering failed: ' + mode)
        for animation in ('curl_horizontal', 'curl', 'curl_random', 'horizontal', 'vertical', 'slide_random', 'none'):
            prefs['series_grid_animation'] = animation
            view.wheelEvent(wheel)
            wait(300)
            check(set(main.library_view.get_selected_ids()) == set(ids[:2]), 'Animation changed stack selection')
        prefs['series_grid_animation'] = 'curl_horizontal'
        prefs['series_grid_stack_size'] = 3
        action.apply_settings()
        check(main.grab().save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'series-grid-plugin-preview.png')), 'Screenshot failed')
        source = main.library_view.model()
        source.search('series:false')
        wait(500)
        check(view.model().rowCount() == 0, 'Filter did not empty view')
        check(main.book_details.book_info.isHidden(), 'Stale details still visible')
        action.qaction.trigger()
        wait(500)
        check(av.current_view is not view, 'Toggle did not leave plugin')
        check(not main.book_details.book_info.isHidden(), 'Details not restored')
        selected = [main.library_view.model().id(row) for row in main.library_view.selectionModel().selectedRows()]
        check_view_action(selected)
        source.search('')
        prefs['series_grid_group_by'] = 'tags'
        action.apply_settings()
        action.qaction.trigger()
        wait()
        check(view.model().rowCount() == 2, f'Tag grouping failed: {view.series_model.groups!r}; source rows={source.rowCount()}')
        prefs['series_grid_group_by'] = 'authors'
        action.apply_settings()
        wait()
        check(view.model().rowCount() == 3, 'Author grouping failed')
        from calibre_plugins.niegen_series_grid.series_grid import SeriesModel, cover_pose
        model = view.series_model
        prefs['series_grid_group_by'] = 'series'
        action.apply_settings()
        index = model.index(model.book_to_group[ids[0]], 0)
        row = index.row()
        # No looping: navigation and neighbor prefetch stop at the endpoints.
        prefs['series_grid_loop'] = False
        model.show_book(ids[0], row)
        check(not model.step(row, -1), 'Non-looping mode wrapped backwards')
        check(model.step(row, 100), 'Non-looping mode failed to reach the last book')
        check(model.book_id(row) == ids[1], 'Non-looping mode overshot the endpoint')
        check(not model.step(row, 1), 'Non-looping mode wrapped forwards')
        check(set(model.nearby_books(row)) == set(ids[:2]), 'Non-looping prefetch invalid')
        prefs['series_grid_loop'] = True
        check(model.step(row, 1) and model.book_id(row) == ids[0], 'Looping no longer works')
        # Stable poses scale continuously, and Hybrid leaves the front straight.
        prefs['series_grid_stack_rendering'] = 'messy'
        prefs['series_grid_messiness'] = 100
        normal_pose = cover_pose(ids[0])
        prefs['series_grid_messiness'] = 200
        check(cover_pose(ids[0]) == tuple(v * 2 for v in normal_pose), 'Intensity did not scale pose')
        prefs['series_grid_messiness'] = 0
        check(cover_pose(ids[0]) == (0, 0, 0), 'Zero intensity not straight')
        prefs['series_grid_messiness'] = 200
        prefs['series_grid_stack_rendering'] = 'hybrid'
        check(cover_pose(ids[0], front=True) == (0, 0, 0), 'Hybrid front tilted')
        action.apply_settings()
        # Duration applies to both curl and slide transitions.
        prefs['series_grid_animation_duration'] = 570
        for mode in ('curl_horizontal', 'vertical'):
            prefs['series_grid_animation'] = mode
            view.delegate.start_transition(row, ids[0], 1, False)
            check(view.delegate.transition_animation.duration() == 570, 'Duration not applied')
            view.delegate.transition_animation.stop()
            view.delegate.finish_transition()
        # Modified wheel browses only when the required modifier is held.
        model.show_book(ids[0], row)
        view.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        view.scrollTo(index)
        wait()
        point = view.visualRect(index).center()
        for mode, modifier in (('ctrl', Qt.KeyboardModifier.ControlModifier), ('alt', Qt.KeyboardModifier.AltModifier)):
            prefs['series_grid_wheel_mode'] = mode
            unmodified = QWheelEvent(QPointF(point), QPointF(point), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                                    Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
            view.wheelEvent(unmodified)
            check(model.book_id(row) == ids[0], 'Unmodified wheel browsed in modified mode')
            view.scrollTo(index)
            wait()
            point = view.visualRect(index).center()
            modified = QWheelEvent(QPointF(point), QPointF(point), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                                  modifier, Qt.ScrollPhase.NoScrollPhase, False)
            view.wheelEvent(modified)
            check(model.book_id(row) == ids[1], 'Modified wheel did not browse')
            model.show_book(ids[0], row)
        prefs['series_grid_wheel_mode'] = 'direct'
        # Last viewed books persist to disk and load into a fresh model.
        prefs['series_grid_opening_book'] = 'last'
        model.show_book(ids[1], row)
        model.save_positions()
        fresh = SeriesModel(None)
        fresh.setSourceModel(source)
        check(fresh.book_id(fresh.book_to_group[ids[0]]) == ids[1], 'Last viewed book not restored')
        from calibre.utils.config import JSONConfig
        persisted = JSONConfig('plugins/niegen_series_grid_positions')
        check(str(db.new_api.library_id) in persisted['libraries'], 'History not written to disk')
        action.qaction.trigger()
        main.library_view.set_current_row(source.db.row(ids[0]), for_sync=True)
        action.qaction.trigger()
        check(model.book_id(model.book_to_group[ids[0]]) == ids[1], 'Opening the view reset the remembered cover')
        prefs['series_grid_opening_book'] = 'first'
        first = SeriesModel(None)
        first.setSourceModel(source)
        check(first.book_id(first.book_to_group[ids[0]]) == ids[0], 'First-book mode restored history')
        prefs['series_grid_opening_book'] = 'last'
        print('PASS: configurable duration, loop boundaries, pose intensity, modifier wheel and persistent startup position')
        from calibre_plugins.niegen_series_grid.prefs import history
        history['libraries'] = {**history['libraries'], 'other-library-test': {'["tags", "Fantasy"]': 99}}
        model.show_book(ids[1], row)
        view.selectionModel().setCurrentIndex(model.index(row, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect)
        check(model.save_positions_timer.isActive() or model.remembered_positions, 'No remembered positions to reset')
        action.reset_positions_action.trigger()
        wait(300)
        check(history['libraries'] == {}, 'Reset did not clear all libraries')
        check(not model.remembered_positions, 'Reset kept in-memory positions')
        check(not model.save_positions_timer.isActive(), 'Old save timer survived reset')
        check(all(model.positions[key] == books[0] for key, books in model.groups), 'Stacks not reset to first available book')
        check(main.library_view.current_book == ids[0], 'Preview did not return to first book')
        check(set(main.library_view.get_selected_ids()) == set(ids[:2]), 'Reset changed full-stack selection')
        prefs['series_grid_group_by'] = 'tags'
        action.apply_settings()
        check(all(model.positions[key] == books[0] for key, books in model.groups), 'Tag stack kept an old position after reset')
        prefs['series_grid_group_by'] = 'series'
        action.apply_settings()
        print('PASS: reset remembered positions across libraries/groupings, preview and selection')
        # A library switch must reset the plugin cache/model without old IDs.
        original_db = db
        with tempfile.TemporaryDirectory() as other_folder:
            other = LibraryDatabase(other_folder)
            mi = Metadata('New library book', ['Other author'])
            mi.series, mi.series_index = 'Alpha', 2
            other_id = other.new_api.create_book_entry(mi)
            other.data.refresh()
            source.set_database(other)
            av.set_database(other)
            av.set_database(other, stage=1)
            action.library_changed(other)
            prefs['series_grid_group_by'] = 'series'
            action.apply_settings()
            wait(250)
            check(view.model().rowCount() == 1, 'Library switch did not reset groups')
            check(view.model().id(0) == other_id, 'Wrong book after library switch')
            source.set_database(original_db)
            av.set_database(original_db)
            av.set_database(original_db, stage=1)
            action.library_changed(original_db)
            other.close()
        from calibre_plugins.niegen_series_grid.config import ConfigWidget
        # Simulate the old preference module remaining cached after an upgrade.
        upgrade_keys = ('series_grid_animation_duration', 'series_grid_loop', 'series_grid_messiness',
                        'series_grid_opening_book', 'series_grid_wheel_mode')
        saved_preferences = dict(prefs)
        for key in upgrade_keys:
            dict.pop(prefs, key, None)
            prefs.defaults.pop(key, None)
        config = ConfigWidget()
        check(config.duration.value() == 240 and config.loop.isChecked(), 'Missing defaults after upgrade')
        check(config.messiness.value() == 100 and config.opening_book.currentData() == 'first', 'Wrong defaults after upgrade')
        check(config.wheel_mode.currentData() == 'direct', 'Wrong wheel default after upgrade')
        for key, value in saved_preferences.items():
            prefs[key] = value
        config = ConfigWidget()
        check(config.size.maximum() == 10, 'Wrong stack size limit')
        config.duration.setValue(380)
        config.hover_edge_relief.setValue(250)
        config.pages_per_cm.setValue(400)
        check(config.spine_text_min_pages.value() == 60, 'Wrong default threshold for spine text')
        config.spine_text_min_pages.setValue(120)
        from qt.core import QFontDatabase
        font_family = QFontDatabase.families()[-1]
        config.spine_font.setCurrentFont(QFont(font_family))
        config.loop.setChecked(False)
        config.messiness.setValue(150)
        config.opening_book.setCurrentIndex(config.opening_book.findData('last'))
        config.wheel_mode.setCurrentIndex(config.wheel_mode.findData('alt'))
        config.save_settings()
        check(prefs['series_grid_animation_duration'] == 380 and not prefs['series_grid_loop'], 'Duration/loop settings not saved')
        check(prefs['series_grid_hover_edge_relief'] == 250, 'Hover edge relief setting not saved above 100%')
        check(prefs['series_grid_pages_per_cm'] == 400, 'Book thickness setting not saved')
        check(prefs['series_grid_spine_text_min_pages'] == 120, 'Spine text page threshold not saved')
        check(prefs['series_grid_spine_font'] == font_family, 'Spine font setting not saved')
        restored_config = ConfigWidget()
        check(restored_config.spine_font.currentFont().family() == font_family, 'Spine font selection not restored')
        check(prefs['series_grid_messiness'] == 150 and prefs['series_grid_wheel_mode'] == 'alt', 'Intensity/wheel settings not saved')
        check(prefs['series_grid_opening_book'] == 'last', 'Startup setting not saved')
        configuration_scrollbars = []
        def inspect_configuration():
            from qt.core import QDialog, QScrollArea
            for dialog in app.topLevelWidgets():
                if isinstance(dialog, QDialog) and 'Series Grid' in dialog.windowTitle():
                    widget = dialog.config_widget
                    for i in range(widget.rendering.count()):
                        widget.rendering.setCurrentIndex(i)
                        dialog.layout().activate()
                        app.processEvents()
                        for area in dialog.findChildren(QScrollArea):
                            configuration_scrollbars.append((area.horizontalScrollBar().maximum(), area.verticalScrollBar().maximum()))
                    dialog.reject()
        QTimer.singleShot(150, inspect_configuration)
        action.interface_action_base_plugin.do_user_config(main)
        check(bool(configuration_scrollbars), 'Configuration dialog not inspected')
        check(all(horizontal == 0 and vertical == 0 for horizontal, vertical in configuration_scrollbars), 'Unexpected configuration scrollbar')
        prefs['series_grid_group_by'] = 'series'
        prefs['series_grid_animation_duration'] = 240
        prefs['series_grid_loop'] = True
        prefs['series_grid_messiness'] = 100
        prefs['series_grid_opening_book'] = 'first'
        prefs['series_grid_wheel_mode'] = 'direct'
        print('PASS: installed stock calibre, ZIP load, shortcut, grouping, full-stack selection, wheel, details, filters, settings and shutdown')
    finally:
        main.shutdown(write_settings=False)
