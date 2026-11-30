"""Skip buttons and the next episode prompt over media segments (docs/segments.md). A media add-on,
here Jellyfin for Kodi, sets segments.<kind>.start/.end for the playing item and says so
(NotifyAll), the skin service copies them; here the test sets them and notifies by hand, so it runs without a segment provider
on the server. The test clips have a key frame every 25 s and
a seek lands on the one before (at 25 s n + 0.023) and plays from there: the test seeks and ends
segments just after a key frame."""
import time
from urllib.parse import urlencode

import pytest

import json

from conftest import action, builtin, cond, info, kdev, rpc, screenshot, seed, wait_for
from test_custom_rows import addon  # noqa: F401 (fixture)

pytestmark = pytest.mark.e2e

MOVIE_ID = 2  # "Kdev Beta", a 10 minute test clip
EPISODES = (2, 3, 1)  # Kdev Show S01E02, S01E03, S01E01: 10 minutes each, two follow the first
KINDS = ('intro', 'recap', 'outro', 'preview', 'commercial')
SKIP = 'Window.IsVisible(1155)'
NEXT = 'Window.IsVisible(1151)'


def clear_segments():
    for kind in KINDS:
        for edge in ('start', 'end'):
            builtin('ClearProperty(segments.{}.{},home)'.format(kind, edge))
            builtin('ClearProperty(nc.seg.{}.{},home)'.format(kind, edge))
        builtin('ClearProperty(nc.seg.hide.{},home)'.format(kind))
    builtin('ClearProperty(nc.seg.done,home)')


def set_segment(kind, start, end, notify=True):
    """As Jellyfin for Kodi does: the segments it found for the playing item, and the notification
    on which the skin service takes them over (nc.seg.*)."""
    builtin('SetProperty(segments.{}.start,{},home)'.format(kind, start))
    builtin('SetProperty(segments.{}.end,{},home)'.format(kind, end))
    if notify:
        builtin('NotifyAll(plugin.video.jellyfin,segments)')
        wait_for('String.IsEqual(Window(Home).Property(nc.seg.{}.end),{})'.format(kind, end))


def shows(label):
    """The skip button is up with the focus and LABEL."""
    wait_for(SKIP)
    wait_for('Control.HasFocus(1156)')
    wait_for('String.Contains(Control.GetLabel(1156),{})'.format(label))


def seek(seconds):
    rpc('Player.Seek', {'playerid': 1, 'value': {'time': {'hours': 0, 'minutes': seconds // 60,
                                                          'seconds': seconds % 60, 'milliseconds': 100}}})
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),{})'.format(seconds - 1))


def started():
    """Playing, and Jellyfin for Kodi done with its start: it has set the segments of the item
    (none on the test server) and the skin service has taken them over."""
    wait_for('Player.HasVideo', timeout=20)
    wait_for('Window.IsActive(fullscreenvideo)', timeout=20)
    try:
        wait_for('String.IsEqual(Window(Home).Property(segments.provider),plugin.video.jellyfin)', timeout=20)
    except AssertionError:
        stop()
        pytest.skip('Jellyfin for Kodi sets no segment properties (a build without docs/segments.md)')
    time.sleep(1)


def stop():
    if rpc('Player.GetActivePlayers'):
        rpc('Player.Stop', {'playerid': 1})
        wait_for('!Player.HasMedia', timeout=15)


@pytest.fixture
def movie(home):
    rpc('Player.Open', {'item': {'movieid': MOVIE_ID}})
    started()
    yield
    stop()
    clear_segments()
    rpc('VideoLibrary.SetMovieDetails', {'movieid': MOVIE_ID, 'playcount': 0, 'resume': {'position': 0, 'total': 0}})


@pytest.fixture
def episodes(home):
    rpc('Playlist.Clear', {'playlistid': 1})
    rpc('Playlist.Add', {'playlistid': 1, 'item': [{'episodeid': e} for e in EPISODES]})
    rpc('Player.Open', {'item': {'playlistid': 1, 'position': 0}})
    started()
    yield
    stop()
    clear_segments()
    for episode in EPISODES:
        rpc('VideoLibrary.SetEpisodeDetails', {'episodeid': episode, 'playcount': 0,
                                               'resume': {'position': 0, 'total': 0}})


def test_skip_intro_shows_in_the_intro_and_seeks_to_its_end(movie):
    set_segment('intro', 0, 100.1)
    shows('skip intro')
    screenshot('segments_skip_intro')
    action('select')
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),100)')
    wait_for('!' + SKIP)
    assert cond('Integer.IsLess(Player.Time(secs),110)')['Integer.IsLess(Player.Time(secs),110)']


def test_skip_button_names_its_segment(movie):
    set_segment('recap', 0, 100)
    shows('skip recap')


