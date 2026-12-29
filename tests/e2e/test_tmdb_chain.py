"""Endless TMDb navigation through TMDb Helper's window manager, end to end.

Needs plugin.video.themoviedb.helper, internet access for TMDb, and a library movie TMDb knows
(The Matrix, 1999, with its IMDb number). Without them the tests are skipped.
"""
import re
import time
import urllib.parse

import pytest

from conftest import _data, action, builtin, cond, info, kodi_log, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

RUNNING = '!String.IsEmpty(Window(Home).Property(TMDbHelper.Instance))'
IDLE = 'String.IsEmpty(Window(Home).Property(TMDbHelper.Instance))'
# Jellyfin for Kodi's mark of a finished sync (library.py save_last_sync), by its words: its line moves
SYNC_MARK = re.compile(r'jellyfin_kodi/library\.py:\d+ --\[ sync/')


def _true(condition):
    return cond(condition)[condition]


def _page(position):
    """The page at POSITION of the chain is open and the manager has seen it. Position alone is
    set before the page before closes: a key sent then hit the closing page or the busy dialog
    between the two and did nothing (a Back with no effect, the chain's Position never moving).
    So wait for the page whose path the manager put at that position."""
    wait_for('String.IsEqual(Window(Home).Property(TMDbHelper.Position),{})'.format(position), timeout=15)
    key = 'Window(Home).Property(TMDbHelper.Path.{})'.format(position)
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(info(key)[key]).query)
    conditions = ['Window.IsActive(movieinformation)']
    if query.get('dbid'):
        conditions.append('String.IsEqual(ListItem.DBID,{})'.format(query['dbid'][0]))
    elif query.get('tmdb_id'):
        conditions.append('String.IsEqual(ListItem.Property(tmdb_id),{})'.format(query['tmdb_id'][0]))
    if query.get('tmdb_type'):
        conditions.append('String.IsEqual(ListItem.Property(tmdb_type),{})'.format(query['tmdb_type'][0]))
    wait_for(' + '.join(conditions), timeout=20)
    time.sleep(1.5)  # the page settles: its scripts park the focus on reopening (info_back)


def _click_opens(cid, position, key='select'):
    """OK (or KEY) on the focused item of list CID opens the chain's page POSITION. The list may just
    be loading again: a library scan makes Kodi reload every list with video items, and the
    Jellyfin add-on starts one when playback changes its user data (about 2 s after, see
    docs/e2e-speed-notes.md). The skin ignores a click on a loading list (ChainClick): then
    once more, as a user would."""
    action(key, delay=0)
    try:
        wait_for('String.IsEqual(Window(Home).Property(TMDbHelper.Position),{})'.format(position), timeout=5)
    except AssertionError:
        wait_for('!Container({}).IsUpdating'.format(cid), timeout=30)
        action(key, delay=0)


PYTHON_RUN = re.compile(r'CPythonInvoker\((\d+), ([^)]*)\): start processing|onExecutionDone\((\d+), ')


def _log():
    return _data() / 'kodi' / 'temp' / 'kodi.log'


def _log_since(offset):
    with open(_log(), 'rb') as f:
        f.seek(offset)
        return f.read().decode(errors='replace')


def _python_running():
    """Ids of TMDb Helper's list plugins that started in Kodi's log and have not ended yet. The
    skin's commands run in its service, which never ends, like other services."""
    text = _log_since(max(0, _log().stat().st_size - 4000000))
    running = set()
    for m in PYTHON_RUN.finditer(text):
        if m.group(1) and 'themoviedb.helper/resources/plugin.py' in m.group(2):
            running.add(m.group(1))
        elif m.group(3):
            running.discard(m.group(3))
    return running


def _settle(timeout=20):
    """Wait until no Python starts behind the test's back: after a chain the OSD holds its cast
    row's plugin until a second after the manager ended (nc_osd_chain), and TMDb Helper's list
    plugins may still run. A test that starts the next info page at that moment has two
    interpreters start at once, which crashes Kodi."""
    wait_for(IDLE, timeout=timeout)
    wait_for('String.IsEmpty(Window(Home).Property(nc.osd.chain))', timeout=5)
    _quiet(timeout)


def _quiet(timeout=20):
    end = time.time() + timeout
    quiet = 0
    while quiet < 2:  # twice in a row: a timer's script shows up in the log a moment late
        if time.time() > end:
            raise AssertionError('Python still running: {}'.format(sorted(_python_running())))
        time.sleep(0.4)
        quiet = quiet + 1 if not _python_running() else 0


def _list_in(cid, timeout=30):
    """A TMDb list of the page holds its items and nothing loads. The info page keeps its lists
    between pages: a list that loads again still holds the items of before (NumItems) while it
    reads IsUpdating, and a click on it then does nothing (ChainClick waits for
    !IsUpdating). Its plugin may start a moment after the page opened, so no plugin may run."""
    wait_for('Integer.IsGreater(Container({}).NumItems,0)'.format(cid), timeout=timeout)
    _quiet(timeout)
    wait_for('!Container({}).IsUpdating + Integer.IsGreater(Container({}).NumItems,0)'.format(cid, cid))


def _back_in(cid):
    """A page reopened on the way back in a chain is back in the list CID it was left from. The
    list being in is not enough: then nc_info_enter moves the focus into it, and a moment later
    the service puts it on the item left (info_back in scripts/nightcity.py); a SetFocus sent
    before that ends is taken back to the list. nc.info.back is set until info_back is done."""
    _list_in(cid)
    wait_for('Control.HasFocus({}) + String.IsEmpty(Window(Home).Property(nc.info.back))'.format(cid))


def _up_past_the_text():
    """Up from the button row of a person page, out of the page."""
    action('up', delay=1)


def _leave_chain():
    if _true(RUNNING):
        builtin('SetProperty(TMDbHelper.Command,exit,home)')
        wait_for(IDLE, timeout=20)


