import os
import tempfile
from io import BytesIO
from zipfile import ZipFile
from pathlib import Path

from calibre.db.legacy import LibraryDatabase
from calibre.ebooks.metadata.book.base import Metadata
from calibre.gui2 import Application, gprefs
from calibre.gui2.main import option_parser
from calibre.gui2.ui import Main
from qt.core import QAction, QBuffer, QByteArray, QColor, QContextMenuEvent, QEvent, QEventLoop, QFont, QFontDatabase, QImage, QIODevice, QMouseEvent, QPainter, QPen, QPoint, QPointF, QTimer, Qt, QWheelEvent


def check(value, message):
    if not value:
        raise AssertionError(message)


def wait(ms=250):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


gprefs['quick_start_guide_added'] = True
app = Application([])
font_id = QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
if font_id >= 0:
    app.setFont(QFont(QFontDatabase.applicationFontFamilies(font_id)[0], 11))
opts, args = option_parser().parse_args([])
opts.ignore_plugins, opts.no_update_check = False, True
with tempfile.TemporaryDirectory() as folder:
    db = LibraryDatabase(folder)
    ids = []
    for number in range(6):
        mi = Metadata(f'Hover demo {number + 1}', ['Demo author'])
        mi.series, mi.series_index = 'Hover demo', number + 1
        if number == 3:
            mi.tags = ['MANGA']
        book = db.new_api.create_book_entry(mi)
        ids.append(book)
        cover = QImage(600, 900, QImage.Format.Format_RGB32)
        cover.fill(QColor.fromHsv(number * 45, 150, 190))
        painter = QPainter(cover)
        painter.setPen(QPen(QColor(240, 235, 220), 4))
        painter.drawRect(28, 28, 544, 844)
        painter.setFont(QFont('Arial', 36, QFont.Weight.Bold))
        painter.drawText(cover.rect().adjusted(45, 40, -45, -540), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                         f'THE GLASS\nHORIZON\n\n{number + 1}')
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(15, 25, 45, 220))
        painter.drawEllipse(120, 470, 360, 360)
        painter.setPen(QPen(QColor(240, 235, 220), 3))
        painter.drawLine(40, 650, 560, 650)
        painter.end()
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        cover.save(buffer, 'PNG')
        db.new_api.set_cover({book: bytes(data)})
    archive_data = BytesIO()
    with ZipFile(archive_data, 'w') as archive:
        archive.writestr('page1.png', b'not the back cover')
        archive.writestr('page2.png', b'not the back cover')
        archive.writestr('page10.png', bytes(data))
        archive.writestr('side.png', bytes(data))
    archive_data.seek(0)
    db.new_api.add_format(ids[0], 'CBZ', archive_data)
    epub_data = BytesIO()
    with ZipFile(epub_data, 'w') as archive:
        archive.writestr('META-INF/container.xml', '<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        archive.writestr('book.opf', '<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Demo</dc:title><dc:identifier id="id">demo</dc:identifier><dc:language>en</dc:language></metadata><manifest><item id="last" href="last.xhtml" media-type="application/xhtml+xml"/><item id="back" href="back-cover.png" media-type="image/png"/></manifest><spine page-progression-direction="rtl"><itemref idref="last"/></spine></package>')
        archive.writestr('last.xhtml', '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Demo</title></head><body><img src="back-cover.png" alt="Back"/></body></html>')
        archive.writestr('back-cover.png', bytes(data))
    epub_data.seek(0)
    db.new_api.add_format(ids[2], 'EPUB', epub_data)
    db.new_api.add_format(ids[3], 'TXT', BytesIO(b'A plain text book.'))

    # Let calibre's independent page scanner settle before testing hover state.
    for attempt in range(100):
        if not db.new_api.pages_needs_scan(ids):
            break
        wait(100)
    db.data.refresh()
    main = Main(opts)
    main.initialize(folder, db, (QAction(main), QAction(main)), show_gui=False)
    try:
        from calibre_plugins.niegen_series_grid.prefs import hover_mode, prefs
        action = main.iactions['Series Grid']
        view, model = action.view, action.view.series_model
        card = view.fan_out.hover
        prefs['series_grid_animation'] = 'none'
        prefs['series_grid_group_by'] = 'series'
        action.apply_settings()
        action.qaction.trigger()
        main.resize(1600, 950)
        main.show()
        wait(1800)
        view.double_clicked(model.index(0, 0))
        wait(400)
        for attempt in range(40):
            if not view.fan_out.loading:
                break
            wait(100)

        def mouse(kind, point):
            button = Qt.MouseButton.LeftButton if kind != QEvent.Type.MouseMove else Qt.MouseButton.NoButton
            app.sendEvent(view.viewport(), QMouseEvent(kind, QPointF(point), QPointF(point), button,
                                                      Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

        point = view.visualRect(model.index(0, 0)).center()
        selected = list(main.library_view.get_selected_ids())
        check(action.hover_actions['off'].isChecked(), 'Hover must be off by default')
        check(list(action.hover_actions) == ['off', 'front', 'full'], 'Incorrect Hover mode submenu')
        prefs['series_grid_hover'] = True
        check(hover_mode() == 'front', 'Legacy enabled hover must migrate to Normal')
        prefs['series_grid_hover'] = False
        mouse(QEvent.Type.MouseMove, point)
        wait()
        check(not card.isVisible() and card.cache is None, 'Disabled mode created a preview or high-resolution cache')
        action.hover_actions['front' if not prefs['series_grid_hover'] else 'off'].trigger()
        check(prefs['series_grid_hover'], 'Hover option was not saved')
        prefs['series_grid_animation'] = 'curl_horizontal'
        point = view.visualRect(model.index(0, 0)).center()
        mouse(QEvent.Type.MouseMove, point)
        wait(450)
        check(card.isVisible() and card.book_id == ids[0], f'Hover did not open requested cover: visible={card.isVisible()} book={card.book_id} pending={card.pending_book} active={view.fan_out.active} loading={view.fan_out.loading} mode={hover_mode()}')
        check(card.target_rect.width() > view.visualRect(model.index(0, 0)).width(), 'Hovered cover did not enlarge')
        check(card.rect().contains(card.target_rect.toRect()), 'Enlarged cover exceeds the viewport')
        check(main.library_view.get_selected_ids() == selected, 'Hover changed batch selection')
        check(not card.image.isNull() and card.image.width() > view.delegate.cover_size.width(), 'Preview did not load a high-resolution cover')
        neutral = card.grab().toImage()
        center = card.target_rect.center()
        mouse(QEvent.Type.MouseMove, center + QPointF(card.target_rect.width() * 0.3, -card.target_rect.height() * 0.3))
        wait(200)
        check(card.book_id == ids[0], 'Pointer tracking switched to a book hidden underneath the enlarged cover')
        check(abs(card.tilt.x()) + abs(card.tilt.y()) > 0.2, 'Relief does not follow the pointer')
        tilted = card.grab().toImage()
        check(neutral != tilted, 'Pointer movement did not change the relief or reflection')
        check(card.reflection.isNull(), 'Normal mode must not compute holographic textures')
        def wheel(delta):
            event = QWheelEvent(QPointF(1, 1), QPointF(1, 1), QPoint(), QPoint(0, delta), Qt.MouseButton.NoButton,
                                Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
            app.sendEvent(view.viewport(), event)

        wheel(-60)
        check(card.book_id == ids[0], 'Partial wheel step changed the book too soon')
        wheel(-60)
        check(card.book_id == ids[1] and card.isVisible(), 'Wheel down did not advance the enlarged book')
        check(main.library_view.get_selected_ids() == selected, 'Wheel browsing changed batch selection')
        wait(300)
        wheel(120)
        wait(300)
        check(card.book_id == ids[0], f'Wheel up did not return: book={card.book_id}, visible={card.isVisible()}, target={card.navigation_target}')
        prefs['series_grid_loop'] = False
        wheel(120)
        check(card.book_id == ids[0], 'Non-looping wheel crossed the first book boundary')
        prefs['series_grid_loop'] = True
        wheel(120)
        check(card.book_id == ids[-1], 'Wheel did not wrap to the last displayed book')
        wait(300)
        wheel(-120)
        check(card.book_id == ids[0], 'Wheel did not wrap back to the first displayed book')
        wait(300)
        prefs['series_grid_animation_duration'] = 600
        wheel(-120)
        check(card.outgoing is not None and card.navigation.state() == card.navigation.State.Running,
              'Wheel navigation did not animate the outgoing book')
        sprite_key = card.outgoing[0].cacheKey()
        origin = card.outgoing[1]
        card.navigation.setCurrentTime(300)
        check(0 < card.progress < 1 and card.current_rect().width() < card.target_rect.width(),
              'Incoming cover did not grow from the grid')
        check(card.outgoing[2].width() < origin.width(), 'Outgoing book does not return to its grid size')
        frame = card.grab().toImage()
        check(frame.save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'hover-navigation.png')), 'Navigation export failed')
        wheel(-120)
        wheel(-120)
        wheel(120)
        check(card.outgoing[0].cacheKey() == sprite_key and card.navigation.currentTime() == 300,
              'Rapid wheel input replaced the in-flight animation')
        check(card.navigation_target == ids[2], 'Rapid wheel input lost the requested destination')
        card.navigation.setCurrentTime(600)
        check(card.book_id == ids[2] and card.outgoing is not None, 'Queued navigation did not start after the previous one finished')
        card.navigation.setCurrentTime(600)
        check(card.progress == 1 and card.outgoing is None, 'Navigation did not release the outgoing image')
        prefs['series_grid_animation'] = 'none'
        wheel(240)
        check(card.book_id == ids[0] and card.outgoing is None and card.progress == 1, 'None mode should switch immediately')
        prefs['series_grid_animation'] = 'curl_horizontal'
        prefs['series_grid_animation_duration'] = 240


        prefs['series_grid_hover_edge_relief'] = 100
        original_quad = card.projected_quad(card.target_rect)
        prefs['series_grid_hover_edge_relief'] = 300
        check(original_quad != card.projected_quad(card.target_rect), 'Relief above 100% did not amplify perspective')
        saved_tilt = card.tilt
        card.tilt = QPointF()
        centered_quad = card.projected_quad(card.target_rect)
        prefs['series_grid_hover_edge_relief'] = 100
        check(centered_quad == card.projected_quad(card.target_rect), 'Edge amplification changed the centered cover')
        card.tilt = saved_tilt
        ticks = []

        def record_tick():
            ticks.append(True)

        card.follow.stop()
        card.follow.timeout.connect(record_tick)
        for step in range(20):
            mouse(QEvent.Type.MouseMove, center + QPointF(card.target_rect.width() * step / 100, 0))
            wait(3)
        card.follow.timeout.disconnect(record_tick)
        check(ticks, 'Continuous mouse input postponed rendering until the mouse stopped')
        action.reflection_action.trigger()
        check(hover_mode() == 'front' and action.reflection_action.isChecked() and sum(a.isChecked() for a in action.hover_actions.values()) == 1,
              'Reflection mode must be exclusive and persistent')
        mouse(QEvent.Type.MouseMove, point)
        wait(450)
        mouse(QEvent.Type.MouseMove, card.target_rect.center() + QPointF(card.target_rect.width() * 0.2, 0))
        wait(250)
        reflected = card.grab().toImage()
        check(not card.reflection.isNull(), 'Reflection mode did not build its texture')
        reflection_key = card.reflection.cacheKey()
        card.grab()
        check(card.reflection.cacheKey() == reflection_key, 'Unchanged reflection was needlessly recomputed')
        check(reflected.save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'hover-card-reflection.png')), 'Reflection export failed')
        check(tilted.save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'hover-card-preview.png')), 'Preview export failed')
        viewer = main.iactions['View']
        original_open, opened = viewer._view_calibre_books, []
        viewer._view_calibre_books = lambda books: opened.extend(books)
        try:
            mouse(QEvent.Type.MouseButtonDblClick, center)
            check(opened == [ids[0]], 'Double-click opened a different book underneath the preview')
        finally:
            viewer._view_calibre_books = original_open

        for animation in ('none', 'curl_horizontal'):
            prefs['series_grid_animation'] = animation
            if not card.isVisible():
                mouse(QEvent.Type.MouseMove, point)
                wait(450)
            right = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(center), QPointF(center), Qt.MouseButton.RightButton,
                                Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier)
            check(card.handle_event(right), 'Right-click on enlarged book was not consumed')
            context = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, center.toPoint(), center.toPoint())
            check(card.handle_event(context), 'Zoom-closing right-click leaked a context menu')
            wait(250)
            check(not card.isVisible() and view.fan_out.active, 'Right-click should close only the zoom')
        prefs['series_grid_animation'] = 'curl_horizontal'
        mouse(QEvent.Type.MouseMove, point)
        wait(450)
        app.sendEvent(view.viewport(), QEvent(QEvent.Type.Leave))
        wait(250)
        check(card.isVisible(), 'Leaving the viewport unexpectedly dismissed the preview')
        mouse(QEvent.Type.MouseMove, QPointF(1, 1))
        wait(250)
        check(card.isVisible() and card.book_id == ids[0], 'Pointer outside the enlarged cover dismissed or switched it')
        check(view.fan_out.eventFilter(view.viewport(), QEvent(QEvent.Type.ToolTip)), 'Expanded view did not suppress tooltips')
        view.fan_out.back()
        wait(250)
        check(not card.isVisible() and card.snapshot.isNull() and view.fan_out.active, 'First back action must only close the preview')
        mouse(QEvent.Type.MouseMove, point)
        wait(450)
        check(card.isVisible(), 'Preview could not reopen')
        action.hover_actions['front' if not prefs['series_grid_hover'] else 'off'].trigger()
        check(not card.isVisible(), 'Disabling Hover did not dismiss the preview')
        action.hover_actions['front' if not prefs['series_grid_hover'] else 'off'].trigger()
        mouse(QEvent.Type.MouseMove, point)
        wait(450)
        main.library_view.model().search('title:"=No matching book"')
        wait(250)
        check(not card.isVisible() and not view.fan_out.active, 'Filtering retained a stale enlarged book')
        main.library_view.model().search('')
        wait()
        prefs['series_grid_animation'] = 'none'
        view.double_clicked(model.index(0, 0))
        wait()
        point = view.visualRect(model.index(0, 0)).center()
        mouse(QEvent.Type.MouseMove, point)
        wait(250)
        check(card.isVisible() and card.progress == 1.0, 'None mode should show the preview without a zoom animation')
        view.fan_out.close_button.click()
        check(not card.isVisible(), 'Returning to stacks retained the hover overlay')
        wait()
        check(view.fan_out.active, 'First close click unexpectedly collapsed the stack')
        view.fan_out.close_button.click()
        wait()
        check(not view.fan_out.active, 'Close button failed while hovering')
        mouse(QEvent.Type.MouseMove, view.visualRect(model.index(0, 0)).center())
        wait()
        check(not card.isVisible(), 'Hover activated outside an expanded stack')
        from unittest.mock import patch
        from calibre_plugins.niegen_series_grid.book_surfaces import decode_surface, read_surfaces, surface_names
        from calibre_plugins.niegen_series_grid.prefs import hover_reflection
        check(surface_names(['page10.png', 'page2.png', 'side.jpg'])[0] == 'page10.png', 'Pages must use natural numeric order')
        check(surface_names(['page10.png', 'page2.png', 'side.jpg'])[1] == 'side.jpg', 'Side filename detection failed')
        for name in ('spine.jpg', 'cover-spine.png', 'tranche.webp', '01_side.jpg'):
            check(surface_names(['page1.png', name])[1] == name, 'Spine alias not recognized: ' + name)
        raw_back, raw_spine, count, status = read_surfaces(db.new_api.format_abspath(ids[0], 'CBZ'))
        check(raw_back == bytes(data) and raw_spine == bytes(data) and count == 3 and not status, 'CBZ surfaces incorrect')
        check(decode_surface(b'broken image').isNull(), 'Invalid image should use generated fallback')
        # Real py7zr archives: a single-file archive is non-solid, a two-file one is solid.
        from calibre.utils.seven_zip import open_archive
        cb7 = str(Path(folder) / 'single.cb7')
        with open_archive(cb7, mode='w') as archive:
            archive.writestr(bytes(data), 'page1.png')
        back, spine, count, status = read_surfaces(cb7)
        check(back == bytes(data) and not spine and count == 1 and not status, 'Non-solid CB7 selective extraction failed')
        solid_cb7 = str(Path(folder) / 'solid.cb7')
        with open_archive(solid_cb7, mode='w') as archive:
            archive.writestr(bytes(data), 'page1.png')
            archive.writestr(bytes(data), 'page2.png')
        check(read_surfaces(solid_cb7)[3] == 'solid', 'Solid CB7 should not extract images')
        entries = [{'filename': name, 'flags': 0, 'unpack_size': 10, 'is_dir': False, 'redir_type': 0}
                   for name in ('page1.png', 'page10.png', 'spine.jpg')]
        with patch('calibre.utils.unrar.headers', return_value=entries), patch('calibre.utils.unrar.extract_member',
                   side_effect=lambda path, name, match: (name, name.encode())) as extract:
            back, spine, count, status = read_surfaces('test.cbr')
            check(back == b'page10.png' and spine == b'spine.jpg' and count == 2, 'CBR selected wrong archive members')
            check(extract.call_count == 2, 'CBR extracted unrelated pages')
            entries[1]['flags'] = 0x10
            extract.reset_mock()
            check(read_surfaces('test.cbr')[3] == 'solid' and not extract.called, 'Solid CBR must not extract images')
        prefs['series_grid_hover_mode'] = 'reflection'
        prefs.pop('series_grid_hover_reflection', None)
        check(hover_mode() == 'front' and hover_reflection(), 'Legacy reflection preference was lost')
        # Full-book assets are lazy, and only supported comic formats become volumes.
        view.double_clicked(model.index(0, 0))
        wait()
        action.hover_actions['full'].trigger()
        action.reflection_action.setChecked(False)
        point = view.visualRect(model.index(0, 0)).center()
        mouse(QEvent.Type.MouseMove, point)
        wait(350)
        check(card.isVisible() and card.volume.enabled, 'CBZ did not become a full book')
        for attempt in range(30):
            if not card.volume.status:
                break
            wait(100)
        check(not card.volume.status, 'Lazy archive loading failed')
        check(card.volume.back.toImage().pixelColor(100, 100) == cover.pixelColor(100, 100), 'Back cover is not the last archive page')
        check(card.volume.spine.width() == 600, 'Named side image was not loaded')
        from calibre_plugins.niegen_series_grid.book_volume import book_thickness, REFERENCE_WIDTH_CM
        check(card.volume.page_count == 3, 'Comic page count was not applied to thickness')
        prefs['series_grid_pages_per_cm'] = 200
        check(abs(book_thickness(200) * REFERENCE_WIDTH_CM - 1) < 0.00001, '200 pages should make a 1 cm spine')
        check(abs(book_thickness(400) - 2 * book_thickness(200)) < 0.00001, 'Thickness is not proportional to page count')
        prefs['series_grid_pages_per_cm'] = 400
        check(abs(book_thickness(200) * REFERENCE_WIDTH_CM - 0.5) < 0.00001, 'Density setting did not change thickness')
        check(book_thickness(0) == book_thickness(200), 'Missing page count has no consistent fallback')
        check(book_thickness(1000000) * REFERENCE_WIDTH_CM == 10, 'Extreme page counts should not break the mesh')
        prefs['series_grid_pages_per_cm'] = 200
        card.tilt = QPointF()
        check([face[1] for face in card.volume.faces(card.target_rect)] == ['front'], 'Front view exposes hidden faces')
        card.tilt = QPointF(1, 0)
        check([face[1] for face in card.volume.faces(card.target_rect)] == ['back'], 'Book did not rotate to its back')
        card.tilt = QPointF(0.2, 1)
        faces = [face[1] for face in card.volume.faces(card.target_rect)]
        check('spine' in faces and ('top' in faces or 'bottom' in faces), 'Book sides were not rendered')
        check(card.grab().save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / 'hover-full-book.png')), 'Full book export failed')
        old_generation = card.volume.generation
        prefs['series_grid_animation'] = 'curl_horizontal'
        wheel(-120)
        check(card.outgoing is not None, 'Full-book navigation did not retain the outgoing 3D book')
        wheel(120)
        card.dismiss(animate=False)
        check(card.navigation.state() == card.navigation.State.Stopped and card.outgoing is None
              and card.navigation_target is None, 'Dismiss retained a navigation animation or queued book')
        prefs['series_grid_animation'] = 'none'
        card.volume.loaded(old_generation, (QImage(), QImage(), 300, ''))
        check(not card.volume.enabled and card.volume.back.isNull(), 'Late archive reply restored a dismissed book')
        card.pending_book = ids[1]
        card.prepare_image(ids[1])
        card.open_pending()
        check(card.isVisible() and not card.volume.enabled, 'Book without a file should retain front cover preview')
        card.dismiss(animate=False)
        for book in (ids[2], ids[3]):
            card.pending_book = book
            card.prepare_image(book)
            card.open_pending()
            check(card.isVisible() and card.volume.enabled, 'Ebook did not become a full 3D volume')
            for attempt in range(30):
                if not card.volume.status:
                    break
                wait(100)
            check(not card.volume.status, 'Ebook lazy loading did not finish')
            if book == ids[2]:
                check(card.volume.rtl, 'Lazy EPUB direction hint was not applied to the volume')
                check(card.volume.back.toImage().pixelColor(100, 100) == cover.pixelColor(100, 100), 'EPUB back image was not applied')

            if book == ids[3]:
                check(card.volume.rtl, 'Case-insensitive Manga tag did not reverse the binding')
                card.tilt = QPointF(-0.2, 0.6)
                check('spine' in [face[1] for face in card.volume.faces(card.target_rect)], 'Manga spine is not on the right')
                action.manga_action.setChecked(False)
                check(not prefs['series_grid_hover_manga_detection'] and not card.volume.rtl, 'Menu did not disable manga detection')
                check('fore' in [face[1] for face in card.volume.faces(card.target_rect)], 'Disabled manga detection kept the spine on the right')
                action.manga_action.setChecked(True)
                check(card.volume.rtl, 'Menu did not restore manga detection')
            card.tilt = QPointF(-0.2 if card.volume.rtl else 0.2, 0.6)
            check(card.grab().save(str(Path(os.environ['SERIES_GRID_TEST_OUTPUT']) / f'hover-ebook-{book}.png')), 'Ebook preview export failed')
            card.dismiss(animate=False)

        from calibre_plugins.niegen_series_grid.book_volume import spine_colour
        from qt.core import QPixmap
        two_edges = QImage(300, 450, QImage.Format.Format_RGB32)
        two_edges.fill(QColor('white'))
        painter = QPainter(two_edges)
        painter.fillRect(0, 0, 20, 450, QColor('red'))
        painter.fillRect(280, 0, 20, 450, QColor('blue'))
        painter.end()
        edge_pixmap = QPixmap.fromImage(two_edges)
        check(spine_colour(edge_pixmap) == QColor('red'), 'Ordinary spine did not sample the left cover edge')
        check(spine_colour(edge_pixmap, rtl=True) == QColor('blue'), 'Manga spine did not sample the right cover edge')
        check(spine_colour(QPixmap()).isValid(), 'Missing cover has no fallback spine colour')
        card.image = edge_pixmap
        card.volume.rtl = True
        card.volume.page_count = 200
        card.volume.make_spine()
        check(card.volume.spine.toImage().pixelColor(0, 0) == QColor('blue'), 'Generated spine did not apply the sampled colour')
        font_id = QFontDatabase.addApplicationFont('C:/Windows/Fonts/times.ttf')
        check(font_id >= 0, 'Test serif font could not be loaded')
        prefs['series_grid_spine_font'] = 'Arial'
        card.volume.make_spine()
        sans_spine = card.volume.spine.toImage()
        prefs['series_grid_spine_font'] = QFontDatabase.applicationFontFamilies(font_id)[0]
        card.volume.make_spine()
        check(card.volume.spine.toImage() != sans_spine, 'Spine renderer ignored the chosen font')
        card.volume.page_count = 59
        card.volume.make_spine()
        plain_spine = card.volume.spine.toImage()
        uniform = QImage(plain_spine.size(), plain_spine.format())
        uniform.fill(QColor('blue'))
        check(plain_spine == uniform, 'Book below threshold should have a solid-colour spine')
        card.volume.page_count = 60
        card.volume.make_spine()
        check(card.volume.spine.toImage() != uniform, 'Spine text should appear at the threshold')
        prefs['series_grid_spine_text_min_pages'] = 0
        card.volume.page_count = 1
        card.volume.make_spine()
        check(card.volume.spine.toImage() != uniform, 'Zero threshold should always show spine text')
        print('PASS: optional hover, high-resolution cover, enlargement, pointer relief, reflections, stable targeting, opening, leave, toggle and stack return')
    finally:
        main.shutdown(write_settings=False)
