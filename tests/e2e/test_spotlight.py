import time

import pytest

from conftest import action, builtin, cond, info, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e


def visible(control_id):
    key = 'Control.IsVisible({})'.format(control_id)
    return cond(key)[key]


def test_spotlight_has_items(home):
    wait_for('Integer.IsGreater(Container(9000).NumItems,0)')
    assert info('Container(9000).ListItem.Title')['Container(9000).ListItem.Title']
    screenshot('home-spotlight')


def test_spotlight_rotates(home):
    wait_for('Integer.IsGreater(Container(9000).NumItems,0)')
    first = info('Container(9000).ListItem.Title')['Container(9000).ListItem.Title']
    end = time.time() + 25
    while time.time() < end:
        if info('Container(9000).ListItem.Title')['Container(9000).ListItem.Title'] != first:
            return
        time.sleep(1)
    pytest.fail('spotlight did not rotate away from {!r}'.format(first))


def test_logo_fallback(home):
    """Review focus 1: the kodi-dev movies have no clearlogo, the title text takes its place."""
    wait_for('Integer.IsGreater(Container(9000).NumItems,0)')
    assert not info('Container(9000).ListItem.Art(clearlogo)')['Container(9000).ListItem.Art(clearlogo)']
    assert visible(9020)
    assert not visible(9021)


def test_rating_slot_hidden_without_data(home):
    """Review focus 3: the Kdev movies have neither a library rating nor TMDb data. The spotlight
    starts on a random one and The Matrix has TMDb data: step past it, and hold the rotation."""
    wait_for('Integer.IsGreater(Container(9000).NumItems,2)')
    hold_rotation()
    if info('Container(9000).ListItem.Title')['Container(9000).ListItem.Title'] == 'The Matrix':
        action('left')  # from the play button: the title before
        wait_for('!String.IsEqual(Container(9000).ListItem.Title,The Matrix)')
        hold_rotation()
    wait_for('String.IsEmpty(Window(Home).Property(TMDbHelper.ListItem.tmdb_rating))')
    labels = info('Container(9000).ListItem.Rating', 'Window(Home).Property(TMDbHelper.ListItem.tmdb_rating)')
    assert labels['Container(9000).ListItem.Rating'] in ('', '0.0')
    assert not labels['Window(Home).Property(TMDbHelper.ListItem.tmdb_rating)']
    assert not visible(9030)


def test_play_from_spotlight(home):
    wait_for('Integer.IsGreater(Container(9000).NumItems,0)')
    builtin('SetFocus(9010)')
    wait_for('Control.HasFocus(9010)')
    action('select')
    try:
        wait_for('Player.HasVideo', timeout=20)
    finally:
        if rpc('Player.GetActivePlayers'):
            rpc('Player.Stop', {'playerid': 1})


def test_tmdbhelper_service_switched_on(home):
    """Review I2: TMDb Helper's poller only fills ListItem properties with this skin bool set."""
    builtin('Skin.Reset(TMDbHelper.Service)')
    builtin('ReplaceWindow(Settings)')  # Home's onload runs only when Home is (re)opened
    wait_for('Window.IsActive(settings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Skin.HasSetting(TMDbHelper.Service)')


def seconds_between_changes(list_id=9000):
    key = 'Container({}).CurrentItem'.format(list_id)
    wait_for('Integer.IsGreater(Container({}).NumItems,2)'.format(list_id))
    start = info(key)[key]
    wait_for('!Integer.IsEqual({},{})'.format(key, start), timeout=70)
    changed, t0 = info(key)[key], time.time()
    wait_for('!Integer.IsEqual({},{})'.format(key, changed), timeout=70)
    return time.time() - t0


