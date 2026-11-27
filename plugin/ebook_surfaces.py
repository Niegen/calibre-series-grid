# License: GPLv3
"""Bounded, lazy surface readers for unencrypted ebook formats."""
import os
import posixpath
import re
import subprocess
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

from lxml import etree

MAX_BYTES = 32 * 1024 * 1024
FONT_OBFUSCATION = {'http://www.idpf.org/2008/embedding', 'http://ns.adobe.com/pdf/enc#RC'}
BACK_NAMES = {'back', 'backcover', 'coverback', 'rear', 'rearcover', 'fourthcover', 'quatriemedecouverture', '4ecouverture'}
SPINE_NAMES = {'side', 'spine', 'tranche', 'bookspine', 'coverspine', 'spinecover'}


def xml(data):
    return etree.fromstring(data, parser=etree.XMLParser(resolve_entities=False, no_network=True))


def nodes(root, name):
    return root.xpath('//*[local-name()=$name]', name=name)


def member_path(base, href):
    url = urlsplit(href)
    if url.scheme or url.netloc or not url.path:
        return None
    path = posixpath.normpath(posixpath.join(posixpath.dirname(base), unquote(url.path)))
    return path if not path.startswith(('../', '/')) else None


def read_member(archive, name, limit=MAX_BYTES):
    if not name:
        return b''
    try:
        entry = archive.getinfo(name)
    except KeyError:
        return b''
    if entry.file_size > limit or entry.flag_bits & 1:
        return b''
    with archive.open(entry) as stream:
        data = stream.read(limit + 1)
    return data if len(data) <= limit else b''


def image_size(data):
    from qt.core import QBuffer, QByteArray, QImageReader, QIODevice
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    size = QImageReader(buffer).size()
    return size.width(), size.height()


def portrait(data):
    width, height = image_size(data)
    return width >= 200 and height >= 250 and height >= width * 1.1


def named_image(names, aliases):
    for name in names:
        stem = posixpath.splitext(posixpath.basename(name))[0].casefold()
        if re.sub(r'[^a-z0-9]', '', stem).strip('0123456789') in aliases:
            return name
    return None


def read_epub(path):
    with ZipFile(path) as archive:
        if any(entry.flag_bits & 1 for entry in archive.infolist()):
            return b'', b'', 0, 'encrypted'
        encrypted = read_member(archive, 'META-INF/encryption.xml', 2 * 1024 * 1024)
        if encrypted:
            methods = nodes(xml(encrypted), 'EncryptionMethod')
            if not methods or any(node.get('Algorithm') not in FONT_OBFUSCATION for node in methods):
                return b'', b'', 0, 'encrypted'
        container = xml(read_member(archive, 'META-INF/container.xml', 2 * 1024 * 1024))
        rootfiles = nodes(container, 'rootfile')
        package_name = rootfiles[0].get('full-path')
        package = xml(read_member(archive, package_name, 2 * 1024 * 1024))
        manifest = {item.get('id'): (member_path(package_name, item.get('href', '')), item.get('media-type', ''))
                    for item in nodes(package, 'item')}
        images = [name for name, mime in manifest.values() if name and mime.startswith('image/')]
        spine = named_image(images, SPINE_NAMES)
        back = named_image(images, BACK_NAMES)
        if back:
            return read_member(archive, back), read_member(archive, spine), 0, ''
        # Follow the actual reading order, never the alphabetical ZIP order.
        reading_order = [manifest[item.get('idref')][0] for item in nodes(package, 'itemref')
                         if item.get('idref') in manifest and item.get('linear', 'yes') != 'no']
        for reference in nodes(package, 'reference'):
            if reference.get('type', '').casefold() in ('backcover', 'back-cover'):
                reading_order.append(member_path(package_name, reference.get('href', '')))
        if reading_order and reading_order[-1]:
            last = reading_order[-1]
            data = read_member(archive, last, 2 * 1024 * 1024)
            if data:
                document = xml(data)
                remaining, candidates = 64 * 1024 * 1024, 16
                for node in document.iter():
                    if not isinstance(node.tag, str) or etree.QName(node).localname not in ('img', 'image', 'object'):
                        continue
                    href = node.get('src') or node.get('data') or node.get('href') or node.get('{http://www.w3.org/1999/xlink}href')
                    candidate = member_path(last, href) if href else None
                    if candidate and candidates > 0 and remaining > 0:
                        image = read_member(archive, candidate, min(MAX_BYTES, remaining))
                        candidates -= 1
                        remaining -= len(image)
                        if portrait(image):
                            return image, read_member(archive, spine), 0, ''
        return b'', read_member(archive, spine), 0, 'generated'


