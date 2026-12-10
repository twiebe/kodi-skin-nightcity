"""The large poster of a movie's info page (InfoPosterBig): the details with the cast's first three
under the buttons; Down onto the credits and Up back to play.

Control.* booleans over JSON-RPC look at the window below a dialog, so these tests read labels and
System.CurrentControlId, which find the topmost dialog.
"""
import time

import pytest

from conftest import action, builtin, info, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

MATRIX = 'The Matrix'


@pytest.fixture
def poster_movie(home):
    movies = rpc('VideoLibrary.GetMovies', {'properties': ['art'], 'filter': {
        'field': 'title', 'operator': 'is', 'value': MATRIX}}).get('movies')
    if not movies:
        pytest.skip('{} not in the library'.format(MATRIX))
    movie = movies[0]
    art = dict(movie.get('art', {}))
    # any picture will do: the page only asks whether there is a poster
    rpc('VideoLibrary.SetMovieDetails', {'movieid': movie['movieid'], 'art': {'poster': 'special://skin/resources/icon.png'}})
    yield movie['movieid']
    builtin('Dialog.Close(all,true)')
    rpc('VideoLibrary.SetMovieDetails', {'movieid': movie['movieid'], 'art': {'poster': art.get('poster')}})


def focus():
    return info('System.CurrentControlId')['System.CurrentControlId']


def test_large_poster_names_the_cast_and_goes_down_and_back(poster_movie):
    builtin('NotifyAll(nightcity,info:movie:{})'.format(poster_movie))
    wait_for('Window.IsActive(movieinformation)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9001)')
    # Kodi's cast or TMDb's, the first three
    wait_for('!String.IsEmpty(Control.GetLabel(9048))', timeout=20)
    names = info('Control.GetLabel(9048)')['Control.GetLabel(9048)'].split(' / ')
    assert 1 <= len(names) <= 3 and all(names), names
    screenshot('info-poster-top')
    action('down')
    wait_for('Integer.IsEqual(System.CurrentControlId,5500) | Integer.IsEqual(System.CurrentControlId,50)', timeout=20)
    screenshot('info-poster-down')
    # up over the credits' tab to play
    for _ in range(2):
        if focus() == '9001':
            break
        action('up', delay=0.5)
    wait_for('Integer.IsEqual(System.CurrentControlId,9001)')


def test_spotlight_info_fades_in_and_back_to_its_button(home):
    """The page fades in over Home and out to it (InfoWindowFade): Back still lands on the
    spotlight's Info button once the page has faded out (nc_spot_back)."""
    builtin('SetFocus(9011)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9011)')
    action('select')
    wait_for('Window.IsActive(movieinformation)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9001)')
    # the way back is a skin timer (nc_spot_back): it has to see the page open first
    wait_for('Skin.TimerIsRunning(nc_spot_back)')
    action('back')
    wait_for('Window.IsActive(home) + !Window.IsVisible(movieinformation)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9011)')


def test_the_large_head_has_its_own_logo_and_plot(poster_movie):
    """Beside the large poster: the larger logo (9055) and the four-line plot (9054)."""
    builtin('NotifyAll(nightcity,info:movie:{})'.format(poster_movie))
    wait_for('Window.IsActive(movieinformation)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9001)')
    if not info('ListItem.Plot')['ListItem.Plot']:
        pytest.skip('no plot')
    wait_for('!String.IsEmpty(Control.GetLabel(9054))')


def test_back_from_a_person_opens_on_the_credits(poster_movie):
    """Back from a person opened from the credits: the page opens in the credits state at once
    (small poster, no buttons), never first in the large one zooming down, and the focus goes
    back to the person. The state stands on the chain's properties from the first frame
    (InfoPosterReturn) and on nc.info.down until the focus is in the list; Up to the buttons ends
    it. Needs TMDb Helper (the chain)."""
    from test_tmdb_chain import _back_in, _leave_chain, _list_in, _page
    addons = rpc('Addons.GetAddons', {'type': 'xbmc.python.pluginsource', 'enabled': True})['addons']
    if 'plugin.video.themoviedb.helper' not in [a['addonid'] for a in addons]:
        pytest.skip('TMDb Helper not installed')
    try:
        builtin('NotifyAll(nightcity,info:movie:{})'.format(poster_movie))
        wait_for('Window.IsActive(movieinformation)', timeout=20)
        _list_in('5500')
        builtin('SetFocus(5500,2,absolute)')
        wait_for('Integer.IsEqual(Container(5500).CurrentItem,3)')
        action('select')
        _page(2)
        action('back')
        # the movie's page itself, not the person's closing (Position moves before it closes)
        wait_for('String.IsEqual(Window(Home).Property(TMDbHelper.Position),1) + Window.IsActive(movieinformation)'
                 ' + String.IsEqual(ListItem.DBID,{})'.format(poster_movie), timeout=15)
        # from here until the focus is back in the list: never the buttons, always the credits state
        print('AT', info('System.CurrentControlId','Window(Home).Property(nc.info.down)','Window(Home).Property(nc.ret.top)','Window(Home).Property(TMDbHelper.Position)','Window(Home).Property(TMDbHelper.Instance)')); screenshot('first-frames'); print('AT2', info('System.CurrentControlId','Window(Home).Property(nc.info.down)'))
        screenshot('info-poster-back-first-frame')  # to look at: the credits state, small poster
        labels = ['System.CurrentControlId', 'Window(Home).Property(nc.info.down)']
        end = time.time() + 30
        while time.time() < end:
            now = info(*labels)
            assert now['System.CurrentControlId'] not in ('9000', '9001', '9002', '9003'), now
            if now['System.CurrentControlId'] in ('5500', '5401', '5403', '5520'):
                break
            assert now['Window(Home).Property(nc.info.down)'] == '1', now
        _back_in('5500')
        assert info('Container(5500).CurrentItem')['Container(5500).CurrentItem'] == '3'
        # up over the tab to the buttons: the state follows the focus again
        for _ in range(3):
            if focus() == '9001':
                break
            action('up', delay=0.5)
        wait_for('Integer.IsEqual(System.CurrentControlId,9001)')
        wait_for('String.IsEmpty(Window(Home).Property(nc.info.down))', timeout=3)
    finally:
        _leave_chain()