def reopen_home():
    builtin('ReplaceWindow(Settings)')  # Home reloads its spotlight includes when reopened
    wait_for('Window.IsActive(settings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def test_spotlight_changes_every_15_seconds_by_default(home):
    assert 14 <= seconds_between_changes() <= 17


def test_spotlight_interval_from_skin_settings(home):
    """The change row of the Home category in the skin settings is a slider: OK takes it, Right
    steps 15, 30, 60 s, still and holds there, Left steps back to 10 s; Home picks the new
    interval up."""
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    try:
        builtin('SetFocus(9002)')
        wait_for('Control.IsVisible(212)')
        builtin('SetFocus(212)')
        wait_for('Control.HasFocus(212)')
        action('select')
        wait_for('!String.IsEmpty(Window.Property(nc.hp.slide))')
        values = []
        for key in ('right',) * 4 + ('left',) * 5:
            action(key, delay=0.5)
            values.append(info('Skin.String(SpotlightInterval)')['Skin.String(SpotlightInterval)'])
        assert values == ['30', '60', 'off', 'off', '60', '30', '15', '10', '10']
        action('select')
        wait_for('String.IsEmpty(Window.Property(nc.hp.slide))')
        builtin('Skin.SetString(SpotlightInterval,10)')
        reopen_home()
        assert 9 <= seconds_between_changes() <= 12
    finally:
        builtin('Skin.Reset(SpotlightInterval)')
        reopen_home()


def test_home_and_movies_change_at_their_own_interval(home):
    """Home and movies have a spotlight each: the movies page's interval leaves home's alone."""
    builtin('Skin.SetString(SpotlightInterval,10)')
    builtin('Skin.SetString(nc.movies.interval,30)')
    try:
        reopen_home()
        assert 9 <= seconds_between_changes(9000) <= 12
        to_page('9102', 'movies')
        assert 29 <= seconds_between_changes(9003) <= 32
    finally:
        builtin('Skin.Reset(SpotlightInterval)')
        builtin('Skin.Reset(nc.movies.interval)')
        to_page('9101', 'home')
        reopen_home()


def spot(list_id):
    """(position, number of titles, title) of a spotlight list."""
    keys = ['Container({}).{}'.format(list_id, k) for k in ('CurrentItem', 'NumItems', 'ListItem.Label')]
    labels = info(*keys)
    return tuple(labels[k] for k in keys)


def to_page(tab_id, page):
    builtin('SetFocus({})'.format(tab_id))
    wait_for('String.IsEqual(Window(Home).Property(nc.page),{})'.format(page))


def hold_rotation():
    """Start the rotation over, so no autoscroll step comes in the next seconds."""
    builtin('Skin.TimerStart(nc_spot_hold)')


def test_page_switch_keeps_the_movie_spotlights(home):
    """Home and movies have a movie spotlight each: a switch between them keeps the title of
    each, which fades in with its page."""
    wait_for('Integer.IsGreater(Container(9000).NumItems,2) + Integer.IsGreater(Container(9003).NumItems,2)')
    try:
        for tab_id, page in (('9102', 'movies'), ('9101', 'home'), ('9102', 'movies')):
            hold_rotation()
            before = spot(9000), spot(9003)
            to_page(tab_id, page)
            time.sleep(0.5)
            assert (spot(9000), spot(9003)) == before, page
    finally:
        to_page('9101', 'home')


def test_page_switch_keeps_the_show_spotlight(home):
    wait_for('Integer.IsGreater(Container(9001).NumItems,1)')  # the library has two shows
    try:
        hold_rotation()
        before = spot(9001)
        to_page('9103', 'shows')
        time.sleep(0.5)
        assert spot(9001) == before
    finally:
        to_page('9101', 'home')


def test_return_from_another_window_keeps_the_title(home):
    """Home coming back from another window with the movies tab focused (its onfocus runs
    again) keeps its title."""
    wait_for('Integer.IsGreater(Container(9003).NumItems,2)')
    try:
        to_page('9102', 'movies')
        hold_rotation()
        position, _, title = spot(9003)
        builtin('ActivateWindow(Settings)')
        wait_for('Window.IsActive(settings)')
        action('back')
        wait_for('Window.IsActive(home) + Control.HasFocus(9102)')
        time.sleep(1)
        assert spot(9003)[0] == position and spot(9003)[2] == title
    finally:
        to_page('9101', 'home')
