"""One cursor on screen (DESIGN.md, What the colours say): while a modal dialog is open over a page,
the focus of the page dims, and only the dialog's focus reads as the cursor. Its label stays
readable.

Both ways hang on the expression FocusUnderDialog: true in a window under the topmost modal
dialog, false in that dialog itself, and false while the topmost one is a dialog without a cursor
(Kodi's busy dialog is modal). Kodi works out a texture's colordiffuse without the window it
stands in, so the condition can't sit there. A control with a label takes its fill colour from
the control's own colordiffuse, which knows its window and reaches every texture without a colour
of its own: RaisedColor lets a raised button's fill through at the same 30 %, FocusFillColor or
AccentFillColor turn to focus_dim or accent_dim, and the label to `text`. A control without a label fades while it has the focus (FocusDimFade); a fade would dim a
label with it."""
import pytest

from conftest import ROOT, parse, window_files
from navigation import load

FILL_VARS = {'$VAR[FocusFillColor]', '$VAR[AccentFillColor]', '$VAR[HomePagesFocusColor]', '$VAR[RaisedColor]'}
FOCUS = {'focus', 'accent'}
FOCUS_TAGS = ('texturefocus', 'alttexturefocus', 'texturesliderbarfocus', 'textureslidernibfocus')
LAYOUTS = ('itemlayout', 'focusedlayout')
# Dialogs Kodi opens under names of its own (not Dialog*.xml, not a custom window of type dialog)
KODI_DIALOGS = {'FileBrowser.xml', 'VideoOSD.xml', 'MusicOSD.xml', 'VideoOSDBookmarks.xml',
                'SmartPlaylistEditor.xml', 'SmartPlaylistRule.xml'}
# Modal dialogs without a cursor of their own: the busy spinner, and two that close as they open
CURSORLESS = {'DialogBusy.xml', 'Custom_1158_PlayerBack.xml', 'Custom_1160_HomeKey.xml'}
UNDER = '$EXP[FocusUnderDialog]'
SKINS = ['nightcity', pytest.param('confuse', marks=pytest.mark.skip(reason='Confuse paused'))]


def expression(name='FocusUnderDialog'):
    for el in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('expression'):
        if el.get('name') == name:
            return el.text.strip()
    return ''


def variables():
    return {el.get('name'): [(v.get('condition'), v.text) for v in el.findall('value')]
            for name in ('Variables.xml', 'Includes_Look.xml', 'Includes_Raised.xml')
            for el in parse(ROOT / '1080i' / name).iter('variable')}


def dialogs():
    return sorted(p.name for p in window_files()
                  if p.name.startswith('Dialog') or p.name in KODI_DIALOGS
                  or parse(p).get('type') == 'dialog')


def skin_layout(skin, request):
    return ROOT / '1080i' if skin == 'nightcity' else request.getfixturevalue('confuse_root') / '1080i'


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


def colored(el, control):
    """The colour `el` is drawn in: its own, else the control's (GUITexture.cpp)."""
    return el.get('colordiffuse') or control.findtext('colordiffuse')


def shows_focus(control):
    """The control draws the focus: a focus texture in the focus colour, the fill of a pill that
    shows another one's focus, or an image of the focus shown while a control has it."""
    for el in control:
        if not (el.text or '').strip() or colored(el, control) not in FOCUS | FILL_VARS:
            continue
        if el.tag in FOCUS_TAGS or el.tag == 'texturenofocus':
            return True
        if el.tag == 'texture' and 'HasFocus(' in (control.findtext('visible') or ''):
            return True
    return False


def mirrors(control):
    """The control shows another one's focus: its fill without a focus of its own."""
    return any(el.tag == 'texturenofocus' and (el.text or '').strip() and colored(el, control) in FOCUS | FILL_VARS
               for el in control)


def faded(control):
    focus_textures = [el for el in control if el.tag in FOCUS_TAGS and colored(el, control) in FOCUS]
    for anim in control.findall('animation'):
        condition = anim.get('condition') or ''
        if (anim.text or '').strip() != 'Conditional' or anim.get('effect') != 'fade':
            continue
        if UNDER not in condition:
            continue
        # a control with focus textures of its own dims while it has the focus, not every one
        if not focus_textures or not control.get('id') or 'Control.HasFocus({})'.format(control.get('id')) in condition:
            return True
    return False


def filled(control):
    """The fill takes the control's colour, which knows the control's window: no focus texture
    keeps the focus colour of its own."""
    tags = FOCUS_TAGS + (('texturenofocus',) if mirrors(control) else ())
    textures = [el for el in control if el.tag in tags and (el.text or '').strip()]
    return (control.findtext('colordiffuse') in FILL_VARS
            and any(not el.get('colordiffuse') for el in textures)
            and not any(el.get('colordiffuse') in FOCUS for el in textures))


def labelled(control):
    return bool((control.findtext('label') or '').strip()) or control.get('type') == 'edit'


def readable(color, names):
    """A label colour that is `text` under a dialog."""
    if color == 'text':
        return True
    if color and color.startswith('$VAR['):
        values = names.get(color[5:-1], [])
        return bool(values) and values[0][1] == 'text' and UNDER in (values[0][0] or '')
    return False