@pytest.fixture
def matrix(home):
    addons = rpc('Addons.GetAddons', {'type': 'xbmc.python.pluginsource', 'enabled': True})['addons']
    if 'plugin.video.themoviedb.helper' not in [a['addonid'] for a in addons]:
        pytest.skip('TMDb Helper not installed')
    movies = rpc('VideoLibrary.GetMovies', {'filter': {'field': 'title', 'operator': 'is', 'value': 'The Matrix'}})
    if not movies.get('movies'):
        pytest.skip('The Matrix not in the library')
    _settle()  # Home's onload started its script
    yield movies['movies'][0]['movieid']
    _leave_chain()
    if rpc('Player.GetActivePlayers'):
        offset = _log().stat().st_size
        rpc('Player.Stop', {'playerid': 1})
        # Jellyfin for Kodi takes the played movie's new state a moment later (its sync mark); a
        # library update after it reloads every list, and a click of the next test in it does
        # nothing. The echo of our own playback brings no update: then the mark is the end
        end = time.time() + 20
        synced = None
        while time.time() < end:
            text = _log_since(offset)
            sync = SYNC_MARK.search(text)
            if sync and 'CRecentlyAddedJob::UpdateVideos' in text[sync.end():]:
                break
            if sync and synced is None:
                synced = time.time()
            if synced is not None and time.time() - synced > 1.5:  # the update follows at once
                break
            time.sleep(0.2)
    # the OSD's script runs as long as the OSD is open, the info script as long as its page: a
    # test that ends with them open would wait for nothing
    builtin('Dialog.Close(all,true)')
    _settle()


def test_info_cast_opens_person_then_movie_and_back(matrix):
    builtin('NotifyAll(nightcity,info:movie:{})'.format(matrix))
    wait_for('Window.IsActive(movieinformation)', timeout=20)
    _list_in('5500')
    builtin('SetFocus(5500)')
    person = info('Container(5500).ListItem.Label')['Container(5500).ListItem.Label']
    action('select')
    _page(2)  # the library page is the chain's origin
    wait_for('String.IsEqual(ListItem.Label,{})'.format(person))  # the page fills a moment after it opened
    _list_in('5510')
    screenshot('tmdb-person')
    builtin('SetFocus(5510)')
    title = info('Container(5510).ListItem.Label')['Container(5510).ListItem.Label']
    _click_opens(5510, 3)
    _page(3)
    assert info('ListItem.Property(tmdb_type)')['ListItem.Property(tmdb_type)'] == 'movie'
    assert info('ListItem.Label')['ListItem.Label'] in title  # unreleased titles come coloured
    action('back')
    _page(2)
    action('back')
    _page(1)
    assert info('ListItem.DBID')['ListItem.DBID'] == str(matrix)


def _open_cast_row():
    action('osd', delay=1.5)
    assert _true('Window.IsActive(videoosd)')
    action('down')  # straight to cast & crew
    wait_for('Window.IsActive(1141)')
    wait_for('Integer.IsGreater(Container(6501).NumItems,0)', timeout=15)


def _play(movieid):
    rpc('Player.Open', {'item': {'movieid': movieid}, 'options': {'resume': False}})
    wait_for('Player.HasVideo', timeout=20)
    wait_for('Window.IsActive(fullscreenvideo)')


def test_osd_cast_row_to_person_and_up_returns_to_the_row(matrix):
    """No way-back button on the person page over the video: Up from its row leaves it, back on
    the cast row on that person, the video still playing."""
    _play(matrix)
    _open_cast_row()
    # the biography follows the focus once it rested
    wait_for('String.IsEqual(Container(6599).ListItem.Property(tmdb_id),Container(6501).ListItem.Property(tmdb_id))', timeout=20)
    screenshot('tmdb-osd-cast')
    person = info('Container(6501).ListItem.Label')['Container(6501).ListItem.Label']
    action('select')
    _page(1)
    assert info('ListItem.Label')['ListItem.Label'] == person
    assert not _true('Window.IsActive(videoosd)')
    assert _true('Player.Playing')  # playback keeps running behind the chain
    wait_for('ControlGroup(9000).HasFocus()', timeout=10)
    assert not _true('Control.IsVisible(9004) + Control.IsVisible(9063)')
    time.sleep(1.5)  # TMDb Helper polls for the page every half second
    screenshot('tmdb-osd-person')
    action('up')
    wait_for(IDLE, timeout=20)
    wait_for('Window.IsActive(1141) + Control.HasFocus(6501)', timeout=10)
    assert info('Container(6501).ListItem.Label')['Container(6501).ListItem.Label'] == person
    assert _true('Player.Playing')


def test_the_crew_over_the_video_starts_with_writing_and_directing(matrix):
    """In the skin's own order, like on the info page (scripts/listorder.py)."""
    _play(matrix)
    _open_cast_row()
    builtin('SetFocus(6522)')  # crew: applies on focus
    wait_for('String.IsEqual(Container(6501).ListItem(0).Property(param.info),crew) + !Container(6501).IsUpdating + '
             'Integer.IsGreater(Container(6501).NumItems,20)', timeout=20)
    names = ['Container(6501).ListItemAbsolute({}).Property(role)'.format(i) for i in range(4)]
    roles = info(*names)
    assert any('Writer' in roles[n] or 'Director' in roles[n] for n in names[:2]), roles
    assert all(any(job in roles[n] for job in ('Writer', 'Screenplay', 'Story', 'Director', 'Producer', 'Characters'))
               for n in names), roles
    screenshot('tmdb-osd-crew')


def _twelfth(control):
    """The focus on the twelfth person of a list, the way a press moves it."""
    wait_for('Integer.IsGreater(Container({0}).NumItems,12) + !Container({0}).IsUpdating'.format(control), timeout=20)
    time.sleep(0.5)
    builtin('SetFocus({},11,absolute)'.format(control))
    wait_for('Integer.IsEqual(Container({}).CurrentItem,12)'.format(control))


