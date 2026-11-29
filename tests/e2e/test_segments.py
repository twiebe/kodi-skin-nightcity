"""Skip buttons and the next episode prompt over Jellyfin's media segments. Jellyfin for Kodi sets
jellyfin.segment.<kind>.start/.end for the playing item; here the test sets them by hand, so it
runs without a segment provider on the server. The test clips have a key frame every 25 s and
a seek lands on the one before (at 25 s n + 0.023) and plays from there: the test seeks and ends
segments just after a key frame."""
import time

import pytest

from conftest import action, builtin, cond, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

MOVIE_ID = 2  # "Kdev Beta", a 10 minute test clip
EPISODES = (2, 3)  # Kdev Show S01E02 and S01E03, 10 minutes each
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
    """Playing, and Jellyfin for Kodi done with its start: its segment fetch clears the properties."""
    wait_for('Player.HasVideo', timeout=20)
    wait_for('Window.IsActive(fullscreenvideo)', timeout=20)
    wait_for('!String.IsEmpty(Window(Home).Property(jellyfin_playing_id))', timeout=20)
    time.sleep(2)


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
