"""Build and test against an installed calibre, with an isolated configuration."""
import argparse
import os
import shutil
import subprocess
import tempfile

from build import ROOT, build


TESTS = ('test_series_grid_plugin.py', 'test_series_grid_curl.py', 'test_fan_out.py', 'test_hover_card.py', 'test_ebook_surfaces.py')


def main(tests=None):
    executables = {name: shutil.which(name) for name in ('calibre-customize', 'calibre-debug')}
    missing = [name for name, path in executables.items() if path is None]
    if missing:
        raise SystemExit(f'Add calibre to PATH. Missing: {", ".join(missing)}')
    archive = build()
    output = ROOT / 'artifacts'
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='series-grid-tests-') as folder:
        environment = os.environ.copy()
        environment.pop('CALIBRE_DEVELOP_FROM', None)
        environment['CALIBRE_CONFIG_DIRECTORY'] = folder
        environment['QT_QPA_PLATFORM'] = 'offscreen'
        environment['SERIES_GRID_TEST_OUTPUT'] = str(output)
        subprocess.run([executables['calibre-customize'], '-a', str(archive)], env=environment, check=True)
        for name in tests or TESTS:
            print(f'Running {name}', flush=True)
            subprocess.run([executables['calibre-debug'], str(ROOT / 'tests' / name)], env=environment, check=True)
    print('All integration tests passed. Screenshots: ' + str(output))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test', action='append', choices=TESTS, help='Run only this test (repeatable)')
    main(parser.parse_args().test)
