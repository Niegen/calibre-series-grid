"""Exercise real PDF, EPUB, PalmDB and FB2 surface readers with synthetic books."""
import base64
import os
import struct
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from calibre.customize.ui import initialized_plugins
from calibre.gui2 import Application
from qt.core import QBuffer, QByteArray, QColor, QImage, QIODevice, QPainter, QPdfWriter


def check(value, message):
    if not value:
        raise AssertionError(message)


def png(color):
    image = QImage(300, 450, QImage.Format.Format_RGB32)
    image.fill(QColor(color))
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, 'PNG')
    return bytes(data)


app = Application([])
plugin = next(plugin for plugin in initialized_plugins() if plugin.name == 'Series Grid')
with plugin:
    from calibre_plugins.niegen_series_grid.book_surfaces import decode_surface, read_surfaces
    from calibre_plugins.niegen_series_grid.book_direction import read_direction, comic_is_rtl

with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    front, back = png('red'), png('green')
    epub = folder / 'test.epub'
    container = '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>'
    package = '''<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
      <metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Demo</dc:title><dc:identifier id="id">demo</dc:identifier><dc:language>en</dc:language></metadata>
      <manifest><item id="first" href="first.xhtml" media-type="application/xhtml+xml"/>
      <item id="last" href="last.xhtml" media-type="application/xhtml+xml"/>
      <item id="a" href="a%20final.png" media-type="image/png"/><item id="z" href="z-wrong.png" media-type="image/png"/>
      <item id="side" href="spine.png" media-type="image/png"/></manifest>
      <spine><itemref idref="first"/><itemref idref="last"/></spine></package>'''

    def write_epub(path, last='<img src="a%20final.png"/>', encryption=None):
        with ZipFile(path, 'w') as archive:
            archive.writestr('mimetype', 'application/epub+zip')
            archive.writestr('META-INF/container.xml', container)
            archive.writestr('OPS/book.opf', package)
            archive.writestr('OPS/first.xhtml', '<html xmlns="http://www.w3.org/1999/xhtml"><body><img src="z-wrong.png"/></body></html>')
            archive.writestr('OPS/last.xhtml', '<html xmlns="http://www.w3.org/1999/xhtml"><body>' + last + '</body></html>')
            archive.writestr('OPS/a final.png', back)
            archive.writestr('OPS/z-wrong.png', front)
            archive.writestr('OPS/spine.png', front)
            if encryption is not None:
                archive.writestr('META-INF/encryption.xml', '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><EncryptedData xmlns="http://www.w3.org/2001/04/xmlenc#"><EncryptionMethod Algorithm="' + encryption + '"/></EncryptedData></encryption>')

    write_epub(epub)
    image, spine, count, status = read_surfaces(str(epub))
    check(image == back and spine == front and count == 0 and not status, 'EPUB ignored spine order or escaped relative image URI')
    write_epub(epub, last='<p>The end. No back cover.</p>')
    check(read_surfaces(str(epub))[0] == b'', 'Text-only ending should not use an unrelated logo')
    write_epub(epub, encryption='http://www.idpf.org/2008/embedding')
    check(read_surfaces(str(epub))[0] == back, 'Font obfuscation was mistaken for content DRM')
    write_epub(epub, encryption='http://www.w3.org/2001/04/xmlenc#aes128-cbc')
    check(read_surfaces(str(epub))[3] == 'encrypted', 'Encrypted EPUB was not rejected')
    write_epub(epub)

    pdf = folder / 'test.pdf'
    writer = QPdfWriter(str(pdf))
    writer.setResolution(72)
    painter = QPainter(writer)
    painter.fillRect(0, 0, writer.width(), writer.height(), QColor('red'))
    writer.newPage()
    painter.fillRect(0, 0, writer.width(), writer.height(), QColor('green'))
    painter.end()
    del writer
    image, spine, count, status = read_surfaces(str(pdf))
    rendered = decode_surface(image)
    check(count == 2 and not rendered.isNull(), 'PDF last-page rendering failed')
    center = rendered.pixelColor(rendered.width() // 2, rendered.height() // 2)
    check(center.green() > 90 and center.red() < 30, 'PDF rendered the first page instead of the last')
    check(max(rendered.width(), rendered.height()) <= 1100, 'PDF render exceeds resolution limit')
    with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, b'Encrypted: yes\nPages: 2\n', b'')) as run:
        check(read_surfaces(str(pdf))[3] == 'encrypted' and run.call_count == 1, 'Encrypted PDF should not be rendered')

    def write_mobi(path, version=6, encrypted=False):
        record = bytearray(280)
        record[16:20] = b'MOBI'
        struct.pack_into('>L', record, 20, 264)
        struct.pack_into('>L', record, 28, 65001)
        struct.pack_into('>L', record, 0x68, version)
        struct.pack_into('>L', record, 0x6c, 1)
        struct.pack_into('>H', record, 12, 2 if encrypted else 0)
        sections = [bytes(record), front, back, b'FLIS\x00']
        header = bytearray(78)
        header[60:68] = b'BOOKMOBI'
        struct.pack_into('>H', header, 76, len(sections))
        offset = 78 + 8 * len(sections)
        offsets = bytearray()
        for section in sections:
            offsets.extend(struct.pack('>LL', offset, 0))
            offset += len(section)
        path.write_bytes(header + offsets + b''.join(sections))

    for extension, version in (('mobi', 6), ('azw3', 8), ('prc', 6)):
        path = folder / ('test.' + extension)
        write_mobi(path, version)
        check(read_surfaces(str(path))[0] == back, 'Unencrypted ' + extension + ' resource extraction failed')
        write_mobi(path, version, encrypted=True)
        check(read_surfaces(str(path))[3] == 'encrypted', 'Encrypted ' + extension + ' was not rejected')

    fb2 = folder / 'test.fb2'
    fb2.write_text('<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0" xmlns:l="http://www.w3.org/1999/xlink"><body><image l:href="#last"/></body><binary id="last">' + base64.b64encode(back).decode() + '</binary></FictionBook>')
    check(read_surfaces(str(fb2))[0] == back, 'FB2 embedded image failed')
    txt = folder / 'test.txt'
    txt.write_text('A plain text book')
    check(read_surfaces(str(txt))[3] == 'generated', 'Other formats should use generated surfaces')

    check(comic_is_rtl(b'<ComicInfo><Manga>YesAndRightToLeft</Manga></ComicInfo>'), 'ComicInfo RTL manga not recognized')
    check(comic_is_rtl(b'<ComicInfo><Manga>Yes</Manga></ComicInfo>'), 'ComicInfo Manga Yes not recognized')
    check(not comic_is_rtl(b'<ComicInfo><Manga>No</Manga></ComicInfo>'), 'ComicInfo Manga No reversed the binding')
    cbz = folder / 'direction.cbz'
    with ZipFile(cbz, 'w') as archive:
        archive.writestr('ComicInfo.xml', '<ComicInfo><Manga>YesAndRightToLeft</Manga></ComicInfo>')
    check(read_direction(str(cbz)), 'CBZ ComicInfo was not read')
    check(not read_direction(str(epub)), 'Ordinary EPUB incorrectly classified RTL')
    package = package.replace('<spine>', '<spine page-progression-direction="rtl">')
    write_epub(epub)
    check(read_direction(str(epub)), 'EPUB RTL progression was not recognized')
    mobi = folder / 'rtl.azw3'
    write_mobi(mobi, version=8)
    raw = bytearray(mobi.read_bytes())
    section_start = struct.unpack_from('>L', raw, 78)[0]
    # Insert a real EXTH page-progression-direction record and update PalmDB offsets.
    exth = b'EXTH' + struct.pack('>LL', 24, 1) + struct.pack('>LL', 527, 11) + b'rtl' + b'\x00'
    section_end = struct.unpack_from('>L', raw, 86)[0]
    struct.pack_into('>L', raw, section_start + 0x80, 0x40)
    for index in range(1, 4):
        offset = struct.unpack_from('>L', raw, 78 + index * 8)[0]
        struct.pack_into('>L', raw, 78 + index * 8, offset + len(exth))
    raw[section_end:section_end] = exth
    mobi.write_bytes(raw)
    check(read_direction(str(mobi)), 'MOBI EXTH RTL progression was not recognized')
    check(not list(folder.glob('*.jpg')), 'PDF rendering left temporary image files behind')
    rendered.save(os.path.join(os.environ['SERIES_GRID_TEST_OUTPUT'], 'hover-pdf-last-page.png'))
print('PASS: EPUB reading order, relative URIs, text fallback, font obfuscation and DRM; actual PDF last-page rendering; MOBI/AZW3/PRC records and DRM; FB2; generic formats')