def _first(control, tab):
    wait_for('String.IsEqual(Container({0}).ListItem(0).Property(param.info),{1}) + !Container({0}).IsUpdating + '
             'Integer.IsEqual(Container({0}).CurrentItem,1)'.format(control, tab), timeout=20)
    time.sleep(1)  # and it stays there
    assert _true('Integer.IsEqual(Container({}).CurrentItem,1)'.format(control))


@pytest.fixture
def second(matrix):
    """Kdev Alpha as a film TMDb Helper finds: The Matrix's first person is further back in it."""
    alpha = next(m for m in rpc('VideoLibrary.GetMovies')['movies'] if m['label'] == 'Kdev Alpha')['movieid']
    rpc('VideoLibrary.SetMovieDetails', {'movieid': alpha, 'title': 'Much Ado About Nothing', 'year': 1993})
    yield alpha
    rpc('VideoLibrary.SetMovieDetails', {'movieid': alpha, 'title': 'Kdev Alpha', 'year': 2001})


def test_the_cast_over_the_video_starts_with_the_first_person(matrix, second):
    """Kodi keeps the place of a list for the next title. The same video keeps it: controls and
    back; a tab starts anew."""
    _play(matrix)
    _open_cast_row()
    _twelfth(6501)
    action('back')
    wait_for('!Window.IsActive(1141) + Window.IsActive(videoosd)')
    time.sleep(1)
    action('down')
    wait_for('Window.IsActive(1141)')
    time.sleep(2)
    assert _true('Integer.IsEqual(Container(6501).CurrentItem,12)')
    builtin('SetFocus(6522)')
    _first(6501, 'crew')
    assert _true('Control.HasFocus(6522)')  # the tab keeps the focus
    builtin('SetFocus(6521)')
    _first(6501, 'cast')
    builtin('SetFocus(6501)')
    _twelfth(6501)
    rpc('Player.Stop', {'playerid': 1})
    wait_for('!Player.HasMedia', timeout=20)
    _play(second)
    _open_cast_row()
    wait_for('!String.IsEqual(Container(6501).ListItem(0).Property(param.tmdb_id),603)', timeout=20)  # not The Matrix's
    _first(6501, 'cast')
    assert 'Keanu Reeves' != info('Container(6501).ListItem.Label')['Container(6501).ListItem.Label']


def test_the_cast_of_the_next_info_page_starts_with_the_first_person(matrix, second):
    for movie in (matrix, second):
        builtin('NotifyAll(nightcity,info:movie:{})'.format(movie))
        wait_for('Window.IsActive(movieinformation)', timeout=20)
        if movie == second:
            wait_for('String.IsEqual(Container(5500).ListItem(0).Property(param.query),Much Ado About Nothing)', timeout=20)
        _first(5500, 'cast')
        keanu = info('Container(5500).ListItem.Label')['Container(5500).ListItem.Label'] == 'Keanu Reeves'
        assert keanu == (movie == matrix)
        assert _true('ControlGroup(9000).HasFocus()')  # the buttons keep the focus
        _twelfth(5500)
        action('back')
        wait_for('!Window.IsActive(movieinformation)', timeout=20)


def test_osd_chain_keeps_the_video_playing_smoothly(matrix):
    """A person page opened from the OSD cast row replaces the player screen. Without a
    videowindow under it Kodi rendered no frame, and every 10 s the audio stalled and the
    player resynced: a black flash and a gap in the sound while the page stayed open."""
    _play(matrix)
    _open_cast_row()
    wait_for('String.IsEqual(Container(6599).ListItem.Property(tmdb_id),Container(6501).ListItem.Property(tmdb_id))', timeout=20)
    action('select')
    _page(1)
    offset = _log().stat().st_size
    time.sleep(15)
    assert _true('Player.Playing')
    text = _log_since(offset)
    assert 'audio stream stalled' not in text
    assert 'OutputPicture - timeout waiting for buffer' not in text


def test_osd_cast_row_click_while_the_biography_loads(matrix):
    """OK in the second the focused person's biography loads used to do nothing: it waits for
    the biography and then opens the person."""
    _play(matrix)
    _open_cast_row()
    wait_for('String.IsEqual(Container(6599).ListItem.Property(tmdb_id),Container(6501).ListItem.Property(tmdb_id))', timeout=20)
    action('right', delay=0)
    person = info('Container(6501).ListItem.Label')['Container(6501).ListItem.Label']
    wait_for('Container(6599).IsUpdating', timeout=10)
    action('select', delay=0)
    _page(1)
    assert info('ListItem.Label')['ListItem.Label'] == person
    assert not _true('Window.IsActive(1141)')


def test_osd_cast_row_down_opens_the_person(matrix):
    """Nothing lies below the cast row: Down on a person opens their page as OK does, the video
    still playing."""
    _play(matrix)
    _open_cast_row()
    wait_for('String.IsEqual(Container(6599).ListItem.Property(tmdb_id),Container(6501).ListItem.Property(tmdb_id))', timeout=20)
    time.sleep(0.5)  # the hint fades in
    screenshot('tmdb-osd-cast-down')
    person = info('Container(6501).ListItem.Label')['Container(6501).ListItem.Label']
    action('down')
    _page(1)
    assert info('ListItem.Label')['ListItem.Label'] == person
    assert info('ListItem.Property(tmdb_type)')['ListItem.Property(tmdb_type)'] == 'person'
    assert not _true('Window.IsActive(videoosd) | Window.IsActive(1141)')
    assert _true('Player.Playing')


def test_movie_cast_down_opens_the_person(matrix):
    """The cast is a movie page's bottom row too: Down on a person opens their page as OK does,
    and the footer names the person."""
    builtin('NotifyAll(nightcity,info:movie:{})'.format(matrix))
    wait_for('Window.IsActive(movieinformation)', timeout=20)
    _list_in('5500')
    builtin('SetFocus(5500)')
    wait_for('Control.HasFocus(5500)')
    time.sleep(0.5)  # the hint fades in
    assert _true('Control.IsVisible(9057)')
    screenshot('tmdb-movie-cast-down')
    person = info('Container(5500).ListItem.Label')['Container(5500).ListItem.Label']
    _click_opens(5500, 2, key='down')
    _page(2)
    assert info('ListItem.Property(tmdb_type)')['ListItem.Property(tmdb_type)'] == 'person'
    assert info('ListItem.Label')['ListItem.Label'] == person


