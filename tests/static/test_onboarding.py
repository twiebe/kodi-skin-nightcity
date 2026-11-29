"""The tour (Custom_1120_Onboarding.xml): four pages, the items of an invisible list. The focus
starts on the pages (an invisible button): Left and Right turn them, OK does nothing, Down leads
to the buttons. At the start they are Remind me later and Skip tour, from the skin settings Close;
on the last page Done alone, which takes the focus. Done and Skip tour end it for good. No settings
inside it. Each page's text fits its box in every language."""
import re

import pytest
from PIL import ImageFont

from conftest import ROOT, parse
from test_confuse_look import font_defs, font_file, fontset_of
from test_translations import LANGUAGES, entries

WINDOW = ROOT / '1080i' / 'Custom_1120_Onboarding.xml'
PAGE = 'Integer.IsEqual(Container(1121).CurrentItem,{})'
LAST = PAGE.format(4)
SETTINGS = 'String.IsEqual(Window(Home).Property(nc.onboard.mode),settings)'
TOUR = ' $LOCALIZE[31726] › $LOCALIZE[31740].'


def lab(label, text):
    return '[COLOR accent][B]$LOCALIZE[{}]:[/B][/COLOR] $LOCALIZE[{}]'.format(label, text)


# the text of each page: the welcome plain, each point after it with its label, as the news do;
# the ways to the tour and to the settings from their own labels (31726 What's new, 31740 Show the
# tour, 5 Settings, 166 Skin), so they read as the settings do
BODY = {
    1: '$LOCALIZE[31756][CR][CR]$LOCALIZE[31757]' + TOUR,
    2: '[CR][CR]'.join((lab(31758, 31759), lab(31760, 31761), lab(31762, 31763), lab(31477, 31775))),
    3: '[CR][CR]'.join((lab(31764, 31765), lab(31766, 31767))),
    4: '[CR][CR]'.join((lab(14200, 31768), lab(5, 31769) + ' › $LOCALIZE[5] › $LOCALIZE[166]. $LOCALIZE[31770]' + TOUR)),
}
BOX = (980, 520)


@pytest.fixture(scope='module')
def window():
    return parse(WINDOW)


def _control(root, cid):
    return next(c for c in root.iter('control') if c.get('id') == cid)


def _button(root, cid):
    """the params of a PillButton by id"""
    for inc in root.iter('include'):
        args = {p.get('name'): p.get('value') for p in inc.findall('param')}
        if inc.get('content') == 'PillButton' and args.get('id') == cid:
            args['nested'] = [a.text for a in inc.iter('onclick')]
            return args
    raise KeyError(cid)


def _include(root, cid):
    """a PillButton include by id"""
    return next(i for i in root.iter('include') if i.get('content') == 'PillButton'
                and any(p.get('name') == 'id' and p.get('value') == cid for p in i.findall('param')))


def _actions(control, tag):
    return [(a.get('condition') or '', a.text) for a in control.findall(tag)]


def test_the_tour_opens_on_its_first_page_with_the_focus_on_the_pages(window):
    assert (window.get('type'), window.get('id'), window.get('modality')) == ('dialog', '1120', 'modal')
    assert window.find('defaultcontrol').text == '1125'
    assert window.find('defaultcontrol').get('always') == 'true'
    # the list keeps its place while the window lives: back to page 1, then on to the pages
    assert [a.text for a in window.findall('onload')] == ['SetFocus(1121,0,absolute)', 'SetFocus(1125)']


def test_four_pages_in_order_the_list_only_holds_the_page(window):
    pages = _control(window, '1121')
    items = pages.find('content').findall('item')
    assert len(items) == 4
    assert [i.findtext('label') for i in items] == ['$LOCALIZE[{}]'.format(31752 + n) for n in range(4)]
    for item in items:
        assert [a.text for a in item.findall('onclick')] == ['noop']
    assert pages.findtext('orientation') == 'horizontal'
    # it has the focus only while the tour opens
    assert _actions(pages, 'ondown') == [('', '1125')]


def test_left_and_right_turn_the_pages_ok_does_nothing(window):
    """A button stands for the pages: a list moves by itself, with no action on the way to the
    last page. Control.Move goes round a list, so the conditions stop it at the ends. Right from
    page 3 hands the focus to Done: Kodi checks the conditions before it runs the actions, so the
    page is still 3, and Done may take the focus while still hidden."""
    pages = _control(window, '1125')
    assert pages.get('type') == 'button'
    # it draws nothing
    assert not pages.findtext('texturefocus') and not pages.findtext('texturenofocus') and not pages.findtext('label')
    assert _actions(pages, 'onclick') == [('', 'noop')]
    assert _actions(pages, 'onleft') == [('!' + PAGE.format(1), 'Control.Move(1121,-1)'), ('', 'noop')]
    assert _actions(pages, 'onright') == [('!' + LAST, 'Control.Move(1121,1)'), (PAGE.format(3), 'SetFocus(1145)'),
                                          ('', 'noop')]
    assert _actions(pages, 'onup') == [('', 'noop')]
    assert _actions(pages, 'ondown') == [('', '1140')]


