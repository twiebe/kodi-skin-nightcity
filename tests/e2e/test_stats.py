"""Stats for nerds (DialogPlayerProcessInfo.xml) over a playing clip: three columns, lines
without a value gone (on this Kodi CoreELEC's lines)."""
import pytest

from conftest import action, builtin, builtins, cond, screenshot, wait_for
from test_playback import tracks  # noqa: F401  (fixture)

pytestmark = pytest.mark.e2e


def test_stats_over_the_video(tracks):  # noqa: F811
    builtin('ActivateWindow(playerprocessinfo)')
    wait_for('Window.IsVisible(playerprocessinfo)', timeout=10)
    screenshot('stats')
    builtin('Dialog.Close(playerprocessinfo)')
    wait_for('!Window.IsVisible(playerprocessinfo)')


def test_stats_show_while_their_button_has_the_focus(tracks):  # noqa: F811
    """In the OSD as a track panel: the focus on stats shows them, Left hides them again; OK keeps
    them over the bare video."""
    builtin('Skin.SetBool(nc.osd.stats)')
    try:
        builtin('ActivateWindow(videoosd)')
        wait_for('Window.IsVisible(videoosd)', timeout=10)
        builtin('SetFocus(609)')
        wait_for('Control.HasFocus(609)')
        screenshot('stats-osd')
        action('left')  # onto chapters: its panel opens and takes the focus
        wait_for('Window.IsVisible(videobookmarks)')
        assert not cond('Control.HasFocus(609)')['Control.HasFocus(609)']
        builtin('Dialog.Close(videobookmarks,true)')
        builtin('SetFocus(609)')
        wait_for('Control.HasFocus(609)')
        action('select')
        wait_for('Window.IsVisible(playerprocessinfo) + !Window.IsVisible(videoosd)', timeout=10)
        builtin('Dialog.Close(playerprocessinfo)')
        wait_for('!Window.IsVisible(playerprocessinfo)')
    finally:
        builtins('Skin.Reset(nc.osd.stats)', 'Dialog.Close(all,true)')


def test_up_on_stats_closes_the_osd(tracks):  # noqa: F811
    """Stats has no panel above it: Up closes the OSD, as on the play controls, and the hint at
    the player's top edge says so."""
    builtin('Skin.SetBool(nc.osd.stats)')
    try:
        wait_for('Window.IsVisible(videoosd)', timeout=10)
        wait_for('Control.IsVisible(609)')
        builtin('SetFocus(609)')
        wait_for('Control.HasFocus(609)')
        wait_for('Control.IsVisible(695)', timeout=5)
        screenshot('stats-osd-up-hint')
        action('up')
        wait_for('!Window.IsVisible(videoosd)', timeout=5)
        assert cond('Player.HasVideo')['Player.HasVideo']
    finally:
        builtin('Skin.Reset(nc.osd.stats)')