def test_skip_button_shows_only_inside_the_segment(movie):
    set_segment('commercial', 200, 300)
    time.sleep(1)
    assert not cond(SKIP)[SKIP]
    seek(200)
    wait_for(SKIP)
    seek(300)
    wait_for('!' + SKIP)


def test_skip_button_hides_after_10_s(movie):
    set_segment('intro', 0, 300)
    wait_for(SKIP)
    wait_for('!' + SKIP, timeout=13)
    assert cond('Integer.IsLess(Player.Time(secs),300)')['Integer.IsLess(Player.Time(secs),300)']


def test_back_hides_the_skip_button(movie):
    set_segment('intro', 0, 300)
    wait_for('Control.HasFocus(1156)')
    action('back')
    wait_for('!' + SKIP)
    time.sleep(1)
    assert not cond(SKIP)[SKIP] and cond('Player.HasVideo')['Player.HasVideo']


def test_skip_credits_to_the_end_lets_the_file_end_watched(movie):
    """Not a stop: Kodi would keep a resume point instead of counting the movie watched. The seek
    3 s before the end lands on the key frame before it (575 s here), so it plays a while."""
    set_segment('outro', 500, 600)
    seek(500)
    shows('skip credits')
    action('select')
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),570)', timeout=10)
    wait_for('!Player.HasMedia', timeout=40)
    details = rpc('VideoLibrary.GetMovieDetails', {'movieid': MOVIE_ID, 'properties': ['playcount', 'resume']})
    assert details['moviedetails']['playcount'] >= 1
    assert details['moviedetails']['resume']['position'] == 0


def test_next_episode_comes_up_at_the_outro(episodes):
    set_segment('outro', 500, 600)
    seek(475)
    time.sleep(1)
    assert not cond(NEXT)[NEXT]
    seek(500)
    wait_for(NEXT)
    wait_for('Control.HasFocus(1152)')
    # the prompt stands for the credits: no skip credits button besides it
    assert not cond(SKIP)[SKIP]
    screenshot('segments_next_episode_at_outro')


def test_no_next_episode_prompt_without_segments(episodes):
    """No guess from the last 30 s or a chapter name: Kodi plays the next episode at the end anyway."""
    seek(575)
    assert NEXT not in watch([NEXT], 3)


def test_segments_the_add_on_has_not_announced_show_nothing(movie):
    """Properties without the add-on's notification: the item before's, until it replaces them."""
    set_segment('intro', 0, 300, notify=False)
    time.sleep(2)
    assert not cond(SKIP)[SKIP]


def next_file(playing, timeout=15):
    """Wait until another file than PLAYING plays."""
    end = time.time() + timeout
    while info('Player.FilenameAndPath')['Player.FilenameAndPath'] in (playing, ''):
        assert time.time() < end, 'still playing ' + playing
        time.sleep(0.05)


def watch(conditions, seconds):
    """Each of CONDITIONS that held at some point in the next SECONDS."""
    seen = set()
    start = time.time()
    while time.time() < start + seconds:
        held = {c for c, on in cond(*conditions).items() if on}
        if held - seen:
            print('{:.2f} s: {}'.format(time.time() - start, held), info(
                'Player.Filename', 'Player.Time(secs)', 'Player.TimeRemaining(secs)',
                'Window(Home).Property(nc.seg.done)', 'Window(Home).Property(nc.seg.outro.start)'))
        seen |= held
        time.sleep(0.05)
    return seen


def test_next_episode_hides_at_once_and_no_skip_button_while_kodi_switches(episodes):
    """OK lets this file end, and Kodi moves on in the playlist while it shows this file until the
    next one opened: neither the prompt nor a skip credits button over it meanwhile. The seek 3 s
    before the end lands on the key frame at 575 s: it plays on 25 s."""
    set_segment('outro', 500, 600)
    seek(501)
    wait_for('Control.HasFocus(1152)')
    playing = info('Player.FilenameAndPath')['Player.FilenameAndPath']
    action('select')
    # gone within its close fade (200 ms), and back at no point: every 50 ms through the switch,
    # until the next file has played a while
    wait_for('!' + NEXT, timeout=1)
    seen = watch([NEXT, SKIP], 8)
    assert not seen
    next_file(playing, timeout=40)
    wait_for('Integer.IsLess(Player.Time(secs),30)', timeout=15)
    seen = watch([NEXT, SKIP], 3)
    assert not seen


def server_userdata(name):
    """Played state of the seed item NAME as the Jellyfin server sees it."""
    return json.loads(kdev('userdata', seed()['user'], name))


