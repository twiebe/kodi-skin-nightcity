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
    """The page fades in over Home and out to it (InfoWindowFade), its poster grows out of the
    spotlight's (InfoPosterGrow): Back still lands on the spotlight's Info button once the page
    has faded out (nc_spot_back)."""
    builtin('SetFocus(9011)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9011)')
    action('select')
    wait_for('Window.IsActive(movieinformation)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9001)')
    # the way back is a skin timer (nc_spot_back): it has to see the page open first
    wait_for('Skin.TimerIsRunning(nc_spot_back)')
    # on the spotlight's buttons Home shows the title's poster: the page grew out of it
    assert _grow() == '64-126'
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


HOME_ROWS = ['920{}'.format(n) for n in range(1, 10)] + ['9201{}'.format(n) for n in range(3)]


def _row(dbtype):
    """The first row of Home's page whose first card is of DBTYPE, or None."""
    labels = info(*['Container({}).ListItem(0).DBType'.format(r) for r in HOME_ROWS])
    return next((r for r in HOME_ROWS if labels['Container({}).ListItem(0).DBType'.format(r)] == dbtype), None)


def _grow():
    return info('Window(Home).Property(nc.info.grow)')['Window(Home).Property(nc.info.grow)']


def test_a_row_card_grows_its_poster_out_of_the_spotlights(home):
    """Owner 2026-12-10: a spotlight that follows the cards shows the focused card's poster where
    the large one starts (nc_info_grow): OK on a movie card of any row opens the page grown out of
    it, and Back leaves the mark for the next one."""
    if info('Skin.String(SpotlightInterval)')['Skin.String(SpotlightInterval)'] == 'off':
        pytest.skip('a still spotlight shows its own title, not the card')
    row = _row('movie')
    if not row:
        pytest.skip('no row of movies on Home')
    builtin('SetFocus({},0)'.format(row))
    wait_for('Integer.IsEqual(System.CurrentControlId,{})'.format(row))
    wait_for('!String.IsEmpty(Window(Home).Property(nc.info.grow))')
    action('select')
    wait_for('Window.IsActive(movieinformation)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9001)')
    # held while the page is up: its close shrinks back onto the spotlight's poster
    assert _grow() == '64-126'
    action('back')
    wait_for('Window.IsActive(home) + !Window.IsVisible(movieinformation)')
    wait_for('Integer.IsEqual(System.CurrentControlId,{})'.format(row))
    assert _grow() == '64-126'
    # off the cards (the menu): gone
    builtin('SetFocus(9100)')
    wait_for('String.IsEmpty(Window(Home).Property(nc.info.grow))')


@pytest.fixture
def still_spotlight(home):
    """Home's spotlight standing still: its hero keeps its own title while the rows have the focus."""
    was = info('Skin.String(SpotlightInterval)')['Skin.String(SpotlightInterval)']
    builtin('Skin.SetString(SpotlightInterval,off)')
    yield
    builtin('Dialog.Close(all,true)')
    builtin('Skin.SetString(SpotlightInterval,{})'.format(was) if was else 'Skin.Reset(SpotlightInterval)')


def test_a_still_spotlights_rows_only_fade(still_spotlight):
    """A still spotlight shows its own title, not the focused card's: the page opened from a row
    has no poster to grow out of and only fades."""
    row = _row('movie')
    if not row:
        pytest.skip('no row of movies on Home')
    builtin('SetFocus({},0)'.format(row))
    wait_for('Integer.IsEqual(System.CurrentControlId,{})'.format(row))
    time.sleep(0.5)
    assert _grow() == ''
    action('select')
    wait_for('Window.IsActive(movieinformation)')
    assert _grow() == ''
