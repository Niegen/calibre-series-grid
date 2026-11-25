# License: GPLv3
"""Expand one stack inside the existing, virtualized cover grid."""
from qt.core import QEasingCurve, QItemSelection, QItemSelectionModel, QPainter, QPixmap, QRect, QStyle, QStyleOptionViewItem, Qt, QVariantAnimation

from calibre_plugins.niegen_series_grid.prefs import gprefs


class FanOut:
    def __init__(self, view):
        self.view = view
        self.key = None
        self.saved_positions = {}
        self.saved_selection = []
        self.saved_current = None
        self.saved_scroll = (0, 0)
        self.origin = QRect()
        self.backdrop = None
        self.stack_image = None
        self.closing = False
        self.collapse_start = 1.0
        self.animation = QVariantAnimation(view)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.valueChanged.connect(lambda value: view.viewport().update())
        self.animation.finished.connect(self.animation_finished)

    def animation_finished(self):
        if self.closing:
            self.leave()
        self.view.viewport().update()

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

    @property
    def active(self):
        return self.key is not None

    def stop(self):
        if self.animation.state() != QVariantAnimation.State.Stopped:
            self.animation.stop()
            self.view.viewport().update()

    def enter(self, index):
        if self.active or not index.isValid():
            return
        view, model = self.view, self.view.series_model
        self.key = model.groups[index.row()][0]
        self.saved_positions = dict(model.positions)
        self.saved_selection = [model.groups[row][0] for row in sorted({i.row() for i in view.selectionModel().selectedIndexes()})]
        current = view.currentIndex()
        self.saved_current = model.groups[current.row()][0] if current.isValid() else self.key
        self.saved_scroll = view.horizontalScrollBar().value(), view.verticalScrollBar().value()
        self.origin = QRect(view.visualRect(index))
        if gprefs['series_grid_animation'] != 'none':
            self.capture_stacks()
        book = model.book_id(index.row())
        view.delegate.finish_transition()
        view.delegate.wrap_timer.stop()
        view.delegate.clear_wrap()
        self.rebuild_selection([('book', book)], ('book', book), (0, 0))
        view.setFocus()
        if gprefs['series_grid_animation'] != 'none':
            self.animation.setDuration(max(50, min(1500, gprefs['series_grid_animation_duration'])))
            self.animation.setDirection(QVariantAnimation.Direction.Forward)
            self.animation.start()

    def leave(self, animate=False):
        if not self.active:
            return
        if animate and gprefs['series_grid_animation'] != 'none' and self.backdrop is not None:
            if not self.closing:
                self.closing = True
                running = self.animation.state() == QVariantAnimation.State.Running
                self.collapse_start = float(self.animation.currentValue() or 0) if running else 1.0
                self.animation.setDirection(QVariantAnimation.Direction.Backward)
                if not running:
                    self.animation.start()
            return
        self.stop()
        self.closing = False
        self.key = None
        self.view.series_model.positions = self.saved_positions
        self.rebuild_selection(self.saved_selection, self.saved_current, self.saved_scroll)
        self.saved_positions = {}
        self.backdrop = self.stack_image = None

    def discard(self):
        # Library switches must never restore positions from the previous DB.
        self.stop()
        self.closing = False
        self.backdrop = self.stack_image = None
        self.key = None
        self.saved_positions = {}
        self.saved_selection = []
        self.saved_current = None

    def groups(self, groups):
        if not self.active:
            return groups
        books = dict(groups).get(self.key)
        if books is None:
            self.view.series_model.positions = self.saved_positions
            self.discard()
            return groups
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
                option.rect.moveTopLeft(self.origin.topLeft() + (target.topLeft() - self.origin.topLeft()) * progress)
                if view.selectionModel().isSelected(index):
                    option.state |= QStyle.StateFlag.State_Selected
                else:
                    option.state &= ~QStyle.StateFlag.State_Selected
                view.delegate.paint(painter, option, index)
        finally:
            painter.end()
        return True