def _info_and_person(matrix, crew_index=None):
    """The Matrix's info page, then the page of a person in its cast (or crew_index in its crew)."""
    builtin('NotifyAll(nightcity,info:movie:{})'.format(matrix))
    wait_for('Window.IsActive(movieinformation)', timeout=20)
    # the list may still hold the items of the page or tab before (TmdbFresh5500), and reloads
    # only a moment after the tab switched: wait for items of the right request, a click while
    # the list loads does nothing
    loaded = ('String.IsEqual(Container(5500).ListItem(0).Property(param.info),{}) + '
              '!Container(5500).IsUpdating + Integer.IsGreater(Container(5500).NumItems,0)')
    wait_for(loaded.format('cast'), timeout=15)
    if crew_index is not None:
        builtin('SetFocus(5522)')
        action('select')
        wait_for('String.IsEqual(Window(Home).Property(nc.info.tab),crew) + ' + loaded.format('crew'), timeout=15)
    builtin('SetFocus(5500,{},absolute)'.format(crew_index or 0))
    action('select')
    _page(2)
    wait_for('!Container(5510).IsUpdating', timeout=15)


def test_credits_tab_applies_on_focus(matrix):
    """DESIGN.md: focus applies. Right from cast to crew shows the crew without OK, Left the
    cast again; a choice made while the list loads follows once it is in."""
    builtin('NotifyAll(nightcity,info:movie:{})'.format(matrix))
    wait_for('Window.IsActive(movieinformation)', timeout=20)
    loaded = ('String.IsEqual(Container(5500).ListItem(0).Property(param.info),{}) + '
              '!Container(5500).IsUpdating + Integer.IsGreater(Container(5500).NumItems,0)')
    wait_for(loaded.format('cast'), timeout=15)
    builtin('SetFocus(5521)')
    wait_for('Control.HasFocus(5521)')
    action('right')
    wait_for('String.IsEqual(Window(Home).Property(nc.info.tab),crew) + ' + loaded.format('crew'), timeout=15)
    screenshot('tmdb-crew-on-focus')
    # the skin's list order (scripts/listorder.py): the writers and directors first, their jobs
    # under the card (Label2, which the order sets from the role)
    first = info('Container(5500).ListItemAbsolute(0).Label', 'Container(5500).ListItemAbsolute(1).Label',
                 'Container(5500).ListItemAbsolute(0).Label2')
    assert {first['Container(5500).ListItemAbsolute(0).Label'],
            first['Container(5500).ListItemAbsolute(1).Label']} == {'Lana Wachowski', 'Lilly Wachowski'}
    assert 'Director' in first['Container(5500).ListItemAbsolute(0).Label2']
    action('left')
    wait_for('String.IsEqual(Window(Home).Property(nc.info.tab),cast) + ' + loaded.format('cast'), timeout=15)
    assert _true('Control.HasFocus(5521)')


def test_person_tabs_apply_on_focus_after_back_from_a_title(matrix):
    """Back from a title page every tab of the person page still applies on focus: none waits
    for a list of the page before (TmdbBusy) and needs OK."""
    _info_and_person(matrix)
    _list_in(5510)
    builtin('SetFocus(5510,0,absolute)')
    _click_opens(5510, 3)
    _page(3)
    action('back')
    wait_for('Window.IsActive(movieinformation) + String.IsEqual(ListItem.Property(tmdb_type),person)', timeout=15)
    _back_in(5510)
    builtin('SetFocus(5523)')
    wait_for('Control.HasFocus(5523)')
    action('right')
    wait_for('String.IsEqual(Window(Home).Property(nc.info.tab),tv) + '
             'String.IsEqual(Container(5510).ListItem(0).Property(param.info),stars_in_tvshows)', timeout=30)


def test_person_without_films_still_reaches_the_tabs(matrix):
    """A crew member with no films (The Matrix's colour timer): Down from the buttons used to do
    nothing, the tabs with the crew jobs were out of reach."""
    _info_and_person(matrix, crew_index=43)
    assert info('Container(5510).NumItems')['Container(5510).NumItems'] in ('', '0')  # '': not filled at all
    action('down', delay=1)
    assert _true('ControlGroup(5520).HasFocus()')
    screenshot('tmdb-person-without-films')
    builtin('SetFocus(5525)')
    action('select', delay=0.5)
    assert _true('Control.HasFocus(5525)')  # the list is empty yet: the focus stays on the tab
    # once the jobs are in, the focus goes down to them by itself (nc_info_enter)
    wait_for('Integer.IsGreater(Container(5510).NumItems,0) + !Container(5510).IsUpdating', timeout=15)
    wait_for('Control.HasFocus(5510)', timeout=2)


def _back_as_the_film_page_appears(matrix, key):
    """From a person's page open their first film and press KEY the moment its page is active,
    before TMDb Helper's manager (it polls every 0.5 s) can have seen it. The chain goes one
    page back, five times in a row: it used to hang 30 s on an empty backdrop and then end."""
    _info_and_person(matrix)
    for _ in range(5):
        _list_in(5510)
        builtin('SetFocus(5510,0,absolute)')
        wait_for('Control.HasFocus(5510)')
        action('select', delay=0)
        wait_for('Window.IsActive(movieinformation) + String.IsEqual(ListItem.Property(tmdb_type),movie)', timeout=20)
        key()
        wait_for('String.IsEqual(Window(Home).Property(TMDbHelper.Position),2) + Window.IsActive(movieinformation)'
                 ' + String.IsEqual(ListItem.Property(tmdb_type),person)', timeout=5)
        assert _true(RUNNING)
        time.sleep(1.5)


def test_back_right_after_a_page_opens_goes_one_page_back(matrix):
    _back_as_the_film_page_appears(matrix, lambda: action('back', delay=0))