def read_pdf(path):
    from calibre.ebooks.metadata.pdf import get_tools
    from calibre.ebooks.pdf.pdftohtml import creationflags
    info_tool, render_tool = get_tools()
    environment = dict(os.environ, LC_ALL='C', LANG='C')
    info = subprocess.run([info_tool, path], capture_output=True, timeout=8, creationflags=creationflags, env=environment)
    raw = info.stdout + info.stderr
    if re.search(rb'^Encrypted:\s*yes', raw, re.MULTILINE) or b'password' in info.stderr.lower():
        return b'', b'', 0, 'encrypted'
    match = re.search(rb'^Pages:\s*(\d+)', info.stdout, re.MULTILINE)
    if info.returncode or match is None:
        return b'', b'', 0, 'unavailable'
    count = int(match[1])
    result = subprocess.run([render_tool, '-f', str(count), '-l', str(count), '-singlefile', '-jpeg', '-cropbox',
                             '-scale-to', '1100', path], capture_output=True, timeout=12, creationflags=creationflags)
    return (result.stdout if result.returncode == 0 and len(result.stdout) <= MAX_BYTES else b''), b'', count, ''


def read_mobi(path):
    from calibre.ebooks.mobi.reader.headers import MetadataHeader
    from calibre.utils.imghdr import what
    from calibre.utils.logging import Log
    with open(path, 'rb') as stream:
        header = MetadataHeader(stream, Log())
        if getattr(header, 'encryption_type', 0):
            return b'', b'', 0, 'encrypted'
        joint = getattr(header.exth, 'kf8_header', None)
        if joint is not None and 0 < joint < header.num_sections:
            stream.seek(header.section_offset(joint) + 12)
            if stream.read(2) != b'\x00\x00':
                return b'', b'', 0, 'encrypted'
        first = getattr(header, 'first_image_index', header.num_sections)
        excluded = {first + offset for attr in ('cover_offset', 'thumbnail_offset')
                    if (offset := getattr(header.exth, attr, None)) is not None}
        remaining = 64 * 1024 * 1024
        for index in range(header.num_sections - 1, max(first - 1, header.num_sections - 65), -1):
            if index in excluded:
                continue
            start = header.section_offset(index)
            end = header.section_offset(index + 1) if index + 1 < header.num_sections else os.fstat(stream.fileno()).st_size
            size = end - start
            if not 0 < size <= min(MAX_BYTES, remaining):
                continue
            stream.seek(start)
            prefix = stream.read(min(64, size))
            if what(None, prefix) not in ('jpeg', 'jpg', 'png', 'gif', 'webp', 'bmp'):
                continue
            stream.seek(start)
            image = stream.read(size)
            remaining -= size
            if portrait(image):
                return image, b'', 0, 'heuristic'
    return b'', b'', 0, 'generated'


def read_fb2(path):
    import base64
    if path.lower().endswith('.fbz'):
        with ZipFile(path) as archive:
            name = next((name for name in archive.namelist() if name.lower().endswith('.fb2')), None)
            data = read_member(archive, name)
    else:
        with open(path, 'rb') as stream:
            data = stream.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        return b'', b'', 0, 'generated'
    document = xml(data)
    bodies = nodes(document, 'body')
    if bodies:
        images = bodies[-1].xpath('.//*[local-name()="image"]')
        if images:
            ref = images[-1].get('{http://www.w3.org/1999/xlink}href', '').lstrip('#')
            for binary in nodes(document, 'binary'):
                if binary.get('id') == ref and binary.text:
                    image = base64.b64decode(binary.text)
                    if len(image) <= MAX_BYTES and portrait(image):
                        return image, b'', 0, 'heuristic'
    return b'', b'', 0, 'generated'


def read_ebook_surfaces(path):
    extension = os.path.splitext(path)[1].lower()
    if extension in ('.epub', '.kepub'):
        return read_epub(path)
    if extension == '.pdf':
        return read_pdf(path)
    if extension in ('.mobi', '.azw', '.azw3', '.prc'):
        return read_mobi(path)
    if extension in ('.fb2', '.fbz'):
        return read_fb2(path)
    return b'', b'', 0, 'generated'
