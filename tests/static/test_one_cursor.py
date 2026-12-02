"""One cursor on screen (DESIGN.md, What the colours say): while a modal dialog is open over a page,
the focus of the page dims, and only the dialog's focus reads as the cursor.

Kodi works out a texture's colordiffuse without the window it stands in, and a control's own
colordiffuse gives way to its textures'. So the dim is a fade of the control while it has the
focus (FocusDimFade), on the expression FocusUnderDialog: true in a window under the topmost modal
dialog, false in that dialog itself, and false while the topmost one is a dialog without a cursor
(Kodi's busy dialog is modal). The setting rows Kodi clones under ids of its own can't be asked
for their focus: their fill takes focus_dim (RowFocusColor) while the topmost modal dialog is
one without setting rows (RowUnderDialog)."""
import pytest

from conftest import ROOT, parse, window_files
from navigation import load

ROW_COLORS = {'$VAR[RowFocusColor]', '$VAR[HomePagesFocusColor]'}
FOCUS = {'focus', 'accent'} | ROW_COLORS
FOCUS_TAGS = ('texturefocus', 'alttexturefocus', 'texturesliderbarfocus', 'textureslidernibfocus')
LAYOUTS = ('itemlayout', 'focusedlayout')
# Dialogs Kodi opens under names of its own (not Dialog*.xml, not a custom window of type dialog)
KODI_DIALOGS = {'FileBrowser.xml', 'VideoOSD.xml', 'MusicOSD.xml', 'VideoOSDBookmarks.xml',
                'SmartPlaylistEditor.xml', 'SmartPlaylistRule.xml'}
# Modal dialogs without a cursor of their own: the busy spinner, and two that close as they open
CURSORLESS = {'DialogBusy.xml', 'Custom_1158_PlayerBack.xml', 'Custom_1160_HomeKey.xml'}


def expression(name='FocusUnderDialog'):
    for el in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('expression'):
        if el.get('name') == name:
            return el.text.strip()
    return ''


def variable(name):
    found = next(el for el in parse(ROOT / '1080i' / 'Variables.xml').iter('variable') if el.get('name') == name)
    return [(v.get('condition'), v.text) for v in found.findall('value')]


def dialogs():
    return sorted(p.name for p in window_files()
                  if p.name.startswith('Dialog') or p.name in KODI_DIALOGS
                  or parse(p).get('type') == 'dialog')


def test_dims_only_under_a_modal_dialog_with_a_cursor():
    text = expression()
    assert text.startswith('System.HasActiveModalDialog + ')
    for name in sorted(CURSORLESS):
        assert '!Window.IsModalDialogTopmost({})'.format(name) in text, name


@pytest.mark.parametrize('name', [n for n in dialogs() if n not in CURSORLESS])
def test_topmost_dialog_keeps_its_focus(name):
    """The dialog on top is no page: its own focus stays as it is."""
    term = '[Window.IsModalDialogTopmost({0}) + String.IsEqual(Window.Property(xmlfile),{0})]'.format(name)
    assert term in expression()


def test_chapter_panel_belongs_to_the_osd():
    """The chapter panel is a dialog over the OSD but part of it: the chapters pill stays the
    cursor until a key moves into the panel, and looks unfocused then (VideoOSD.xml)."""
    term = '[Window.IsModalDialogTopmost(VideoOSDBookmarks.xml) + String.IsEqual(Window.Property(xmlfile),VideoOSD.xml)]'
    assert term in expression()


def outside_layouts(window):
    """The controls of `window` outside list layouts: Kodi evaluates what a layout draws without its
    window too, so only these can know they are under a dialog."""
    found = []

    def walk(el):
        for child in el:
            if child.tag in LAYOUTS:
                continue
            if child.tag == 'control':
                found.append(child)
            walk(child)
    walk(window)
    return found