def test_no_settings_inside_the_tour(window):
    """A colour picked in the tour reloads the skin, which closed the tour and the news of that
    start: the tour names where the settings are instead."""
    ids = {c.get('id') for c in window.iter('control')}
    assert not ids & {'1129', '1130', '1131', '1132'}
    assert not [c for c in window.iter('control') if c.get('type') in ('radiobutton', 'grouplist')
                and c.get('id') != '1140']


def test_the_buttons_at_the_start_from_the_settings_and_done(window):
    buttons = _control(window, '1140')
    assert buttons.find('defaultcontrol') is None
    assert _actions(buttons, 'onup') == [('', '1125')]
    assert _actions(buttons, 'ondown') == _actions(buttons, 'onright') == [('', 'noop')]
    # Left from Done passes the hidden buttons to the row's own Left: back a page and to the
    # pages; the noop keeps the row from wrapping round (Kodi checks the conditions as it builds it)
    assert _actions(buttons, 'onleft') == [(LAST, 'Control.Move(1121,-1)'), (LAST, 'SetFocus(1125)'), ('', 'noop')]
    later, skip, close, done = (_button(window, cid) for cid in ('1141', '1142', '1144', '1145'))
    assert later['visible'] == skip['visible'] == '!' + SETTINGS + ' + !' + LAST
    assert close['visible'] == SETTINGS + ' + !' + LAST
    assert (later['onclick'], later['onclick2']) == ('Skin.SetString(nc.onboard,later)', 'Dialog.Close(1120)')
    # the toast before the close: actions after Dialog.Close are lost
    assert (skip['onclick'], skip['onclick2']) == ('Skin.SetString(nc.onboard,done)', 'NotifyAll(nightcity,onboard_skipped)')
    assert skip['nested'] == ['Dialog.Close(1120)']
    # from the settings the state stays as it is
    assert close['onclick'] == 'Dialog.Close(1120)' and 'onclick2' not in close
    # Done, alone on the last page; it may take the focus from the pages on page 3, before it shows
    assert (done['label'], done['visible']) == ('$LOCALIZE[31747]', LAST)
    assert (done['onclick'], done['onclick2']) == ('Skin.SetString(nc.onboard,done)', 'Dialog.Close(1120)')
    (hidden,) = _include(window, '1145').findall('visible')
    assert hidden.get('allowhiddenfocus') == 'Control.HasFocus(1125) + ' + PAGE.format(3) and not hidden.text
    # no Next: OK does nothing on the pages
    assert '"1143"' not in WINDOW.read_text(encoding='utf-8')
    assert 'OnboardNext' not in (ROOT / '1080i' / 'Variables.xml').read_text(encoding='utf-8')


def test_the_side_hints_name_the_pages_and_stop_at_either_end(window):
    hints = {}
    for inc in window.iter('include'):
        args = {p.get('name'): p.get('value') for p in inc.findall('param')}
        if inc.get('content', '').startswith('LevelHint'):
            hints[args['id']] = (inc.get('content'), args.get('label'), args.get('visible'))
    # no OK hint (OK does nothing on the pages), no Down hint (the buttons are in sight)
    assert hints == {'1126': ('LevelHintLeft', '$LOCALIZE[31748]', '!' + PAGE.format(1)),
                     '1127': ('LevelHintRight', '$LOCALIZE[31749]', '!' + LAST),
                     # page 3, which is about them, lights them in pink
                     '1136': ('LevelHintLeft', '[COLOR accent2]$LOCALIZE[31748][/COLOR]', None),
                     '1137': ('LevelHintRight', '[COLOR accent2]$LOCALIZE[31749][/COLOR]', None)}
    groups = {g.findtext('visible'): g for g in window.iter('control') if g.get('type') == 'group'
              and any(i.get('content', '').startswith('LevelHint') for i in g.findall('include'))}
    # while Left and Right turn the pages: on the pages, on Done
    turning = '[Control.HasFocus(1125) | Control.HasFocus(1145)] + !' + PAGE.format(3)
    lit = 'Control.HasFocus(1125) + ' + PAGE.format(3)
    assert set(groups) == {turning, lit}
    pulse = groups[lit].find('animation')
    assert (pulse.get('effect'), pulse.get('pulse'), pulse.text) == ('fade', 'true', 'Conditional')


def test_the_settings_row_opens_the_tour():
    settings = parse(ROOT / '1080i' / 'SkinSettings.xml')
    row = _control(settings, '913')
    assert row.findtext('label') == '$LOCALIZE[31740]'
    assert [a.text for a in row.findall('onclick')] == ['NotifyAll(nightcity,onboard)']
    desc = (ROOT / '1080i' / 'Variables.xml').read_text(encoding='utf-8')
    assert '<value condition="Control.HasFocus(913)">$LOCALIZE[31741]</value>' in desc


def _timer(name):
    return next(t for t in parse(ROOT / '1080i' / 'Timers.xml').iter('timer') if t.findtext('name') == name)


