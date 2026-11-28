"""The restart prompt after an update while Kodi runs (Custom_1181_Update.xml). A real update
would overwrite the mounted checkout, so the tests play what the service sees: a changed version
(nc.update.pending, scripts/nightcity.py update_seen) and a service from before it noted its
version (no nc.service.version); then a skin reload, as Kodi does after an update."""
import time
import xml.etree.ElementTree as ET
import pathlib

import pytest

from conftest import action, builtin, builtins, cond, info, screenshot, wait_for
from test_playback import tracks  # noqa: F401  (fixture)

pytestmark = pytest.mark.e2e

ROOT = pathlib.Path(__file__).resolve().parents[2]
VERSION = 'Window(Home).Property(nc.service.version)'


def true(condition):
    return cond(condition)[condition]


def prop(name):
    key = 'Window(Home).Property({})'.format(name)
    return info(key)[key]


@pytest.fixture
def noted(home):
    """The version the running service noted, back after each test."""
    before = prop('nc.service.version')
    yield before
    builtin('Dialog.Close(1181,true)')
    builtins('SetProperty(nc.service.version,{},home)'.format(before), 'ClearProperty(nc.update.pending,home)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def test_the_service_notes_its_version(noted):
    assert noted == ET.parse(ROOT / 'addon.xml').getroot().get('version')
    assert true('String.IsEqual({},System.AddonVersion(skin.nightcity))'.format(VERSION))


def test_an_update_asks_for_a_restart(noted):
    builtin('SetProperty(nc.update.pending,9.9.9,home)')
    builtin('ReloadSkin()')
    wait_for('Window.IsVisible(1181)', timeout=15)
    assert not prop('nc.update.pending')  # the dialog took it
    # on this Linux box: restart, exit, reboot only where Kodi may reboot, cancel
    assert true('Control.IsVisible(1184) + Control.IsVisible(1185) + Control.IsVisible(1187)')
    assert true('Control.HasFocus(1184)')
    screenshot('update-prompt')
    action('up', delay=0.5)  # Up does not close it
    assert cond('Window.IsVisible(1181) + Control.HasFocus(1184)')['Window.IsVisible(1181) + Control.HasFocus(1184)']
    action('back', delay=0.5)  # Back is Cancel
    wait_for('!Window.IsVisible(1181)')
    time.sleep(4)  # longer than the timer: asked once
    assert not cond('Window.IsVisible(1181)')['Window.IsVisible(1181)']


def test_a_service_from_before_the_version_asks_once(noted):
    builtin('ClearProperty(nc.service.version,home)')
    wait_for('Window.IsVisible(1181)', timeout=15)
    assert prop('nc.service.version') == 'old'
    builtin('SetFocus(1187)')
    action('select', delay=0.5)
    wait_for('!Window.IsVisible(1181)')
    time.sleep(4)
    assert not cond('Window.IsVisible(1181)')['Window.IsVisible(1181)']


def test_it_waits_for_the_video(noted, tracks):  # noqa: F811
    builtin('SetProperty(nc.update.pending,9.9.9,home)')
    time.sleep(5)
    assert not cond('Window.IsVisible(1181)')['Window.IsVisible(1181)']
