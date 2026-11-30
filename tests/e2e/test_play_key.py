"""The remote's Play key (DESIGN.md: OK shows, Play starts) starts the focused title in full
screen, wherever it has the focus: a card of Home, a card of the library window, an episode or a
season of an info page, the buttons of an info page. A show or a season starts its next episode
(pick_next_episode). An info page closes once the video is up.

The keys go through the keymaps (Input.ButtonEvent): a remote's Play (CEC and IR remotes, Kodi's
remote.xml: PlayPause), a keyboard's play/pause media key (PlayPause) and P (Play)."""
import time

import pytest

from conftest import action, builtin, cond, info, rpc, wait_for
from test_info import open_episode_info, reset, seconds, server_position, show, stop
from test_stop_return import _focus, _open
from test_widgets import NEW_MOVIES, ON_DECK, clear_progress, reload_home

pytestmark = pytest.mark.e2e

# (button, keymap) of Input.ButtonEvent
REMOTE_PLAY = ('play', 'R1')
MEDIA_PLAY_PAUSE = ('play_pause', 'KB')
KEY_P = ('p', 'KB')
MOVIE_ID = 1  # Kdev Alpha


def press(key):
    button, keymap = key
    rpc('Input.ButtonEvent', {'button': button, 'keymap': keymap})


def _label(name):
    return info(name)[name]


def assert_plays_in_full_screen(dbid, content):
    """The title with DBID (VideoPlayer.Content CONTENT) plays, in full screen: an info page it
    started from closes once the video is up (until then it stays, as on its Play button), and
    does not come back over it."""
    wait_for('Player.HasVideo + String.IsEqual(VideoPlayer.DBID,{}) + VideoPlayer.Content({})'.format(dbid, content),
             timeout=20)
    wait_for('Window.IsActive(fullscreenvideo) + !Window.IsVisible(movieinformation)', timeout=20)
    end = time.time() + 3
    while time.time() < end:
        state = cond('Window.IsVisible(movieinformation)', 'Window.IsActive(fullscreenvideo)')
        assert not state['Window.IsVisible(movieinformation)'], 'an info page over the video'
        assert state['Window.IsActive(fullscreenvideo)'], 'the video left full screen'
        time.sleep(0.1)


def stop_returns_to(episode):
    """As from the page's Play button: after the stop the page is back, on the episode that
    played."""
    stop()
    wait_for('Window.IsActive(movieinformation)', timeout=15)
    wait_for('!String.IsEmpty(Window(Home).Property(nc.info.ready))', timeout=15)
    assert _label('Container(5100).ListItem.DBID') == str(episode['episodeid'])
    action('back')
    wait_for('!Window.IsActive(movieinformation)')


def watched(episode):
    rpc('VideoLibrary.SetEpisodeDetails', {'episodeid': episode['episodeid'], 'playcount': 1,
                                           'lastplayed': time.strftime('%Y-%m-%d %H:%M:%S')})


@pytest.fixture
def kdev_show(home):
    tvshowid, episodes = show('Kdev Show')
    reset(episodes)
    yield tvshowid, episodes
    stop()
    reset(episodes)
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(home)')


@pytest.mark.parametrize('key', [REMOTE_PLAY, MEDIA_PLAY_PAUSE, KEY_P], ids=['remote', 'media', 'p'])
def test_play_on_an_episode_of_an_info_page_starts_that_episode(kdev_show, key):
    """The owner's case: on the episode row of an episode's page another episode has the focus.
    Kodi played it but left the page over the video (its busy dialog was on top when the player
    switched to full screen)."""
    tvshowid, episodes = kdev_show
    open_episode_info(tvshowid)
    builtin('SetFocus(5100,1,absolute)')
    wait_for('Integer.IsEqual(System.CurrentControlId,5100) + String.IsEqual(Container(5100).ListItem.DBID,{})'
             .format(episodes[1]['episodeid']))
    press(key)
    assert_plays_in_full_screen(episodes[1]['episodeid'], 'episodes')
    stop_returns_to(episodes[1])


