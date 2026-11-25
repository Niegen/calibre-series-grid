# License: GPLv3
from calibre.customize import InterfaceActionBase


class SeriesGridPlugin(InterfaceActionBase):
    name = 'Series Grid'
    description = 'Browse series, authors and tags as interactive cover stacks'
    author = 'Niegen'
    version = (1, 0, 2)
    supported_platforms = ['windows', 'osx', 'linux']
    minimum_calibre_version = (9, 16, 0)
    actual_plugin = 'calibre_plugins.niegen_series_grid.ui:SeriesGridAction'

    def is_customizable(self):
        return True

    def config_widget(self):
        from calibre_plugins.niegen_series_grid.config import ConfigWidget
        return ConfigWidget()

    def save_settings(self, widget):
        widget.save_settings()
        if self.actual_plugin_ is not None:
            self.actual_plugin_.apply_settings()