def test_the_timer_opens_the_tour_once_home_is_free():
    timer = _timer('nc_onboard')
    assert timer.findtext('start') == 'Window.IsActive(home) + !String.IsEmpty(Window(Home).Property(nc.onboard.pending))'
    free = 'Window.IsActive(home) + !System.HasActiveModalDialog + !Window.IsActive(1120)'
    assert _actions(timer, 'onstop') == [(free, 'ClearProperty(nc.onboard.pending,home)'),
                                         (free, 'Skin.SetString(nc.onboard,later)'),
                                         (free, 'SetProperty(nc.onboard.mode,start,home)'),
                                         (free, 'ActivateWindow(1120)')]


def test_the_news_wait_for_the_tour():
    start = _timer('nc_news').findtext('start')
    assert 'String.IsEmpty(Window(Home).Property(nc.onboard.pending))' in start
    assert '!Window.IsActive(1120)' in start


def _lines(text, font, width):
    """lines of a text as Kodi wraps it: at spaces, a language without them at any character"""
    count = 0
    text = re.sub(r'\[/?[A-Z]+(?: [a-z_]+)?\]', lambda m: '\n' if m.group(0) == '[CR]' else '', text)
    for para in text.replace('\\"', '"').split('\n'):
        count += 1
        line = ''
        for piece in (re.findall(r'\S+\s*', para) if ' ' in para else list(para)):
            if line and font.getlength(line + piece.rstrip()) > width:
                count += 1
                line = piece
            else:
                line += piece
    return count


def _resolve(text, strings, kodi):
    """the page's text as it shows: the skin's strings, Kodi's in English (no translation here)"""
    return re.sub(r'\$LOCALIZE\[(\d+)\]', lambda m: strings.get(int(m.group(1))) or kodi[int(m.group(1))], text)


KODI = {5: 'Settings', 166: 'Skin', 14200: 'Player'}


@pytest.mark.parametrize('lang', ('en_gb',) + LANGUAGES)
def test_each_page_text_fits_its_box(lang):
    filename, size = font_defs(ROOT, fontset_of(lang))['font_body']
    font = ImageFont.truetype(str(font_file(ROOT, filename)), size)
    ascent, descent = font.getmetrics()
    strings = {int(i): tr or en for i, en, tr in entries(lang)}
    for page, body in BODY.items():
        height = _lines(_resolve(body, strings, KODI), font, BOX[0]) * (ascent + descent)
        assert height <= BOX[1], (lang, page, height)


def test_the_text_shows_each_page():
    variables = {v.get('name'): v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable')}
    values = [(v.get('condition'), v.text) for v in variables['OnboardBody'].findall('value')]
    assert values == [(PAGE.format(page), body) for page, body in BODY.items()]


def test_the_skip_note_names_the_way_as_the_welcome_does():
    script = (ROOT / 'scripts' / 'nightcity.py').read_text(encoding='utf-8')
    assert "'$LOCALIZE[31751]" + TOUR + "'" in script


def test_the_colours_are_named_by_their_look():
    """Colours in the skin settings name the look: the default is Netrunner in Nightcity, not
    Kodi's Default."""
    import xml.etree.ElementTree as ET
    root = ROOT
    var = next(v for v in ET.parse(root / '1080i' / 'Variables.xml').getroot().iter('variable')
               if v.get('name') == 'ColourSchemeLabel')
    values = {v.get('condition', ''): v.text for v in var.findall('value')}
    assert any('SKINDEFAULT' in c and t == '$VAR[DefaultColourName]' for c, t in values.items())
    assert any('tokyonight' in c and t == 'Tokyo Night' for c, t in values.items())
    look = next(v for v in ET.parse(root / '1080i' / 'Includes_Look.xml').getroot().iter('variable')
                if v.get('name') == 'DefaultColourName')
    assert look.findtext('value') == 'Netrunner'


def test_the_tour_comes_and_goes_as_a_page_does(window):
    """It fades in and rises, and goes the same way back; the dim under it only fades; the
    drawing of the next page fades in as the pages turn (DESIGN.md, Dialogs)."""
    controls = window.find('controls')
    dim, frame = controls.findall('control')[:2]
    assert [i.text for i in dim.findall('include')] == ['DialogDimFade']
    assert [i.text for i in frame.findall('include')][:2] == ['DialogFade', 'DialogFrameSides']
    base = {i.get('name'): i for i in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('include') if i.get('name')}
    fade = base['DialogFade']
    assert {a.get('type') for a in fade.findall('animation')} == {'WindowOpen', 'WindowClose'}
    assert {a.text for a in base['DialogDimFade'].findall('animation')} == {'WindowOpen', 'WindowClose'}
    drawings = next(i for i in parse(ROOT / '1080i' / 'Includes_Onboarding.xml').iter('include')
                    if i.get('name') == 'OnboardDrawings')
    pages = drawings.findall('control')
    assert len(pages) == 4
    assert all(p.find('animation').text == 'Visible' for p in pages)
