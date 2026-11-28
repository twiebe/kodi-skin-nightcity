"""Stats for nerds (DialogPlayerProcessInfo.xml) over a playing clip: three columns, lines
without a value gone (on this Kodi CoreELEC's lines)."""
import pytest

from conftest import action, builtin, cond, screenshot, wait_for
from test_playback import tracks  # noqa: F401  (fixture)

pytestmark = pytest.mark.e2e


def test_stats_over_the_video(tracks):  # noqa: F811
    builtin('ActivateWindow(playerprocessinfo)')
    wait_for('Window.IsVisible(playerprocessinfo)', timeout=10)
    screenshot('stats')
    builtin('Dialog.Close(playerprocessinfo)')
    wait_for('!Window.IsVisible(playerprocessinfo)')
