"""The track panels of the OSD (subtitles 651, audio 652, video 653) show while their button or
the panel has the focus. The chapter and cast rows below the controls open as dialogs over the
OSD, which keeps its focus on the button: the panels hide with the controls then."""
import pytest

from conftest import ROOT, parse
from navigation import load

ROWS_HIDDEN = ('!Window.IsActive(videobookmarks)', '!$EXP[OSDCastShown]')


def panel_group(panel):
    """The outer group of the panel (TrackPanel, VideoPanel): the one holding the panel's list."""
    osd = load('VideoOSD.xml')
    return next(c for c in osd.find('controls').findall('control')
                if any(k.get('id') == str(panel) for k in c.iter('control')))


@pytest.mark.parametrize('panel', [651, 652, 653])
def test_panel_hides_while_a_row_is_open(panel):
    visible = ' + '.join(v.text for v in panel_group(panel).findall('visible'))
    for part in ROWS_HIDDEN:
        assert part in visible, (panel, visible)


CAST_SHOWN = 'Window.IsActive(1141) | !String.IsEmpty(Window(Home).Property(nc.osd.dim))'


def test_cast_row_leaving_with_the_osd_keeps_the_osd_hidden():
    """A person opened from the cast row closes the row and the OSD at once. A closing dialog is
    no longer active, so what the row hides (plot, title, cover, the controls) faded in again
    while the OSD faded out, twice, for Kodi runs the two closes a frame apart. Hidden while the
    chain's dim is set, which the click sets before both closes."""
    exp = {e.get('name'): e.text for e in parse(ROOT / '1080i' / 'Includes_Player.xml').iter('expression')}
    assert exp['OSDCastShown'] == CAST_SHOWN
    for name in ('VideoOSD.xml', 'Includes_Player.xml'):
        text = (ROOT / '1080i' / name).read_text(encoding='utf-8')
        assert '!Window.IsActive(1141)' not in text, name
        assert '!$EXP[OSDCastShown]' in text, name
