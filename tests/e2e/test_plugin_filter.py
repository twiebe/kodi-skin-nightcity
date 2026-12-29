"""A plugin's list that filters itself (docs/plugin-filter.md), end to end, against the fake add-on
in fixtures/: the library's filter dialog asks the plugin for its folder with the choice, the
header names it; the music window's genre filter does the same; the jump bar of the music library
works on a plugin's video list. Movies: Arrival Point (Drama), Bright Harbour (Comedy), Crimson
Line (Crime), Dust Signal (Drama), Echo Valley (Crime), Fable Road (Comedy)."""
import pathlib
import shutil
import time
import urllib.parse

import pytest

from conftest import _data, action, builtin, cond, info, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

ADDON = 'plugin.video.nightcity.filter'
FIXTURE = pathlib.Path(__file__).parent / 'fixtures' / ADDON
ROOT_URL = 'plugin://{}/'.format(ADDON)
MOVIES = ROOT_URL + '?folder=movies'
EPISODES = ROOT_URL + '?folder=episodes'
ALBUMS = ROOT_URL + '?folder=albums'
MIXED = ROOT_URL + '?folder=mixed'
LONG = ROOT_URL + '?folder=long'
COLUMN_FILTER, MENU_FILTER = 9075, 9061
BAR = 5200
READY = '!String.IsEmpty(Window(Home).Property(nc.lib.bar))'
LABEL = 'Window(Home).Property(nc.lib.label)'


def _holds(condition):
    return cond(condition)[condition]


def _installed():
    try:
        return rpc('Addons.GetAddonDetails', {'addonid': ADDON, 'properties': ['enabled']})['addon']
    except RuntimeError:
        return None


@pytest.fixture(scope='module')
def addon():
    target = _data() / 'kodi' / 'addons' / ADDON
    shutil.copytree(FIXTURE, target, dirs_exist_ok=True)
    builtin('UpdateLocalAddons')
    end = time.time() + 20
    while not _installed() and time.time() < end:
        time.sleep(0.5)
    rpc('Addons.SetAddonEnabled', {'addonid': ADDON, 'enabled': True})
    try:
        yield
    finally:
        rpc('Addons.SetAddonEnabled', {'addonid': ADDON, 'enabled': False})
        shutil.rmtree(target, ignore_errors=True)
        builtin('UpdateLocalAddons')


@pytest.fixture
def clean(home, addon):
    for prop in ('nc.pluginfilter.path', 'nc.pluginfilter.label', 'nc.musicfilter.path', 'nc.musicfilter.label'):
        builtin('ClearProperty({},home)'.format(prop))
    yield
    builtin('Dialog.Close(all,true)')
    builtin('Container.SetViewMode(50)')
    builtin('ActivateWindow(home)')
    wait_for('Window.IsActive(home)')


def _open(window, path, count):
    builtin('ActivateWindow({},{},return)'.format(window, path))
    wait_for('String.IsEqual(Container.FolderPath,{}) + !Container.IsUpdating'.format(path), timeout=20)
    builtin('Container.SetViewMode(50)')
    _count_is(count)


def _count_is(count):
    wait_for('Integer.IsEqual(Container.NumItems,{}) + !Container.IsUpdating'.format(count), timeout=20)


def _labels():
    count = int(info('Container(50).NumItems')['Container(50).NumItems'])
    names = ['Container(50).ListItemAbsolute({}).Label'.format(i) for i in range(1, count + 1)]
    labels = info(*names)
    return [labels[n] for n in names if labels[n] != '..']


def _header():
    return info('Control.GetLabel(9026)')['Control.GetLabel(9026)']


def _group(index):
    wait_for('Control.HasFocus(6)')
    builtin('SetFocus(6,{},absolute)'.format(index))
    wait_for('Control.HasFocus(6) + Integer.IsEqual(Container(6).CurrentItem,{})'.format(index + 1))