def test_escape_right_after_a_page_opens_goes_one_page_back(matrix):
    """Esc on a keyboard, and Back on many remotes, is PreviousMenu, not Back."""
    _back_as_the_film_page_appears(matrix, lambda: rpc('Input.ButtonEvent', {'button': 'escape', 'keymap': 'KB'}))


def test_home_key_in_a_chain_ends_it_on_home(matrix):
    """The key asks the manager to exit, then goes Home a second after it ended (nc_home_key):
    closing the info page under the manager looked like Back to it, and it brought the page
    before back over Home. Home's script then starts alone, two interpreters at once crashed
    Kodi."""
    _info_and_person(matrix)
    builtin('ActivateWindow(1160)')
    wait_for(IDLE, timeout=20)
    wait_for('String.IsEmpty(Window(Home).Property(nc.home.key))', timeout=5)
    wait_for('Window.IsActive(home) + !System.HasActiveModalDialog + String.IsEqual(Window(Home).Property(nc.page),home)', timeout=10)
    time.sleep(2)  # the manager must not bring a page back
    assert _true('Window.IsActive(home) + !Window.IsActive(movieinformation)')
    assert rpc('JSONRPC.Ping') == 'pong'  # Kodi survived both interpreters


def test_quick_menu_link_in_a_chain_ends_it_first(matrix):
    """A link of the quick menu goes through the Home key window (nc.go): the chain ends first,
    then the link's window opens and no info page comes back over it."""
    _info_and_person(matrix)
    builtin('SetProperty(nc.go,files,home)')
    builtin('ActivateWindow(1160)')
    wait_for(IDLE, timeout=20)
    wait_for('Window.IsActive(filemanager) + !System.HasActiveModalDialog', timeout=10)
    time.sleep(2)  # the manager must not bring a page back
    assert _true('Window.IsActive(filemanager) + !Window.IsActive(movieinformation)')
    assert not info('Window(Home).Property(nc.go)')['Window(Home).Property(nc.go)']
    action('back', delay=1)


def _plugin_starts():
    """Times (s) of the TMDb Helper plugin starts in this Kodi run, with their query."""
    import re
    starts = []
    for line in kodi_log('running add-on script TMDb Helper').splitlines():
        m = re.match(r"\S+ (\d+):(\d+):([\d.]+) .*TMDb Helper\('[^']*', '[^']*', '\?(info=\w+)", line)
        if m:
            starts.append((int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), m.group(4)))
    return starts


def test_click_right_after_leaving_a_chain_opens_the_next(matrix):
    """The claim against a second manager start outlived a short chain by seconds: a person
    clicked right after a chain was closed did not open."""
    _info_and_person(matrix)  # loads the cast and the person into TMDb Helper's cache
    builtin('SetProperty(TMDbHelper.Command,exit,home)')
    _settle()  # Home's held script
    wait_for('String.IsEmpty(Window(Home).Property(nc.chain.claim))', timeout=10)
    builtin('NotifyAll(nightcity,info:movie:{})'.format(matrix))
    wait_for('Window.IsActive(movieinformation) + Integer.IsGreater(Container(5500).NumItems,0) + !Container(5500).IsUpdating', timeout=20)
    builtin('SetFocus(5500,0,absolute)')
    action('select')
    wait_for(RUNNING, timeout=10)  # a short chain: page, then close all
    _page(2)
    builtin('SetProperty(TMDbHelper.Command,exit,home)')
    _settle()
    started = time.time()
    builtin('NotifyAll(nightcity,info:movie:{})'.format(matrix))
    wait_for('Window.IsActive(movieinformation) + Integer.IsGreater(Container(5500).NumItems,0) + !Container(5500).IsUpdating', timeout=20)
    assert time.time() - started < 5, 'too slow to show it'
    builtin('SetFocus(5500,1,absolute)')
    action('select')
    _page(2)


def test_up_steps_back_through_the_chain(matrix):
    """No way-back button on a chain page with other buttons: Up from the row goes one page back
    past the chain's first page, from the first one back to where the chain started (the movies
    page)."""
    builtin('SetFocus(9102)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),movies)')
    _info_and_person(matrix)
    wait_for('Integer.IsGreater(Container(5510).NumItems,0)', timeout=15)
    person = info('ListItem.Label')['ListItem.Label']
    builtin('SetFocus(5510,0,absolute)')
    _click_opens(5510, 3)
    _page(3)
    wait_for('ControlGroup(9000).HasFocus()', timeout=10)
    assert not _true('Control.IsVisible(9004)')
    time.sleep(1.5)  # TMDb Helper polls for the page every half second
    action('up', delay=1)
    _page(2)
    assert info('ListItem.Label')['ListItem.Label'] == person
    # back on the title that opened the next page (DESIGN.md): up to the row first
    time.sleep(1.5)
    builtin('SetFocus(9000)')
    wait_for('ControlGroup(9000).HasFocus()', timeout=10)
    action('up', delay=1)
    _page(1)
    time.sleep(1.5)
    builtin('SetFocus(9000)')
    wait_for('ControlGroup(9000).HasFocus()', timeout=10)
    action('up')
    wait_for(IDLE, timeout=20)
    wait_for('Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),movies)', timeout=10)


