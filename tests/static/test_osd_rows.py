"""The track panels of the OSD (subtitles 651, audio 652, video 653) show while their button or
the panel has the focus. The chapter and cast rows below the controls open as dialogs over the
OSD, which keeps its focus on the button: the panels hide with the controls then."""
import xml.etree.ElementTree as ET

import pytest

from conftest import ROOT, parse
from navigation import load

ROWS_HIDDEN = ('!$EXP[OSDChaptersShown]', '!$EXP[OSDCastShown]')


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


CHAPTERS_SHOWN = ('Window.IsActive(videobookmarks) | !String.IsEmpty(Window(Home).Property(nc.osd.leave))'
                  ' | !String.IsEmpty(Window(Home).Property(nc.osd.chapters))')


def test_chapter_panel_leaving_keeps_the_osd_hidden():
    """Back in the chapter panel closes it at once and the OSD a frame later; Down opens the cast
    row a frame after the panel closed. In between the plot, title, cover and finish time came
    up. Hidden while the panel is up, the OSD leaves with it (nc.osd.leave) or the cast row
    opened from it comes or goes (nc.osd.chapters)."""
    exp = {e.get('name'): e.text for e in parse(ROOT / '1080i' / 'Includes_Player.xml').iter('expression')}
    assert exp['OSDChaptersShown'] == CHAPTERS_SHOWN
    for name in ('VideoOSD.xml', 'Includes_Player.xml'):
        text = (ROOT / '1080i' / name).read_text(encoding='utf-8')
        assert '!Window.IsActive(videobookmarks)' not in text, name
        assert '!Window.IsVisible(videobookmarks)' not in text, name
    # cleared when the next OSD opens, and once the seek bar dialog (300 ms close, after the
    # OSD's) is gone: never while what it hides still fades out
    osd = parse(ROOT / '1080i' / 'VideoOSD.xml')
    assert 'ClearProperty(nc.osd.leave,home)' in [a.text for a in osd.findall('onload')]
    seek = parse(ROOT / '1080i' / 'DialogSeekBar.xml')
    assert 'ClearProperty(nc.osd.leave,home)' in [a.text for a in seek.findall('onunload')]


def test_stats_hide_under_the_cast_row():
    """Down from Stats opens the cast row; the OSD keeps its focus on Stats, so the stats for
    nerds (shown while it has the focus) stayed up under the row."""
    osd = load('VideoOSD.xml')
    group = next(c for c in osd.iter('control')
                 if any(v.text == 'Control.HasFocus(609)' or (v.text or '').startswith('Control.HasFocus(609) +')
                        for v in c.findall('visible')))
    assert group.findtext('visible') == 'Control.HasFocus(609) + !$EXP[OSDCastShown]'


def test_seek_bar_times_wait_for_closing_dialogs():
    """The remaining time and the hint over the bare video show once the info or the stats dialog
    is gone, not as soon as it starts to fade out with the seek bar."""
    text = (ROOT / '1080i' / 'DialogSeekBar.xml').read_text(encoding='utf-8')
    assert '!Window.IsActive(fullscreeninfo)' not in text
    assert '!Window.IsActive(playerprocessinfo)' not in text
    assert '!Window.IsVisible(videoosd) + !Window.IsVisible(fullscreeninfo)' in text
    assert '!Window.IsVisible(videoosd) + !Window.IsVisible(playerprocessinfo)' in text


def test_remaining_time_stays_hidden_while_a_person_opens_from_the_cast_row():
    """A person opened from the cast row closes the row and the OSD, and the OSD is gone a little
    before the seek bar dialog is: the remaining time (visible while the OSD is not) came up at
    full brightness for about 70 ms, bottom right. It waits on OSDCastShown like the OSD does."""
    seek = parse(ROOT / '1080i' / 'DialogSeekBar.xml')
    label = next(c for c in seek.iter('control')
                 if 'Player.TimeRemaining' in (c.findtext('label') or ''))
    assert '!$EXP[OSDCastShown]' in label.findtext('visible')


def test_info_stays_visible_while_the_seek_bar_closes():
    """The info closes in 150 ms, the seek bar dialog under it in 300 (DialogSeekBar.xml): the
    info counts as visible for 300 ms, with nothing more on screen, so the remaining time does
    not come up in place of "ends at"."""
    info = parse(ROOT / '1080i' / 'DialogFullScreenInfo.xml')
    close = next(a for a in info.findall('animation') if a.get('type') == 'WindowClose' or a.text == 'WindowClose')
    effects = [(e.get('start'), e.get('end'), e.get('time')) for e in close.findall('effect')]
    assert effects == [('100', '0', 'WindowFadeTime'), ('100', '100', '300')]


def test_player_details_hide_under_the_stats():
    """The stats for nerds cover what plays; when they go (with the OSD, under the cast row) it
    faded out in sight. Hidden while Stats has the focus of the OSD."""
    seek = load('DialogSeekBar.xml')
    group = next(c for c in seek.iter('control') if any('OSDChaptersShown' in (v.text or '') for v in c.findall('visible')))
    assert '![Window.IsVisible(videoosd) + Integer.IsEqual(System.CurrentControlId,609)]' in [v.text for v in group.findall('visible')]


def test_info_line_gives_way_to_the_seek_bubble():
    """The info key's line (title and tags) stands in the seek bubble's lane. While the bubble
    shows, the line fades out and comes back after it: one condition (SeekBubbleShown) on the
    group's own visible, shared with SeekBubbles so they cannot drift; nothing inside repeats it."""
    info = parse(ROOT / '1080i' / 'DialogFullScreenInfo.xml')
    group = next(c for c in info.iter('control') if c.get('type') == 'group'
                 and any('SeekBubbleShown' in (v.text or '') for v in c.findall('visible')))
    assert [v.text for v in group.findall('visible')] == ['!$EXP[SeekBubbleShown]']
    assert [a.get('effect') for a in group.findall('animation') if a.text == 'VisibleChange'] == ['fade']
    assert len(group.findall('control')) == 2 and all(c.get('type') == 'grouplist' for c in group.findall('control'))
    assert 'SeekBubbleShown' not in ''.join(
        ET.tostring(c, encoding='unicode') for c in group.iter('control') if c is not group)
    player = (ROOT / '1080i' / 'Includes_Player.xml').read_text(encoding='utf-8')
    assert '<expression name="SeekBubbleShown">Player.Seeking | Player.HasPerformedSeek(3) | !String.IsEmpty(Player.SeekNumeric)</expression>' in player
    bubbles = parse(ROOT / '1080i' / 'Includes_Player.xml')
    shown = next(i for i in bubbles.iter('include') if i.get('name') == 'SeekBubbles').find('control')
    assert shown.findtext('visible') == '$EXP[SeekBubbleShown]'
