"""Build the installable calibre plugin ZIP using only the standard library."""
import argparse
import ast
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'plugin'


def plugin_version():
    tree = ast.parse((SOURCE / '__init__.py').read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == 'SeriesGridPlugin':
            for assignment in node.body:
                if isinstance(assignment, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == 'version' for target in assignment.targets
                ):
                    return '.'.join(map(str, ast.literal_eval(assignment.value)))
    raise ValueError('Plugin version not found')


def build(output_directory=None):
    destination = Path(output_directory) if output_directory else ROOT / 'dist'
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / f'Series-Grid-{plugin_version()}.zip'
    entries = [(path, path.relative_to(SOURCE).as_posix()) for path in SOURCE.rglob('*')
               if path.is_file() and not any(part.startswith('.') or part == '__pycache__' for part in path.relative_to(SOURCE).parts)
               and path.suffix in {'.py', '.png', '.svg', '.txt', '.mo'}]
    entries += [(ROOT / name, name) for name in ('LICENSE', 'README.md', 'CHANGELOG.md')]
    with ZipFile(archive, 'w', compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for source, name in sorted(entries, key=lambda entry: entry[1]):
            info = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            bundle.writestr(info, source.read_bytes(), compresslevel=9)
    with ZipFile(archive) as bundle:
        required = {'__init__.py', 'plugin-import-name-niegen_series_grid.txt', 'LICENSE', 'images/series_grid.png'}
        if not required.issubset(bundle.namelist()) or bundle.testzip() is not None:
            raise ValueError('Invalid plugin archive')
    return archive


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, help='Defaults to dist/ in the repository')
    args = parser.parse_args()
    print(build(args.output_dir))