def test_ok_on_the_prompt_counts_the_episode_watched_once(episodes):
    """OK first lets Kodi count the episode watched (playcount up, no resume point), then plays
    the next one; Jellyfin for Kodi reports the stop at the end and the server marks it played.
    The server counts a play at its start (PlayCount) and sets Played at a stop past 90 %: the
    stop must not count it a second time."""
    set_segment('outro', 500, 600)
    seek(501)
    wait_for('Control.HasFocus(1152)')
    started_count = server_userdata('Kdev Show Second')['PlayCount']
    playing = info('Player.FilenameAndPath')['Player.FilenameAndPath']
    action('select')
    # the seek 3 s before the end lands on the key frame at 575 s: it plays on 25 s
    next_file(playing, timeout=40)
    started()
    details = rpc('VideoLibrary.GetEpisodeDetails', {'episodeid': EPISODES[0],
                                                     'properties': ['playcount', 'resume']})
    # Jellyfin for Kodi takes the server's count over: not 1 after the fixture's reset
    assert details['episodedetails']['playcount'] >= 1
    assert details['episodedetails']['resume']['position'] == 0
    end = time.time() + 15
    while not server_userdata('Kdev Show Second')['Played']:
        assert time.time() < end, 'the server never marked it played'
        time.sleep(0.5)
    time.sleep(3)
    after = server_userdata('Kdev Show Second')
    assert after['PlayCount'] == started_count and after['PositionSeconds'] == 0


# s the fake add-on takes to start the next item: longer than the file before plays on after OK
# (it seeks 3 s before the end and lands on the key frame at 575 s)
SLOW_START = 28


@pytest.fixture
def slow_next(home, addon):  # noqa: F811
    """Kdev Show Second, then an item of an add-on that takes SLOW_START s to start (Kdev Show
    Third), then the first episode."""
    data = seed()
    third = data['items']['Kdev Show Third']
    stream = '{}/Videos/{}/stream?static=true&api_key={}'.format(data['server']['internal'], third,
                                                                 data['admin']['api_key'])
    slow = 'plugin://plugin.video.nightcity.fake/?' + urlencode({'resolve': stream, 'wait': SLOW_START})
    rpc('Playlist.Clear', {'playlistid': 1})
    rpc('Playlist.Add', {'playlistid': 1, 'item': [{'episodeid': EPISODES[0]}, {'file': slow},
                                                   {'episodeid': EPISODES[2]}]})
    rpc('Player.Open', {'item': {'playlistid': 1, 'position': 0}})
    started()
    yield third
    stop()
    clear_segments()
    for episode in EPISODES:
        rpc('VideoLibrary.SetEpisodeDetails', {'episodeid': episode, 'playcount': 0,
                                               'resume': {'position': 0, 'total': 0}})


def test_ok_on_the_prompt_plays_the_next_item_however_slow_it_starts(slow_next):
    """A next item of an add-on starts while the file before plays on. Had that file ended
    meanwhile, Kodi would have moved on once more from the starting item: past it, or at the end
    of the playlist out of the player, and the info page came back instead of the next episode.
    OK lets the file end by itself, and Kodi moves on once."""
    set_segment('outro', 500, 600)
    seek(501)
    wait_for('Control.HasFocus(1152)')
    action('select')
    wait_for('String.Contains(Player.FilenameAndPath,{})'.format(slow_next), timeout=SLOW_START + 45)
    time.sleep(2)
    state = info('Player.FilenameAndPath', 'VideoPlayer.PlaylistPosition', 'VideoPlayer.PlaylistLength')
    assert slow_next in state['Player.FilenameAndPath'], state
    assert (state['VideoPlayer.PlaylistPosition'], state['VideoPlayer.PlaylistLength']) == ('2', '3'), state


def test_next_item_gets_its_prompt_again(episodes):
    """OK hides the prompt until the next file has started; its own credits bring it up again,
    the item before's do not."""
    set_segment('outro', 500, 600)
    seek(501)
    wait_for('Control.HasFocus(1152)')
    playing = info('Player.FilenameAndPath')['Player.FilenameAndPath']
    action('select')
    next_file(playing, timeout=40)
    started()
    # the add-on has set the new item's segments (none here): the item before's are gone
    seek(525)
    assert NEXT not in watch([NEXT], 2)
    set_segment('outro', 525, 600)
    wait_for(NEXT)


def test_skip_button_closes_when_the_item_changes(episodes):
    set_segment('intro', 0, 300)
    wait_for(SKIP)
    playing = info('Player.FilenameAndPath')['Player.FilenameAndPath']
    rpc('Player.GoTo', {'playerid': 1, 'to': 'next'})
    next_file(playing)
    wait_for('!' + SKIP, timeout=1)
    # the next file under way before the stop: a stop while it opens leaves Kodi half started
    started()


def test_countdown_is_the_time_left(episodes):
    set_segment('outro', 550, 600)
    seek(576)
    wait_for(NEXT)
    for _ in range(3):
        label, left = (lambda i: (i['Control.GetLabel(1152)'], i['Player.TimeRemaining(secs)']))(
            info('Control.GetLabel(1152)', 'Player.TimeRemaining(secs)'))
        count = int(label.split()[-1])
        assert 0 < count <= 25 and abs(count - int(left)) <= 1
        time.sleep(1)