def shows_focus(control):
    """The control draws the focus: a focus texture in the focus colour, the fill of a pill that
    shows another one's focus, or an image of the focus shown while a control has it."""
    for el in control:
        if el.get('colordiffuse') not in FOCUS:
            continue
        if el.tag in FOCUS_TAGS or el.tag == 'texturenofocus':
            return True
        if el.tag == 'texture' and 'HasFocus(' in (control.findtext('visible') or ''):
            return True
    return False


def mirrors(control):
    """The control shows another one's focus: its fill without a focus of its own."""
    return any(el.tag == 'texturenofocus' and el.get('colordiffuse') in FOCUS for el in control)


def dimmed(control):
    focus_textures = [el for el in control if el.tag in FOCUS_TAGS and el.get('colordiffuse') in FOCUS]
    for anim in control.findall('animation'):
        condition = anim.get('condition') or ''
        if (anim.text or '').strip() != 'Conditional' or anim.get('effect') != 'fade':
            continue
        if '$EXP[FocusUnderDialog]' not in condition:
            continue
        # a control with focus textures of its own dims while it has the focus, not every one
        if not focus_textures or not control.get('id') or 'Control.HasFocus({})'.format(control.get('id')) in condition:
            return True
    # a setting row: its fill in the colour that dims
    return bool(focus_textures) and all(el.get('colordiffuse') in ROW_COLORS for el in focus_textures)


@pytest.mark.parametrize('skin', ['nightcity', 'confuse'])
def test_page_focus_dims_under_a_dialog(skin, request):
    layout = ROOT / '1080i' if skin == 'nightcity' else request.getfixturevalue('confuse_root') / '1080i'
    bad = []
    for path in window_files():
        for control in outside_layouts(load(path.name, layout=layout)):
            # a control without id takes no focus; the spotlight's pills show another one's
            if not control.get('id') and control.get('type') != 'image' and not mirrors(control):
                continue
            if shows_focus(control) and not dimmed(control):
                bad.append((path.name, control.get('type'), control.get('id')))
    assert bad == []


@pytest.mark.parametrize('name', ['RowFocusColor', 'HomePagesFocusColor'])
def test_rows_dim_under_a_dialog_first(name):
    assert variable(name)[0] == ('$EXP[RowUnderDialog]', 'focus_dim')
    assert variable(name)[-1] == (None, 'focus')


def test_row_dialogs_keep_their_rows():
    """A dialog with setting rows on top keeps the fill of its own focused row; any other modal
    dialog with a cursor dims the rows under it."""
    rows = sorted(n for n in dialogs() if n not in CURSORLESS
                  and any(el.get('colordiffuse') in ROW_COLORS for el in load(n).iter()))
    assert rows
    terms = ['!Window.IsModalDialogTopmost({})'.format(n) for n in sorted(CURSORLESS) + rows]
    assert expression('RowUnderDialog') == ' + '.join(['System.HasActiveModalDialog'] + terms)


@pytest.mark.parametrize('skin', ['nightcity', 'confuse'])
def test_dim_is_one_strength(skin, request):
    """The fade and the dimmed fill dim the focus alike: focus_dim is the focus colour at the
    fade's end."""
    base = parse(ROOT / '1080i' / 'Includes_Base.xml')
    fade = next(el for el in base.iter('include') if el.get('name') == 'FocusDimFade')
    anim = fade.find('definition/animation')
    # Kodi's fade starts at 0 unless told: back from the dim the control would be gone
    assert anim.get('start') == '100'
    end = int(anim.get('end'))
    root = ROOT if skin == 'nightcity' else request.getfixturevalue('confuse_root')
    for path in sorted((root / 'colors').glob('*.xml')):
        colors = {c.get('name'): c.text.strip() for c in parse(path).iter('color')}
        assert colors['focus_dim'][2:] == colors['focus'][2:], path.name
        assert round(int(colors['focus_dim'][:2], 16) / 255 * 100) == end, path.name
