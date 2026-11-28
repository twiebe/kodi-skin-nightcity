"""Dialog margins (DESIGN.md, Dialogs): a dialog keeps 40 inside its frame to what you see, the
left edge of its text, the top of the kicker's (or heading's) caps, the bottom of its buttons
without their glow; on an axis where a key hint can stand inside the frame both sides keep 64."""
import xml.etree.ElementTree as ET

import pytest

from conftest import ROOT

GLOW = 10
MARGIN = 40
HINTS = 64
# the tour: hints on all four edges, OK at its bottom inside the frame
BOTTOM = {'Custom_1120_Onboarding.xml': HINTS}
# DialogHeading: group top 8, its label 22 further down, 52 high, the caps centred in it: what
# you see starts 40 below the frame (measured)
HEADING_TOP = 8
# a kicker's caps sit about 10 below its group's top
KICKER_TOP = {'Custom_1180_News.xml': 30, 'Custom_1120_Onboarding.xml': 54}

# dialog: the bottom row of buttons
DIALOGS = {
    'DialogConfirm.xml': '9000',
    'DialogSelect.xml': '9001',
    'DialogMediaSource.xml': '9001',
    'FileBrowser.xml': '9000',
    'SmartPlaylistRule.xml': '9000',
    'DialogSettings.xml': '9002',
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
                c.tag == 'include' and (c.text or '').strip() == 'DialogFrame' for c in group):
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
    assert int(frame.findtext('height')) - bottom == BOTTOM.get(name, MARGIN), name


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
    # the tour's kicker is the include itself; its caps 64 below the frame, as hints stand
    # on all its edges
    frame = _frame('Custom_1120_Onboarding.xml')
    (kicker,) = [i for i in frame.findall('include') if i.get('content') == 'Kicker']
    top = {p.get('name'): p.get('value') for p in kicker.findall('param')}['top']
    assert top == str(KICKER_TOP['Custom_1120_Onboarding.xml'])


def test_the_rule_is_written_down():
    design = (ROOT / 'DESIGN.md').read_text(encoding='utf-8')
    assert '## Dialogs' in design
    assert design.index('## Dialogs') < design.index('## What the colours say')