def test_play_on_the_buttons_of_an_info_page_starts_its_episode(kdev_show):
    tvshowid, episodes = kdev_show
    open_episode_info(tvshowid)
    builtin('SetFocus(9001)')
    wait_for('Integer.IsEqual(System.CurrentControlId,9001)')
    press(REMOTE_PLAY)
    assert_plays_in_full_screen(episodes[0]['episodeid'], 'episodes')
    stop_returns_to(episodes[0])


def test_play_on_a_season_of_an_info_page_starts_its_next_episode(kdev_show):
    """Kodi played the whole season from its first episode, under the page."""
    tvshowid, episodes = kdev_show
    watched(episodes[0])
    open_episode_info(tvshowid)
    builtin('SetFocus(5200)')
    wait_for('Integer.IsEqual(System.CurrentControlId,5200) + String.IsEqual(Container(5200).ListItem.DBType,season)')
    press(REMOTE_PLAY)
    assert_plays_in_full_screen(episodes[1]['episodeid'], 'episodes')
    stop_returns_to(episodes[1])


def test_play_on_a_show_of_on_deck_starts_its_next_episode(kdev_show):
    """Next up in On Deck shows the show: Kodi did nothing (a row with two contents is a
    CMultiProvider, which has no OnPlay)."""
    tvshowid, episodes = kdev_show
    clear_progress()
    watched(episodes[0])
    reload_home()
    wait_for('Integer.IsGreater(Container({}).NumItems,0)'.format(ON_DECK), timeout=15)
    builtin('SetFocus({},0,absolute)'.format(ON_DECK))
    wait_for('Control.HasFocus({}) + String.IsEqual(Container({}).ListItem.DBType,tvshow)'.format(ON_DECK, ON_DECK))
    press(REMOTE_PLAY)
    assert_plays_in_full_screen(episodes[1]['episodeid'], 'episodes')
    clear_progress()


@pytest.fixture
def movie(home):
    clear_progress()
    yield
    stop()
    rpc('VideoLibrary.SetMovieDetails', {'movieid': MOVIE_ID, 'resume': {'position': 0, 'total': 0}})
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(home)')


def test_play_on_a_movie_of_home_starts_it(movie):
    reload_home()
    builtin('SetFocus({},0,absolute)'.format(NEW_MOVIES))
    wait_for('Control.HasFocus({}) + String.IsEqual(Container({}).ListItem.DBType,movie)'.format(NEW_MOVIES, NEW_MOVIES))
    dbid = _label('Container({}).ListItem.DBID'.format(NEW_MOVIES))
    press(REMOTE_PLAY)
    assert_plays_in_full_screen(dbid, 'movies')


def test_play_on_a_movie_resumes_it(movie):
    """Play resumes like the info page's Play button: from the resume point, without asking
    (Kodi asked). jellyfin-kodi starts from the server's position, 10 s before it."""
    server_position('Kdev Alpha', 120)
    try:
        for _ in range(20):  # until jellyfin-kodi's sync leaves Kodi's resume point alone
            rpc('VideoLibrary.SetMovieDetails', {'movieid': MOVIE_ID, 'resume': {'position': 120, 'total': 600}})
            time.sleep(0.5)
            details = rpc('VideoLibrary.GetMovieDetails', {'movieid': MOVIE_ID, 'properties': ['resume']})
            if int(details['moviedetails']['resume']['position']) > 0:
                break
        _open('movies')
        _focus(MOVIE_ID)
        press(REMOTE_PLAY)
        assert_plays_in_full_screen(MOVIE_ID, 'movies')
        time.sleep(2)
        assert seconds(_label('Player.Time')) >= 105
    finally:
        stop()
        server_position('Kdev Alpha', 0)


