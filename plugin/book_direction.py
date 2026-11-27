# License: GPLv3
"""Read optional binding-direction hints without unpacking whole books."""
import os
import posixpath
from zipfile import ZipFile

from calibre_plugins.niegen_series_grid.ebook_surfaces import nodes, read_member, xml

MAX_METADATA_BYTES = 2 * 1024 * 1024


def comic_is_rtl(data):
    if not data:
        return False
    root = xml(data)
    return any((node.text or '').strip().casefold() in ('yes', 'yesandrighttoleft') for node in nodes(root, 'Manga')) or any(
        (node.text or '').strip().casefold() in ('rtl', 'righttoleft', 'right-to-left') for node in nodes(root, 'ReadingDirection'))


def comic_info_name(names):
    return next((name for name in names if posixpath.basename(name.replace('\\', '/')).casefold() == 'comicinfo.xml'), None)


def read_direction(path):
    extension = os.path.splitext(path)[1].lower()
    if extension in ('.cbz', '.epub', '.kepub'):
        with ZipFile(path) as archive:
            if extension == '.cbz':
                return comic_is_rtl(read_member(archive, comic_info_name(archive.namelist()), MAX_METADATA_BYTES))
            container = xml(read_member(archive, 'META-INF/container.xml', MAX_METADATA_BYTES))
            package = xml(read_member(archive, nodes(container, 'rootfile')[0].get('full-path'), MAX_METADATA_BYTES))
            return any(node.get('page-progression-direction', '').casefold() == 'rtl' for node in nodes(package, 'spine'))
    if extension == '.cbr':
        from calibre.utils.unrar import extract_member, headers
        entries = list(headers(path))
        if any(entry['flags'] & 0x10 for entry in entries):
            return False
        name = comic_info_name(entry['filename'] for entry in entries
                               if not entry['is_dir'] and not entry['redir_type'] and entry['unpack_size'] <= MAX_METADATA_BYTES)
        if name:
            result = extract_member(path, name=name, match=None)
            return comic_is_rtl(result[1]) if result else False
    if extension == '.cb7':
        from calibre.utils.seven_zip import open_archive, read_file
        with open_archive(path) as archive:
            if archive.archiveinfo().solid:
                return False
            name = comic_info_name(entry.filename for entry in archive.list() if entry.uncompressed <= MAX_METADATA_BYTES)
            return comic_is_rtl(read_file(archive, name)) if name else False
    if extension in ('.mobi', '.azw', '.azw3', '.prc'):
        from calibre.ebooks.mobi.reader.headers import MetadataHeader
        from calibre.utils.logging import Log
        with open(path, 'rb') as stream:
            header = MetadataHeader(stream, Log())
            if getattr(header, 'encryption_type', 0):
                return False
            return (getattr(header.exth, 'page_progression_direction', None) == 'rtl'
                    or getattr(header.exth, 'primary_writing_mode', None) in ('vertical-rl', 'horizontal-rl'))
    return False