def test_walking_back_out_of_an_osd_chain_never_seeks(matrix):
    """Up walks back page by page; the last one ends the chain. It used to end on the bare video,
    where one Up too many jumped a chapter (or 10 minutes) ahead. The chain ends on the cast row
    it was entered from, so extra keys only move between the player's levels."""
    from test_level_hints import key
    _play(matrix)
    time.sleep(2)
    _open_cast_row()
    wait_for('String.IsEqual(Container(6599).ListItem.Property(tmdb_id),Container(6501).ListItem.Property(tmdb_id))', timeout=20)
    key('select')
    _page(1)
    before = rpc('Player.GetProperties', {'playerid': 1, 'properties': ['time']})['time']
    started = time.time()
    # the biography is a stop above the buttons (test_plot_text.py): one Up more than before
    for _ in range(4):
        key('up')
        time.sleep(0.6)
    wait_for(IDLE, timeout=20)
    # the chain ends on the cast row; an Up left over closes it onto the bar, where Up closes the
    # OSD (the player keys, on by default), and over the bare video Up does nothing
    wait_for('Window.IsActive(videoosd) | Window.IsActive(fullscreenvideo)', timeout=5)
    time.sleep(1)
    after = rpc('Player.GetProperties', {'playerid': 1, 'properties': ['time']})['time']
    seconds = lambda t: t['hours'] * 3600 + t['minutes'] * 60 + t['seconds']
    assert seconds(after) - seconds(before) <= time.time() - started + 2, (before, after)


def _menu_entries():
    labels = []
    for cid in range(1001, 1041):
        key = 'Control.IsVisible({})'.format(cid)
        if not _true(key):
            break
        labels.append(info('Control.GetLabel({})'.format(cid))['Control.GetLabel({})'.format(cid)])
    return labels


def test_more_on_a_title_without_library_copy_opens_its_menu(matrix):
    """… on a TMDb title the library lacks: the title's context menu as TMDb Helper lists it,
    loaded on OK only, and the focus back on … once it closes."""
    _info_and_person(matrix)
    wait_for('Integer.IsGreater(Container(5510).NumItems,3)', timeout=15)
    before = max([t for t, _ in _plugin_starts()] or [0])
    builtin('SetFocus(5510,3,absolute)')
    _click_opens(5510, 3)
    _page(3)
    wait_for('!String.IsEmpty(ListItem.Property(tmdb_id)) + String.IsEmpty(ListItem.DBID)')
    wait_for('!Container(5500).IsUpdating + !Container(5901).IsUpdating + Control.IsVisible(9005)', timeout=15)
    time.sleep(2)
    assert not _true('Control.IsVisible(9006)')
    details = lambda: [name for t, name in _plugin_starts() if t > before].count('info=details')
    assert details() == 0  # … loads nothing before OK
    builtin('SetFocus(9005)')
    wait_for('Control.HasFocus(9005)')
    action('select')
    wait_for('Window.IsVisible(contextmenu)', timeout=20)
    labels = _menu_entries()
    assert details() == 1
    assert 'Browse lists' in labels, labels
    screenshot('more-tmdb-menu')
    action('back')
    wait_for('!Window.IsVisible(contextmenu)')
    wait_for('Control.HasFocus(9005)', timeout=3)
    # a second OK opens it at once, from the loaded list
    action('select')
    wait_for('Window.IsVisible(contextmenu)', timeout=3)
    action('back')
    wait_for('Control.HasFocus(9005)', timeout=3)


def test_back_in_the_chain_returns_to_the_person_left(matrix):
    """Back reopens the page before as a new page; it goes back to the item it was left from."""
    builtin('NotifyAll(nightcity,info:movie:{})'.format(matrix))
    wait_for('Window.IsActive(movieinformation)', timeout=20)
    wait_for('Integer.IsGreater(Container(5500).NumItems,3) + !Container(5500).IsUpdating', timeout=15)
    builtin('SetFocus(5500,2,absolute)')
    wait_for('Integer.IsEqual(Container(5500).CurrentItem,3)')
    person = info('Container(5500).ListItem.Label')['Container(5500).ListItem.Label']
    action('select')
    _page(2)
    action('back', delay=0)
    # until the list is in the focus waits out of sight (9098), never on the buttons
    seen, end = set(), time.time() + 30
    while time.time() < end:
        now = info('ListItem.DBID', 'System.CurrentControlId', 'Container(5500).CurrentItem')
        if now['ListItem.DBID'] == str(matrix):
            seen.add(now['System.CurrentControlId'])
            if now['System.CurrentControlId'] == '5500' and now['Container(5500).CurrentItem'] == '3':
                break
    assert seen <= {'9098', '5500'}, seen
    assert '5500' in seen
    assert info('Container(5500).ListItem.Label')['Container(5500).ListItem.Label'] == person


def test_a_new_chain_opens_the_person_on_the_buttons(matrix):
    """A chain that ended on a title page kept the way back into the person page before it; the
    next chain through that person opened the page on that title, not on its buttons."""
    _info_and_person(matrix)
    _list_in(5510)
    builtin('SetFocus(5510,0,absolute)')
    _click_opens(5510, 3)
    _page(3)
    _leave_chain()
    _settle()
    _info_and_person(matrix)
    _list_in(5510)
    time.sleep(3)  # the way back would have taken the focus into the titles by now
    # the row's first button, the biography's (no way-back button beside it)
    assert info('System.CurrentControlId')['System.CurrentControlId'] in ('9063', '9004')
    assert _true('ControlGroup(9000).HasFocus()')


def test_back_in_the_chain_returns_to_the_crew_tab(matrix):
    builtin('NotifyAll(nightcity,info:movie:{})'.format(matrix))
    wait_for('Window.IsActive(movieinformation)', timeout=20)
    wait_for('Integer.IsGreater(Container(5500).NumItems,0) + !Container(5500).IsUpdating', timeout=15)
    builtin('SetFocus(5522)')  # crew: applies on focus
    wait_for('String.IsEqual(Container(5500).ListItem(0).Property(param.info),crew) + !Container(5500).IsUpdating + '
             'Integer.IsGreater(Container(5500).NumItems,1)', timeout=30)
    builtin('SetFocus(5500,1,absolute)')
    wait_for('Integer.IsEqual(Container(5500).CurrentItem,2)')
    person = info('Container(5500).ListItem.Label')['Container(5500).ListItem.Label']
    action('select')
    _page(2)
    action('back')
    _page(1)
    wait_for('Control.HasFocus(5500) + Integer.IsEqual(Container(5500).CurrentItem,2) + '
             'String.IsEqual(Container(5500).ListItem(0).Property(param.info),crew)', timeout=30)
    assert info('Container(5500).ListItem.Label')['Container(5500).ListItem.Label'] == person


