"""The tour (Custom_1120_Onboarding.xml): at the first start a second after Home, until it is done
or skipped; Remind me later and Back bring it back at the next start. From the skin settings any
time, with Close in place of those two. The focus starts on Next, which is Done on the last page."""
import time

import pytest

from conftest import POOL, _wait_for_service, action, builtin, builtins, cond, info, kdev, screenshot, wait_for

pytestmark = pytest.mark.e2e

STATE = 'Skin.String(nc.onboard)'


def state():
    return info(STATE)[STATE]


def page():
    key = 'Container(1121).CurrentItem'
    return info(key)[key]


def shows(condition):
    return cond(condition)[condition]


@pytest.fixture
def clean(home):
    """The tour is done in the e2e runs (conftest.py reload_skin): done again after each test."""
    yield
    builtin('Dialog.Close(all,true)')
    builtins('Skin.SetString(nc.onboard,done)', 'ClearProperty(nc.onboard.pending,home)',
             'ClearProperty(nc.onboard.mode,home)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def line_up():
    """what the service does at a start with the tour not done (scripts/nightcity.py onboard_start)"""
    builtins('Skin.SetString(nc.onboard,pending)', 'SetProperty(nc.onboard.pending,1,home)')
    wait_for('Window.IsVisible(1120)', timeout=10)
    wait_for('Control.HasFocus(1125)')
    time.sleep(0.5)  # keys during the opening animation are lost


@pytest.mark.skipif(not POOL, reason='restarts Kodi: on a pool only')
def test_a_first_start_shows_the_tour_until_it_is_answered(clean):
    builtin('Skin.SetString(nc.onboard,)')
    kdev('restart')
    _wait_for_service()
    wait_for('Window.IsVisible(1120)', timeout=20)
    wait_for('Control.HasFocus(1125)')
    # open, the state is later: a close without a choice brings it back
    assert state() == 'later'
    assert page() == '1'
    assert shows('String.IsEqual(Window(Home).Property(nc.onboard.mode),start)')
    assert not shows('Control.IsVisible(1126)') and shows('Control.IsVisible(1127)')
    screenshot('onboarding-1')
    action('back')
    wait_for('!Window.IsVisible(1120)')
    assert state() == 'later'
    # the next start shows it again
    kdev('restart')
    _wait_for_service()
    wait_for('Window.IsVisible(1120)', timeout=20)
    assert state() == 'later'


def test_the_pages_turn_and_done_takes_the_focus_on_the_last(clean):
    line_up()
    # OK does nothing on the pages
    action('select')
    assert page() == '1' and shows('Control.HasFocus(1125)')
    action('left')
    assert page() == '1'
    for n in range(2, 4):
        action('right')
        assert page() == str(n) and shows('Control.HasFocus(1125)')
        assert not shows('Control.IsVisible(1145)')
    time.sleep(0.6)
    screenshot('onboarding-3')
    # page 3 is about the hints: lit in pink
    assert shows('Control.IsVisible(1136)')
    # the last page: Done alone, with the focus
    action('right')
    assert page() == '4' and shows('Control.HasFocus(1145)')
    assert not shows('Control.IsVisible(1141)') and not shows('Control.IsVisible(1142)')
    assert shows('Control.IsVisible(1126)') and not shows('Control.IsVisible(1127)')
    time.sleep(0.6)
    screenshot('onboarding-4')
    action('right')
    assert page() == '4' and shows('Control.HasFocus(1145)')
    # Up to the pages and Down back
    action('up')
    assert shows('Control.HasFocus(1125)') and page() == '4'
    action('down')
    assert shows('Control.HasFocus(1145)')
    # Left on Done: back a page, Done hides, the focus on the pages
    action('left')
    assert page() == '3' and shows('Control.HasFocus(1125)')
    wait_for('!Control.IsVisible(1145)')
    action('right', 'select')
    wait_for('!Window.IsVisible(1120)')
    assert state() == 'done'


def test_down_leads_to_the_buttons_and_up_back(clean):
    line_up()
    action('right', 'right')
    assert page() == '3'
    action('down')
    assert shows('Control.HasFocus(1141)')
    # in the row Left and Right go along the buttons, the hidden Done stays out
    time.sleep(0.6)
    screenshot('onboarding-3-buttons')
    action('right', 'right')
    assert shows('Control.HasFocus(1142)') and page() == '3'
    action('left', 'left')
    assert shows('Control.HasFocus(1141)') and page() == '3'
    action('up')
    assert shows('Control.HasFocus(1125)') and page() == '3'


def test_remind_me_later(clean):
    line_up()
    action('right')
    assert page() == '2'
    action('down')
    assert shows('Control.HasFocus(1141)')
    action('select')
    wait_for('!Window.IsVisible(1120)')
    assert state() == 'later'
    assert shows('String.IsEmpty(Window(Home).Property(nc.onboard.pending))')


def test_skip_tour_ends_it_and_says_where_it_is(clean):
    line_up()
    action('down', 'right')
    assert shows('Control.HasFocus(1142)')
    action('select')
    wait_for('!Window.IsVisible(1120)')
    assert state() == 'done'
    wait_for('Window.IsVisible(notification)')
    screenshot('onboarding-skipped')


def test_the_skin_settings_show_the_tour(clean):
    builtin('ActivateWindow(skinsettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9008)')
    wait_for('Control.IsVisible(900)')
    builtin('SetFocus(913)')
    wait_for('Control.HasFocus(913)')
    action('select')
    wait_for('Window.IsVisible(1120)')
    wait_for('Control.HasFocus(1125)')
    assert shows('String.IsEqual(Window(Home).Property(nc.onboard.mode),settings)')
    assert shows('Control.IsVisible(1144)')
    assert not shows('Control.IsVisible(1141)') and not shows('Control.IsVisible(1142)')
    screenshot('onboarding-settings')
    action('down')
    assert shows('Control.HasFocus(1144)')
    action('select')
    wait_for('!Window.IsVisible(1120)')
    # from the settings the state stays
    assert state() == 'done'
    assert shows('Window.IsActive(skinsettings)')


def test_the_news_of_the_same_start_wait_for_the_tour(clean):
    import pathlib
    import xml.etree.ElementTree as ET
    version = ET.parse(pathlib.Path(__file__).resolve().parents[2] / 'addon.xml').getroot().get('version')
    major, minor, patch = (int(p) for p in version.split('.'))
    seen = info('Skin.String(nc.news.seen)')['Skin.String(nc.news.seen)']
    try:
        builtins('Skin.Reset(nc.news.off)', 'Skin.SetString(nc.news.seen,{}.{}.{})'.format(major, minor, patch - 1),
                 'Skin.SetString(nc.onboard,pending)', 'SetProperty(nc.onboard.pending,1,home)')
        builtin('RunScript(special://skin/scripts/nightcity.py,startup)')
        wait_for('Window.IsVisible(1120)', timeout=15)
        time.sleep(2)
        assert not shows('Window.IsVisible(1180)')
        action('down', 'select')
        wait_for('!Window.IsVisible(1120)')
        wait_for('Window.IsVisible(1180)', timeout=10)
    finally:
        builtin('Dialog.Close(all,true)')
        builtins('Skin.SetBool(nc.news.off)', 'Skin.SetString(nc.news.seen,{})'.format(seen),
                 'ClearProperty(nc.news.pending,home)')

