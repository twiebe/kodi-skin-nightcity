"""Dialog margins (DESIGN.md, Dialogs): a dialog keeps 40 inside its frame to what you see, the
left edge of its text, the top of the kicker's (or heading's) caps, the bottom of its buttons
without their glow; on an axis where a key hint can stand inside the frame both sides keep 64,
while the key hints are shown. Switched off (nc.hints.off) the panel narrows to 40 there too, the
content stays where it is (DialogFrameSides), and the context menu's entries move to 40."""
import xml.etree.ElementTree as ET

import pytest

from conftest import ROOT
from navigation import load

GLOW = 10
MARGIN = 40
HINTS = 64
FRAMES = ('DialogFrame', 'DialogFrameSides')
OFF = {'nc.hints.off': True}
# DialogHeading: group top 8, its label 22 further down, 52 high, the caps centred in it: what
# you see starts 40 below the frame (measured)
HEADING_TOP = 8
# a kicker's caps sit about 10 below its group's top
KICKER_TOP = {'Custom_1180_News.xml': 30, 'Custom_1120_Onboarding.xml': 30, 'DialogKeyboard.xml': 30,
               'DialogSelect.xml': 30}

# dialog: the bottom row of buttons
DIALOGS = {
    'DialogConfirm.xml': '9000',
    'DialogSelect.xml': '9001',
    'DialogMediaSource.xml': '9001',
    'FileBrowser.xml': '9000',
    'SmartPlaylistRule.xml': '9000',
    'DialogSettings.xml': '9002',
    'DialogPVRChannelManager.xml': '9002',
    'DialogPVRGuideSearch.xml': '9002',
    'DialogAddonSettings.xml': '9002',
    'DialogKeyboard.xml': '9006',
    'DialogSubtitles.xml': '9003',
    'Custom_1180_News.xml': '1183',
    'Custom_1120_Onboarding.xml': '1140',
}
# dialog: (the control at the left edge, the one at the right edge, their glow); the dialogs
# where ← or → can stand inside the frame
SIDES = {
    'DialogSelect.xml': ('9001', '9001', GLOW),
    'DialogAddonSettings.xml': ('3', '5', GLOW),
    'Custom_1120_Onboarding.xml': ('1140', '1140', GLOW),
    'DialogTextViewer.xml': ('5', '60', 0),
}


def _frame(name):
    root = ET.parse(ROOT / '1080i' / name).getroot()
    for group in root.iter('control'):
        if group.get('type') == 'group' and any(
                c.tag == 'include' and (c.text or '').strip() in FRAMES for c in group):
            return group
    raise AssertionError(name)


def _path(frame, cid):
    """The controls from the frame down to the control cid."""
    def walk(node, trail):
        for child in node.findall('control'):
            if child.get('id') == cid:
                return trail + [child]
            found = walk(child, trail + [child])
            if found:
                return found
        return None
    found = walk(frame, [])
    assert found, cid
    return found


def _offset(trail, tag):
    return sum(int(c.findtext(tag) or 0) for c in trail)


@pytest.mark.parametrize('name', sorted(DIALOGS))
def test_buttons_end_40_above_the_frame(name):
    frame = _frame(name)
    cid = DIALOGS[name]
    trail = _path(frame, cid)
    bottom = _offset(trail, 'top') + int(trail[-1].findtext('height')) - GLOW
    assert int(frame.findtext('height')) - bottom == MARGIN, name


@pytest.mark.parametrize('name', sorted(SIDES))
def test_the_content_keeps_64_where_a_side_hint_can_stand(name):
    """Without the glow, the content starts 64 in and ends 64 before the right edge."""
    frame = _frame(name)
    left, right, glow = SIDES[name]
    trail = _path(frame, left)
    assert _offset(trail, 'left') + glow == HINTS, name
    trail = _path(frame, right)
    end = _offset(trail, 'left') + int(trail[-1].findtext('width')) - glow
    assert int(frame.findtext('width')) - end == HINTS, name