def test_up_from_an_osd_chain_returns_to_the_person_left(matrix):
    """Up at the top of the person page ends the chain back on the cast row, on that person; it
    used to end on the row above."""
    _play(matrix)
    time.sleep(2)
    _open_cast_row()
    wait_for('Integer.IsGreater(Container(6501).NumItems,3) + !Container(6501).IsUpdating', timeout=20)
    builtin('SetFocus(6501,2,absolute)')
    wait_for('Integer.IsEqual(Container(6501).CurrentItem,3)')
    wait_for('String.IsEqual(Container(6599).ListItem.Property(tmdb_id),Container(6501).ListItem.Property(tmdb_id))', timeout=20)
    person = info('Container(6501).ListItem.Label')['Container(6501).ListItem.Label']
    action('select')
    _page(1)
    _up_past_the_text()
    wait_for(IDLE, timeout=20)
    wait_for('Window.IsActive(1141) + Control.HasFocus(6501) + Integer.IsEqual(Container(6501).CurrentItem,3)', timeout=20)
    assert info('Container(6501).ListItem.Label')['Container(6501).ListItem.Label'] == person
    screenshot('tmdb-osd-back-on-the-person')


def _osd_chain_from_the_second_person(matrix):
    """Play the movie and open the page of the second person of the OSD cast row."""
    _play(matrix)
    time.sleep(2)
    _open_cast_row()
    wait_for('Integer.IsGreater(Container(6501).NumItems,1) + !Container(6501).IsUpdating', timeout=20)
    builtin('SetFocus(6501,1,absolute)')
    wait_for('Integer.IsEqual(Container(6501).CurrentItem,2)')
    wait_for('String.IsEqual(Container(6599).ListItem.Property(tmdb_id),Container(6501).ListItem.Property(tmdb_id))', timeout=20)
    action('select')
    _page(1)


@pytest.mark.parametrize('leave', ['up', 'back'])
def test_after_an_osd_chain_up_from_the_cast_row_lands_on_the_controls(matrix, leave):
    """Up (or Back) from the person page lands on the cast row, Up from there on the player's
    controls, the video still playing."""
    _osd_chain_from_the_second_person(matrix)
    if leave == 'up':
        _up_past_the_text()
    else:
        action('back')
    wait_for(IDLE, timeout=20)
    # on the second person: the row is back and the script set the focus (osd_back)
    wait_for('Window.IsActive(1141) + Control.HasFocus(6501) + Integer.IsEqual(Container(6501).CurrentItem,2)', timeout=20)
    action('up')
    wait_for('Control.HasFocus(6521)')
    action('up')
    wait_for('Window.IsActive(videoosd) + !Window.IsVisible(1141) + Player.HasVideo', timeout=5)


def test_up_right_after_an_osd_chain_stays_on_the_tabs(matrix):
    """The cast row is back at once, its list reloads a moment later and the script then puts the
    focus on the person left (osd_back). An Up in that moment moves on to the tabs and stays there:
    the script used to pull the focus back down to the list."""
    _osd_chain_from_the_second_person(matrix)
    action('up')  # off the page
    wait_for('Window.IsActive(1141) + Control.HasFocus(6501)', timeout=20)
    assert not _true('String.IsEmpty(Window(Home).Property(nc.osd.chain))'), 'the list reloaded already'
    action('up')
    wait_for('Control.HasFocus(6521)', timeout=5)
    # the list reloads once the chain is gone; the script waits for that, then sets the focus
    wait_for('String.IsEmpty(Window(Home).Property(nc.osd.chain)) + !Container(6501).IsUpdating + '
             'Integer.IsGreater(Container(6501).NumItems,1)', timeout=20)
    time.sleep(3)
    assert _true('Control.HasFocus(6521)'), info('System.CurrentControlId')
    action('up')
    wait_for('Window.IsActive(videoosd) + !Window.IsActive(1141)', timeout=5)


def test_a_new_osd_chain_opens_the_person_on_the_buttons(matrix):
    """Like test_a_new_chain_opens_the_person_on_the_buttons, for a chain from the OSD cast row:
    its person page is the first of the chain, and nothing in the chain is left before it."""
    _osd_chain_from_the_second_person(matrix)
    _list_in(5510)
    builtin('SetFocus(5510,0,absolute)')
    _click_opens(5510, 2)
    _page(2)
    _leave_chain()
    _settle()
    # the chain ends back on the cast row
    wait_for('Window.IsActive(1141) + Control.HasFocus(6501)', timeout=20)
    wait_for('Integer.IsGreater(Container(6501).NumItems,1) + !Container(6501).IsUpdating', timeout=20)
    builtin('SetFocus(6501,1,absolute)')
    wait_for('Integer.IsEqual(Container(6501).CurrentItem,2)')
    wait_for('String.IsEqual(Container(6599).ListItem.Property(tmdb_id),Container(6501).ListItem.Property(tmdb_id))', timeout=20)
    action('select')
    _page(1)
    _list_in(5510)
    time.sleep(3)  # the way back would have taken the focus into the titles by now
    # the row's first button, the biography's (no way-back button beside it)
    assert info('System.CurrentControlId')['System.CurrentControlId'] in ('9063', '9004')
    assert _true('ControlGroup(9000).HasFocus()')


# Back held: the keymap sends this (BACK_KEYMAP in scripts/nightcity.py); JSON-RPC sends no long
# key presses
BACK_HELD = 'NotifyAll(nightcity,back_to_start)'


