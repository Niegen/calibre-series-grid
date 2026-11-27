# License: GPLv3
from calibre.gui2 import gprefs as calibre_prefs
from calibre.utils.config import JSONConfig

from calibre_plugins.niegen_series_grid.defaults import DEFAULTS

prefs = JSONConfig('plugins/niegen_series_grid')
prefs.defaults.update(DEFAULTS)


def fan_out_mode():
    # The old boolean remains the fallback until a mode is explicitly saved.
    if 'series_grid_fan_out_mode' not in prefs:
        return 'standard' if prefs.get('series_grid_fan_out', True) else 'disabled'
    mode = prefs['series_grid_fan_out_mode']
    return mode if mode in ('disabled', 'standard', 'fill') else 'standard'


class Preferences:
    def __getitem__(self, key):
        return prefs.get(key, DEFAULTS[key]) if key in DEFAULTS else calibre_prefs[key]


def hover_mode():
    if 'series_grid_hover_mode' not in prefs:
        return 'front' if prefs.get('series_grid_hover', False) else 'off'
    mode = prefs['series_grid_hover_mode']
    if mode in ('normal', 'reflection'):
        return 'front'
    return mode if mode in ('off', 'front', 'full') else 'off'


def hover_reflection():
    if 'series_grid_hover_reflection' not in prefs:
        return prefs.get('series_grid_hover_mode') == 'reflection'
    return bool(prefs['series_grid_hover_reflection'])


gprefs = Preferences()


history = JSONConfig('plugins/niegen_series_grid_positions')
history.defaults['libraries'] = {}
