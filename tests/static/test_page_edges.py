"""Page edges (DESIGN.md, Sizes and edges): a page keeps 64 on both sides, what it shows lies
between x 64 and 1856. The panels in the top right (notifications, the progress and volume toasts,
the quick menu) end at 1856 too, where the clock ends. Their frame is their group, so the group's
right edge is the frame's; the content keeps its inset inside it."""
import pytest

from conftest import ROOT, parse

from navigation import load

RIGHT = 1856
# window: (the group that holds the frame, its width)
PANELS = {
    'DialogNotification.xml': (None, 640),
    'DialogExtendedProgressBar.xml': (None, 640),
    'DialogVolumeBar.xml': (None, 540),
    'Custom_1170_QuickMenu.xml': ('1200', 640),
    'Home.xml': ('9180', 640),
}


def panel(name):
    root = load(name)
    cid = PANELS[name][0]
    for group in root.iter('control'):
        if group.get('type') == 'group' and (group.get('id') == cid if cid else True):
            return group
    raise AssertionError(name)


@pytest.mark.parametrize('name', sorted(PANELS))
def test_the_panel_ends_at_the_page_edge(name):
    group = panel(name)
    right = int(group.findtext('left')) + int(group.findtext('width'))
    assert right == RIGHT, (name, right)
    assert int(group.findtext('width')) == PANELS[name][1]


def _stats():
    tree = parse(ROOT / '1080i' / 'Includes_Player.xml')
    return next(i for i in tree.iter('include') if i.get('name') == 'StatsForNerds').find('control')


def test_stats_for_nerds_plate_sits_on_the_page_edges():
    """The plate over the video is 64 to 1856; its content keeps the 24 inset (88)."""
    group = _stats()
    plate = group.find('control[@type="image"]')
    left = int(group.findtext('left')) + int(plate.findtext('left'))
    assert (left, left + int(plate.findtext('width'))) == (64, RIGHT)
    assert int(group.findtext('left')) == 64 + 24
    columns = [c for c in group.findall('control') if c.get('type') == 'grouplist' and c.findtext('orientation') == 'vertical']
    assert len(columns) == 3
    assert len({c.findtext('width') for c in columns}) == 1
    # the three columns and their gaps fill the content, edge to edge
    lefts = [int(c.findtext('left')) for c in columns]
    assert lefts[0] == 0 and lefts[2] + int(columns[2].findtext('width')) == RIGHT - 24 - (64 + 24)
    assert lefts[1] - lefts[0] == lefts[2] - lefts[1]


def test_seek_bar_info_is_hidden_under_the_stats_plate():
    """The plate covers whole blocks: the poster, title and plot give way to it, never half of them."""
    tree = parse(ROOT / '1080i' / 'Includes_Player.xml')
    details = next(i for i in tree.iter('include') if i.get('name') == 'PlayerDetails')
    group = details.find('definition/control')
    assert '!Window.IsVisible(playerprocessinfo)' in [v.text for v in group.findall('visible')]
