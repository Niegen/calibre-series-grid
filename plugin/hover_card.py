# License: GPLv3
"""One cached, pointer-driven cover preview over an expanded grid."""
from math import cos, radians, sin

from calibre.utils.localization import _
from qt.core import (
    QColor, QContextMenuEvent, QEasingCurve, QEvent, QItemSelectionModel, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap, QPointF, QPolygonF, QRadialGradient, QRectF, QSize, Qt, QTimer, QTransform, QVariantAnimation, QWidget,
)

from calibre_plugins.niegen_series_grid.prefs import gprefs, hover_mode, hover_reflection, prefs


from calibre_plugins.niegen_series_grid.book_volume import BookVolume


class HoverCard(QWidget):
    def __init__(self, fan_out):
        super().__init__(fan_out.viewport)
        self.fan_out = fan_out
        self.view = fan_out.view
        self.book_id = self.pending_book = None
        self.image = self.snapshot = QPixmap()
        self.dimmed_snapshot = self.reflection = QPixmap()
        self.reflection_key = None
        self.start_rect = self.target_rect = QRectF()
        self.progress = 0.0
        self.tilt = self.target_tilt = QPointF()
        self.cache = None
        self.library_id = None
        self.title = ''
        self.wheel_delta = 0
        self.wheel_pixels = False
        self.suppress_context = False
        self.outgoing = None
        self.navigation_target = None
        self.navigation = QVariantAnimation(self)
        self.navigation.setStartValue(0.0)
        self.navigation.setEndValue(1.0)
        self.navigation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.navigation.valueChanged.connect(self.navigate_frame)
        self.navigation.finished.connect(self.navigation_done)
        self.volume = BookVolume(self)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.setInterval(180)
        self.delay.timeout.connect(self.open_pending)
        self.follow = QTimer(self)
        self.follow.setInterval(16)
        self.follow.timeout.connect(self.follow_pointer)
        self.animation = QVariantAnimation(self)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.animate)
        self.animation.finished.connect(self.animation_done)

    def available(self):
        return (hover_mode() != 'off' and self.fan_out.active and not self.fan_out.loading
                and not self.fan_out.closing and self.fan_out.animation.state() == QVariantAnimation.State.Stopped)

    def index_for_book(self, book):
        model = self.view.series_model
        return model.index(model.book_to_group.get(book, -1), 0)

    def prepare_image(self, book):
        if self.cache is None:
            self.cache = self.view.delegate.cache_class(max_size=16, name='series-grid-hover', ram_limit=2, parent=self)
            self.cache.rendered.connect(self.cover_ready)
        db = self.view.gui.current_db
        if self.library_id != str(db.new_api.library_id):
            self.cache.set_database(db)
            self.library_id = str(db.new_api.library_id)
        dpr = self.view.device_pixel_ratio
        size = QSize(max(1, int((self.fan_out.viewport.width() - 64) * dpr)),
                     max(1, int((self.fan_out.viewport.height() - 100) * dpr)))
        if max(size.width(), size.height()) > 1100:
            size.scale(QSize(1100, 1100), Qt.AspectRatioMode.KeepAspectRatio)
        self.cache.set_thumbnail_size(size.width(), size.height())
        self.cache.renderer.wanted_ids = frozenset({book})
        self.cache.thumbnail_as_pixmap(book)

    def schedule(self, book):
        if book == self.pending_book or book == self.book_id:
            return
        self.pending_book = book
        self.prepare_image(book)
        self.delay.start()

    def open_pending(self):
        book = self.pending_book
        self.pending_book = None
        if not self.available() or not self.index_for_book(book).isValid():
            return
        self.dismiss(animate=False, keep_request=True)
        self.book_id = book
        self.title = self.view.gui.current_db.new_api.field_for('title', book, default_value='')
        self.image = self.cache.peek(book)
        if self.image is None:
            self.image = self.view.delegate.cover_cache.peek(book)
        self.image = QPixmap(self.image) if self.image is not None else QPixmap()
        self.snapshot = self.fan_out.viewport.grab()
        self.dimmed_snapshot = QPixmap(self.snapshot)
        painter = QPainter(self.dimmed_snapshot)
        painter.fillRect(self.snapshot.rect(), QColor(8, 10, 20, 165))
        painter.end()
        self.setGeometry(self.fan_out.viewport.rect())
        tile = QRectF(self.view.visualRect(self.index_for_book(book)))
        self.start_rect = tile.adjusted(10, 10, -10, -max(16, tile.height() * 0.2))
        self.update_target()
        self.tilt = self.target_tilt = QPointF()
        self.show()
        self.raise_()
        self.fan_out.close_button.raise_()
        self.transition(1.0)
        self.volume.start(book)

    def update_target(self):
        slot = QRectF(self.rect()).adjusted(32, 28, -32, -64)
        size = self.image.size() if not self.image.isNull() else self.view.delegate.cover_size
        size = size.scaled(QSize(max(1, int(slot.width())), max(1, int(slot.height()))), Qt.AspectRatioMode.KeepAspectRatio)
        self.target_rect = QRectF(0, 0, size.width(), size.height())
        self.target_rect.moveCenter(slot.center())

    def cover_ready(self, book, image):
        if book == self.book_id and self.isVisible():
            self.image = QPixmap(image)
            if self.volume.enabled and self.volume.spine_generated:
                self.volume.make_spine()
            self.update_target()
            self.update()

    def transition(self, target):
        self.animation.stop()
        if gprefs['series_grid_animation'] == 'none':
            self.animate(target)
            self.animation_done()
            return
        self.animation.setStartValue(self.progress)
        self.animation.setEndValue(target)
        self.animation.setDuration(180)
        self.animation.start()

    def animate(self, value):
        self.progress = float(value)
        self.update()

    def animation_done(self):
        if self.progress <= 0:
            self.hide()
            self.book_id = None
            self.volume.clear()
            self.image = self.snapshot = QPixmap()
            self.dimmed_snapshot = self.reflection = QPixmap()
            self.reflection_key = None

    def dismiss(self, animate=True, keep_request=False):
        self.navigation.stop()
        self.outgoing = None
        self.navigation_target = None
        self.wheel_delta = 0
        self.delay.stop()
        self.pending_book = None
        self.follow.stop()
        if animate and self.isVisible():
            self.transition(0.0)
        else:
            self.animation.stop()
            self.progress = 0.0
            self.animation_done()
        if self.cache is not None and not keep_request:
            self.cache.renderer.wanted_ids = frozenset()

    def pointer(self, point):
        rect = self.target_rect
        self.target_tilt = QPointF(max(-1, min(1, (point.x() - rect.center().x()) / max(1, rect.width() / 2))),
                                  max(-1, min(1, (point.y() - rect.center().y()) / max(1, rect.height() / 2))))
        if gprefs['series_grid_animation'] == 'none':
            self.tilt = self.target_tilt
            self.update()
        else:
            # Restarting this timer for every mouse event can postpone every
            # frame until the pointer stops moving on high-polling-rate mice.
            if not self.follow.isActive():
                self.follow.start()

    def follow_pointer(self):
        delta = self.target_tilt - self.tilt
        self.tilt += delta * 0.45
        self.update()
        if abs(delta.x()) + abs(delta.y()) < 0.002:
            self.tilt = self.target_tilt
            self.follow.stop()

    def browse(self, event):
        if not self.available():
            return
        pixels = event.angleDelta().y() == 0
        delta = event.pixelDelta().y() if pixels else event.angleDelta().y()
        if pixels != self.wheel_pixels:
            self.wheel_delta = 0
            self.wheel_pixels = pixels
        self.wheel_delta += delta
        unit = 40 if pixels else 120
        steps = int(self.wheel_delta / unit)
        self.wheel_delta -= steps * unit
        model = self.view.series_model
        index = self.index_for_book(self.navigation_target if self.navigation_target is not None else self.book_id)
        count = model.rowCount()
        if not steps or not index.isValid() or not count:
            return
        row = index.row() - steps
        row = row % count if gprefs['series_grid_loop'] else max(0, min(count - 1, row))
        book = model.id(model.index(row, 0))
        if self.navigation.state() == QVariantAnimation.State.Running:
            # Coalesce fast wheel input without replacing an animation mid-frame.
            self.navigation_target = book
            return
        self.navigate_to(book)

    def current_rect(self):
        p = self.progress
        return QRectF(self.start_rect.x() + (self.target_rect.x() - self.start_rect.x()) * p,
                      self.start_rect.y() + (self.target_rect.y() - self.start_rect.y()) * p,
                      self.start_rect.width() + (self.target_rect.width() - self.start_rect.width()) * p,
                      self.start_rect.height() + (self.target_rect.height() - self.start_rect.height()) * p)

    def navigate_to(self, book):
        if book == self.book_id or not self.index_for_book(book).isValid():
            return
        animated = gprefs['series_grid_animation'] != 'none'
        self.animation.stop()
        if animated:
            rect = self.current_rect()
            # Freeze just the outgoing book once, including its 3D pose and reflection.
            # Every frame then scales this bounded sprite instead of rendering two volumes.
            dpr = self.devicePixelRatioF()
            sprite = QPixmap(max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr)))
            sprite.setDevicePixelRatio(dpr)
            sprite.fill(Qt.GlobalColor.transparent)
            painter = QPainter(sprite)
            painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            self.paint_preview(painter, rect)
            painter.end()
            self.outgoing = sprite, rect, QRectF(self.start_rect)
        self.delay.stop()
        self.pending_book = None
        self.book_id = book
        self.title = self.view.gui.current_db.new_api.field_for('title', book, default_value='')
        self.prepare_image(book)
        image = self.cache.peek(book)
        if image is None:
            image = self.view.delegate.cover_cache.peek(book)
        self.image = QPixmap(image) if image is not None else QPixmap()
        self.reflection_key = None
        tile = QRectF(self.view.visualRect(self.index_for_book(book)))
        self.start_rect = tile.adjusted(10, 10, -10, -max(16, tile.height() * 0.2))
        self.update_target()
        self.volume.start(book)
        if animated:
            self.progress = 0.0
            self.navigation.setDuration(gprefs['series_grid_animation_duration'])
            self.navigation.start()
        else:
            self.progress = 1.0
        self.update()

    def navigate_frame(self, value):
        # Give the returning book a small head start while the next comes forward.
        self.progress = max(0.0, min(1.0, (float(value) - 0.12) / 0.88))
        self.update()

    def navigation_done(self):
        self.progress = 1.0
        self.outgoing = None
        book, self.navigation_target = self.navigation_target, None
        if book is not None and self.isVisible() and self.available():
            self.navigate_to(book)
        self.update()

    def paint_outgoing(self, painter):
        if self.outgoing is None:
            return
        sprite, origin, destination = self.outgoing
        p = float(self.navigation.currentValue() or 0.0)
        rect = QRectF(origin.x() + (destination.x() - origin.x()) * p,
                      origin.y() + (destination.y() - origin.y()) * p,
                      origin.width() + (destination.width() - origin.width()) * p,
                      origin.height() + (destination.height() - origin.height()) * p)
        painter.save()
        painter.setOpacity(min(1.0, (1 - p) / 0.18))
        painter.translate(rect.topLeft())
        painter.scale(rect.width() / max(1, origin.width()), rect.height() / max(1, origin.height()))
        painter.translate(-origin.topLeft())
        painter.drawPixmap(0, 0, sprite)
        painter.restore()

    def handle_event(self, event):
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress:
            self.suppress_context = False
            if self.isVisible() and event.button() == Qt.MouseButton.RightButton:
                self.suppress_context = True
                self.dismiss()
                return True
        if self.suppress_context and (
            (kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.RightButton)
            or (kind == QEvent.Type.ContextMenu and event.reason() == QContextMenuEvent.Reason.Mouse)
        ):
            return True
        if kind == QEvent.Type.Leave:
            self.delay.stop()
            self.pending_book = None
            return False
        if self.isVisible() and kind == QEvent.Type.Wheel:
            self.browse(event)
            event.accept()
            return True
        if kind == QEvent.Type.Resize:
            if self.isVisible():
                self.setGeometry(self.fan_out.viewport.rect())
                self.update_target()
            return False
        if not self.available():
            return False
        if kind == QEvent.Type.MouseMove:
            point = event.position()
            if self.isVisible():
                self.pointer(point)
                return True
            index = self.view.indexAt(point.toPoint())
            if index.isValid():
                self.schedule(self.view.series_model.id(index))
            else:
                self.delay.stop()
                self.pending_book = None
        if self.isVisible() and kind == QEvent.Type.ToolTip:
            return True
        if (self.isVisible() and kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick)
                and self.target_rect.contains(event.position()) and event.button() == Qt.MouseButton.LeftButton):
            index = self.index_for_book(self.book_id)
            if index.isValid():
                flags = (QItemSelectionModel.SelectionFlag.Toggle if event.modifiers() & Qt.KeyboardModifier.ControlModifier
                         else QItemSelectionModel.SelectionFlag.ClearAndSelect)
                self.view.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.NoUpdate)
                self.view.selectionModel().select(index, flags)
                if kind == QEvent.Type.MouseButtonDblClick:
                    self.view.double_clicked(index)
            return True
        if self.isVisible() and kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick,
                                         QEvent.Type.MouseButtonRelease, QEvent.Type.ContextMenu):
            return True
        return False

    def projected_quad(self, rect):
        edge = max(abs(self.tilt.x()), abs(self.tilt.y()))
        strength = max(100, min(300, prefs['series_grid_hover_edge_relief'])) / 100
        gain = 1 + (strength - 1) * edge ** 2
        rx = radians(max(-30, min(30, self.tilt.y() * 9 * gain)) * self.progress)
        ry = radians(max(-30, min(30, -self.tilt.x() * 12 * gain)) * self.progress)
        distance = max(rect.width(), rect.height()) * 2.8
        points = []
        for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
            x, y = x * rect.width(), y * rect.height()
            px, py = x * cos(ry) + y * sin(rx) * sin(ry), y * cos(rx)
            z = -x * sin(ry) + y * sin(rx) * cos(ry)
            scale = distance / max(1, distance + z)
            points.append(QPointF(rect.center().x() + px * scale, rect.center().y() + py * scale))
        return QPolygonF(points)

    def texture(self, image=None):
        image = self.image if image is None else image
        if not hover_reflection() or image.isNull():
            return image
        key = image.cacheKey(), round(self.tilt.x() * 8), round(self.tilt.y() * 8)
        if key == self.reflection_key:
            return self.reflection
        self.reflection_key = key
        self.reflection = (image.scaled(QSize(900, 900), Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation)
                           if max(image.width(), image.height()) > 900 else QPixmap(image))
        painter = QPainter(self.reflection)
        card = QRectF(self.reflection.rect())
        x, y = self.tilt.x(), self.tilt.y()
        p = 1.0
        rainbow = QLinearGradient(-card.width() * (0.4 + x * 0.25), -card.height() * (0.2 + y * 0.1),
                                  card.width() * (1.2 - x * 0.25), card.height() * (1.1 - y * 0.1))
        for stop, hue in ((0, 195), (0.2, 280), (0.4, 325), (0.6, 45), (0.8, 150), (1, 205)):
            rainbow.setColorAt(stop, QColor.fromHsv(hue, 190, 255, int(45 * p)))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen)
        painter.fillRect(card, rainbow)
        glare = QRadialGradient(QPointF(card.width() * (0.5 + 0.35 * x), card.height() * (0.5 + 0.35 * y)), max(card.width(), card.height()) * 0.65)
        glare.setColorAt(0, QColor(255, 255, 255, int(90 * p)))
        glare.setColorAt(1, QColor(255, 255, 255, 0))
        painter.fillRect(card, glare)
        painter.setPen(QPen(QColor(150, 230, 255, int(20 * p)), 1))
        shift = x * 12 + y * 8
        for line in range(-int(card.height()), int(card.width()), 22):
            painter.drawLine(QPointF(line + shift, 0), QPointF(line + card.height() + shift, card.height()))
        painter.end()
        return self.reflection

    def paint_preview(self, painter, rect):
        p = self.progress
        if self.volume.enabled:
            self.volume.paint(painter, rect)
        else:
            quad = self.projected_quad(rect)
            painter.setPen(Qt.PenStyle.NoPen)
            for depth, alpha in ((14, 25), (9, 45), (5, 80)):
                painter.setBrush(QColor(0, 0, 0, int(alpha * p)))
                painter.drawPolygon(quad.translated(depth * p, depth * p))
            source = QPolygonF([QPointF(0, 0), QPointF(rect.width(), 0), QPointF(rect.width(), rect.height()), QPointF(0, rect.height())])
            transform = QTransform()
            valid = QTransform.quadToQuad(source, quad, transform)
            if not valid:
                return
            painter.save()
            painter.setTransform(transform, True)
            card = QRectF(0, 0, rect.width(), rect.height())
            clip = QPainterPath()
            clip.addRoundedRect(card, 5, 5)
            painter.setClipPath(clip)
            painter.fillRect(card, QColor(60, 65, 80))
            if not self.image.isNull():
                texture = self.texture()
                painter.drawPixmap(card, texture, QRectF(texture.rect()))
            else:
                painter.setPen(Qt.GlobalColor.white)
                painter.drawText(card.adjusted(12, 12, -12, -12), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.title)
            painter.restore()
            painter.setPen(QPen(QColor(180, 230, 255, int(150 * p)), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolygon(quad)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            if self.progress >= 0.999 or self.outgoing is not None:
                painter.drawPixmap(0, 0, self.dimmed_snapshot)
            else:
                painter.drawPixmap(0, 0, self.snapshot)
                painter.fillRect(self.rect(), QColor(8, 10, 20, int(165 * self.progress)))
            if not self.book_id or (self.progress <= 0 and self.outgoing is None):
                return
            painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            p = self.progress
            rect = self.current_rect()
            self.paint_outgoing(painter)
            if self.progress > 0:
                self.paint_preview(painter, rect)
            painter.setPen(QColor(245, 245, 255, int(255 * p)))
            title = painter.fontMetrics().elidedText(self.title, Qt.TextElideMode.ElideRight, max(1, self.width() - 48))
            painter.drawText(QRectF(24, self.height() - 52, self.width() - 48, 22), Qt.AlignmentFlag.AlignCenter, title)
            painter.drawText(QRectF(24, self.height() - 28, self.width() - 48, 20), Qt.AlignmentFlag.AlignCenter,
                             self.volume.status or _('Esc or close to return · Double-click to read'))
        finally:
            painter.end()

    def shutdown(self):
        self.volume.loader.shutdown()
        self.dismiss(animate=False)
        if self.cache is not None:
            self.cache.shutdown()
