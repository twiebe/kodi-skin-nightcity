"""Buttons under a list close its round (DESIGN.md Navigation): Down on the last row goes to the
buttons, Down on the buttons to the first row, Up on the first row to the buttons, Up on the
buttons to the last row.

Kodi moves a list's focus to its onup or ondown only at the list's end (CGUIBaseContainer::OnUp,
CGUIControlGroupList::AddControl gives the first and last child the grouplist's own). Back on a
container `SetFocus(id,9999,absolute)` lands on its last item (Kodi clamps the position to it)
and `SetFocus(id,0,absolute)` on its first; a grouplist of rows (Kodi's settings) takes the focus
and then `Action(LastPage)` or `Action(FirstPage)`, which CGUIControlGroupList handles on Kodi 21
and 22."""
import xml.etree.ElementTree as ET

from conftest import ROOT
from navigation import load


def _controls(name):
    return {c.get('id'): c for c in load(name).iter('control') if c.get('id')}


def _actions(control, side):
    return [(a.get('condition') or '', (a.text or '').strip()) for a in control.findall(side)]


def _items(cid, condition):
    """A list without items takes no focus (test_setfocus_items.py): the buttons keep it."""
    items = 'Integer.IsGreater(Container({}).NumItems,0)'.format(cid)
    return condition + ' + ' + items if condition else items


def last(cid, condition=''):
    return [(_items(cid, condition), 'SetFocus({},9999,absolute)'.format(cid))]


def first(cid, condition=''):
    return [(_items(cid, condition), 'SetFocus({},0,absolute)'.format(cid))]


def rows_last(cid, condition=''):
    return [(condition, 'SetFocus({})'.format(cid)), (condition, 'Action(LastPage)')]


def rows_first(cid, condition=''):
    return [(condition, 'SetFocus({})'.format(cid)), (condition, 'Action(FirstPage)')]


SELECT_OK = 'Window(Home).Property(nc.select.ok)'
FOLDER = 'String.IsEqual({},folder)'.format(SELECT_OK)
# the skin's filter dialogs go to their one OK (a multi-select's is Kodi's 5), the folder dialogs
# of a custom row to their Cancel, Kodi's own selects to their row of buttons
SELECT_BUTTONS = [
    ('String.IsEmpty({})'.format(SELECT_OK), '9001'),
    ('!String.IsEmpty({}) + $EXP[SelectMulti]'.format(SELECT_OK), '5'),
    ('!String.IsEmpty({}) + !$EXP[SelectMulti] + !{}'.format(SELECT_OK, FOLDER), '9'),
    (FOLDER, '15'),
]


def test_the_select_dialogs_round():
    controls = _controls('DialogSelect.xml')
    for lid in ('3', '6'):
        assert _actions(controls[lid], 'ondown') == SELECT_BUTTONS, lid
        assert _actions(controls[lid], 'onup') == SELECT_BUTTONS, lid
    buttons = controls['9001']
    assert _actions(buttons, 'onup') == last('6', 'Control.IsVisible(6)') + last('3', '!Control.IsVisible(6)')
    assert _actions(buttons, 'ondown') == first('6', 'Control.IsVisible(6)') + first('3', '!Control.IsVisible(6)')
    # Left and Right go along the buttons and wrap
    assert _actions(buttons, 'onleft') == [] and _actions(buttons, 'onright') == []


def test_a_multi_select_is_told_by_its_ok():
    """Kodi shows its button 5 in single selects too (Add art type 13516, Manual 413, New set
    20468, GUIDialogVideoInfo.cpp, MusicInfoScanner.cpp); a multi-select labels it OK (186,
    CGUIDialogSelect::OnInitWindow). Only there Left takes the choice through it and Right stays."""
    root = ET.parse(ROOT / '1080i' / 'Includes_Dialogs.xml').getroot()
    (exp,) = [e for e in root.iter('expression') if e.get('name') == 'SelectMulti']
    assert exp.text == 'Control.IsVisible(5) + String.IsEqual(Control.GetLabel(5),$LOCALIZE[186])'
    text = (ROOT / '1080i' / 'DialogSelect.xml').read_text(encoding='utf-8')
    assert 'IsVisible(5)' not in text


def test_right_takes_the_choice_in_every_select():
    """Right on a list of choices acts as OK, in Kodi's own selects too; a multi-select (Kodi's
    OK 5 shown) keeps Right where it is, the buttons are reached through the round. A Right still
    held from the context menu waits (test_context_levels.py)."""
    controls = _controls('DialogSelect.xml')
    for lid in ('3', '6'):
        (_, held), (condition, right), _ = _actions(controls[lid], 'onright')
        assert held == 'SetProperty(nc.menu.held,1,home)' and right == 'Action(Select)', lid
        assert condition.startswith('!$EXP[SelectMulti] + [String.IsEmpty(Window(Home).Property(nc.menu.held)) | '), lid