def _panel_inset(name, skin):
    """How far in the panel of the frame of `name` is drawn on each side (left, right), with the
    skin settings in `skin`: the images of LookPanel, the first controls of the frame group."""
    root = load(name, skin)
    width = {'DialogSelect.xml': '1148', 'DialogAddonSettings.xml': '1648',
             'DialogTextViewer.xml': '1448', 'Custom_1120_Onboarding.xml': '1480'}[name]
    frame = next(g for g in root.iter('control') if g.get('type') == 'group' and g.findtext('width') == width
                 and any((i.findtext('texture') or '') == 'ui/cut.png' for i in g.findall('control')))
    panel = [c for c in frame.findall('control') if c.get('type') == 'image'
             and (c.findtext('texture') or '').startswith('ui/cut')]
    assert len(panel) == 3, name
    insets = {(c.findtext('left'), c.findtext('right')) for c in panel}
    assert len(insets) == 1, name
    (left, right), = insets
    assert all(c.findtext('width') is None for c in panel), name
    return int(left), int(right)


@pytest.mark.parametrize('name', sorted(SIDES))
def test_the_frame_keeps_the_room_of_the_hints_while_they_show(name):
    assert _panel_inset(name, {}) == (0, 0)


@pytest.mark.parametrize('name', sorted(SIDES))
def test_without_the_key_hints_no_hint_margin_is_left(name):
    """The panel narrows by the hints' room on both sides: 40 to the content, as on every side;
    the content stays where it is, so the panel stays centred on it."""
    left, right = _panel_inset(name, OFF)
    assert (HINTS - left, HINTS - right) == (MARGIN, MARGIN), name


def _heading_left(name, skin):
    """The heading's left in the frame: its group's left and DialogHeading's 40."""
    root = load(name, skin)
    for group in root.iter('control'):
        inner = [c for c in group.findall('control') if c.get('type') == 'group'
                 and any(l.get('id') in ('1', '2') and l.findtext('font') == 'font_title'
                         for l in c.findall('control'))]
        if inner:
            return int(group.findtext('left') or 0) + int(inner[0].findtext('left'))
    raise AssertionError(name)


@pytest.mark.parametrize('name', ['DialogAddonSettings.xml', 'DialogTextViewer.xml'])
def test_the_heading_keeps_40_to_the_narrowed_frame(name):
    """The heading stands 40 in from the frame; without the hints the frame is 24 further in."""
    assert _heading_left(name, {}) == MARGIN
    assert _heading_left(name, OFF) == MARGIN + HINTS - MARGIN


def test_the_context_menu_keeps_the_dialogs_margins():
    """The entries 64 in on the sides of the Left and Right hints, 40 without the key hints, and 40
    above; its frame is as wide as the control Kodi measures the menu by."""
    def geometry(skin):
        root = load('DialogContextMenu.xml', skin)
        controls = {c.get('id'): c for c in root.iter('control') if c.get('id')}
        width, entries = int(controls['999'].findtext('width')), controls['996']
        frames = {int(g.findtext('width')) for g in _menu_frames(root)}
        assert frames == {width}
        left = int(entries.findtext('left')) + GLOW
        return left, width - left - (int(entries.findtext('width')) - 2 * GLOW), int(entries.findtext('top')) + GLOW
    assert geometry({}) == (HINTS, HINTS, MARGIN)
    assert geometry(OFF) == (MARGIN, MARGIN, MARGIN)


def _menu_frames(root):
    """The context menu's frames: groups around the images of LookPanel."""
    return [g for g in root.iter('control') if g.get('type') == 'group'
            and any((i.findtext('texture') or '') == 'ui/cut.png' for i in g.findall('control'))]


