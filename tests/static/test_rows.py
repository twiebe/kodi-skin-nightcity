"""Sizes and edges (DESIGN.md): controls side by side in one row are equally tall, a pill next to
a field takes the field's height, and both share top and bottom edges. Boxes are visual: the rect
of the control inset by the glow Kodi draws in its padded textures."""
import xml.etree.ElementTree as ET

import pytest

from conftest import ROOT
from navigation import load

GLOW = 10


def _trail(node, cid):
    """The controls from `node` down to the control cid (the control last)."""
    for child in node:
        if child.tag == 'control' and child.get('id') == cid:
            return [child]
        found = _trail(child, cid)
        if found:
            return ([child] if child.tag == 'control' else []) + found
    return None


def visual_box(root, cid):
    """(left, top, right, bottom) of the control cid as you see it: the groups' lefts and tops
    added up down to it, the glow taken off each side. The right edge is None for an auto width.
    Grouplists are not handled."""
    trail = _trail(root, cid)
    assert trail, cid
    left = sum(int(c.findtext('left') or 0) for c in trail)
    top = sum(int(c.findtext('top') or 0) for c in trail)
    width = trail[-1].findtext('width')
    height = int(trail[-1].findtext('height'))
    return left + GLOW, top + GLOW, (left + int(width) - GLOW if width.isdigit() else None), top + height - GLOW


# window: rows of controls side by side, left to right, as ids
ROWS = {'Home.xml': [('9750', '9776')]}


@pytest.mark.parametrize('name,row', [(n, r) for n, rows in ROWS.items() for r in rows])
def test_controls_in_a_row_are_equally_tall(name, row):
    root = load(name)
    boxes = [visual_box(root, cid) for cid in row]
    assert len({b[1] for b in boxes}) == 1, ('top', row, boxes)
    assert len({b[3] for b in boxes}) == 1, ('bottom', row, boxes)


def test_the_clear_pill_stands_24_right_of_the_search_field():
    root = load('Home.xml')
    field, pill = visual_box(root, '9750'), visual_box(root, '9776')
    assert pill[0] - field[2] == 24


def _keyboard_right_edges():
    """{what: visual right edge in the frame} of the keyboard's edit field, its key rows, its
    function row and its Done/Cancel row. The rows are grouplists: the keys' widths and the gap."""
    root = load('DialogKeyboard.xml')
    edges = {}
    field = visual_box(root, '312')
    edges['edit'] = field[2] + GLOW  # the edit's texture is not padded: its rect is what you see
    frame = next(g for g in root.iter('control') if g.get('type') == 'group' and g.findtext('width') in ('1060', '1080'))
    for gid in ('9001', '9002', '9003', '9004', '9005', '9006'):
        row = next(c for c in frame.iter('control') if c.get('id') == gid)
        widths = [int(c.findtext('width')) for c in row.findall('control')]
        used = sum(widths) + int(row.findtext('itemgap')) * (len(widths) - 1)
        left = int(row.findtext('left'))
        if row.findtext('align') == 'right':
            left += int(row.findtext('width')) - used
        edges[gid] = left + used - GLOW
    return edges, int(frame.findtext('width'))


def test_the_keyboard_rows_share_one_right_edge():
    edges, _ = _keyboard_right_edges()
    assert len(set(edges.values())) == 1, edges


def test_the_keyboard_keeps_40_right_of_its_rows():
    edges, width = _keyboard_right_edges()
    assert width - edges['9001'] == 40


def test_the_first_home_tab_starts_at_the_page_edge():
    """The top menu's first tab: its pill, not its padded rect, starts at 64 like the head and the rows
    (owner D4). The three gaps before it are 44 wide with a gap of -20 between."""
    root = ET.parse(ROOT / '1080i' / 'Includes_Look.xml').getroot()
    left = int(next(c.text for c in root.iter('constant') if c.get('name') == 'LookMenuLeft'))
    menu = next(i for i in ET.parse(ROOT / '1080i' / 'Includes_Home.xml').getroot().iter('include') if i.get('name') == 'MainMenu')
    group = next(g for g in menu.iter('control') if g.get('id') == '9100')
    assert group.findtext('itemgap') == '-20'
    lead = []
    for inc in group.findall('include'):
        if inc.get('content') == 'MenuButton':
            break
        if inc.get('content') == 'TabGap':
            lead.append(int(next(p.get('value') for p in inc.findall('param') if p.get('name') == 'width')))
    assert lead == [44, 44, 44]
    assert left + sum(lead) - 20 * len(lead) + GLOW == 64


SEARCH_GAP = 36  # the field's visual bottom to the RECENT heading, the page's gap between blocks


def test_search_results_start_the_page_gap_under_the_recent_terms():
    """The rows of the results do not hang on LookPageRowsTop (the other pages' rows): their
    heading stands 36 under the recent terms, and 36 under the field with no terms (the group
    around the rows slides up then)."""
    root = load('Home.xml')
    rows = next(c for c in root.iter('control') if c.get('id') == '9710')
    assert rows.findtext('top').isdigit()  # not LookPageRowsTop
    heading = next(c for c in next(g for g in root.iter('control') if g.get('id') == '9711').iter('control')
                   if c.get('type') == 'label').findtext('top')
    header = int(rows.findtext('top')) + int(heading)
    terms = visual_box(root, '9750')
    recent = next(c for c in root.iter('control') if c.get('id') == '9770')
    terms_bottom = int(recent.findtext('top')) + int(recent.findtext('height'))
    assert header - terms_bottom == SEARCH_GAP
    wrapper = next(g for g in root.iter('control') if g.get('type') == 'group' and rows in list(g))
    slide = next(a for a in wrapper.findall('animation') if a.get('type') == 'Conditional')
    assert 'nc.search.recent.1' in slide.get('condition')
    shift = int(slide.find('effect').get('end').split(',')[1])
    assert header + shift - terms[3] == SEARCH_GAP


# the player's pill rows: window, grouplist id. The pages' pills stand 16 apart (itemgap -4).
PLAYER_PILL_ROWS = [('VideoOSD.xml', '600'), ('VideoOSD.xml', '620'), ('MusicOSD.xml', '600'),
                    ('MusicOSD.xml', '620'), ('Custom_1151_NextEpisode.xml', '1153'),
                    ('Custom_1155_SkipSegment.xml', '1157')]
PAGE_PILL_GAP = 16


@pytest.mark.parametrize('name,gid', PLAYER_PILL_ROWS)
def test_the_players_pills_stand_as_far_apart_as_the_pages(name, gid):
    """Neighbouring buttons overlap by their glow (2 x 10) less the itemgap: the visual gap."""
    row = next(c for c in load(name).iter('control') if c.get('id') == gid)
    assert 2 * GLOW + int(row.findtext('itemgap')) == PAGE_PILL_GAP
