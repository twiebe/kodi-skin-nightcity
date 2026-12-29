"""Player controls that hide by themselves (skin settings, Player; Timers.xml nc_osd_hide), on by
default: with a 3 s delay the OSD closes while the video plays, stays while paused and
closes 3 s after playback goes on; switched off it stays. The delay slider in the skin settings
moves a second per left or right while taken. The plot under the title follows its switch.
Uses the tracks clip and a library movie."""
import time

import pytest
from PIL import Image

from conftest import action, builtin, cond, info, screenshot, wait_for
from test_playback import playing, tracks  # noqa: F401 (fixtures)

pytestmark = pytest.mark.e2e


def osd_up():
    return cond('Window.IsActive(videoosd)')['Window.IsActive(videoosd)']


def skin_string(name):
    return info('Skin.String({})'.format(name))['Skin.String({})'.format(name)]



def test_osd_stays_while_stats_has_the_focus(autohide, tracks):
    """Stats (609) shows the stats for nerds only while it has the focus: the countdown waits
    there and starts in full once the focus leaves it."""
    builtin('Skin.SetBool(nc.osd.stats)')
    try:
        # an OSD key during the close animation of the last test's OSD would close it again
        wait_for('!Window.IsActive(videoosd)', timeout=8)
        time.sleep(0.5)
        action('osd', delay=1)
        wait_for('Window.IsActive(videoosd)')
        builtin('SetFocus(609)')
        wait_for('Control.HasFocus(609)')
        time.sleep(6)
        assert osd_up()
        start = time.time()
        # back to the first button (chapters, 608, would open its row on focus)
        builtin('SetFocus(602)')
        wait_for('Control.HasFocus(602)')
        wait_for('!Window.IsActive(videoosd)', timeout=8)
        assert 1.5 <= time.time() - start <= 5.5
    finally:
        builtin('Skin.Reset(nc.osd.stats)')

def test_osd_hides_again_after_back_from_a_panel(autohide, tracks):
    """In a track panel the countdown waits; Back from it lands on the panel's button, where the
    OSD hides by itself again, the delay after the key."""
    wait_for('!Window.IsActive(videoosd)', timeout=8)
    time.sleep(0.5)
    action('osd', delay=1)
    wait_for('Window.IsActive(videoosd)')
    builtin('SetFocus(605)')
    wait_for('Control.HasFocus(605) + Control.IsVisible(651)')
    action('up')
    wait_for('Control.HasFocus(651)')
    time.sleep(5)
    assert osd_up()
    start = time.time()
    action('back')
    wait_for('Control.HasFocus(605)')
    wait_for('!Window.IsActive(videoosd)', timeout=8)
    assert 1.5 <= time.time() - start <= 5.5


@pytest.fixture
def autohide():
    builtin('Skin.Reset(nc.osd.autohide.off)')
    builtin('Skin.SetString(nc.osd.hide.secs,3)')
    builtin('Skin.SetString(nc.osd.hide.wait,2)')
    yield
    for name in ('secs', 'wait', 'from', 'to'):
        builtin('Skin.Reset(nc.osd.hide.{})'.format(name))


def test_osd_hides_while_playing_stays_while_paused(autohide, tracks):
    # a key holds it open: the delay counts from the last key
    for _ in range(3):
        start = time.time()
        action('right', delay=1.2)
        assert osd_up()
    wait_for('!Window.IsActive(videoosd)', timeout=8)
    assert 2.5 <= time.time() - start <= 5.5
    assert not cond('Window.IsActive(videobookmarks)')['Window.IsActive(videobookmarks)']
    # paused, the OSD stays (an OSD key during its close animation would close it again)
    time.sleep(0.5)
    action('osd')
    wait_for('Window.IsActive(videoosd)')
    action('pause')
    wait_for('Player.Paused')
    time.sleep(5)
    assert osd_up()
    # playing on, it closes the delay later
    start = time.time()
    action('pause')
    wait_for('!Player.Paused')
    wait_for('!Window.IsActive(videoosd)', timeout=8)
    assert 2.5 <= time.time() - start <= 5.5


@pytest.fixture
def autohide_off():
    builtin('Skin.SetString(nc.osd.hide.wait,2)')  # hidden after 3 s if it were on
    builtin('Skin.SetBool(nc.osd.autohide.off)')
    yield
    builtin('Skin.Reset(nc.osd.autohide.off)')
    builtin('Skin.Reset(nc.osd.hide.wait)')


def test_osd_stays_while_switched_off(autohide_off, tracks):
    time.sleep(5)
    assert osd_up()


def changed_pixels(before, after, box):
    """Pixels that differ clearly between two screenshots within BOX (1080p coordinates), counted
    as on a 1280 x 720 screen: the pool's Kodis may run smaller."""
    one, two = Image.open(before).convert('L'), Image.open(after).convert('L')
    scale = one.width / 1920
    box = [int(v * scale) for v in box]
    changed = sum(1 for a, b in zip(one.crop(box).tobytes(), two.crop(box).tobytes()) if abs(a - b) > 40)
    return changed * (1280 / one.width) ** 2


# with the OSD up: the plot (textbox 420 of the seek bar dialog, which JSON-RPC cannot ask
# about: Control.IsVisible looks at the OSD) and the title above it
PLOT = (336, 584, 336 + 900, 584 + 192)
TITLE = (336, 422, 336 + 900, 422 + 60)


