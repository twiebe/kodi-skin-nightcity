"""Sizes and edges (DESIGN.md): a library's side column, the focused title's art, its text and the
menu of pills under them, has one left edge, the visual edge of the pills, in the video and the
music library alike. Kodi's menu of view and sort (9060) is pills like the library's (MyVideoNav
9070), its last pill level with the list's last row."""
import pytest

from navigation import load
from test_rows import GLOW

EDGE = 1431  # the visual left edge of the column (MyVideoNav 9070, Custom_1110_Library 5100)
PILL_WIDTH = 439  # visual
PILL_HEIGHT = 74  # PillButton
GAP = 24  # between the description and the first pill, visually

# window: (the menu's ids in order, width of the pane's text)
MENUS = {'MyMusicNav.xml': (['2', '3', '4', '9061'], 439),
         'MyVideoNav.xml': (['2', '3', '4', '9061'], 360)}
# the filter of a plugin that filters itself (test_plugin_filter.py): its pill takes the plot's place
PLUGIN_FILTER = 'String.IsEmpty(Container.Property(filter.groups))'


def _parents(root):
    return {child: parent for parent in root.iter() for child in parent}


def _offset(root, el):
    """Left and top of el in the window: its own and every group's above it added up."""
    parents = _parents(root)
    left = top = 0
    while el is not None and el is not root:
        if el.tag == 'control':
            assert parents.get(el) is None or parents[el].get('type') != 'grouplist', \
                'grouplists stack their controls: compute those apart'
            for name in ('left', 'top'):
                text = el.findtext(name) or '0'
                assert text.lstrip('-').isdigit(), (name, text, el.get('type'), el.get('id'))
            left += int(el.findtext('left') or 0)
            top += int(el.findtext('top') or 0)
        el = parents.get(el)
    return left, top


def _number(el, name):
    text = el.findtext(name)
    assert text and text.isdigit(), (name, text, el.get('type'), el.get('id'))
    return int(text)


def _control(root, cid):
    return next(c for c in root.iter('control') if c.get('id') == cid)


def _pane(root):
    """The detail pane next to the list: the focused item's art and text."""
    return next(c for c in root.iter('control') if c.get('type') == 'group'
                and (c.findtext('visible') or '').startswith('Control.IsVisible(50) + !ListItem.IsParentFolder'))


def _last_row_bottom(root):
    """The visual bottom of the list's last whole row: the plain focused layout's glow, 10 in."""
    lst = _control(root, '50')
    layout = next(f for f in lst.findall('focusedlayout') if f.get('condition') is None)
    rows = _number(lst, 'height') // int(layout.get('height'))
    glow = next(i for i in layout.iter('control') if i.get('type') == 'image'
                and 'cut_btn_glow' in (i.findtext('texture') or ''))
    trail_top = 0
    parents = _parents(layout)
    el = glow
    while el is not layout:
        trail_top += int(el.findtext('top') or 0)
        el = parents[el]
    item_top = _number(lst, 'top') + (rows - 1) * int(layout.get('height'))
    return item_top + trail_top + _number(glow, 'height') - GLOW


def _menu_boxes(root, plugin_filter=True):
    """(left, top, right, bottom) of each pill of the menu as you see it, all pills shown (but a
    plugin's filter without PLUGIN_FILTER): a vertical grouplist aligned right stacks them from
    its bottom."""
    menu = _control(root, '9060')
    assert menu.findtext('orientation') in (None, 'vertical')
    assert menu.findtext('align') == 'right', 'the last pill at the bottom'
    pills = [p for p in menu.findall('control') if plugin_filter or 'PluginFilterable' not in (p.findtext('visible') or '')]
    gap = int(menu.findtext('itemgap') or 0)
    left, top = _number(menu, 'left'), _number(menu, 'top')
    bottom = top + _number(menu, 'height')
    stack = sum(_number(p, 'height') for p in pills) + gap * (len(pills) - 1)
    assert stack <= _number(menu, 'height'), 'the pills fit the grouplist'
    boxes, y = [], bottom - stack
    for pill in pills:
        height = _number(pill, 'height')
        boxes.append((left + GLOW, y + GLOW, left + _number(pill, 'width') - GLOW, y + height - GLOW))
        y += height + gap
    return boxes


@pytest.mark.parametrize('name', sorted(MENUS))
def test_kodis_menu_is_a_column_of_pills(name):
    root = load(name)
    menu = _control(root, '9060')
    ids, _ = MENUS[name]
    assert [c.get('id') for c in menu.findall('control')] == ids
    for pill in menu.findall('control'):
        assert pill.get('type') == 'button', (pill.get('id'), pill.get('type'))
        assert pill.findtext('font') == 'font_caps_pill', pill.get('id')
        assert _number(pill, 'height') == PILL_HEIGHT, pill.get('id')
    assert menu.findtext('itemgap') == '-4', 'as the library menu (MyVideoNav 9070)'
    # Kodi labels 2 and 3 itself; the direction as in the library's list
    for cid in ('2', '3'):
        assert not menu.find("control[@id='{}']".format(cid)).findtext('label'), cid
    assert menu.find("control[@id='4']").findtext('label') == '$VAR[VideoNavDirectionLabel]'


@pytest.mark.parametrize('name', sorted(MENUS))
def test_the_pills_share_the_columns_edge(name):
    for box in _menu_boxes(load(name)):
        assert box[0] == EDGE, box
        assert box[2] - box[0] == PILL_WIDTH, box


@pytest.mark.parametrize('name', sorted(MENUS))
def test_the_last_pill_is_level_with_the_lists_last_row(name):
    root = load(name)
    assert _menu_boxes(root)[-1][3] == _last_row_bottom(root)


@pytest.mark.parametrize('name', sorted(MENUS))
def test_the_panes_art_and_text_start_at_the_columns_edge(name):
    root = load(name)
    pane = _pane(root)
    _, width = MENUS[name]
    art = next(i for i in pane.iter('control') if i.get('type') == 'image' and i.findtext('width') == '360')
    assert _offset(root, art)[0] == EDGE
    texts = [c for c in pane.iter('control') if c.get('type') in ('label', 'textbox')]
    assert {c.get('type') for c in texts} == {'label', 'textbox'}
    for text in texts:
        assert _offset(root, text)[0] == EDGE, text.get('type')
        visible = ''.join(t.text or '' for t in _ancestors_visible(root, text))
        if 'Control.HasFocus(5200)' in visible and '!Control.HasFocus(5200)' not in visible:
            continue  # narrow while the bar's cursor has the focus (test_music_bar.py)
        assert _number(text, 'width') == width, text.get('type')


def _ancestors_visible(root, el):
    parents = _parents(root)
    found = []
    while el is not None:
        found.extend(el.findall('visible'))
        el = parents.get(el)
    return found


@pytest.mark.parametrize('name', sorted(MENUS))
def test_the_description_ends_clear_of_the_pills(name):
    root = load(name)
    for box in [c for c in _pane(root).iter('control') if c.get('type') == 'textbox']:
        first = _menu_boxes(root, box.findtext('visible') != PLUGIN_FILTER)[0]
        bottom = _offset(root, box)[1] + _number(box, 'height')
        # a box is a little deeper than its lines, for what hangs under the last one
        assert bottom <= first[1] - GAP + 2, (bottom, first)
