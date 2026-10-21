# License: GPLv3
from calibre.utils.localization import _
from qt.core import QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QSize, QSpinBox, QTimer, QWidget

from calibre_plugins.niegen_series_grid.defaults import DEFAULTS
from calibre_plugins.niegen_series_grid.prefs import prefs


class ConfigWidget(QWidget):
    def __init__(self):
        super().__init__()
        # calibre can retain the previous prefs module when updating a plugin
        # in a running session. Restore missing defaults without changing values.
        prefs.defaults.update(DEFAULTS)
        form = QFormLayout(self)
        self.group_by = QComboBox(self)
        for label, key in ((_('Series'), 'series'), (_('Authors'), 'authors'), (_('Tags'), 'tags')):
            self.group_by.addItem(label, key)
        form.addRow(_('Group books by:'), self.group_by)
        self.standalone = QCheckBox(_('Show books without a series'), self)
        self.standalone.setChecked(prefs['series_grid_show_standalone'])
        form.addRow(self.standalone)
        self.animation = QComboBox(self)
        for label, key in (
            (_('Horizontal page curl'), 'curl_horizontal'), (_('Vertical page curl'), 'curl'), (_('Random page curl'), 'curl_random'),
            (_('Horizontal page slide'), 'horizontal'), (_('Vertical page slide'), 'vertical'), (_('Random page slide'), 'slide_random'), (_('None'), 'none'),
        ):
            self.animation.addItem(label, key)
        form.addRow(_('Animation:'), self.animation)
        self.duration = QSpinBox(self)
        self.duration.setRange(50, 1500)
        self.duration.setSingleStep(10)
        self.duration.setSuffix(_(' ms'))
        self.duration.setValue(prefs['series_grid_animation_duration'])
        form.addRow(_('Animation duration:'), self.duration)
        self.loop = QCheckBox(_('Loop from the last book back to the first'), self)
        self.loop.setChecked(prefs['series_grid_loop'])
        form.addRow(self.loop)
        self.rendering = QComboBox(self)
        for label, key in ((_('Neat'), 'neat'), (_('Messy'), 'messy'), (_('Hybrid'), 'hybrid')):
            self.rendering.addItem(label, key)
        self.description = QLabel(self)
        self.description.setWordWrap(True)
        row = QHBoxLayout()
        row.addWidget(self.rendering)
        row.addWidget(self.description, 1)
        form.addRow(_('Stack rendering:'), row)
        self.messiness = QSpinBox(self)
        self.messiness.setRange(0, 200)
        self.messiness.setSingleStep(10)
        self.messiness.setSuffix(' %')
        self.messiness.setValue(prefs['series_grid_messiness'])
        self.messiness.setToolTip(_('Controls cover tilt and offset in Messy and Hybrid modes. 100% is the original appearance.'))
        form.addRow(_('Messy/Hybrid intensity:'), self.messiness)
        self.size = QSpinBox(self)
        self.size.setRange(1, 10)
        self.size.setValue(prefs['series_grid_stack_size'])
        form.addRow(_('Stack size:'), self.size)
        note = QLabel(_('Larger stacks load more covers and use more memory. They can slow down scrolling.'), self)
        note.setWordWrap(True)
        form.addRow(note)
        self.opening_book = QComboBox(self)
        self.opening_book.addItem(_('First book'), 'first')
        self.opening_book.addItem(_('Last viewed book'), 'last')
        self.opening_book.setToolTip(_(
            'The book initially shown in each stack when calibre starts. Last viewed books are remembered separately for each library.'))
        form.addRow(_('Book shown on startup:'), self.opening_book)
        self.wheel_mode = QComboBox(self)
        self.wheel_mode.addItem(_('Wheel browses covers; Shift+wheel scrolls the grid'), 'direct')
        self.wheel_mode.addItem(_('Ctrl+wheel browses covers; wheel scrolls the grid'), 'ctrl')
        self.wheel_mode.addItem(_('Alt+wheel browses covers; wheel scrolls the grid'), 'alt')
        form.addRow(_('Mouse wheel:'), self.wheel_mode)
        for widget, key in ((self.group_by, 'series_grid_group_by'), (self.animation, 'series_grid_animation'),
                            (self.rendering, 'series_grid_stack_rendering'), (self.opening_book, 'series_grid_opening_book'),
                            (self.wheel_mode, 'series_grid_wheel_mode')):
            widget.setCurrentIndex(max(0, widget.findData(prefs[key])))
        self.group_by.currentIndexChanged.connect(self.update_description)
        self.rendering.currentIndexChanged.connect(self.update_description)
        self.animation.currentIndexChanged.connect(self.update_description)
        self.update_description()

    def sizeHint(self):
        return super().sizeHint() + QSize(40, 24)

    def showEvent(self, event):
        super().showEvent(event)
        # Apply after calibre restores the previously saved dialog geometry.
        QTimer.singleShot(0, self.ensure_dialog_size)

    def ensure_dialog_size(self):
        dialog = self.window()
        if dialog is not self:
            dialog.resize(dialog.size().expandedTo(dialog.sizeHint() + QSize(12, 12)))

    def update_description(self):
        self.standalone.setEnabled(self.group_by.currentData() == 'series')
        self.duration.setEnabled(self.animation.currentData() != 'none')
        self.messiness.setEnabled(self.rendering.currentData() != 'neat')
        self.description.setText({
            'neat': _('All covers aligned.'), 'messy': _('All covers slightly tilted and offset.'),
            'hybrid': _('Front cover straight; others tilted and offset.'),
        }[self.rendering.currentData()])

    def save_settings(self):
        with prefs:
            prefs['series_grid_group_by'] = self.group_by.currentData()
            prefs['series_grid_show_standalone'] = self.standalone.isChecked()
            prefs['series_grid_animation'] = self.animation.currentData()
            prefs['series_grid_stack_rendering'] = self.rendering.currentData()
            prefs['series_grid_stack_size'] = self.size.value()

            prefs['series_grid_animation_duration'] = self.duration.value()
            prefs['series_grid_loop'] = self.loop.isChecked()
            prefs['series_grid_messiness'] = self.messiness.value()
            prefs['series_grid_opening_book'] = self.opening_book.currentData()
            prefs['series_grid_wheel_mode'] = self.wheel_mode.currentData()