def test_play_on_a_show_of_the_library_starts_its_next_episode(kdev_show):
    """Kodi played the whole show from its first episode."""
    tvshowid, episodes = kdev_show
    watched(episodes[0])
    _open('tvshows')
    _focus(tvshowid)
    press(REMOTE_PLAY)
    assert_plays_in_full_screen(episodes[1]['episodeid'], 'episodes')


def test_play_while_a_video_plays_pauses_it(home):
    """Over a playing video the key stays Kodi's play/pause, also on Home."""
    rpc('Player.Open', {'item': {'movieid': MOVIE_ID}})
    try:
        wait_for('Player.HasVideo + Window.IsActive(fullscreenvideo)', timeout=20)
        builtin('ActivateWindow(home)')
        wait_for('Window.IsActive(home)')
        press(REMOTE_PLAY)
        wait_for('Player.Paused', timeout=5)
        assert _label('VideoPlayer.DBID') == str(MOVIE_ID)
    finally:
        stop()
        rpc('VideoLibrary.SetMovieDetails', {'movieid': MOVIE_ID, 'resume': {'position': 0, 'total': 0}})


def test_play_on_a_search_result_starts_it(movie):
    beta = rpc('VideoLibrary.GetMovies', {'filter': {'field': 'title', 'operator': 'is', 'value': 'Kdev Beta'}})['movies'][0]
    builtin('SetFocus(9104)')
    wait_for('Control.HasFocus(9104)')
    builtin('NotifyAll(nightcity,search:Kdev Beta)')
    wait_for('Integer.IsGreater(Container(9701).NumItems,0)', timeout=15)
    builtin('SetFocus(9701,0,absolute)')
    wait_for('Control.HasFocus(9701) + String.IsEqual(Container(9701).ListItem.DBID,{})'.format(beta['movieid']))
    try:
        press(REMOTE_PLAY)
        assert_plays_in_full_screen(beta['movieid'], 'movies')
    finally:
        stop()
        rpc('VideoLibrary.SetMovieDetails', {'movieid': beta['movieid'], 'playcount': 0, 'resume': {'position': 0, 'total': 0}})
        builtin('NotifyAll(nightcity,search_clear:home)')


