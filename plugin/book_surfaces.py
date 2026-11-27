# License: GPLv3
"""Read just the book surfaces, outside the GUI thread and without disk extraction."""
import os
import re
from queue import Empty, Full, Queue
from threading import Event, Thread
from zipfile import ZipFile

from qt.core import QBuffer, QByteArray, QImage, QImageReader, QIODevice, QObject, QSize, Qt, pyqtSignal

MAX_IMAGE_BYTES = 32 * 1024 * 1024
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.avif'}
SPINE_NAMES = {'side', 'spine', 'tranche', 'bookspine', 'coverspine', 'spinecover'}


def page_key(name):
    return tuple((0, int(part)) if part.isdigit() else (1, part.casefold()) for part in re.split(r'(\d+)', name))


def surface_names(names):
    images = sorted((n for n in names if os.path.splitext(n)[1].lower() in IMAGE_EXTENSIONS
                     and not n.replace('\\', '/').startswith('__MACOSX/')), key=page_key)
    spine = next((n for n in images if re.sub(r'[^a-z]', '', os.path.splitext(n.replace('\\', '/').rsplit('/', 1)[-1])[0].lower())
                  in SPINE_NAMES), None)
    pages = [n for n in images if n != spine]
    return (pages[-1] if pages else None), spine, len(pages)


def read_surfaces(path):
    extension = os.path.splitext(path)[1].lower()
    if extension == '.cbz':
        with ZipFile(path) as archive:
            back, spine, count = surface_names(archive.namelist())

            def read(name):
                if name is None or archive.getinfo(name).file_size > MAX_IMAGE_BYTES:
                    return b''
                with archive.open(name) as stream:
                    return stream.read(MAX_IMAGE_BYTES + 1)[:MAX_IMAGE_BYTES]

            return read(back), read(spine), count, ''
    if extension == '.cbr':
        from calibre.utils.unrar import extract_member, headers
        entries = list(headers(path))
        # RHDF_SOLID in the UnRAR DLL header flags. Do not decode dependent blocks.
        if any(entry['flags'] & 0x10 for entry in entries):
            return b'', b'', 0, 'solid'
        files = {entry['filename']: entry for entry in entries if not entry['is_dir'] and not entry['redir_type']}
        back, spine, count = surface_names(files)

        def read(name):
            if name is None or files[name]['unpack_size'] > MAX_IMAGE_BYTES:
                return b''
            result = extract_member(path, name=name, match=None)
            return result[1] if result else b''

        return read(back), read(spine), count, ''
    if extension == '.cb7':
        from calibre.utils.seven_zip import Writer, open_archive
        with open_archive(path) as archive:
            if archive.archiveinfo().solid:
                return b'', b'', 0, 'solid'
            back, spine, count = surface_names(archive.getnames())
            sizes = {entry.filename: entry.uncompressed for entry in archive.list()}
            targets = [name for name in (back, spine) if name is not None and sizes.get(name, MAX_IMAGE_BYTES + 1) <= MAX_IMAGE_BYTES]
            if not targets:
                return b'', b'', count, ''
            with Writer() as writer:
                archive.extract(targets=list(dict.fromkeys(targets)), factory=writer)
                data = writer.asdatadict()
                return data.get(back, b''), data.get(spine, b''), count, ''
    from calibre_plugins.niegen_series_grid.ebook_surfaces import read_ebook_surfaces
    return read_ebook_surfaces(path)


def decode_surface(data):
    if not data or len(data) > MAX_IMAGE_BYTES:
        return QImage()
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > 1100:
        reader.setScaledSize(size.scaled(QSize(1100, 1100), Qt.AspectRatioMode.KeepAspectRatio))
    return reader.read()


class BookSurfaces(QObject):
    ready = pyqtSignal(object, object)

    def __init__(self, parent):
        super().__init__(parent)
        self.requests = Queue(maxsize=1)
        self.stopped = Event()
        self.worker = None

    def request(self, token, path, detect_direction=True):
        if self.stopped.is_set():
            return
        if self.worker is None:
            self.worker = Thread(target=self.run, name='series-grid-surfaces', daemon=True)
            self.worker.start()
        try:
            self.requests.get_nowait()
        except Empty:
            pass
        self.requests.put_nowait((token, path, detect_direction))

    def run(self):
        while not self.stopped.is_set():
            job = self.requests.get()
            if job is None:
                break
            token, path, detect_direction = job
            try:
                back, spine, count, status = read_surfaces(path)
                result = decode_surface(back), decode_surface(spine), count, status
            except Exception:
                result = QImage(), QImage(), 0, 'unavailable'
            rtl = False
            if detect_direction and result[3] != 'encrypted' and not self.stopped.is_set():
                try:
                    from calibre_plugins.niegen_series_grid.book_direction import read_direction
                    rtl = read_direction(path)
                except Exception:
                    pass  # Optional malformed metadata must not discard usable surfaces.
            if not self.stopped.is_set():
                self.ready.emit(token, (*result, rtl))

    def shutdown(self):
        self.stopped.set()
        try:
            self.requests.get_nowait()
        except Empty:
            pass
        try:
            self.requests.put_nowait(None)
        except Full:
            pass
