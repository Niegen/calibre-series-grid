# License: GPLv3
from types import MethodType

from calibre.gui2 import gprefs
from calibre.gui2.actions import InterfaceAction
from calibre.utils.localization import _
from qt.core import QActionGroup

from calibre_plugins.niegen_series_grid.compat import clear_book_details
from calibre_plugins.niegen_series_grid.prefs import fan_out_mode, history, hover_mode, hover_reflection, prefs
from calibre_plugins.niegen_series_grid.series_grid import SeriesGridView


class SeriesGridAction(InterfaceAction):
    name = 'Series Grid'
    action_spec = (_('Series Grid'), None, _('Toggle browsable cover stacks'), 'Ctrl+Shift+G')
    action_add_menu = True
    action_menu_clone_qaction = True

    def genesis(self):
        self.view = None
        self.stopped = False
        self.return_view = None
        self.qaction.setIcon(get_icons('images/series_grid.png', self.name))  # noqa: F821 - provided by calibre's plugin loader
        self.menuless_qaction.setIcon(self.qaction.icon())
        self.qaction.setCheckable(True)
        self.qaction.triggered.connect(self.toggle)
        menu = self.qaction.menu()
        menu.addAction(_('Series Grid settings…'), self.configure)
        fan_menu = menu.addMenu(_('Fan out'))
        self.fan_out_group = QActionGroup(fan_menu)
        self.fan_out_actions = {}
        for label, mode in ((_('Disabled'), 'disabled'), (_('Standard'), 'standard'), (_('Fill display'), 'fill')):
            action = fan_menu.addAction(label)
            action.setCheckable(True)
            action.setData(mode)
            action.setChecked(mode == fan_out_mode())
            self.fan_out_group.addAction(action)
            self.fan_out_actions[mode] = action
        self.fan_out_group.triggered.connect(lambda action: self.set_fan_out_mode(action.data()))
        hover_menu = menu.addMenu(_('Hover mode'))
        self.hover_group = QActionGroup(hover_menu)
        self.hover_actions = {}
        for label, mode in ((_('Off'), 'off'), (_('Front cover'), 'front'), (_('Full book'), 'full')):
            action = hover_menu.addAction(label)
            action.setCheckable(True)
            action.setData(mode)
            action.setChecked(mode == hover_mode())
            self.hover_group.addAction(action)
            self.hover_actions[mode] = action
        self.hover_group.triggered.connect(lambda action: self.set_hover_mode(action.data()))
        hover_menu.addSeparator()
        self.reflection_action = hover_menu.addAction(_('Reflection'))
        self.reflection_action.setCheckable(True)
        self.reflection_action.setChecked(hover_reflection())
        self.reflection_action.toggled.connect(self.set_hover_reflection)
        self.manga_action = hover_menu.addAction(_('Detect manga / right-to-left binding'))
        self.manga_action.setCheckable(True)
        self.manga_action.setChecked(prefs['series_grid_hover_manga_detection'])
        self.manga_action.toggled.connect(self.set_manga_detection)
        self.reset_positions_action = menu.addAction(_('Reset all remembered stack positions'), self.reset_positions)
        self.reset_positions_action.setToolTip(_('Forget saved positions in all libraries and return stacks to their first available book.'))
        self.gui.shutdown_started.connect(self.shutdown)

    def initialization_complete(self):
        # Do not mix a plugin instance with the development fork's built-in view.
        if hasattr(self.gui, 'series_grid'):
            self.qaction.setEnabled(False)
            self.qaction.setToolTip(_('Run standard calibre to use the Series Grid plugin.'))
            return
        self.install_view()

    def install_view(self):
        av = self.gui.library_view.alternate_views
        self.view = view = SeriesGridView(self.gui)
        self.original_current = original_current = av.slave_current_changed
        self.original_selection = original_selection = av.slave_selection_changed
        self.original_show = original_show = av.show_view

        def current_changed(manager, index, *args):
            if manager.current_view is not view:
                return original_current(index, *args)
            if not manager.break_link:
                with manager:
                    manager.main_view.set_current_row(view.source_row(index.row()), for_sync=True)

        def selection_changed(manager, *args):
            if manager.current_view is not view:
                return original_selection(*args)
            if not manager.break_link:
                with manager:
                    manager.main_view.select_rows(view.selection_source_rows(), using_ids=False, change_current=False, scroll=False)

        def show_view(manager, key=None):
            leaving = manager.current_view is view and key != 'niegen_series_grid'
            if leaving:
                view.fan_out.leave()
            entering = manager.current_view is not view and key == 'niegen_series_grid'
            view.preserve_stack_positions = entering
            try:
                original_show(key)
            finally:
                view.preserve_stack_positions = False
            if entering:
                manager.slave_current_changed(view.currentIndex())
            self.qaction.setChecked(manager.current_view is view)
            if leaving:
                self.restore_details()

        av.slave_current_changed = MethodType(current_changed, av)
        av.slave_selection_changed = MethodType(selection_changed, av)
        av.show_view = MethodType(show_view, av)
        av.add_view('niegen_series_grid', view)
        view.set_database(self.gui.current_db)
        view.set_database(self.gui.current_db, stage=1)
        view.set_context_menu(self.gui.library_view.context_menu)
        self.gui.library_view.model().new_bookdisplay_data.connect(self.filter_details)
        self.details_model = self.gui.library_view.model()
        layout_action = self.gui.iactions.get('Layout Actions')
        if layout_action is not None and layout_action.qaction.menu() is not None:
            layout_action.qaction.menu().addSeparator()
            layout_action.qaction.menu().addAction(self.qaction)
        # Preserve the active built-in layout while registering the new widget.
        av.stack.setCurrentIndex(av.stack_positions[next(key for key, value in av.views.items() if value is av.current_view)])
        self.install_view_action()
        self.location_selected('library')

    def install_view_action(self):
        action = self.gui.iactions['View']
        original_view_books = action._view_books

        def view_books(view_action, rows):
            av = self.gui.library_view.alternate_views
            if self.gui.current_view() is self.gui.library_view and av.current_view is self.view and len(rows) > 1:
                # Viewing a stack opens its current cover, without changing the
                # full-stack selection used by batch actions. Explicit single-
                # book requests (double-click, random book, etc.) keep their target.
                index = self.view.series_model.mapToSource(self.view.currentIndex())
                rows = [index] if index.isValid() else []
            return original_view_books(rows)

        action._view_books = MethodType(view_books, action)

    def filter_details(self, data):
        av = self.gui.library_view.alternate_views
        if av.current_view is self.view and not self.view.model().rowCount():
            clear_book_details(self.gui.book_details)
        else:
            self.gui.book_details.book_info.show()
            self.gui.book_details.cover_view.setVisible(gprefs['bd_show_cover'])

    def restore_details(self):
        source = self.gui.library_view.model()
        index = self.gui.library_view.currentIndex()
        if not index.isValid() and source.rowCount():
            self.gui.library_view.set_current_row(0, for_sync=True)
            index = self.gui.library_view.currentIndex()
        if index.isValid():
            self.gui.book_details.book_info.show()
            self.gui.book_details.cover_view.setVisible(gprefs['bd_show_cover'])
            source.current_changed(index, None)
        else:
            clear_book_details(self.gui.book_details)

    def toggle(self, checked=False):
        if self.view is None or self.gui.current_view() is not self.gui.library_view:
            self.qaction.setChecked(False)
            return
        av = self.gui.library_view.alternate_views
        if av.current_view is self.view:
            av.show_view(self.return_view if self.return_view in av.views else None)
        else:
            self.return_view = next(key for key, value in av.views.items() if value is av.current_view)
            av.show_view('niegen_series_grid')
        self.qaction.setChecked(av.current_view is self.view)
        if av.current_view is self.view:
            av.slave_selection_changed()

    def reset_positions(self):
        if self.view is None:
            return
        view = self.view
        view.fan_out.leave()
        model = view.series_model
        model.save_positions_timer.stop()
        history['libraries'] = {}
        model.remembered_positions.clear()
        model.positions = {key: books[0] for key, books in model.groups}
        view.delegate.transition_animation.stop()
        view.delegate.finish_transition()
        view.delegate.wrap_timer.stop()
        view.delegate.clear_wrap()
        if model.rowCount():
            model.dataChanged.emit(model.index(0, 0), model.index(model.rowCount() - 1, model.columnCount() - 1))
        view.viewport().update()
        av = self.gui.library_view.alternate_views
        if av.current_view is view:
            av.slave_current_changed(view.currentIndex())
            av.slave_selection_changed()
            view.sync_book_details()

    def configure(self):
        self.interface_action_base_plugin.do_user_config(self.gui)

    def set_fan_out_mode(self, mode):
        prefs['series_grid_fan_out_mode'] = mode
        prefs['series_grid_fan_out'] = mode != 'disabled'
        if self.view is not None:
            if mode == 'disabled':
                self.view.fan_out.leave()
            elif self.view.fan_out.active:
                self.view.fan_out.stop()
                self.view.fan_out.apply_fit()

    def set_hover_mode(self, mode):
        prefs['series_grid_hover_reflection'] = hover_reflection()
        prefs['series_grid_hover_mode'] = mode
        prefs['series_grid_hover'] = mode != 'off'
        if self.view is not None:
            self.view.fan_out.hover.dismiss(animate=False)

    def set_hover_reflection(self, enabled):
        prefs['series_grid_hover_reflection'] = enabled
        if self.view is not None:
            self.view.fan_out.hover.reflection_key = None
            self.view.fan_out.hover.update()

    def set_manga_detection(self, enabled):
        prefs['series_grid_hover_manga_detection'] = enabled
        if self.view is not None:
            card = self.view.fan_out.hover
            if card.isVisible() and card.book_id is not None:
                card.volume.start(card.book_id)
                card.update()

    def apply_settings(self):
        if self.view is not None:
            self.view.refresh_settings()
            self.view.series_model.rebuild()
            self.view.sync_book_details()

    def location_selected(self, location):
        self.qaction.setEnabled(location == 'library' and self.view is not None)

    def library_changed(self, db):
        if self.view is not None:
            model = self.gui.library_view.model()
            if model is not self.details_model:
                self.details_model.new_bookdisplay_data.disconnect(self.filter_details)
                model.new_bookdisplay_data.connect(self.filter_details)
                self.details_model = model
            self.view.series_model.rebuild()

    def shutdown(self):
        if self.view is not None and not self.stopped:
            self.stopped = True
            self.view.shutdown()
