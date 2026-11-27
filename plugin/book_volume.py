# License: GPLv3
"""Small textured book mesh painted through Qt's existing perspective renderer."""
from collections import Counter
from math import cos, radians, sin

from calibre.utils.localization import _
from qt.core import QColor, QFont, QPainter, QPen, QPixmap, QPointF, QPolygonF, QRectF, Qt, QTransform

from calibre_plugins.niegen_series_grid.book_surfaces import BookSurfaces
from calibre_plugins.niegen_series_grid.prefs import hover_mode, prefs

REFERENCE_WIDTH_CM = 15
DEFAULT_PAGE_COUNT = 200


def book_thickness(pages):
    centimetres = (pages if pages > 0 else DEFAULT_PAGE_COUNT) / max(20, prefs['series_grid_pages_per_cm'])
    # Bound extreme metadata values so the mesh remains usable in the viewport.
    return max(0.1, min(10, centimetres)) / REFERENCE_WIDTH_CM


def spine_colour(pixmap, rtl=False):
    if pixmap.isNull():
        return QColor(38, 45, 62)
    image = pixmap.toImage()
    width, height = image.width(), image.height()
    strip = max(1, int(width * 0.04))
    samples = image.copy(width - strip if rtl else 0, int(height * 0.10), strip, max(1, int(height * 0.80))).scaled(
        8, 48, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
    colours = [samples.pixelColor(x, y) for y in range(samples.height()) for x in range(samples.width())]
    colours = [colour for colour in colours if colour.alpha() >= 32]
    if not colours:
        return QColor(38, 45, 62)
    def bucket(colour):
        return colour.red() // 16, colour.green() // 16, colour.blue() // 16
    dominant = Counter(bucket(colour) for colour in colours).most_common(1)[0][0]
    colours = [colour for colour in colours if bucket(colour) == dominant]
    return QColor(*(round(sum(getattr(colour, component)() for colour in colours) / len(colours))
                    for component in ('red', 'green', 'blue')))


class BookVolume:
    def __init__(self, card):
        self.card = card
        self.loader = BookSurfaces(card)
        self.loader.ready.connect(self.loaded, Qt.ConnectionType.QueuedConnection)
        self.generation = 0
        self.enabled = False
        self.back = self.spine = self.pages = QPixmap()
        self.page_count = DEFAULT_PAGE_COUNT
        self.thickness = book_thickness(self.page_count)
        self.status = ''
        self.rtl = False
        self.spine_generated = True
        self.authors = ''

    def clear(self):
        self.generation += 1
        self.enabled = False
        self.back = self.spine = self.pages = QPixmap()
        self.status = ''
        self.rtl = False
        self.spine_generated = True
        self.authors = ''
        self.page_count = DEFAULT_PAGE_COUNT
        self.thickness = book_thickness(self.page_count)

    def start(self, book):
        self.clear()
        if hover_mode() != 'full':
            return
        db = self.card.view.gui.current_db.new_api
        formats = db.formats(book)
        fmt = next((fmt for fmt in ('CBZ', 'CBR', 'CB7', 'PDF', 'EPUB', 'KEPUB', 'AZW3', 'MOBI', 'AZW', 'PRC', 'FB2', 'FBZ')
                    if fmt in formats), next(iter(sorted(formats)), None))
        if fmt is None:
            return
        path = db.format_abspath(book, fmt)
        if not path:
            return
        self.enabled = True
        for field in ('pages', '#pages', '#page_count'):
            if field in db.field_metadata:
                try:
                    count = int(db.field_for(field, book, default_value=0) or 0)
                except (TypeError, ValueError, OverflowError):
                    continue
                if count > 0:
                    self.page_count = count
                    break
        self.thickness = book_thickness(self.page_count)
        self.rtl = prefs['series_grid_hover_manga_detection'] and any(
            tag.strip().casefold() == 'manga' for tag in db.field_for('tags', book, default_value=()))
        self.authors = ' & '.join(db.field_for('authors', book, default_value=()))
        self.make_textures(self.card.title, self.authors)
        self.status = _('Loading back cover…')
        self.loader.request(self.generation, path, detect_direction=prefs['series_grid_hover_manga_detection'])

    def make_textures(self, title, authors):
        self.back = QPixmap(600, 900)
        self.back.fill(QColor(46, 53, 69))
        painter = QPainter(self.back)
        painter.setPen(QColor(220, 225, 235))
        painter.setFont(QFont('Arial', 28))
        painter.drawText(QRectF(45, 80, 510, 700), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, title + '\n\n' + authors)
        painter.end()
        self.make_spine()
        self.pages = QPixmap(160, 900)
        self.pages.fill(QColor(226, 222, 209))
        painter = QPainter(self.pages)
        for y in range(0, 900, 4):
            painter.setPen(QColor(180 + y % 23, 177 + y % 23, 165 + y % 23))
            painter.drawLine(0, y, 160, y)
        painter.end()

    def make_spine(self):
        self.spine = QPixmap(100, 900)
        colour = spine_colour(self.card.image, self.rtl)
        self.spine.fill(colour)
        if self.page_count < prefs['series_grid_spine_text_min_pages']:
            return
        painter = QPainter(self.spine)
        painter.translate(100, 0)
        painter.rotate(90)
        luminance = 0.2126 * colour.red() + 0.7152 * colour.green() + 0.0722 * colour.blue()
        painter.setPen(QColor(25, 25, 30) if luminance > 145 else QColor(245, 245, 240))
        painter.setFont(QFont(prefs['series_grid_spine_font'], 24))
        text = painter.fontMetrics().elidedText(self.card.title + '  ·  ' + self.authors, Qt.TextElideMode.ElideRight, 820)
        painter.drawText(QRectF(40, 0, 820, 100), Qt.AlignmentFlag.AlignCenter, text)
        painter.end()

    def loaded(self, generation, result):
        if generation != self.generation or not self.enabled or not self.card.isVisible():
            return
        back, spine, count, status = result[:4]
        if prefs['series_grid_hover_manga_detection'] and len(result) > 4:
            self.rtl = self.rtl or bool(result[4])
        if status == 'encrypted':
            self.enabled = False
            self.back = self.spine = self.pages = QPixmap()
            self.status = _('Encrypted book: front cover only')
            self.card.update()
            return
        if not back.isNull():
            self.back = QPixmap.fromImage(back)
        if count > 0:
            self.page_count = count
        self.spine_generated = spine.isNull()
        if self.spine_generated:
            self.make_spine()
        else:
            self.spine = QPixmap.fromImage(spine)
        self.thickness = book_thickness(self.page_count)
        self.status = {'solid': _('Solid archive: generated back and spine'),
                       'unavailable': _('Book unavailable: generated back and spine')}.get(status, '')
        self.card.update()

    def faces(self, rect):
        card = self.card
        strength = max(100, min(300, prefs['series_grid_hover_edge_relief'])) / 100
        # Cover mode uses subtle relief; full-book mode permits a complete turn.
        edge = max(abs(card.tilt.x()), abs(card.tilt.y()))
        gain = 1 + (strength - 1) * edge ** 2
        yaw = radians(max(-180, min(180, -180 * card.tilt.x() * gain)) * card.progress)
        pitch = radians(max(-55, min(55, 30 * card.tilt.y() * gain)) * card.progress)
        width, height = rect.width() * 0.90, rect.height() * 0.90
        depth = width * self.thickness
        distance = max(width, height) * 2.8

        def rotate(x, y, z):
            return (x * cos(yaw) + (y * sin(pitch) + z * cos(pitch)) * sin(yaw),
                    y * cos(pitch) - z * sin(pitch),
                    -x * sin(yaw) + (y * sin(pitch) + z * cos(pitch)) * cos(yaw))

        points = [rotate(x * width / 2, y * height / 2, z * depth / 2)
                  for z in (-1, 1) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        front = card.image if not card.image.isNull() else self.back
        definitions = (
            ('front', (0, 1, 2, 3), (0, 0, -1), front),
            ('back', (5, 4, 7, 6), (0, 0, 1), self.back),
            ('fore' if self.rtl else 'spine', (4, 0, 3, 7), (-1, 0, 0), self.pages if self.rtl else self.spine),
            ('spine' if self.rtl else 'fore', (1, 5, 6, 2), (1, 0, 0), self.spine if self.rtl else self.pages),
            ('top', (4, 5, 1, 0), (0, -1, 0), self.pages),
            ('bottom', (3, 2, 6, 7), (0, 1, 0), self.pages),
        )
        visible = []
        for name, indices, normal, texture in definitions:
            normal = rotate(*normal)
            vertices = [points[index] for index in indices]
            center = tuple(sum(v[axis] for v in vertices) / 4 for axis in range(3))
            if sum(normal[axis] * (center[axis] + (distance if axis == 2 else 0)) for axis in range(3)) >= 0:
                continue
            quad = QPolygonF([QPointF(rect.center().x() + x * distance / (distance + z),
                                     rect.center().y() + y * distance / (distance + z)) for x, y, z in vertices])
            if name in ('front', 'back'):
                texture = card.texture(texture)
            visible.append((center[2], name, quad, texture, min(0.55, (1 - abs(normal[2])) * 0.4)))
        return sorted(visible, key=lambda face: face[0], reverse=True)

    def paint(self, painter, rect):
        for depth, name, quad, texture, shade in self.faces(rect):
            if texture.isNull():
                continue
            source_rect = QRectF(texture.rect())
            source = QPolygonF([source_rect.topLeft(), source_rect.topRight(), source_rect.bottomRight(), source_rect.bottomLeft()])
            transform = QTransform()
            if not QTransform.quadToQuad(source, quad, transform):
                continue
            painter.save()
            painter.setTransform(transform, True)
            painter.drawPixmap(source_rect, texture, source_rect)
            painter.fillRect(source_rect, QColor(0, 0, 0, int(255 * shade)))
            painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(20, 23, 30, 130), 0.7))
            painter.drawPolygon(quad)
