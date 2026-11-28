"""The tour (Custom_1120_Onboarding.xml): ten pages, the items of an invisible list that holds the
focus. Left and Right turn the pages, OK goes on, Down leads to the last page's switches and the
buttons. At the start it offers Remind me later and Skip tour, from the skin settings Close; Done
and Skip tour end it for good. Each page's text fits its box in every language."""
import re

import pytest
from PIL import ImageFont

from conftest import ROOT, parse
from test_confuse_look import font_defs, font_file, fontset_of
from test_translations import LANGUAGES, entries

WINDOW = ROOT / '1080i' / 'Custom_1120_Onboarding.xml'
PAGE = 'Integer.IsEqual(Container(1121).CurrentItem,{})'
LAST = PAGE.format(10)
SETTINGS = 'String.IsEqual(Window(Home).Property(nc.onboard.mode),settings)'
BODY = {n: 31761 + n for n in range(1, 11)}
WHY = {3: 31772, 5: 31773, 7: 31774, 8: 31775, 9: 31776}
BOX = (980, 520)
# the last page's switches start at 500, the text above them
LAST_PAGE_HEIGHT = 500 - 190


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


def _actions(control, tag):
    return [(a.get('condition') or '', a.text) for a in control.findall(tag)]


def test_the_tour_is_a_modal_dialog_on_its_pages(window):
    assert (window.get('type'), window.get('id'), window.get('modality')) == ('dialog', '1120', 'modal')
    assert window.find('defaultcontrol').text == '1121'
    assert window.find('defaultcontrol').get('always') == 'true'
    assert window.findtext('onload') == 'SetFocus(1121,0,absolute)'


def test_ten_pages_in_order_ok_goes_on_and_done_at_the_end(window):
    items = _control(window, '1121').find('content').findall('item')
    assert len(items) == 10
    assert [i.findtext('label') for i in items] == ['$LOCALIZE[{}]'.format(31752 + n) for n in range(10)]
    for item in items[:-1]:
        assert [a.text for a in item.findall('onclick')] == ['Control.Move(1121,1)']
    assert [a.text for a in items[-1].findall('onclick')] == ['Skin.SetString(nc.onboard,done)', 'Dialog.Close(1120)']


def test_the_pages_turn_with_left_and_right_and_stop_at_either_end(window):
    pages = _control(window, '1121')
    assert pages.findtext('orientation') == 'horizontal'
    assert pages.find('wrapmultiline') is None
    # a list stops at its ends; noop keeps Kodi from leaving it to the next control
    assert _actions(pages, 'onleft') == [('', 'noop')]
    assert _actions(pages, 'onright') == [('', 'noop')]
    assert _actions(pages, 'onup') == [('', 'noop')]
    assert _actions(pages, 'ondown') == [(LAST, '1130'), ('!' + LAST, '1140')]


def test_the_switches_of_the_last_page(window):
    switches = _control(window, '1129')
    assert switches.findtext('visible') == LAST
    assert (_actions(switches, 'onup'), _actions(switches, 'ondown')) == ([('', '1121')], [('', '1145')])
    colours, plot, search = (_control(window, cid) for cid in ('1130', '1131', '1132'))
    assert [a.text for a in colours.findall('onclick')] == ['NotifyAll(nightcity,colours)']
    assert colours.findtext('label2') == '$VAR[ColourSchemeLabel]'
    # both read the other way round: on is the setting off
    assert plot.findtext('selected') == '!Skin.HasSetting(nc.osd.plot.off)'
    assert [a.text for a in plot.findall('onclick')] == ['Skin.ToggleSetting(nc.osd.plot.off)']
    assert search.findtext('selected') == '!Skin.HasSetting(nc.search.forget)'
    assert [a.text for a in search.findall('onclick')] == ['Skin.ToggleSetting(nc.search.forget)',
                                                           'NotifyAll(nightcity,search_forget)']


