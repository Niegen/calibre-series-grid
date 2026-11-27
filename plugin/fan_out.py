# License: GPLv3
"""Expand one stack inside the existing, virtualized cover grid."""
from calibre.utils.localization import _
from qt.core import QEasingCurve, QEvent, QItemSelection, QItemSelectionModel, QObject, QPainter, QPixmap, QRect, QSize, QStyle, QStyleOptionViewItem, Qt, QTimer, QToolButton, QVariantAnimation

from calibre_plugins.niegen_series_grid.prefs import fan_out_mode, gprefs
from calibre_plugins.niegen_series_grid.hover_card import HoverCard


class FanOut(QObject):
    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.viewport = view.viewport()
        self.key = None
        self.saved_positions = {}
        self.saved_selection = []
        self.saved_current = None
        self.saved_scroll = (0, 0)
        self.origin = QRect()
        self.backdrop = None
        self.stack_image = None
        self.saved_covers = {}
        self.saved_thumbnail_size = None
        self.closing = False
        self.collapse_start = 1.0
        self.fit_size = None
        self.saved_spacing = view.spacing()
        self.saved_scroll_policies = view.horizontalScrollBarPolicy(), view.verticalScrollBarPolicy()
        self.fitting = False
        self.loading = False
        self.saved_cursor = self.viewport.cursor()
        self.preload_ids = frozenset()
        self.preloaded = {}
        self.preload_timer = QTimer(self)
        self.preload_timer.setInterval(20)
        self.preload_timer.timeout.connect(self.check_preload)
        view.delegate.cover_cache.rendered.connect(self.cover_loaded)
        self.fit_timer = QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.setInterval(50)
        self.fit_timer.timeout.connect(self.apply_fit)
        self.animation = QVariantAnimation(view)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.valueChanged.connect(lambda value: view.viewport().update())
        self.animation.finished.connect(self.animation_finished)
        self.close_button = QToolButton(view.viewport())
        self.close_button.setIcon(view.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        self.close_button.setAutoRaise(True)
        self.close_button.setFixedSize(26, 26)
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.setAccessibleName(_('Return to stacks'))
        self.close_button.clicked.connect(lambda checked=False: self.back())
        self.close_button.hide()
        self.hover = HoverCard(self)
        self.viewport.setMouseTracking(True)
        view.setMouseTracking(True)
        view.viewport().installEventFilter(self)

    def position_close_button(self):
        self.close_button.move(max(0, self.viewport.width() - self.close_button.width() - 8), 8)
        self.close_button.raise_()

    def back(self):
        if self.hover.isVisible():
            self.hover.dismiss()
        else:
            self.leave(animate=True)

    def eventFilter(self, watched, event):
        if self.active and event.type() == QEvent.Type.ToolTip:
            return True
        if self.loading and watched is self.viewport and event.type() in (
            QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
            QEvent.Type.Wheel, QEvent.Type.ContextMenu,
        ):
            return True
        if watched is self.viewport and self.hover.handle_event(event):
            return True
        if event.type() == QEvent.Type.Resize and watched is self.viewport:
            self.position_close_button()
            if self.active and fan_out_mode() == 'fill' and not self.fitting and not self.closing:
                self.fit_timer.start()
        return False

    def cover_loaded(self, book, image):
        if self.loading and book in self.preload_ids:
            self.preloaded[book] = QPixmap(image)

    def prepare_preload(self):
        if not self.loading or not self.active:
            return
        view = self.view
        cache = view.delegate.cover_cache
        scale = self.fit_size.width() / view.delegate.item_size.width() if self.fit_size is not None else 1.0
        dpr = view.device_pixel_ratio
        cache.set_thumbnail_size(max(1, int(view.delegate.cover_size.width() * scale * dpr)),
                                 max(1, int(view.delegate.cover_size.height() * scale * dpr)))
        self.preload_ids = frozenset(view.series_model.book_id(row) for row in range(view.series_model.rowCount()))
        self.preloaded = {book: QPixmap(image) for book in self.preload_ids if (image := cache.peek(book)) is not None}
        cache.set_ram_limit(max(20, len(self.preload_ids)))
        cache.renderer.wanted_ids = self.preload_ids
        for book in self.preload_ids - self.preloaded.keys():
            cache.renderer.request_render(book)

    def check_preload(self):
        if not self.loading or not self.active:
            self.preload_timer.stop()
            return
        if self.fit_timer.isActive():
            return
        cache = self.view.delegate.cover_cache
        cache.renderer.wanted_ids |= self.preload_ids
        for book in self.preload_ids - self.preloaded.keys():
            image = cache.peek(book)
            if image is not None:
                self.preloaded[book] = QPixmap(image)
            else:
                cache.renderer.request_render(book)
        if len(self.preloaded) == len(self.preload_ids):
            self.preload_timer.stop()
            cache.set_ram_limit(max(20, len(self.preload_ids)))
            for book, image in self.preloaded.items():
                cache.renderer.ram_cache[book] = image
            self.loading = False
            self.viewport.setCursor(self.saved_cursor)
            self.animation.setDuration(max(50, min(1500, gprefs['series_grid_animation_duration'])))
            self.animation.setDirection(QVariantAnimation.Direction.Forward)
            self.animation.start()
            self.viewport.update()

    def cancel_preload(self):
        self.preload_timer.stop()
        self.loading = False
        self.viewport.setCursor(self.saved_cursor)
        self.preload_ids = frozenset()
        self.preloaded = {}

    def apply_fit(self):
        if self.fitting:
            return
        self.fitting = True
        try:
            view = self.view
            size, spacing = None, self.saved_spacing
            count = view.model().rowCount() if self.active else 0
            filling = self.active and fan_out_mode() == 'fill' and count
            policies = (Qt.ScrollBarPolicy.ScrollBarAlwaysOff,) * 2 if filling else self.saved_scroll_policies
            view.setHorizontalScrollBarPolicy(policies[0])
            view.setVerticalScrollBarPolicy(policies[1])
            if filling:
                base = view.delegate.item_size
                width, height = max(1, self.viewport.width() - 2), max(1, self.viewport.height() - 2)
                cell_w = base.width() + 2 * self.saved_spacing
                cell_h = base.height() + 2 * self.saved_spacing
                # Maximize the uniform cover scale across all feasible row /
                # column counts. Spacing and captions scale with the covers.
                scale = max(min(width / (columns * cell_w), height / (((count + columns - 1) // columns) * cell_h))
                            for columns in range(1, min(count, width) + 1))
                size = QSize(max(1, int(base.width() * scale)), max(1, int(base.height() * scale)))
                spacing = max(0, int(self.saved_spacing * scale))
            if size == self.fit_size and spacing == view.spacing():
                return
            self.fit_size = size
            view.setSpacing(spacing)
            view.doItemsLayout()
            if size is not None:
                view.horizontalScrollBar().setValue(0)
                view.verticalScrollBar().setValue(0)
            view.update_memory_cover_cache_size()
            if self.loading:
                self.prepare_preload()
            view.viewport().update()
        finally:
            self.fitting = False

    def animation_finished(self):
        if self.closing:
            self.leave()
        else:
            self.release_preloaded_covers()
        self.view.viewport().update()

    def release_preloaded_covers(self):
        cache = self.view.delegate.cover_cache
        model = self.view.series_model
        # Stops can also occur halfway through a model rebuild after filtering.
        for row in self.view.visible_rows:
            if 0 <= row < len(model.groups):
                book = model.positions.get(model.groups[row][0])
                if book is not None:
                    cache.peek(book)
        self.preloaded = {}
        self.preload_ids = frozenset()
        self.view.update_memory_cover_cache_size()

    def capture_stacks(self):
        # Keep one viewport-sized snapshot, independent of library/stack size.
        # Excluding the active tile lets it unfold while other stacks fade.
        snapshot = self.view.viewport().grab()
        ratio = snapshot.devicePixelRatio()
        self.stack_image = snapshot.copy(QRect(
            int(self.origin.x() * ratio), int(self.origin.y() * ratio),
            int(self.origin.width() * ratio), int(self.origin.height() * ratio)))
        self.backdrop = QPixmap(snapshot.size())
        self.backdrop.setDevicePixelRatio(ratio)
        self.backdrop.fill(Qt.GlobalColor.transparent)
        painter = QPainter(self.backdrop)
        painter.drawPixmap(0, 0, snapshot)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(self.origin, Qt.GlobalColor.transparent)
        painter.end()

    def save_visible_covers(self):
        view = self.view
        cache = view.delegate.cover_cache
        self.saved_thumbnail_size = cache.thumbnail_size
        # QPixmap copies share their pixels. Pin only the original viewport's
        # nearby covers, never every book in the stack being expanded.
        wanted = {book for row in view.rows_in_viewport() for book in view.series_model.nearby_books(row)}
        self.saved_covers = {book: QPixmap(image) for book in wanted if (image := cache.peek(book)) is not None}

    def restore_visible_covers(self):
        view = self.view
        view.update_memory_cover_cache_size()
        cache = view.delegate.cover_cache
        if self.saved_thumbnail_size is not None:
            cache.set_thumbnail_size(*self.saved_thumbnail_size)
            cache.renderer.wanted_ids |= frozenset(self.saved_covers)
            for book, image in self.saved_covers.items():
                cache.renderer.ram_cache[book] = image
        view.visible_rows.clear()
        view.delegate.cover_rects.clear()
        # Returning to a saved position is not an ongoing user scroll: allow
        # cached rear covers on the very first frame instead of placeholders.
        view.last_scroll_at = 0
        self.saved_covers = {}
        self.saved_thumbnail_size = None

    def resize_thumbnail_cache(self, width, height):
        cache = self.view.delegate.cover_cache
        if cache.thumbnail_size == (width, height):
            return
        # Keep already visible books drawable across Fill display's size
        # change. Replace these temporary images asynchronously at the new
        # resolution instead of showing an empty tile for a frame.
        model = self.view.series_model
        wanted = {model.book_id(row) for row in self.view.visible_rows}
        previous = {book: QPixmap(image) for book in wanted if (image := cache.peek(book)) is not None}
        cache.set_thumbnail_size(width, height)
        cache.renderer.wanted_ids |= frozenset(wanted)
        for book, image in previous.items():
            cache.renderer.ram_cache[book] = image
            cache.renderer.request_render(book)

    @property
    def active(self):
        return self.key is not None

    def stop(self):
        if self.animation.state() != QVariantAnimation.State.Stopped:
            self.animation.stop()
            if not self.closing and not self.loading:
                self.release_preloaded_covers()
            self.view.viewport().update()

    def enter(self, index):
        if self.active or not index.isValid():
            return
        self.hover.dismiss(animate=False)
        view, model = self.view, self.view.series_model
        self.key = model.groups[index.row()][0]
        self.saved_positions = dict(model.positions)
        self.saved_selection = [model.groups[row][0] for row in sorted({i.row() for i in view.selectionModel().selectedIndexes()})]
        current = view.currentIndex()
        self.saved_current = model.groups[current.row()][0] if current.isValid() else self.key
        self.saved_scroll = view.horizontalScrollBar().value(), view.verticalScrollBar().value()
        self.saved_spacing = view.spacing()
        self.saved_scroll_policies = view.horizontalScrollBarPolicy(), view.verticalScrollBarPolicy()
        self.origin = QRect(view.visualRect(index))
        self.save_visible_covers()
        if gprefs['series_grid_animation'] != 'none':
            self.capture_stacks()
        book = model.book_id(index.row())
        view.delegate.finish_transition()
        view.delegate.wrap_timer.stop()
        view.delegate.clear_wrap()
        updating = view.updatesEnabled()
        view.setUpdatesEnabled(False)
        try:
            self.loading = gprefs['series_grid_animation'] != 'none'
            self.saved_cursor = self.viewport.cursor()
            if self.loading:
                self.viewport.setCursor(Qt.CursorShape.BusyCursor)
            self.rebuild_selection([('book', book)], ('book', book), (0, 0))
            self.position_close_button()
            self.close_button.show()
            view.setFocus()
            if gprefs['series_grid_animation'] != 'none':
                self.prepare_preload()
                self.preload_timer.start()
        finally:
            view.setUpdatesEnabled(updating)
        view.viewport().update()

    def leave(self, animate=False):
        if not self.active:
            return
        self.hover.dismiss(animate=False)
        if animate and not self.loading and gprefs['series_grid_animation'] != 'none' and self.backdrop is not None:
            if not self.closing:
                self.closing = True
                running = self.animation.state() == QVariantAnimation.State.Running
                self.collapse_start = float(self.animation.currentValue() or 0) if running else 1.0
                self.animation.setDirection(QVariantAnimation.Direction.Backward)
                if not running:
                    self.animation.start()
            return
        self.stop()
        self.cancel_preload()
        self.fit_timer.stop()
        view = self.view
        updating = view.updatesEnabled()
        view.setUpdatesEnabled(False)
        try:
            self.closing = False
            self.key = None
            self.apply_fit()
            self.close_button.hide()
            view.series_model.positions = self.saved_positions
            self.rebuild_selection(self.saved_selection, self.saved_current, self.saved_scroll)
            self.restore_visible_covers()
            self.saved_positions = {}
            self.backdrop = self.stack_image = None
        finally:
            view.setUpdatesEnabled(updating)
        view.viewport().update()

    def discard(self):
        # Library switches must never restore positions from the previous DB.
        self.hover.dismiss(animate=False)
        self.stop()
        self.cancel_preload()
        self.fit_timer.stop()
        self.closing = False
        self.close_button.hide()
        self.backdrop = self.stack_image = None
        self.saved_covers = {}
        self.saved_thumbnail_size = None
        self.key = None
        self.apply_fit()
        self.saved_positions = {}
        self.saved_selection = []
        self.saved_current = None

    def groups(self, groups):
        self.hover.dismiss(animate=False)
        if not self.active:
            return groups
        books = dict(groups).get(self.key)
        if books is None:
            self.view.series_model.positions = self.saved_positions
            self.discard()
            return groups
        if fan_out_mode() == 'fill' and not self.closing:
            self.fit_timer.start()
        if self.loading:
            QTimer.singleShot(0, self.prepare_preload)
        return [(('book', book), [book]) for book in books]

    def rebuild_selection(self, selected, current, scroll):
        view = self.view
        manager = view.gui.library_view.alternate_views
        previous = manager.break_link
        manager.break_link = True
        try:
            model = view.series_model
            model.rebuild_timer.stop()
            model.rebuild()
            self.apply_fit()
            rows = {key: row for row, (key, books) in enumerate(model.groups)}
            selection = QItemSelection()
            for key in selected:
                if key in rows:
                    index = model.index(rows[key], 0)
                    selection.select(index, index)
            view.selectionModel().select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
            view.selectionModel().setCurrentIndex(model.index(rows.get(current, -1), 0), QItemSelectionModel.SelectionFlag.NoUpdate)
            view.doItemsLayout()
            view.horizontalScrollBar().setValue(scroll[0])
            view.verticalScrollBar().setValue(scroll[1])
        finally:
            manager.break_link = previous
        if not previous and manager.current_view is view:
            manager.slave_current_changed(view.currentIndex())
            manager.slave_selection_changed()
            view.sync_book_details()
        view.viewport().update()

    def paint(self):
        if self.loading:
            painter = QPainter(self.viewport)
            try:
                if self.backdrop is not None:
                    painter.drawPixmap(0, 0, self.backdrop)
                if self.stack_image is not None:
                    painter.drawPixmap(self.origin.topLeft(), self.stack_image)
            finally:
                painter.end()
            return True
        if not self.active or self.animation.state() != QVariantAnimation.State.Running:
            return False
        view = self.view
        painter = QPainter(view.viewport())
        painter.setClipRect(view.viewport().rect())
        base = QStyleOptionViewItem()
        view.initViewItemOption(base)
        progress = float(self.animation.currentValue() or 0)
        # Only animate destination tiles in the viewport: never materialize
        # thousands of widgets, textures or thumbnail requests for a large tag.
        rows = sorted(view.visible_rows, reverse=True)
        current = view.currentIndex().row()
        if current in rows:
            rows.remove(current)
            rows.append(current)
        try:
            painter.setOpacity(1.0 - progress)
            if self.backdrop is not None:
                painter.drawPixmap(0, 0, self.backdrop)
            if self.closing and self.stack_image is not None:
                # The original stack disappears immediately on expansion.
                # Reintroduce it only while folding back, starting at zero
                # opacity even when Esc reverses a partially opened stack.
                opacity = max(0.0, min(1.0, (self.collapse_start - progress) / max(0.001, self.collapse_start)))
                painter.setOpacity(opacity)
                painter.drawPixmap(self.origin.topLeft(), self.stack_image)
            # Keep moving books solid; only blend briefly at the stack end so
            # their individual captions merge into the original stack tile.
            painter.setOpacity(min(1.0, progress * 8.0))
            for row in rows:
                index = view.model().index(row, 0)
                target = view.visualRect(index)
                option = QStyleOptionViewItem(base)
                option.rect = QRect(target)
                if self.fit_size is not None:
                    option.rect.setSize(QSize(
                        max(1, round(self.origin.width() + (target.width() - self.origin.width()) * progress)),
                        max(1, round(self.origin.height() + (target.height() - self.origin.height()) * progress))))
                option.rect.moveTopLeft(self.origin.topLeft() + (target.topLeft() - self.origin.topLeft()) * progress)
                if view.selectionModel().isSelected(index):
                    option.state |= QStyle.StateFlag.State_Selected
                else:
                    option.state &= ~QStyle.StateFlag.State_Selected
                view.delegate.paint(painter, option, index)
        finally:
            painter.end()
        return True
