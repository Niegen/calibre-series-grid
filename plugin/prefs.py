# License: GPLv3
from calibre.gui2 import gprefs as calibre_prefs
from calibre.utils.config import JSONConfig

from calibre_plugins.niegen_series_grid.defaults import DEFAULTS

prefs = JSONConfig('plugins/niegen_series_grid')
prefs.defaults.update(DEFAULTS)


class Preferences:
    def __getitem__(self, key):
        return prefs.get(key, DEFAULTS[key]) if key in DEFAULTS else calibre_prefs[key]


gprefs = Preferences()


history = JSONConfig('plugins/niegen_series_grid_positions')
history.defaults['libraries'] = {}