def page_controls(skin, request):
    layout = skin_layout(skin, request)
    for path in window_files():
        for control in outside_layouts(load(path.name, layout=layout)):
            # a control without id takes no focus; the spotlight's pills show another one's
            if not control.get('id') and control.get('type') != 'image' and not mirrors(control):
                continue
            if shows_focus(control):
                yield path.name, control


@pytest.mark.parametrize('skin', SKINS)
def test_page_focus_dims_under_a_dialog(skin, request):
    bad = [(name, c.get('type'), c.get('id')) for name, c in page_controls(skin, request)
           if not faded(c) and not filled(c)]
    assert bad == []


@pytest.mark.parametrize('skin', SKINS)
def test_dimmed_label_stays_readable(skin, request):
    """A fade dims a label with its fill: a control with a label dims its fill by colour, and its
    focused label turns to `text`, light on the dimmed fill."""
    names = variables()
    bad = []
    for name, control in page_controls(skin, request):
        if not labelled(control):
            continue
        # a pill that shows another one's focus never has it: its label is in its textcolor
        color = control.findtext('textcolor' if mirrors(control) else 'focusedcolor')
        if color in ('00FFFFFF', '$VAR[NoColor]'):
            continue  # the halo of a spotlight pill: its label only gives it its width
        if faded(control) or not readable(color, names):
            bad.append((name, control.get('type'), control.get('id'), color))
    assert bad == []


def test_texts_over_a_focused_tile_stay_readable():
    """Texts drawn over a focused control by controls of their own turn dark with its focus; under
    a dialog its fill dims, so they keep their own colour. (In a list layout a colour knows no
    window: there the focus of a list is gone under any dialog.)"""
    used = set()
    for path in window_files():
        for control in outside_layouts(load(path.name)):
            for tag in ('textcolor', 'focusedcolor'):
                color = control.findtext(tag) or ''
                if color.startswith('$VAR['):
                    used.add(color[5:-1])
    bad = []
    for name, values in variables().items():
        if name not in used:
            continue
        for condition, value in values:
            if value == 'focus_text' and 'Control.HasFocus(' in (condition or '') and '!' + UNDER not in condition:
                bad.append(name)
    assert bad == []


def test_no_texture_asks_for_the_dialog():
    """Kodi works out a texture's colour without its window: there FocusUnderDialog is never true."""
    names = variables()
    under = {'$VAR[{}]'.format(n) for n, values in names.items() if any(UNDER in (c or '') for c, _ in values)}
    bad = []
    for path in window_files():
        for el in load(path.name).iter():
            if el.tag.startswith('texture') or el.tag.startswith('alttexture'):
                if el.get('colordiffuse') in under:
                    bad.append((path.name, el.tag, el.get('colordiffuse')))
    assert bad == []


@pytest.mark.parametrize('name, dim, full', [
    ('FocusFillColor', 'focus_dim', 'focus'),
    ('AccentFillColor', 'accent_dim', 'accent'),
    ('FocusTextColor', 'text', 'focus_text'),
    ('HomePagesFocusColor', '4DFFFFFF', 'FFFFFFFF'),
    ('RaisedColor', '4DFFFFFF', 'FFFFFFFF'),
])
def test_dims_under_a_dialog_first(name, dim, full):
    values = variables()[name]
    assert values[0] == (UNDER, dim)
    assert values[-1] == (None, full)


def palettes(skin, request):
    root = ROOT if skin == 'nightcity' else request.getfixturevalue('confuse_root')
    for path in sorted((root / 'colors').glob('*.xml')):
        yield path.name, {c.get('name'): c.text.strip() for c in parse(path).iter('color')}


@pytest.mark.parametrize('skin', SKINS)
def test_dim_is_one_strength(skin, request):
    """The fade and the dimmed fills dim the focus alike: focus_dim and accent_dim are their
    colours at the fade's end."""
    base = parse(ROOT / '1080i' / 'Includes_Base.xml')
    fade = next(el for el in base.iter('include') if el.get('name') == 'FocusDimFade')
    anim = fade.find('definition/animation')
    # Kodi's fade starts at 0 unless told: back from the dim the control would be gone
    assert anim.get('start') == '100'
    end = int(anim.get('end'))
    for name, colors in palettes(skin, request):
        for color in ('focus', 'accent'):
            dim = colors[color + '_dim']
            assert dim[2:] == colors[color][2:], (name, color)
            assert round(int(dim[:2], 16) / 255 * 100) == end, (name, color)


def luminance(rgb):
    def channel(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = map(channel, rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def rgb(argb):
    return tuple(int(argb[i:i + 2], 16) for i in (2, 4, 6))


@pytest.mark.parametrize('skin', SKINS)
def test_text_reads_on_the_dimmed_fill(skin, request):
    """`text` on focus_dim and accent_dim over the page's grounds reaches 4.5:1 (WCAG AA)."""
    bad = []
    for name, colors in palettes(skin, request):
        for color in ('focus_dim', 'accent_dim'):
            alpha = int(colors[color][:2], 16) / 255
            for ground in ('bg', 'bg_alt', 'petrol'):
                if ground not in colors:
                    continue
                fill = tuple(alpha * f + (1 - alpha) * g for f, g in zip(rgb(colors[color]), rgb(colors[ground])))
                lo, hi = sorted((luminance(fill), luminance(rgb(colors['text']))))
                ratio = (hi + 0.05) / (lo + 0.05)
                if ratio < 4.5:
                    bad.append((name, color, ground, round(ratio, 2)))
    assert bad == []
