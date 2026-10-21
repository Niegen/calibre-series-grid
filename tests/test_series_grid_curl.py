import os
import tempfile
from pathlib import Path
from qt.core import QAction, QAbstractAnimation, QBuffer, QByteArray, QColor, QImage, QIODevice, QPainter, QPixmap, QRect
from calibre.db.legacy import LibraryDatabase
from calibre.ebooks.metadata.book.base import Metadata
from calibre.gui2 import Application, gprefs
from calibre.gui2.main import option_parser
from calibre.gui2.ui import Main


def check(value, message):
    if not value:
        raise AssertionError(message)


gprefs['quick_start_guide_added'] = True
app = Application([])
opts, args = option_parser().parse_args([])
opts.ignore_plugins = False
opts.no_update_check = True
with tempfile.TemporaryDirectory() as folder:
    db = LibraryDatabase(folder)
    ids = []
    colors = ['#c74035', '#369251', '#316dc0', '#a168c7', '#daa529']
    for n, color in enumerate(colors):
        mi = Metadata(f'Volume {n + 1}', ['Demo'])
        mi.series, mi.series_index = 'Curl demo', n + 1
        bid = db.new_api.create_book_entry(mi)
        ids.append(bid)
        image = QImage(240, 340, QImage.Format.Format_RGB32)
        image.fill(QColor(color))
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, 'PNG')
        db.new_api.set_cover({bid: bytes(data)})
    db.data.refresh()
    main = Main(opts)
    main.initialize(folder, db, (QAction(main), QAction(main)), show_gui=False)
    try:
        from calibre_plugins.niegen_series_grid.prefs import prefs
        from calibre_plugins.niegen_series_grid.series_grid import MAX_CONCURRENT_CURLS
        action = main.iactions['Series Grid']
        view, delegate = action.view, action.view.delegate
        model = view.series_model
        prefs['series_grid_group_by'] = 'series'
        prefs['series_grid_loop'] = True
        prefs['series_grid_animation_duration'] = 1000
        action.apply_settings()
        action.qaction.trigger()
        for bid, color in zip(ids, colors):
            pixmap = QPixmap(240, 340)
            pixmap.fill(QColor(color))
            delegate.cover_cache.renderer.ram_cache[bid] = pixmap

        def navigate(delta):
            old = model.book_id(0)
            check(model.step(0, delta), 'Navigation did not change book')
            delegate.start_transition(0, old, delta, False)

        def frame():
            margin = delegate.stack_margin
            rect = QRect(margin, margin, delegate.cover_size.width(), delegate.cover_size.height())
            image = QImage(rect.width() + 2 * margin, rect.height() + 2 * margin, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(QColor('#555555'))
            painter = QPainter(image)
            delegate.paint_curl_layers(painter, rect)
            painter.end()
            return image

        def freeze(animation, time):
            if animation.state() == QAbstractAnimation.State.Running:
                animation.pause()
            animation.setCurrentTime(time)

        comparisons = 0
        for rendering in ('neat', 'messy', 'hybrid'):
            prefs['series_grid_stack_rendering'] = rendering
            action.apply_settings()
            for mode in ('curl_horizontal', 'curl', 'curl_random'):
                prefs['series_grid_animation'] = mode
                delegate.finish_transition()
                model.show_book(ids[0], 0)
                navigate(1)
                first = delegate.curl_layers[0]
                freeze(first.animation, 400)
                angle, axis = first.skew, first.mode
                before = frame()
                navigate(-1)
                check(len(delegate.curl_layers) == 1 and delegate.curl_layers[0] is first, 'Reverse created a replacement animation')
                check(first.animation.direction() == QAbstractAnimation.Direction.Backward, 'Reverse did not rewind')
                check(first.animation.currentTime() == 400, 'Reverse restarted the animation')
                check(first.skew == angle and first.mode == axis, 'Reverse changed fold geometry')
                check(frame() == before, 'Reverse caused a visual jump')
                freeze(first.animation, 250)
                before = frame()
                navigate(1)
                check(delegate.curl_layers[0] is first and first.animation.direction() == QAbstractAnimation.Direction.Forward, 'Forward did not resume the same page')
                check(frame() == before, 'Resume caused a visual jump')
                freeze(first.animation, 450)
                before = frame()
                navigate(2)
                check(len(delegate.curl_layers) == 2, 'Second turn replaced the first')
                check(delegate.curl_layers[0] is first and first.animation.currentTime() == 450, 'Second turn restarted the first')
                check(first.animation.state() == QAbstractAnimation.State.Paused, 'First turn was stopped')
                second = delegate.curl_layers[1]
                check(second.animation.currentTime() == 0, 'Second turn did not start immediately')
                after = frame()
                center = QRect(before.width() // 4, before.height() // 4, before.width() // 2, before.height() // 2)
                check(before.copy(center) == after.copy(center), 'Second turn erased the preceding page')
                freeze(second.animation, 200)
                before = frame()
                if rendering == 'neat' and mode == 'curl_horizontal':
                    check(before.save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'series-grid-curl-overlap-preview.png')), 'Preview export failed')
                navigate(-3)
                check(len(delegate.curl_layers) == 2, 'Multi-volume rewind created replacement layers')
                check(all(layer.animation.direction() == QAbstractAnimation.Direction.Backward for layer in delegate.curl_layers), 'Multi-volume rewind missed a page')
                check(frame() == before, 'Multi-volume rewind jumped visually')
                for layer in delegate.curl_layers:
                    layer.animation.stop()
                delegate.curl_finished()
                check(not delegate.curl_layers and delegate.transition is None, 'Completed transitions retained layers')
                check(model.book_id(0) == ids[0], 'Wrong book after rewind')
                comparisons += 1
        # Repeated wheel input keeps costs bounded, preserving the visible frame.
        prefs['series_grid_stack_rendering'] = 'neat'
        prefs['series_grid_animation'] = 'curl_horizontal'
        action.apply_settings()
        model.show_book(ids[0], 0)
        for n in range(MAX_CONCURRENT_CURLS * 3):
            before = frame() if delegate.curl_layers else None
            navigate(1)
            check(len(delegate.curl_layers) <= MAX_CONCURRENT_CURLS, 'Unbounded curl layers')
            if n == MAX_CONCURRENT_CURLS and before is not None:
                check(frame() == before, 'Burst compaction caused a visible jump')
            freeze(delegate.curl_layers[-1].animation, 300)
        check(len(delegate.curl_textures) <= MAX_CONCURRENT_CURLS * 2, 'Unbounded texture cache')
        delegate.finish_transition()
        # Disabled animations must discard all pending page turns immediately.
        model.show_book(ids[0], 0)
        navigate(1)
        prefs['series_grid_animation'] = 'none'
        navigate(1)
        check(not delegate.curl_layers and delegate.transition is None, 'None left a curl active')
        print(f'PASS: {comparisons} render/axis combinations, exact reversal continuity, immediate overlapping turns, multi-volume rewind, bounded bursts and None mode')
    finally:
        main.shutdown(write_settings=False)