@pytest.fixture
def custom_shows_row(kdev_show):
    """Slot 4 of Home shows a library folder of the user's choice, All shows."""
    names = ('', '.path', '.label')
    builtin('Skin.SetString(nc.home.slot4,custom)')
    builtin('Skin.SetString(nc.home.slot4.path,videodb://tvshows/titles/)')
    builtin('Skin.SetString(nc.home.slot4.label,All shows)')
    builtin('ActivateWindow(SkinSettings)')  # Home picks its slots' rows when it loads
    wait_for('Window.IsActive(skinsettings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    try:
        yield kdev_show
    finally:
        for name in names:
            builtin('Skin.Reset(nc.home.slot4{})'.format(name))


def test_play_on_a_show_of_a_custom_folder_starts_its_next_episode(custom_shows_row):
    tvshowid, episodes = custom_shows_row
    watched(episodes[0])
    wait_for('Integer.IsGreater(Container(9204).NumItems,0)', timeout=10)
    count = int(_label('Container(9204).NumItems'))
    ids = [_label('Container(9204).ListItemAbsolute({}).DBID'.format(i)) for i in range(count)]
    builtin('SetFocus(9204,{},absolute)'.format(ids.index(str(tvshowid))))
    wait_for('Control.HasFocus(9204) + String.IsEqual(Container(9204).ListItem.DBID,{})'.format(tvshowid))
    press(REMOTE_PLAY)
    assert_plays_in_full_screen(episodes[1]['episodeid'], 'episodes')


# --- after the stop: back where Play was pressed ------------------------------------------------

def focus_card(row, position):
    wait_for('Integer.IsGreater(Container({}).NumItems,{})'.format(row, position), timeout=15)
    builtin('SetFocus({},{},absolute)'.format(row, position))
    wait_for('Control.HasFocus({}) + Integer.IsEqual(Container({}).CurrentItem,{})'.format(row, row, position + 1))
    return _label('Container({}).ListItem.DBID'.format(row)), _label('Container({}).ListItem.DBType'.format(row))


def assert_back_on(page, row, position, dbid):
    """After the stop Home is in front again, on PAGE, the focus on the card it was on."""
    wait_for('Window.IsActive(home) + !Player.HasMedia + !System.HasActiveModalDialog', timeout=15)
    wait_for('String.IsEqual(Window(Home).Property(nc.page),{})'.format(page))
    wait_for('Control.HasFocus({}) + Integer.IsEqual(Container({}).CurrentItem,{})'.format(row, row, position + 1),
             timeout=10)
    assert _label('Container({}).ListItem.DBID'.format(row)) == dbid
    time.sleep(2)  # and it stays there: no info page or other focus comes after
    state = cond('Window.IsVisible(movieinformation)', 'Control.HasFocus({})'.format(row))
    assert not state['Window.IsVisible(movieinformation)']
    assert state['Control.HasFocus({})'.format(row)]


def play_and_stop(dbid, dbtype):
    press(REMOTE_PLAY)
    content = 'movies' if dbtype == 'movie' else 'episodes'
    if dbtype == 'movie':
        assert_plays_in_full_screen(dbid, content)
    else:
        wait_for('Player.HasVideo + Window.IsActive(fullscreenvideo)', timeout=20)
    time.sleep(2)
    stop()


def test_stop_returns_to_the_card_of_a_movies_row(movie):
    builtin('SetFocus(9102)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),movies)')
    position = 1
    dbid, dbtype = focus_card(9401, position)
    try:
        play_and_stop(dbid, dbtype)
        assert_back_on('movies', 9401, position, dbid)
    finally:
        rpc('VideoLibrary.SetMovieDetails', {'movieid': int(dbid), 'playcount': 0, 'resume': {'position': 0, 'total': 0}})


def test_stop_returns_to_the_search_result(movie):
    builtin('SetFocus(9104)')
    wait_for('Control.HasFocus(9104)')
    builtin('NotifyAll(nightcity,search:Kdev)')
    position = 1
    dbid, dbtype = focus_card(9701, position)
    try:
        play_and_stop(dbid, dbtype)
        assert_back_on('search', 9701, position, dbid)
    finally:
        if dbtype == 'movie':
            rpc('VideoLibrary.SetMovieDetails', {'movieid': int(dbid), 'playcount': 0, 'resume': {'position': 0, 'total': 0}})
        builtin('NotifyAll(nightcity,search_clear:home)')


def test_stop_returns_to_the_card_of_a_custom_row(custom_shows_row):
    tvshowid, episodes = custom_shows_row
    builtin('SetFocus(9101)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),home)')
    count = int(_label('Container(9204).NumItems') or 0) or 1
    position = min(1, count - 1)
    dbid, dbtype = focus_card(9204, position)
    play_and_stop(dbid, dbtype)
    assert_back_on('home', 9204, position, dbid)


def test_stop_returns_to_the_card_of_the_library_window(kdev_show):
    """A show in All shows: its next episode plays, after the stop the grid is there on the show,
    with no info page."""
    tvshowid, episodes = kdev_show
    _open('tvshows')
    position = _focus(tvshowid)
    press(REMOTE_PLAY)
    assert_plays_in_full_screen(episodes[0]['episodeid'], 'episodes')
    time.sleep(2)
    stop()
    wait_for('Window.IsActive(1110) + !Player.HasMedia + !System.HasActiveModalDialog', timeout=15)
    wait_for('Control.HasFocus(5000) + Integer.IsEqual(Container(5000).CurrentItem,{})'.format(position + 1), timeout=10)
    time.sleep(2)
    assert not cond('Window.IsVisible(movieinformation)')['Window.IsVisible(movieinformation)']
    assert _label('Container(5000).ListItem.DBID') == str(tvshowid)