def test_back_held_returns_to_the_page_the_chain_started_from(matrix):
    """The Matrix, a person, one of their films, Back held: the chain ends and The Matrix opens
    again as before the chain, no page in between, on the person the chain went on from; Back
    from there leaves it like before the chain."""
    builtin('NotifyAll(nightcity,info:movie:{})'.format(matrix))
    wait_for('Window.IsActive(movieinformation)', timeout=20)
    wait_for('Integer.IsGreater(Container(5500).NumItems,3) + !Container(5500).IsUpdating', timeout=15)
    builtin('SetFocus(5500,2,absolute)')
    wait_for('Integer.IsEqual(Container(5500).CurrentItem,3)')
    person = info('Container(5500).ListItem.Label')['Container(5500).ListItem.Label']
    action('select')
    _page(2)
    _list_in(5510)
    builtin('SetFocus(5510,0,absolute)')
    _click_opens(5510, 3)
    _page(3)
    builtin(BACK_HELD)
    seen, end = set(), time.time() + 20
    while time.time() < end:
        now = info('Window(Home).Property(TMDbHelper.Position)', 'ListItem.DBID', 'Window.IsActive(movieinformation)')
        seen.add(now['Window(Home).Property(TMDbHelper.Position)'])
        if not now['Window(Home).Property(TMDbHelper.Position)'] and now['ListItem.DBID'] == str(matrix) \
                and now['Window.IsActive(movieinformation)']:
            break
        time.sleep(0.1)
    assert not {'1', '2'} & seen, seen
    wait_for(IDLE + ' + Window.IsActive(movieinformation) + String.IsEqual(ListItem.DBID,{})'.format(matrix), timeout=10)
    _back_in(5500)
    assert info('Container(5500).ListItem.Label')['Container(5500).ListItem.Label'] == person
    action('back')
    wait_for('!Window.IsActive(movieinformation)', timeout=10)
    assert _true(IDLE)


def test_back_held_on_the_first_page_is_a_back(matrix):
    _info_and_person(matrix)
    action('back', delay=0)
    _page(1)
    _back_in(5500)
    builtin(BACK_HELD)
    wait_for(IDLE, timeout=20)


def test_back_held_in_a_chain_from_the_player_returns_to_its_controls(matrix):
    """A chain from the OSD cast row: Back held two pages deep ends it on the player's controls,
    on their own first button (play or resume), not on the cast row (back_to_start)."""
    _osd_chain_from_the_second_person(matrix)
    _list_in(5510)
    builtin('SetFocus(5510,0,absolute)')
    _click_opens(5510, 2)
    _page(2)
    builtin(BACK_HELD)
    wait_for(IDLE, timeout=20)
    wait_for('Window.IsActive(videoosd) + !Window.IsVisible(1141) + Integer.IsEqual(System.CurrentControlId,602)', timeout=20)



def _jellyfin_folder(name):
    """The plugin path of the folder NAME in the Jellyfin add-on's Movies library."""
    top = rpc('Files.GetDirectory', {'directory': 'plugin://plugin.video.jellyfin/', 'media': 'video'})['files']
    view = next((f['file'] for f in top if f['label'] == 'Movies'), '').rstrip('/').rsplit('jellyfinmovies', 1)[-1]
    if not view:
        return None
    path = 'plugin://plugin.video.jellyfin/?mode=browse&type=movies&id={}'.format(view)
    folders = rpc('Files.GetDirectory', {'directory': path, 'media': 'video'})['files']
    return next((f['file'] for f in folders if f['label'] == name), None)


def test_back_from_a_person_returns_to_a_movie_of_a_plugin_folder(matrix):
    """The Matrix in a folder of the Jellyfin add-on (a playlist of a favourite: no library id,
    no TMDb id), a person in its cast, Back: The Matrix again (its library copy), not the
    folder (info_origin)."""
    folder = _jellyfin_folder('Movies')
    if not folder:
        pytest.skip('no Movies library in the Jellyfin add-on')
    builtin('ActivateWindow(Videos,"{}",return)'.format(folder))
    wait_for('Window.IsActive(videos) + Integer.IsGreater(Container(50).NumItems,1)', timeout=20)
    n = int(info('Container(50).NumItems')['Container(50).NumItems'])
    labels = [info('Container(50).ListItemAbsolute({}).Label'.format(i))['Container(50).ListItemAbsolute({}).Label'.format(i)]
              for i in range(n + 1)]
    if 'The Matrix' not in labels:
        pytest.skip('The Matrix not in the folder')
    builtin('SetFocus(50,{},absolute)'.format(labels.index('The Matrix')))
    wait_for('String.IsEqual(Container(50).ListItem.Label,The Matrix) + String.IsEmpty(Container(50).ListItem.DBID)')
    action('info')
    wait_for('Window.IsActive(movieinformation) + String.IsEqual(ListItem.Title,The Matrix)', timeout=20)
    wait_for('String.IsEqual(Window(Home).Property(nc.chain.origin.dbid),{})'.format(matrix))
    _list_in('5500')
    builtin('SetFocus(5500,0,absolute)')
    _click_opens(5500, 2)
    _page(2)
    action('back')
    _page(1)
    assert info('ListItem.DBID')['ListItem.DBID'] == str(matrix)
    assert _true(RUNNING)


def test_a_skip_button_stays_away_while_a_person_opens_over_the_video(matrix):
    """The intro begins as the OSD's cast row is up: the button came up over the bare video between
    the click and the first page. Kodi opens no window under a modal dialog, so the page never
    came, the video stayed dimmed and Home covered after a stop."""
    _play(matrix)
    _open_cast_row()
    wait_for('String.IsEqual(Container(6599).ListItem.Property(tmdb_id),Container(6501).ListItem.Property(tmdb_id))', timeout=20)
    try:
        builtin('SetProperty(nc.seg.intro.start,0,home)')
        builtin('SetProperty(nc.seg.intro.end,3000,home)')
        time.sleep(0.6)  # its timer runs (nc_seg_intro)
        assert _true('Integer.IsLess(Skin.TimerElapsedSecs(nc_seg_intro),5) + Skin.TimerIsRunning(nc_seg_intro)')
        action('select', delay=0)
        _page(1)
        assert not _true('Window.IsVisible(1155)')
        assert not _true('!String.IsEmpty(Window(Home).Property(nc.chain.cover))')
    finally:
        for name in ('start', 'end'):
            builtin('ClearProperty(nc.seg.intro.{},home)'.format(name))
