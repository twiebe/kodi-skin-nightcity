import functools
import pathlib
import sys
import xml.etree.ElementTree as ET

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SKIP_DIRS = {'.git', 'skins', '_build', '.superpowers', '.venv', '.pytest_cache', '__pycache__'}
NON_WINDOW_FILES = {'Font.xml', 'Variables.xml'}

sys.path.insert(0, str(ROOT / 'tools'))


def parse(path):
    return ET.parse(path).getroot()


def parse_shared(path):
    """parse() for a caller that only reads the tree: one tree per state of the file, shared by every
    caller of the test process (helpers that look up constants or expressions do it thousands of
    times). Never change what it returns."""
    stat = pathlib.Path(path).stat()
    return _parse_shared(str(path), stat.st_mtime_ns, stat.st_size)


@functools.lru_cache(maxsize=None)
def _parse_shared(path, mtime, size):
    return ET.parse(path).getroot()


def all_xml_files():
    return [p for p in ROOT.rglob('*.xml') if not SKIP_DIRS & set(p.relative_to(ROOT).parts)]


def layout_files():
    return sorted((ROOT / '1080i').glob('*.xml'))


def window_files():
    return [p for p in layout_files()
            if not p.name.startswith('Includes') and p.name not in NON_WINDOW_FILES]


@pytest.fixture
def skin_root():
    return ROOT


@pytest.fixture(scope='session')
def confuse_root(tmp_path_factory):
    from build import assemble
    return assemble('confuse', tmp_path_factory.mktemp('confuse') / 'skin.confuse')
