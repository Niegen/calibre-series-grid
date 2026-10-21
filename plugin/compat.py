# License: GPLv3
"""Instance-local adapters for calibre's internal grid API (tested on 9.16).

No calibre source files or global classes are modified. All adaptations are
restricted to this plugin's view, delegate, cache and AlternateViews instance.
"""
from calibre.gui2 import gprefs
from calibre.gui2.library.alternate_views import CoverDelegate as CalibreCoverDelegate
from calibre.gui2.library.alternate_views import GridView as CalibreGridView
from calibre.gui2.library.alternate_views import double_click_action
from calibre.gui2.library.caches import CoverThumbnailCache as CalibreCoverThumbnailCache
from calibre.gui2.library.caches import RAMCache, ThumbnailCache, Thumbnailer
from calibre.utils.config import tweaks
from qt.core import QObject, Qt

from calibre_plugins.niegen_series_grid.prefs import prefs

__all__ = ['CoverDelegate', 'CoverThumbnailCache', 'GridView', 'clear_book_details', 'double_click_action']


def clear_book_details(details):
    details.last_data = {}
    details.current_path = ''
    details.book_info.setHtml('')
    details.book_info.hide()
    details.cover_view.hide()


class CoverThumbnailCache(CalibreCoverThumbnailCache):
    def __init__(self, max_size=1024, thumbnail_size=(100, 100), name='series-grid-plugin', version=1,
                 ram_limit=100, thumbnailer=None, parent=None):
        QObject.__init__(self, parent)
        self.renderer = self.renderer_class(
            ThumbnailCache(max_size=max_size, thumbnail_size=thumbnail_size, name=name, version=version),
            RAMCache(limit=ram_limit), thumbnailer or Thumbnailer(), self,
        )
        self.renderer.rendered.connect(self.rendered)


class CoverDelegate(CalibreCoverDelegate):
    def set_dimensions(self):
        super().set_dimensions()
        if not isinstance(self.cover_cache, self.cache_class):
            previous = self.cover_cache
            size = previous.thumbnail_size
            previous.shutdown()
            previous.deleteLater()
            self.cover_cache = self.cache_class(max_size=gprefs['cover_grid_disk_cache_size'], thumbnail_size=size, parent=self, version=1)

    def paint(self, painter, option, index):
        # The stock delegate reads db.id(row), so give it a source index.
        model = index.model()
        if not index.isValid() or model is None:
            return
        source_index = model.mapToSource(index)
        if source_index.isValid():
            super().paint(painter, option, source_index)

    def helpEvent(self, event, view, option, index):
        # Qt also requests tooltips over empty space or during model resets.
        model = index.model()
        if not index.isValid() or model is None:
            return False
        source_index = model.mapToSource(index)
        if not source_index.isValid():
            return False
        return super().helpEvent(event, view, option, source_index)


class GridView(CalibreGridView):
    def __init__(self, parent):
        super().__init__(parent)
        if not isinstance(self.delegate, self.delegate_class):
            previous = self.delegate
            previous.animation.stop()
            previous.cover_cache.shutdown()
            self.delegate = self.delegate_class(self)
            self.delegate.animation.valueChanged.connect(self.animation_value_changed)
            self.delegate.animation.finished.connect(self.animation_done)
            self.delegate.cover_cache.rendered.connect(self.re_render)
            self.setItemDelegate(self.delegate)
            self.setSpacing(self.delegate.spacing)
            previous.deleteLater()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and tweaks['enter_key_behavior'] not in (
            'edit_cell', 'edit_metadata', 'do_nothing', 'show_locked_book_details', 'show_book_details',
        ):
            index = self.currentIndex()
            if index.isValid():
                if prefs['series_grid_animation'] != 'none':
                    self.start_view_animation(index)
                self.gui.iactions['View'].view_triggered(self.action_index(index))
                self.gui.enter_key_pressed_in_book_list.emit(self)
            event.accept()
            return
        super().keyPressEvent(event)
