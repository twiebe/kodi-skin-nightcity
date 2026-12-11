"""What's new (Custom_1180_News.xml): at Kodi's start after an update the news since the version
seen before, a second after Home; from the skin settings all news."""
import re
import time
import xml.etree.ElementTree as ET
import pathlib

import pytest

from conftest import action, builtin, builtins, cond, info, screenshot, wait_for

pytestmark = pytest.mark.e2e

ROOT = pathlib.Path(__file__).resolve().parents[2]


def skin(name):
    key = 'Skin.String({})'.format(name)
    return info(key)[key]


def text():
    key = 'Window(Home).Property(nc.news.text)'
    return info(key)[key]


@pytest.fixture
def clean(home):
    """The news are off in the e2e runs (conftest.py reload_skin): back off after each test."""
    seen = skin('nc.news.seen')
    yield
    builtin('Dialog.Close(all,true)')
    builtins('Skin.SetBool(nc.news.off)', 'Skin.SetString(nc.news.seen,{})'.format(seen),
             'ClearProperty(nc.news.pending,home)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def test_start_shows_the_news_since_the_version_seen(clean):
    version = ET.parse(ROOT / 'addon.xml').getroot().get('version')
    major, minor, patch = (int(p) for p in version.split('.'))
    before = '{}.{}.{}'.format(major, minor, patch - 2)
    builtins('Skin.Reset(nc.news.off)', 'Skin.SetString(nc.news.seen,{})'.format(before))
    builtin('RunScript(special://skin/scripts/nightcity.py,startup)')
    wait_for('Window.IsVisible(1180)', timeout=15)
    assert skin('nc.news.seen') == version
    shown = text()
    assert '{}.{}.{}'.format(major, minor, patch) in shown
    assert '{}.{}.{}'.format(major, minor, patch - 1) in shown
    # a hotfix of the seen version (0.4.117.1) is news, the seen version itself is not
    assert not re.search(re.escape(before) + r'(?![.\d])', shown)
    assert cond('Control.HasFocus(1184)')['Control.HasFocus(1184)']
    assert cond('Control.IsVisible(1185)')['Control.IsVisible(1185)']
    screenshot('news-start')
    # Don't show again: closes and switches the news off
    action('right')
    assert cond('Control.HasFocus(1185)')['Control.HasFocus(1185)']
    action('select')
    wait_for('!Window.IsVisible(1180)')
    assert cond('Skin.HasSetting(nc.news.off)')['Skin.HasSetting(nc.news.off)']
    # switched off, the next start shows nothing
    builtin('Skin.SetString(nc.news.seen,{})'.format(before))
    builtin('RunScript(special://skin/scripts/nightcity.py,startup)')
    time.sleep(3)
    assert not cond('Window.IsVisible(1180)')['Window.IsVisible(1180)']
    assert skin('nc.news.seen') == version


def test_same_version_shows_nothing(clean):
    version = ET.parse(ROOT / 'addon.xml').getroot().get('version')
    builtins('Skin.Reset(nc.news.off)', 'Skin.SetString(nc.news.seen,{})'.format(version))
    builtin('RunScript(special://skin/scripts/nightcity.py,startup)')
    time.sleep(3)
    assert not cond('Window.IsVisible(1180)')['Window.IsVisible(1180)']


def test_skin_settings_show_all_news(clean):
    builtin('ActivateWindow(skinsettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9008)')
    wait_for('Control.IsVisible(900)')
    builtin('SetFocus(912)')
    time.sleep(0.3)
    action('select')
    wait_for('Window.IsVisible(1180)', timeout=15)
    shown = text()
    assert '0.4.49' in shown and '0.4.105' in shown
    assert not cond('Control.IsVisible(1185)')['Control.IsVisible(1185)']
    # Down pages the text, the focus stays on OK
    action('down', delay=0.5)
    assert cond('Container(1181).HasPrevious')['Container(1181).HasPrevious']
    assert cond('Control.HasFocus(1184)')['Control.HasFocus(1184)']
    screenshot('news-all')
    # Up pages back and, on the first page, stays: only OK or Back close it
    action('up', delay=0.5)
    assert not cond('Container(1181).HasPrevious')['Container(1181).HasPrevious']
    action('up', delay=0.5)
    assert cond('Window.IsVisible(1180) + Control.HasFocus(1184)')['Window.IsVisible(1180) + Control.HasFocus(1184)']
    action('select')
    wait_for('!Window.IsVisible(1180) + Window.IsActive(skinsettings)')