def _tick(*indices):
    """Ticks the values at INDICES of a multi-select, its OK confirms."""
    for index in indices:
        builtin('SetFocus(3,{},absolute)'.format(index))
        wait_for('Integer.IsEqual(Container(3).CurrentItem,{})'.format(index + 1))
        action('select')
    builtin('SetFocus(5)')
    wait_for('Control.HasFocus(5)')
    action('select', delay=1)


def test_the_filter_shows_only_for_a_folder_that_filters_itself(clean):
    _open('Videos', MIXED, 2)
    assert not _holds('Control.IsVisible({})'.format(MENU_FILTER))
    _open('Videos', MOVIES, 6)
    wait_for('Control.IsVisible({})'.format(COLUMN_FILTER))
    _open('Videos', EPISODES, 3)
    wait_for('Control.IsVisible({})'.format(MENU_FILTER))


def test_the_plugin_filters_its_list_and_the_header_says_so(clean):
    _open('Videos', MOVIES, 6)
    builtin('SetFocus({})'.format(COLUMN_FILTER))
    wait_for('Control.HasFocus({})'.format(COLUMN_FILTER))
    action('select')
    wait_for('Window.IsActive(selectdialog) + Integer.IsEqual(Container(6).NumItems,4)', timeout=10)  # its 4 groups
    _group(1)  # genre, after the watched state
    action('select')
    # the plugin's genres, sorted: Comedy, Crime, Drama
    wait_for('Window.IsActive(selectdialog) + Integer.IsEqual(Container(3).NumItems,3)')
    _tick(2)  # Drama
    wait_for('Window.IsActive(selectdialog) + Control.IsVisible(6)')  # the groups again
    action('back')
    wait_for('!Window.IsActive(selectdialog)')
    path = MOVIES + '&' + urllib.parse.urlencode({'genre': 'Drama'})
    wait_for('String.IsEqual(Container.FolderPath,{})'.format(path), timeout=10)
    _count_is(2)
    assert _labels() == ['Arrival Point', 'Dust Signal']
    assert 'Drama' in _header() or 'DRAMA' in _header(), _header()
    label = 'Control.GetLabel({})'.format(COLUMN_FILTER)
    assert 'Drama' in info(label)[label], info(label)
    screenshot('plugin-filter-movies')
    # the choice comes back from the plugin's filter.active: a second group adds to it
    builtin('SetFocus({})'.format(COLUMN_FILTER))
    action('select')
    wait_for('Window.IsActive(selectdialog) + Integer.IsEqual(Container(6).NumItems,4)', timeout=10)
    _group(2)  # resolution
    action('select')
    wait_for('Window.IsActive(selectdialog) + Integer.IsEqual(Container(3).NumItems,4)')
    _tick(0)  # 4K
    wait_for('Window.IsActive(selectdialog) + Control.IsVisible(6)')
    action('back')
    wait_for('!Window.IsActive(selectdialog)')
    _count_is(1)
    assert _labels() == ['Arrival Point']
    # the Clear button clears it
    builtin('SetFocus({})'.format(COLUMN_FILTER))
    action('select')
    wait_for('Window.IsActive(selectdialog) + Control.IsVisible(14)', timeout=10)
    builtin('SetFocus(14)')
    wait_for('Control.HasFocus(14)')
    action('select')
    wait_for('Window.IsActive(selectdialog) + Control.IsVisible(6) + !Control.IsVisible(14)', timeout=10)
    action('back')
    wait_for('!Window.IsActive(selectdialog)')
    wait_for('String.IsEqual(Container.FolderPath,{})'.format(MOVIES), timeout=10)
    _count_is(6)


