import pytest

from conftest import window_files
from navigation import dead_ends, unreachable

# Controls a D-pad never needs: off-screen data lists, hidden setting templates Kodi clones,
# and controls Kodi focuses itself.
EXPECTED = {
    'Home.xml': {'9000', '9001', '9003', '9221', '9224', '9422', '9521', '9523', '9721', '9722', '9723', '9724', '9725',
                 '9002', '9005', '9822', '9922', '9924', '9189', '9271', '9571', '9290', '9490', '9590', '9890', '9990', '8800', '8890'} | {'883{}'.format(n) for n in range(1, 6)} | {'882{}9'.format(n) for n in range(1, 5)} | {'{}0{}9'.format(b, n) for b in range(90, 100) for n in range(1, 13)},  # spotlight data lists (info parks focus there), row counters, loaders and the split loaders of the default On Deck rows, stand-in Back of the quick menu goes to
    'DialogSettings.xml': {str(i) for i in range(7, 16)},
    'DialogAddonSettings.xml': {str(i) for i in range(7, 16)},
    'SettingsCategory.xml': {str(i) for i in range(7, 16)},
    'SettingsSystemInfo.xml': {'99', '101'},  # PVR and donate, hidden
    'DialogAddonInfo.xml': {'50'},  # screenshots, not shown
    'DialogTextViewer.xml': {'60'},  # scrollbar for the mouse; the button 61 pages it
    'Custom_1180_News.xml': {'1182'},  # scrollbar for the mouse; the buttons page it
    'Custom_1120_Onboarding.xml': {'1121'},  # the tour's pages, focused only at the opening; the button 1125 turns them
    'DialogVideoInfo.xml': {'5901', '9006', '9098', '9099'},  # off-screen library copy, invisible TMDb menu list of a TMDb title (Timers.xml focuses 9006), stand-in on the way back in a chain, keys of the trailer (9008 focuses it)
    'Custom_1141_OSDCast.xml': {'6599'},  # off-screen biography of the focused person
    'VideoOSD.xml': {'699'},  # off-screen stand-in that opens the cast row after a chain
}


def windows_with_focus():
    return [p.name for p in window_files() if '<defaultcontrol' in p.read_text() or '<menucontrol' in p.read_text()]


@pytest.mark.parametrize('name', windows_with_focus())
def test_every_control_reachable_by_remote(name):
    assert set(unreachable(name)) - EXPECTED.get(name, set()) == set()


@pytest.mark.parametrize('name', windows_with_focus())
def test_no_dead_ends(name):
    assert dead_ends(name) == []