def test_the_file_browser_round():
    controls = _controls('FileBrowser.xml')
    for lid in ('450', '451'):
        assert _actions(controls[lid], 'ondown') == [('', '9000')], lid
        assert _actions(controls[lid], 'onup') == [('', '9000')], lid
    buttons = controls['9000']
    assert _actions(buttons, 'onup') == last('451', 'Control.IsVisible(451)') + last('450', '!Control.IsVisible(451)')
    assert _actions(buttons, 'ondown') == first('451', 'Control.IsVisible(451)') + first('450', '!Control.IsVisible(451)')


def test_the_add_on_settings_round():
    """The settings (5) and their buttons; the categories (3) beside them are a column without
    buttons under them and simply wrap."""
    controls = _controls('DialogAddonSettings.xml')
    assert _actions(controls['5'], 'ondown') == [('', '9002')]
    assert _actions(controls['5'], 'onup') == [('', '9002')]
    assert _actions(controls['9002'], 'onup') == rows_last('5')
    assert _actions(controls['9002'], 'ondown') == rows_first('5')
    assert _actions(controls['3'], 'onup') == [] and _actions(controls['3'], 'ondown') == []


BLOCK = '$EXP[RewindSettingsBlock]'


def test_the_settings_dialog_round():
    """Kodi's list 5, the skin's block of jump back picks (9100) where it shows, the buttons, back
    to Kodi's first row. Kodi's list takes the up and down of the grouplist 9098 it stands in."""
    controls = _controls('DialogSettings.xml')
    flow = controls['9098']
    assert _actions(flow, 'onup') == [('', '9002')]
    assert _actions(flow, 'ondown') == [('', '9002')]
    block = controls['9100']
    assert _actions(block, 'onup') == rows_last('5')
    assert _actions(block, 'ondown') == [('', '9002')]
    buttons = controls['9002']
    assert _actions(buttons, 'onup') == [(BLOCK, '9102')] + rows_last('5', '!' + BLOCK)
    assert _actions(buttons, 'ondown') == rows_first('5')


def test_the_settings_categories_round():
    """The categories and the level button under them."""
    controls = _controls('SettingsCategory.xml')
    assert _actions(controls['3'], 'ondown') == [('', '20')]
    assert _actions(controls['3'], 'onup') == [('', '20')]
    level = controls['9003']
    leave = [('', 'ClearProperty(nc.level.changed)')]  # the categories may glow again (RailRest)
    assert _actions(level, 'onup') == leave + rows_last('3')
    assert _actions(level, 'ondown') == leave + rows_first('3')


def test_the_playlist_rule_round():
    controls = _controls('SmartPlaylistRule.xml')
    assert _actions(controls['9001'], 'ondown') == [('', '9000')]
    assert _actions(controls['9001'], 'onup') == [('', '9000')]
    assert _actions(controls['9000'], 'onup') == [('', '17')]
    assert _actions(controls['9000'], 'ondown') == [('', '15')]


def test_the_guide_search_round():
    controls = _controls('DialogPVRGuideSearch.xml')
    rows = [c.get('id') for c in controls['9001'].findall('control')]
    assert _actions(controls['9001'], 'ondown') == _actions(controls['9001'], 'onup') == [('', '9002')]
    assert _actions(controls['9002'], 'onup') == [('', rows[-1])]
    assert _actions(controls['9002'], 'ondown') == [('', rows[0])]


def test_the_channel_manager_round():
    controls = _controls('DialogPVRChannelManager.xml')
    rows = [c.get('id') for c in controls['9001'].findall('control') if c.get('id')]
    items = 'Integer.IsGreater(Container(20).NumItems,0)'
    assert _actions(controls['9001'], 'ondown') == _actions(controls['9001'], 'onup') == [('', '9002')]
    assert _actions(controls['9002'], 'onup') == [('', rows[-1])]
    # without channels Kodi disables the first rows, which are about one
    assert _actions(controls['9002'], 'ondown') == [(items, rows[0]), ('!' + items, '30')]


def test_the_media_source_round():
    """Paths, name, buttons: a vertical chain made round."""
    controls = _controls('DialogMediaSource.xml')
    assert _actions(controls['10'], 'ondown') == [('', '12')]
    assert _actions(controls['10'], 'onup') == [('', '9001')]
    assert _actions(controls['12'], 'onup') == last('10')
    assert _actions(controls['12'], 'ondown') == [('', '9001')]
    assert _actions(controls['9001'], 'onup') == [('', '12')]
    assert _actions(controls['9001'], 'ondown') == first('10')


def test_the_subtitle_search_round():
    """The services (150) and the button under them; Right goes to the results beside them."""
    controls = _controls('DialogSubtitles.xml')
    assert _actions(controls['150'], 'ondown') == [('', '160')]
    assert _actions(controls['150'], 'onup') == [('', '160')]
    assert _actions(controls['9003'], 'onup') == last('150')
    assert _actions(controls['9003'], 'ondown') == first('150')
