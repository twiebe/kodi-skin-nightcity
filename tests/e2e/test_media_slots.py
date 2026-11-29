"""The rows of the Music and Music videos pages are slots like those of Movies (skin settings
categories Music and Music videos, Includes_Sections.xml): the genre row as tabs or cards, rows
that move, and the artists row of the music videos with a picture for every artist. Needs the
media of tools/make_musicvideos.py and a music library; skips without them."""
import pytest

from conftest import action, builtin, builtins, cond, info, wait_for

pytestmark = pytest.mark.e2e

PAGES = ('music', 'musicvideos')


def true(condition):
    return cond(condition)[condition]


def reset():
    builtins(*('Skin.Reset(nc.{}.slot{}{})'.format(p, n, o) for p in PAGES for n in range(1, 13) for o in ('', '.opt')))


@pytest.fixture
def media(home):
    if not true('Library.HasContent(musicvideos) + Library.HasContent(music)'):
        pytest.skip('no music videos or no music in this Kodi')
    reset()
    yield
    builtin('Dialog.Close(all,true)')
    reset()
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def step_option(category, tab, slot_id):
    """Right on a slot of the skin settings: the next option of its section."""
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus({})'.format(category))
    wait_for('String.IsEqual(Window.Property(nc.hp.tab),{})'.format(tab))
    builtin('SetFocus({})'.format(slot_id))
    wait_for('Control.HasFocus({})'.format(slot_id))
    action('right')


def open_page(tab, page):
    # Home builds its slots when it loads: through another window, as from the skin settings
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    builtin('SetFocus({})'.format(tab))
    wait_for('String.IsEqual(Window(Home).Property(nc.page),{})'.format(page))


def test_music_video_genres_as_tabs_then_cards(media):
    open_page(9120, 'musicvideos')
    # tabs by default: the videos of the biggest genre
    wait_for('Control.IsVisible(9930) + Integer.IsGreater(Container(9905).NumItems,0)', timeout=15)
    wait_for('String.IsEqual(Container(9905).ListItem.DBType,musicvideo)')
    step_option(9010, 'musicvideos', 1325)
    wait_for('String.IsEqual(Skin.String(nc.musicvideos.slot5.opt),cards)')
    open_page(9120, 'musicvideos')
    wait_for('Integer.IsGreater(Container(9905).NumItems,0)', timeout=15)
    assert true('!Control.IsVisible(9930)')
    wait_for('String.StartsWith(Container(9905).ListItem.FolderPath,videodb://musicvideos/genres/)')


def test_music_genres_as_tabs_then_cards(media):
    open_page(9107, 'music')
    wait_for('Control.IsVisible(9830) + Integer.IsGreater(Container(9805).NumItems,0)', timeout=15)
    wait_for('String.IsEqual(Container(9805).ListItem.DBType,album)')
    step_option(9009, 'music', 1025)
    wait_for('String.IsEqual(Skin.String(nc.music.slot5.opt),cards)')
    open_page(9107, 'music')
    wait_for('Integer.IsGreater(Container(9805).NumItems,0)', timeout=15)
    assert true('!Control.IsVisible(9830)')
    wait_for('String.IsEqual(Container(9805).ListItem.DBType,genre)')


def test_artists_row_moves_up_with_a_picture_for_every_artist(media):
    """Artists on slot 1, new music videos on slot 3: the service's artists, each with a picture,
    also those the music library does not know."""
    builtins('Skin.SetString(nc.musicvideos.slot1,mvartists)', 'Skin.SetString(nc.musicvideos.slot3,newmusicvideos)')
    open_page(9120, 'musicvideos')
    count = int(info('Window(Home).Property(nc.mva.count)')['Window(Home).Property(nc.mva.count)'])
    assert count > 0
    wait_for('Integer.IsEqual(Container(9901).NumItems,{})'.format(count), timeout=15)
    for k in range(count):
        label = 'Container(9901).ListItemAbsolute({}).Art(thumb)'.format(k)
        assert info(label)[label], k
    action('down')
    wait_for('ControlGroup(9950).HasFocus()')
    action('down')
    wait_for('Control.HasFocus(9901)')
    action('select')
    wait_for('Window.IsActive(videos) + String.StartsWith(Container.FolderPath,videodb://musicvideos/titles/?artistid=)')
