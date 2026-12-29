"""The files tools/e2e.py runs on Kodi 22 (KODI22) and before a release (CORE) exist: a renamed
test must not drop out."""
import importlib.util

from conftest import ROOT


def _e2e():
    spec = importlib.util.spec_from_file_location('e2e', ROOT / 'tools' / 'e2e.py')
    e2e = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(e2e)
    return e2e


def test_the_files_for_kodi_22_exist():
    names = _e2e().KODI22
    assert len(set(names)) == len(names)
    assert [n for n in names if not (ROOT / 'tests' / 'e2e' / 'test_{}.py'.format(n)).is_file()] == []


def test_the_core_tests_exist():
    for name in _e2e().CORE:
        module, _, test = name.partition('::')
        text = (ROOT / 'tests' / 'e2e' / 'test_{}.py'.format(module)).read_text()
        assert not test or 'def {}('.format(test) in text, name
