"""Sizes and edges (DESIGN.md): controls side by side in one row are equally tall, a pill next to
a field takes the field's height, and both share top and bottom edges. Boxes are visual: the rect
of the control inset by the glow Kodi draws in its padded textures."""
import pytest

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
