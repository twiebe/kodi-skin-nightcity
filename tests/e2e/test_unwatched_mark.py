"""The dog-ear of unwatched titles on the posters outside Home, read off the screen: the library's
grid, Kodi's video window and a smart playlist, and an add-on's list as posters. An add-on's titles
have no DBID: Jellybear's carry the server's watched state and get the ear, any other's do not.
Jellybear is the fake add-on of the filter tests under its id (movies Arrival Point, unwatched,
Bright Harbour, watched, Crimson Line, unwatched, ...)."""
import shutil
import time

import pytest
from PIL import Image

from conftest import _data, builtin, cond, info, rpc, screenshot, wait_for
from test_plugin_filter import ADDON, FIXTURE, addon  # noqa: F401 (fixture)

pytestmark = pytest.mark.e2e

JELLYBEAR = 'plugin.video.jellybear'
FOCUS = (0x5f, 0xd8, 0xe8)
ALPHA, BETA = 'Kdev Alpha', 'Kdev Beta'
# the first card's left and top in Custom_1110_Library.xml and MyVideoNav.xml, the step to the next
LEFT, TOP, STEP, ROW, COLUMNS = 64, 108, 228, 340, 6


def _enabled(addon_id):
    try:
        return rpc('Addons.GetAddonDetails', {'addonid': addon_id, 'properties': ['enabled']})['addon']['enabled']
    except RuntimeError:
        return False


@pytest.fixture(scope='module')
def jellybear():
    target = _data() / 'kodi' / 'addons' / JELLYBEAR
    if (target / 'addon.xml').exists():
        pytest.skip('the real Jellybear is installed here')
    shutil.copytree(FIXTURE, target, dirs_exist_ok=True)  # a pool template may have the empty folder of a mount
    try:
        for name in ('addon.xml', 'default.py'):
            path = target / name
            path.write_text(path.read_text(encoding='utf-8').replace(ADDON, JELLYBEAR), encoding='utf-8')
        builtin('UpdateLocalAddons')
        end = time.time() + 20
        while not _enabled(JELLYBEAR) and time.time() < end:
            try:
                rpc('Addons.SetAddonEnabled', {'addonid': JELLYBEAR, 'enabled': True})
            except RuntimeError:
                pass  # Kodi has not found it yet
            time.sleep(0.5)
        assert _enabled(JELLYBEAR)
        yield
    finally:
        try:
            rpc('Addons.SetAddonEnabled', {'addonid': JELLYBEAR, 'enabled': False})
        finally:
            shutil.rmtree(target, ignore_errors=True)
            builtin('UpdateLocalAddons')


@pytest.fixture
def posters(home):
    yield
    builtin('Dialog.Close(all,true)')
    if cond('Window.IsActive(videos)')['Window.IsActive(videos)']:
        builtin('Container.SetViewMode(50)')
    builtin('ActivateWindow(home)')
    wait_for('Window.IsActive(home)')


def _eared(card, focused=False):
    """Whether CARD (from 0) has the ear in its bottom right corner; a focused card
    is 6 % larger around its centre."""
    image = Image.open(screenshot('unwatched-mark')).convert('RGB')
    scale = image.width / 1920
    x, y = LEFT + STEP * (card % COLUMNS) + 200 - 5, TOP + ROW * (card // COLUMNS) + 300 - 5
    if focused:
        x, y = x + 6, y + 9
    return all(abs(a - b) <= 12 for a, b in zip(image.getpixel((int(x * scale), int(y * scale))), FOCUS))


def _wait_eared(card, wanted, focused=False, timeout=10):
    end = time.time() + timeout
    while _eared(card, focused) != wanted:
        assert time.time() < end, 'card {}: ear {}'.format(card, not wanted)
        time.sleep(0.3)


def _posters(path, count):
    builtin('ActivateWindow(videos,{},return)'.format(path))
    wait_for('String.IsEqual(Container.FolderPath,{}) + !Container.IsUpdating'.format(path), timeout=20)
    builtin('Container.SetViewMode(51)')
    wait_for('Control.IsVisible(51) + Integer.IsEqual(Container(51).NumItems,{})'.format(count), timeout=20)


def _index(container, label):
    """Where LABEL stands in CONTAINER, counted from 0 with the .. of a folder."""
    names = ['Container({}).ListItemAbsolute({}).Label'.format(container, i) for i in range(8)]
    labels = info(*names)
    return [labels[n] for n in names].index(label)


def _set_played(label, count):
    """A play count until it sticks: Jellyfin for Kodi writes the server's back."""
    movie = next(m['movieid'] for m in rpc('VideoLibrary.GetMovies')['movies'] if m['label'] == label)
    for _ in range(20):
        rpc('VideoLibrary.SetMovieDetails', {'movieid': movie, 'playcount': count})
        time.sleep(0.5)
        details = rpc('VideoLibrary.GetMovieDetails', {'movieid': movie, 'properties': ['playcount']})
        if details['moviedetails']['playcount'] == count:
            return
    raise AssertionError('{} keeps its play count'.format(label))


@pytest.fixture
def unwatched(posters):
    _set_played(ALPHA, 0)
    _set_played(BETA, 0)
    yield
    _set_played(ALPHA, 0)


@pytest.mark.parametrize('view', ['library', 'videodb://movies/titles/', 'special://skin/playlists/WidgetNewMovies.xsp'],
                         ids=['library', 'window', 'playlist'])
def test_a_library_title_loses_and_regains_its_ear_in_place(unwatched, view):
    if view == 'library':
        container = 5000
        builtin('SetProperty(nc.library,movies,home)')
        builtin('ActivateWindow(1110)')
        wait_for('Window.IsActive(1110) + Integer.IsGreater(Container(5000).NumItems,2) + !Container(5000).IsUpdating', timeout=20)
        wait_for('!String.IsEmpty(Window(Home).Property(nc.lib.layout))')
    else:
        container = 51
        _posters(view, 3)
    alpha, beta = _index(container, ALPHA), _index(container, BETA)
    builtin('SetFocus({},{},absolute)'.format(container, beta))
    _wait_eared(beta, True, focused=True)
    _wait_eared(alpha, True)
    _set_played(ALPHA, 1)
    _wait_eared(alpha, False)
    _set_played(ALPHA, 0)
    _wait_eared(alpha, True)


def test_jellybears_folder_marks_the_unwatched(posters, jellybear):
    _posters('plugin://{}/?folder=movies'.format(JELLYBEAR), 6)
    cards = {title: _index(51, title) for title in ('Arrival Point', 'Bright Harbour', 'Crimson Line', 'Dust Signal')}
    builtin('SetFocus(51,{},absolute)'.format(cards['Arrival Point']))
    _wait_eared(cards['Arrival Point'], True, focused=True)
    _wait_eared(cards['Crimson Line'], True)
    _wait_eared(cards['Bright Harbour'], False)  # watched, as Dust Signal
    builtin('SetFocus(51,{},absolute)'.format(cards['Dust Signal']))
    _wait_eared(cards['Arrival Point'], True)
    _wait_eared(cards['Dust Signal'], False, focused=True)


def test_another_add_ons_folder_marks_none(posters, addon):  # noqa: F811
    """Its titles say nothing of whether the watched state is known."""
    _posters('plugin://{}/?folder=movies'.format(ADDON), 6)
    builtin('SetFocus(51,1,absolute)')
    time.sleep(1)
    assert [_eared(card) for card in range(2, 7)] == [False] * 5
    assert not _eared(1, focused=True)