def test_plot_follows_its_switch(playing):
    assert info('VideoPlayer.Plot')['VideoPlayer.Plot']
    # paused, so only the switch changes the picture; the pause opens the OSD
    action('pause')
    wait_for('Player.Paused + Window.IsActive(videoosd)')
    time.sleep(1)
    shown = screenshot('osd-plot-on')
    builtin('Skin.SetBool(nc.osd.plot.off)')
    try:
        time.sleep(0.5)
        hidden = screenshot('osd-plot-off')
    finally:
        builtin('Skin.Reset(nc.osd.plot.off)')
    assert changed_pixels(shown, hidden, PLOT) > 300
    assert changed_pixels(shown, hidden, TITLE) < 30


def test_delay_slider(home):
    builtin('Skin.Reset(nc.osd.hide.secs)')
    try:
        builtin('ActivateWindow(SkinSettings)')
        wait_for('Window.IsActive(skinsettings)')
        # the page writes the default delay
        wait_for('String.IsEqual(Skin.String(nc.osd.hide.secs),8)')
        builtin('SetFocus(9006)')
        wait_for('Control.HasFocus(9006) + Control.IsVisible(700)')
        action('right')
        wait_for('ControlGroup(700).HasFocus()')
        builtin('SetFocus(712)')
        wait_for('Control.HasFocus(712)')
        # not taken, right takes the slider as OK does and leaves the value
        action('right', delay=0.8)
        wait_for('!String.IsEmpty(Window.Property(nc.hp.slide))')
        assert skin_string('nc.osd.hide.secs') == '8'
        # 0.6 s: the slider writes its value through the skin's script, a right before it did is lost
        for _ in range(2):
            action('right', delay=0.6)
        wait_for('String.IsEqual(Skin.String(nc.osd.hide.secs),10)')
        assert [skin_string('nc.osd.hide.' + n) for n in ('wait', 'from', 'to')] == ['9', '24', '32']
        screenshot('osd-autohide-settings')
        action('left', delay=0.6)
        wait_for('String.IsEqual(Skin.String(nc.osd.hide.secs),9)')
        assert cond('Control.HasFocus(712)')['Control.HasFocus(712)']
        action('select')
        wait_for('String.IsEmpty(Window.Property(nc.hp.slide))')
        action('left')
        wait_for('Control.HasFocus(9006)')
    finally:
        for name in ('secs', 'wait', 'from', 'to'):
            builtin('Skin.Reset(nc.osd.hide.{})'.format(name))


@pytest.mark.parametrize('button, panel', [(605, 651), (606, 652), (607, 653)])
def test_osd_stays_while_in_a_track_panel(autohide, tracks, button, panel):
    """Subtitles, audio, video: in the panel the OSD stays past the delay; back on the button the
    delay counts again."""
    builtin('SetFocus({})'.format(button))
    wait_for('Control.HasFocus({})'.format(button))
    wait_for('Control.IsVisible({})'.format(panel))
    action('up')
    wait_for('Control.HasFocus({})'.format(panel))
    time.sleep(5)
    assert osd_up()
    assert cond('Control.HasFocus({})'.format(panel))['Control.HasFocus({})'.format(panel)]
    # down along the panel's rows, past the last one back to the button
    for _ in range(10):
        start = time.time()
        action('down')
        if cond('Control.HasFocus({})'.format(button))['Control.HasFocus({})'.format(button)]:
            break
    wait_for('Control.HasFocus({})'.format(button))
    wait_for('!Window.IsActive(videoosd)', timeout=8)
    assert 2.5 <= time.time() - start <= 5.5


def test_osd_stays_in_the_chapter_panel(autohide, tracks):
    """The chapter panel is a dialog over the OSD, up while its button has the focus: the OSD stays
    until the focus moves on, then the delay counts again."""
    builtin('SetFocus(608)')
    # the panel shows with the focus on the button, as a track panel
    wait_for('Window.IsActive(videobookmarks) + Control.HasFocus(90)', timeout=5)
    time.sleep(5)
    assert osd_up() and cond('Window.IsActive(videobookmarks)')['Window.IsActive(videobookmarks)']
    # the delay counts from the key (System.IdleTime), not from the end of the panel's close
    # animation: timed from there it was 0.4 s short now and then (2.43 s)
    start = time.time()
    action('left')  # on to video: the panel goes with the focus
    wait_for('!Window.IsVisible(videobookmarks)')
    wait_for('!Window.IsActive(videoosd)', timeout=8)
    assert 2.5 <= time.time() - start <= 5.5


def test_osd_stays_in_the_cast_row(autohide, playing):
    action('osd')
    wait_for('Window.IsActive(videoosd)')
    action('down')
    wait_for('Window.IsActive(1141)')
    time.sleep(5)
    assert osd_up() and cond('Window.IsActive(1141)')['Window.IsActive(1141)']
    start = time.time()  # from the key, as in the chapter panel
    action('back')
    # gone, not only closing: Kodi drops a key sent during the close animation
    wait_for('!Window.IsVisible(1141)')
    assert osd_up()
    wait_for('!Window.IsActive(videoosd)', timeout=8)
    assert 2.5 <= time.time() - start <= 5.5
