"""Stop after playing a title picked in the library window (All shows, All movies): an episode
brings its info page back on the episode that played, a movie leaves the window on its card."""
import time

import pytest

from conftest import action, builtin, info, rpc, wait_for
from test_info import reset, show, stop

pytestmark = pytest.mark.e2e

GRID = 5000


def _open(kind):
    builtin('SetProperty(nc.library,{},home)'.format(kind))
    builtin('ActivateWindow(1110)')
    wait_for('Window.IsActive(1110)')
    wait_for('!String.IsEmpty(Window(Home).Property(nc.lib.layout))')
    wait_for('Integer.IsGreater(Container({}).NumItems,0) + !Container({}).IsUpdating'.format(GRID, GRID), timeout=20)


def _focus(dbid):
    """The cursor of the grid on the title with DBID."""
    count = int(info('Container({}).NumItems'.format(GRID))['Container({}).NumItems'.format(GRID)])
    keys = ['Container({}).ListItemAbsolute({}).DBID'.format(GRID, i) for i in range(count)]
    ids = info(*keys)
    position = [ids[key] for key in keys].index(str(dbid))
    builtin('SetFocus({},{},absolute)'.format(GRID, position))
    wait_for('Control.HasFocus({}) + Integer.IsEqual(Container({}).CurrentItem,{})'.format(GRID, GRID, position + 1))
    return position


def _label(name):
    return info(name)[name]


@pytest.fixture
def kdev_show(home):
    tvshowid, episodes = show('Kdev Show')
    reset(episodes)
    yield tvshowid, episodes
    stop()
    reset(episodes)
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(home)')


def test_stop_after_an_episode_from_all_shows_brings_back_its_info_page(kdev_show):
    tvshowid, episodes = kdev_show
    second = episodes[1]
    _open('tvshows')
    _focus(tvshowid)
    builtin('ClearProperty(nc.info.ready,home)')
    action('select')
    wait_for('Window.IsActive(movieinformation)', timeout=15)
    wait_for('!String.IsEmpty(Window(Home).Property(nc.info.ready))', timeout=15)
    builtin('SetFocus(5100)')
    wait_for('Integer.IsEqual(System.CurrentControlId,5100)')
    action('right')
    wait_for('String.IsEqual(Container(5100).ListItem.Episode,{})'.format(second['episode']))
    action('select')  # OK on an episode goes to its play button
    wait_for('Integer.IsEqual(System.CurrentControlId,9001)')
    action('select')
    wait_for('String.IsEqual(VideoPlayer.DBID,{})'.format(second['episodeid']), timeout=20)
    wait_for('Window.IsActive(fullscreenvideo) + !Window.IsVisible(movieinformation)', timeout=20)
    time.sleep(2)
    action('stop')
    wait_for('Window.IsActive(movieinformation)', timeout=15)
    wait_for('!String.IsEmpty(Window(Home).Property(nc.info.ready))', timeout=15)
    assert _label('Container(5100).ListItem.Episode') == str(second['episode'])
    # Back from it is the library window again, on the show
    action('back', delay=1)
    wait_for('Window.IsActive(1110) + !Window.IsVisible(movieinformation)')
    assert _label('Container({}).ListItem.DBID'.format(GRID)) == str(tvshowid)


@pytest.fixture
def movie(home):
    movies = rpc('VideoLibrary.GetMovies', {'filter': {'field': 'title', 'operator': 'is', 'value': 'Kdev Beta'}})['movies']
    movieid = movies[0]['movieid']
    yield movieid
    stop()
    rpc('VideoLibrary.SetMovieDetails', {'movieid': movieid, 'playcount': 0, 'resume': {'position': 0, 'total': 0}})
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(home)')


def test_stop_after_a_movie_from_all_movies_keeps_its_card(movie):
    _open('movies')
    position = _focus(movie)
    action('select')
    wait_for('Window.IsActive(movieinformation)', timeout=15)
    builtin('SetFocus(9001)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9001)')
    action('select')
    wait_for('String.IsEqual(VideoPlayer.DBID,{})'.format(movie), timeout=20)
    wait_for('Window.IsActive(fullscreenvideo) + !Window.IsVisible(movieinformation)', timeout=20)
    time.sleep(2)
    action('stop')
    wait_for('Window.IsActive(1110) + !Player.HasMedia', timeout=15)
    wait_for('Control.HasFocus({}) + Integer.IsEqual(Container({}).CurrentItem,{})'.format(GRID, GRID, position + 1))
    assert _label('Container({}).ListItem.DBID'.format(GRID)) == str(movie)
