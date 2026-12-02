"""Page edges (DESIGN.md, Sizes and edges): a page keeps 64 on both sides, what it shows lies
between x 64 and 1856. The panels in the top right (notifications, the progress and volume toasts,
the quick menu) end at 1856 too, where the clock ends. Their frame is their group, so the group's
right edge is the frame's; the content keeps its inset inside it."""
import pytest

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