def test_the_buttons_at_the_start_and_from_the_settings(window):
    buttons = _control(window, '1140')
    assert _actions(buttons, 'onup') == [(LAST, '1129'), ('!' + LAST, '1121')]
    assert buttons.find('defaultcontrol').text == '1143'
    later, skip, close, more, done = (_button(window, cid) for cid in ('1141', '1142', '1144', '1143', '1145'))
    assert later['visible'] == skip['visible'] == '!' + SETTINGS
    assert close['visible'] == SETTINGS
    assert (later['onclick'], later['onclick2']) == ('Skin.SetString(nc.onboard,later)', 'Dialog.Close(1120)')
    # the toast before the close: actions after Dialog.Close are lost
    assert (skip['onclick'], skip['onclick2']) == ('Skin.SetString(nc.onboard,done)', 'NotifyAll(nightcity,onboard_skipped)')
    assert skip['nested'] == ['Dialog.Close(1120)']
    # from the settings the state stays as it is
    assert close['onclick'] == 'Dialog.Close(1120)' and 'onclick2' not in close
    assert (more['visible'], done['visible']) == ('!' + LAST, LAST)
    assert (more['onclick'], more['onclick2']) == ('Control.Move(1121,1)', 'SetFocus(1121)')
    assert (done['onclick'], done['onclick2']) == ('Skin.SetString(nc.onboard,done)', 'Dialog.Close(1120)')


def test_the_side_hints_name_the_pages_and_stop_at_either_end(window):
    hints = {}
    for inc in window.iter('include'):
        args = {p.get('name'): p.get('value') for p in inc.findall('param')}
        if inc.get('content', '').startswith('LevelHint'):
            hints[args['id']] = (inc.get('content'), args.get('label'), args.get('visible'))
    assert hints == {'1126': ('LevelHintLeft', '$LOCALIZE[31748]', '!' + PAGE.format(1)),
                     '1127': ('LevelHintRight', '$LOCALIZE[31749]', '!' + LAST),
                     '1128': ('LevelHint', '$VAR[OnboardOkHint]', None),
                     # page 4, which is about them, lights them in pink
                     '1136': ('LevelHintLeft', '[COLOR accent2]$LOCALIZE[31748][/COLOR]', None),
                     '1137': ('LevelHintRight', '[COLOR accent2]$LOCALIZE[31749][/COLOR]', None),
                     '1138': ('LevelHint', '[COLOR accent2]$VAR[OnboardOkHint][/COLOR]', None)}
    groups = {g.findtext('visible'): g for g in window.iter('control') if g.get('type') == 'group'
              and any(i.get('content', '').startswith('LevelHint') for i in g.findall('include'))}
    assert set(groups) == {'Control.HasFocus(1121) + !' + PAGE.format(4), 'Control.HasFocus(1121) + ' + PAGE.format(4)}
    pulse = groups['Control.HasFocus(1121) + ' + PAGE.format(4)].find('animation')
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


@pytest.mark.parametrize('lang', ('en_gb',) + LANGUAGES)
def test_each_page_text_fits_its_box(lang):
    filename, size = font_defs(ROOT, fontset_of(lang))['font_body']
    font = ImageFont.truetype(str(font_file(ROOT, filename)), size)
    ascent, descent = font.getmetrics()
    strings = {int(i): tr or en for i, en, tr in entries(lang)}
    for page, body in BODY.items():
        text = strings[body] + ('[CR][CR]' + strings[WHY[page]] if page in WHY else '')
        height = _lines(text, font, BOX[0]) * (ascent + descent)
        assert height <= (LAST_PAGE_HEIGHT if page == 10 else BOX[1]), (lang, page, height)


def test_the_text_shows_each_page_with_its_why():
    variables = {v.get('name'): v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable')}
    values = [(v.get('condition'), v.text) for v in variables['OnboardBody'].findall('value')]
    expected = []
    for page, body in BODY.items():
        why = '[CR][CR][COLOR text_dim]$LOCALIZE[{}][/COLOR]'.format(WHY[page]) if page in WHY else ''
        expected.append((PAGE.format(page), '$LOCALIZE[{}]{}'.format(body, why)))
    assert values == expected


def test_the_colours_are_named_as_the_swatches_name_them():
    """Colours on the last page and in the skin settings name the look, as its swatch does: the
    default is Netrunner in Nightcity, not Kodi's Default."""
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
    assert [i.text for i in frame.findall('include')][:2] == ['DialogFade', 'DialogFrame']
    base = {i.get('name'): i for i in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('include') if i.get('name')}
    fade = base['DialogFade']
    assert {a.get('type') for a in fade.findall('animation')} == {'WindowOpen', 'WindowClose'}
    assert {a.text for a in base['DialogDimFade'].findall('animation')} == {'WindowOpen', 'WindowClose'}
    drawings = next(i for i in parse(ROOT / '1080i' / 'Includes_Onboarding.xml').iter('include')
                    if i.get('name') == 'OnboardDrawings')
    pages = drawings.findall('control')
    assert len(pages) == 10
    assert all(p.find('animation').text == 'Visible' for p in pages)
