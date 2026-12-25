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


def px(text):
    """A length as Kodi reads it: a number, or a constant of Includes_Look.xml."""
    constants = parse_shared(ROOT / '1080i' / 'Includes_Look.xml').iter('constant')
    return int(next((c.text for c in constants if c.get('name') == text), text))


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


def _is_confuse(value):
    return value == 'confuse' or 'skins/confuse' in str(value).replace('\\', '/')


COMPARES_WITH_CONFUSE = {'test_both_look_files_have_the_same_names'}


def pytest_collection_modifyitems(items):
    """Confuse is paused: skip every test of it, so work on Nightcity never has to keep it green.
    A test of both skins keeps its Nightcity case."""
    paused = pytest.mark.skip(reason='Confuse paused')
    for item in items:
        params = getattr(item, 'callspec', None)
        values = list(params.params.values()) if params else []
        if item.name in COMPARES_WITH_CONFUSE or 'confuse' in item.name.lower() or 'confuse' in item.path.name or any(_is_confuse(v) for v in values):
            item.add_marker(paused)
        elif 'confuse_root' in item.fixturenames and not values:
            item.add_marker(paused)
