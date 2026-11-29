"""Skip buttons and the next episode prompt over Jellyfin's media segments. Jellyfin for Kodi sets
jellyfin.segment.<kind>.start/.end for the playing item; here the test sets them by hand, so it
runs without a segment provider on the server. The test clips have a key frame every 25 s and
a seek lands on the one before (at 25 s n + 0.023) and plays from there: the test seeks and ends
segments just after a key frame."""
import time

import pytest

from conftest import action, builtin, cond, info, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

MOVIE_ID = 2  # "Kdev Beta", a 10 minute test clip
EPISODES = (2, 3, 1)  # Kdev Show S01E02, S01E03, S01E01: 10 minutes each, two follow the first
KINDS = ('intro', 'recap', 'outro', 'preview', 'commercial')
SKIP = 'Window.IsVisible(1155)'
NEXT = 'Window.IsVisible(1151)'


def clear_segments():
    for kind in KINDS:
        for edge in ('start', 'end'):
            builtin('ClearProperty(jellyfin.segment.{}.{},home)'.format(kind, edge))
        builtin('ClearProperty(nc.seg.hide.{},home)'.format(kind))
    builtin('ClearProperty(nc.next.hide,home)')


def set_segment(kind, start, end):
    """As Jellyfin for Kodi does: the segments it found for the playing file, which the skin
    service has matched to it (nc.seg.ok) on the add-on's notification."""
    builtin('SetProperty(jellyfin.segment.{}.start,{},home)'.format(kind, start))
    builtin('SetProperty(jellyfin.segment.{}.end,{},home)'.format(kind, end))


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
    """Playing, and Jellyfin for Kodi done with its start: it has set the segments of the file (none
    on the test server) and the skin service has matched them to the playing file."""
    wait_for('Player.HasVideo', timeout=20)
    wait_for('Window.IsActive(fullscreenvideo)', timeout=20)
    try:
        wait_for('!String.IsEmpty(Window(Home).Property(jellyfin.segment.playing))', timeout=20)
    except AssertionError:
        stop()
        pytest.skip('Jellyfin for Kodi sets no segment properties (a version before 2.2.0-16)')
    wait_for('!String.IsEmpty(Window(Home).Property(nc.seg.ok))')
    wait_for('!String.IsEmpty(Window(Home).Property(nc.av))')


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
    rpc('VideoLibrary.SetMovieDetails', {'movieid': MOVIE_ID, 'resume': {'position': 0, 'total': 0}})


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


def test_skip_credits_to_the_end_without_a_next_episode_stops(movie):
    set_segment('outro', 500, 600)
    seek(500)
    shows('skip credits')
    action('select')
    wait_for('!Player.HasMedia', timeout=15)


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


def test_next_episode_falls_back_to_the_last_30_s(episodes):
    seek(550)
    time.sleep(1)
    assert not cond(NEXT)[NEXT]
    seek(575)
    wait_for(NEXT)


def test_segments_of_another_file_show_nothing(movie):
    """The add-on names another file than the one playing: the item before's segments."""
    builtin('SetProperty(jellyfin.segment.playing,http://jellyfin:8096/Videos/other/stream,home)')
    builtin('NotifyAll(plugin.video.jellyfin,segments)')
    wait_for('String.IsEmpty(Window(Home).Property(nc.seg.ok))')
    set_segment('intro', 0, 300)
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
    end = time.time() + seconds
    while time.time() < end:
        seen.update(c for c, held in cond(*conditions).items() if held)
        time.sleep(0.05)
    return seen


def test_next_episode_hides_at_once_and_no_skip_button_while_kodi_switches(episodes):
    """OK moves the playlist on at once, while this file plays until the next one opened: neither
    the prompt nor a skip credits button (no next episode any more) over it meanwhile."""
    set_segment('outro', 500, 600)
    seek(501)
    wait_for('Control.HasFocus(1152)')
    playing = info('Player.FilenameAndPath')['Player.FilenameAndPath']
    action('select')
    # every 50 ms through the switch, until the next file has played a while
    seen = watch([NEXT, SKIP], 8)
    assert not seen
    next_file(playing)
    wait_for('Integer.IsLess(Player.Time(secs),30)', timeout=15)
    seen = watch([NEXT, SKIP], 3)
    assert not seen


def test_skip_button_closes_when_the_item_changes(episodes):
    set_segment('intro', 0, 300)
    wait_for(SKIP)
    playing = info('Player.FilenameAndPath')['Player.FilenameAndPath']
    rpc('Player.GoTo', {'playerid': 1, 'to': 'next'})
    next_file(playing)
    wait_for('!' + SKIP, timeout=1)
    # the next file under way before the stop: a stop while it opens leaves Kodi half started
    wait_for('!String.IsEmpty(Window(Home).Property(nc.av))', timeout=15)


def test_countdown_is_the_time_left(episodes):
    seek(576)
    wait_for(NEXT)
    for _ in range(3):
        label, left = (lambda i: (i['Control.GetLabel(1152)'], i['Player.TimeRemaining(secs)']))(
            info('Control.GetLabel(1152)', 'Player.TimeRemaining(secs)'))
        count = int(label.split()[-1])
        assert 0 < count <= 25 and abs(count - int(left)) <= 1
        time.sleep(1)
