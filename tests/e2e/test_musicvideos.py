"""The Music videos page of Home (Includes_MusicVideos.xml). Its tab shows only with music videos in
the video library; the default pool has none, so the page's own tests skip there (a pool with
the media of tools/make_musicvideos.py runs them)."""
import pytest

from conftest import action, builtin, cond, wait_for

pytestmark = pytest.mark.e2e


def holds(condition):
    return cond(condition)[condition]


@pytest.fixture
def musicvideos(home):
    if not holds('Library.HasContent(musicvideos)'):
        pytest.skip('no music videos in this Kodi')
    yield
    if holds('Player.HasVideo'):
        builtin('PlayerControl(Stop)')
        wait_for('!Player.HasVideo')


def test_no_tab_without_music_videos(home):
    if holds('Library.HasContent(musicvideos)'):
        pytest.skip('this Kodi has music videos')
    assert holds('!Control.IsVisible(9120)')


def open_page():
    builtin('SetFocus(9120)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),musicvideos)')
    wait_for('Integer.IsGreater(Container(9005).NumItems,0)')


def test_page_walks_down_and_ok_plays(musicvideos):
    open_page()
    action('down')
    wait_for('ControlGroup(9950).HasFocus()')
    action('down')
    wait_for('Control.HasFocus(9901)')
    # the hero follows the card
    wait_for('Control.IsVisible(9307)')
    action('select')
    wait_for('Player.HasVideo + !String.IsEmpty(VideoPlayer.Artist)', timeout=20)


def test_artist_opens_its_videos(musicvideos):
    open_page()
    builtin('SetFocus(9903)')
    wait_for('Control.HasFocus(9903)')
    action('select')
    wait_for('Window.IsActive(videos) + String.StartsWith(Container.FolderPath,videodb://musicvideos/titles/?artistid=)')
    action('back')
    wait_for('Control.HasFocus(9903)')