def test_the_context_menu_has_a_frame_for_each_number_of_entries():
    """Kodi stretches 999 alone: to its height less the grouplist's most and plus the entries. The
    frame for n entries is that high and shows for n entries only, the last where the menu scrolls."""
    root = load('DialogContextMenu.xml')
    controls = {c.get('id'): c for c in root.iter('control') if c.get('id')}
    row = int(controls['1000'].findtext('height')) - 2 * GLOW
    most = int(controls['996'].find('height').get('max'))
    frames = _menu_frames(root)
    assert most == len(frames) * row + 2 * GLOW
    for n, frame in enumerate(frames, 1):
        assert int(frame.findtext('height')) == int(controls['999'].findtext('height')) - most + n * row + 2 * GLOW
        assert int(frame.findtext('height')) == 2 * MARGIN + n * row
        shown = 'Control.IsVisible({})'.format(1000 + n)
        shown += '' if n == len(frames) else ' + !Control.IsVisible({})'.format(1001 + n)
        assert frame.findtext('visible') == shown
        panel = [c.find('texture').get('colordiffuse') for c in frame.findall('control') if c.get('type') == 'image']
        assert panel == ['bg', 'surface', 'border_dim']


def test_side_hints_stand_where_64_was_kept():
    """A dialog with an in-frame ← or → hint is one of SIDES."""
    for path in sorted((ROOT / '1080i').glob('*.xml')):
        text = path.read_text(encoding='utf-8')
        if 'DialogFrame' in text and ('LevelHintLeft' in text or 'LevelHintRight' in text) \
                and path.name != 'DialogContextMenu.xml' and not path.name.startswith('Includes'):
            assert path.name in SIDES, path.name


def test_dialog_heading_puts_the_caps_40_below_the_frame():
    root = ET.parse(ROOT / '1080i' / 'Includes_Dialogs.xml').getroot()
    inc = next(i for i in root.iter('include') if i.get('name') == 'DialogHeading')
    group = inc.find('definition/control')
    assert (group.findtext('left'), group.findtext('top')) == ('40', str(HEADING_TOP))


def test_the_kickers_of_the_own_dialogs_stand_40_below_the_frame():
    frame = _frame('Custom_1180_News.xml')
    (group,) = [c for c in frame.findall('control') if c.get('type') == 'group'
                and any(i.get('content') == 'Kicker' for i in c.findall('include'))]
    assert group.findtext('top') == str(KICKER_TOP['Custom_1180_News.xml'])
    # the tour's kicker is the include itself
    frame = _frame('Custom_1120_Onboarding.xml')
    (kicker,) = [i for i in frame.findall('include') if i.get('content') == 'Kicker']
    top = {p.get('name'): p.get('value') for p in kicker.findall('param')}['top']
    assert top == str(KICKER_TOP['Custom_1120_Onboarding.xml'])


def test_the_keyboard_heading_is_a_kicker():
    """Kodi sets the heading text into control 311 and drops any [UPPERCASE] of the label, so the
    kicker's look is written out here with a font that sets the caps itself."""
    frame = _frame('DialogKeyboard.xml')
    (head,) = [c for c in _path(frame, '311')]
    assert head.findtext('font') == 'font_caps_small_upper'
    assert head.findtext('textcolor') == 'accent2'
    assert (head.findtext('left'), head.findtext('top')) == (str(MARGIN), str(KICKER_TOP['DialogKeyboard.xml']))
    assert not (head.findtext('label') or '').strip()


def test_the_select_heading_is_a_kicker():
    """Kodi sets the heading text into control 1 of the select dialog, as in the keyboard: the
    kicker's look written out with the font that sets the caps itself, 40 below the frame and
    64 from its left edge (the hints' room)."""
    frame = _frame('DialogSelect.xml')
    trail = _path(frame, '1')
    head = trail[-1]
    assert head.findtext('font') == 'font_caps_small_upper'
    assert head.findtext('textcolor') == 'accent2'
    assert sum(int(c.findtext('left') or 0) for c in trail) == HINTS
    assert sum(int(c.findtext('top') or 0) for c in trail) == KICKER_TOP['DialogSelect.xml']
    assert not (head.findtext('label') or '').strip()


def test_the_rule_is_written_down():
    design = (ROOT / 'DESIGN.md').read_text(encoding='utf-8')
    assert '## Dialogs' in design
    assert design.index('## Dialogs') < design.index('## What the colours say')
