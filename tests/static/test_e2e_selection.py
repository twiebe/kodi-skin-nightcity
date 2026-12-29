"""The files tools/e2e.py runs on Kodi 22 (KODI22) exist: a renamed test file must not drop out."""
import importlib.util

from conftest import ROOT


def test_the_files_for_kodi_22_exist():
    spec = importlib.util.spec_from_file_location('e2e', ROOT / 'tools' / 'e2e.py')
    e2e = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(e2e)
    names = e2e.KODI22
    assert len(set(names)) == len(names)
    assert [n for n in names if not (ROOT / 'tests' / 'e2e' / 'test_{}.py'.format(n)).is_file()] == []