def test_episodes_filter_from_kodis_menu(clean):
    _open('Videos', EPISODES, 3)
    builtin('SetFocus({})'.format(MENU_FILTER))
    wait_for('Control.HasFocus({})'.format(MENU_FILTER))
    action('select')
    wait_for('Window.IsActive(selectdialog) + Integer.IsEqual(Container(6).NumItems,1)', timeout=10)
    _group(0)
    action('select')
    wait_for('Window.IsActive(selectdialog) + Integer.IsEqual(Container(3).NumItems,3)')
    _tick(0)  # unwatched
    wait_for('Window.IsActive(selectdialog) + Control.IsVisible(6)')
    action('back')
    wait_for('!Window.IsActive(selectdialog)')
    _count_is(2)
    assert _labels() == ['Second', 'Third']
    screenshot('plugin-filter-episodes')


def test_the_music_window_filters_a_plugins_albums_by_genre(clean):
    _open('Music', ALBUMS, 4)
    builtin('SetFocus({})'.format(MENU_FILTER))
    wait_for('Control.HasFocus({})'.format(MENU_FILTER))
    action('select')
    # the plugin's genres, sorted: Jazz, Rock, Synthwave
    wait_for('Window.IsActive(selectdialog) + Integer.IsEqual(Container(3).NumItems,3)', timeout=10)
    _tick(2)
    wait_for('!Window.IsActive(selectdialog)')
    _count_is(2)
    assert _labels() == ['Night Drive', 'Static Sky']
    label = 'Control.GetLabel({})'.format(MENU_FILTER)
    assert 'Synthwave' in info(label)[label], info(label)
    screenshot('plugin-filter-albums')


def _sort_by(method=1):
    for _ in range(5):
        if _holds('Container.SortMethod({})'.format(method)):
            return
        builtin('Container.NextSortMethod')
        time.sleep(0.5)
    raise AssertionError('no sort {}'.format(method))


def test_the_jump_bar_of_a_plugins_list(clean):
    """Six titles, six letters: Right from the column's pills is the bar, Down a letter."""
    _open('Videos', MOVIES, 6)
    _sort_by()
    builtin('SetFocus(50,0,absolute)')
    wait_for('Control.HasFocus(50)')
    action('right')
    wait_for('Control.HasFocus(9070) | Control.HasFocus(9071) | Control.HasFocus(9072) | Control.HasFocus(9073) | Control.HasFocus(9074) | Control.HasFocus(9075)')
    wait_for(READY, timeout=10)
    action('right')
    wait_for('Control.HasFocus({})'.format(BAR))
    wait_for('String.IsEqual({},A)'.format(LABEL))
    action('down')
    action('down')
    wait_for('String.IsEqual({},C)'.format(LABEL))
    screenshot('plugin-bar')
    action('select')
    wait_for('Control.HasFocus(50) + String.IsEqual(Container(50).ListItem.Label,Crimson Line)', timeout=5)


def _long_bar(sort):
    _open('Videos', LONG, 40)
    _sort_by(sort)
    builtin('SetFocus(50,1,absolute)')
    wait_for('Control.HasFocus(50)')
    action('right')
    wait_for('ControlGroup(9070).HasFocus')
    wait_for(READY, timeout=10)
    action('right')
    wait_for('Control.HasFocus({})'.format(BAR))


def test_titles_of_one_letter_go_by_pages(clean):
    """41 lines with the parent folder, 15 on a page."""
    _long_bar(1)
    wait_for('String.IsEqual({},1/3)'.format(LABEL))
    action('down')
    wait_for('String.IsEqual({},2/3)'.format(LABEL))
    screenshot('plugin-bar-pages')
    action('select')
    wait_for('Control.HasFocus(50) + String.IsEqual(Container(50).ListItem.Label,Bulk 14)', timeout=5)


def test_the_date_added_goes_by_months(clean):
    _long_bar(40)
    wait_for('String.Contains({}, 26)'.format(LABEL))
    first = info(LABEL)[LABEL]
    action('down')
    wait_for('!String.IsEqual({},{})'.format(LABEL, first))
    assert (first, info(LABEL)[LABEL]) in (('Jan 26', 'Feb 26'), ('Apr 26', 'Mar 26'))
    screenshot('plugin-bar-months')
