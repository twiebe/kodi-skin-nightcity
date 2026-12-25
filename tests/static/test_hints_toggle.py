"""The key hints can be switched off in the skin settings (Main menu, under Appearance: Show the
key hints, on by default, the skin bool nc.hints.off stores off). Every hint of both skins hides
with it: the LevelHint includes and the footers of keys acting on the spot (the console's, the
skin settings' slots), by a visible condition. The room a dialog keeps for its side hints goes with
them (test_dialog_margins.py)."""
import re

import pytest

from conftest import ROOT, parse, window_files
from navigation import load

SETTING = 'nc.hints.off'
GATE = '$EXP[HintsShown]'
HINTS = ('LevelHint', 'LevelHintLeft', 'LevelHintRight')
# a key of a hint: an arrow or OK in the colour of its key
KEY = re.compile(r'\[COLOR [^\]]+\](?:[↑↓←→]+|OK)\[/COLOR\]')
LOCALIZE = re.compile(r'\$LOCALIZE\[(\d+)\]')
VAR = re.compile(r'\$VAR\[([A-Za-z0-9_]+)\]')
# the tour's picture of a screen with its hints (Includes_Onboarding.xml, page 3) shows them, it
# is none
PICTURE = ('Custom_1120_Onboarding.xml', 'font_tiny')


def _strings():
    text = (ROOT / 'language' / 'resource.language.en_gb' / 'strings.po').read_text(encoding='utf-8')
    return dict(re.findall(r'msgctxt "#(\d+)"\nmsgid "([^"]*)"', text))


def _variables():
    root = parse(ROOT / '1080i' / 'Variables.xml')
    return {v.get('name'): ' '.join(x.text or '' for x in v.findall('value')) for v in root.iter('variable')}


def _text(text, strings, variables, depth=0):
    """`text` with its strings and variables written out (every value of a variable)."""
    if depth > 4:
        return text
    text = LOCALIZE.sub(lambda m: strings.get(m.group(1), ''), text)
    return VAR.sub(lambda m: _text(variables.get(m.group(1), ''), strings, variables, depth + 1), text)


def _hint_labels(name, strings, variables):
    """(label control, whether it or a group around it is gated) of every label of window `name`
    that names a key."""
    found = []

    def walk(node, gated):
        for control in node.findall('controls/control') + node.findall('control'):
            here = gated or any(GATE in (v.text or '') for v in control.findall('visible'))
            if control.get('type') in ('label', 'fadelabel', 'textbox'):
                label = ' '.join(x.text or '' for x in control.findall('label'))
                if KEY.search(_text(label, strings, variables)) \
                        and (name, control.findtext('font')) != PICTURE:
                    found.append((control, here))
            walk(control, here)

    walk(load(name), False)
    return found


def test_the_gate_is_the_skin_bool():
    expr = next(e for e in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('expression')
                if e.get('name') == 'HintsShown')
    assert expr.text == '!Skin.HasSetting({})'.format(SETTING)


@pytest.mark.parametrize('name', HINTS)
def test_every_hint_include_hides_with_the_setting(name):
    """A visible of its own beside the page's: Kodi ands them."""
    inc = next(i for i in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('include')
               if i.get('name') == name)
    group = inc.find('definition/control')
    assert [v.text for v in group.findall('visible')] == ['$PARAM[visible]', GATE]


def test_every_hint_hides_with_the_setting():
    strings, variables = _strings(), _variables()
    ungated, seen = [], 0
    for path in window_files():
        for control, gated in _hint_labels(path.name, strings, variables):
            seen += 1
            if not gated:
                ungated.append((path.name, control.findtext('label')))
    assert seen > 50
    assert not ungated


def test_the_footers_of_keys_on_the_spot_are_hints_too():
    """The console's footer (OK open) and the skin settings' slot footer: found as hints."""
    strings, variables = _strings(), _variables()
    for name, text in (('Settings.xml', '$LOCALIZE[31178]'), ('SkinSettings.xml', '$VAR[HomePagesHint]')):
        labels = [c for c, gated in _hint_labels(name, strings, variables) if gated]
        assert any(text in ' '.join(x.text or '' for x in c.findall('label')) for c in labels), name


def test_no_hint_hides_by_an_include_condition():
    """The setting switches the hints at once, without a reload of the window. Only the room of
    the side hints in a dialog follows it by an include condition (test_dialog_margins.py), which
    Kodi applies when it loads the dialog."""
    room = {'DialogFrameSides', 'HintRoomLeft', 'HintRoomWidth'}
    for path in sorted((ROOT / '1080i').glob('*.xml')):
        root = parse(path)
        for inc in root.iter('include'):
            if SETTING in (inc.get('condition') or ''):
                assert any(inc in d.iter('include') for d in root.findall('include')
                           if d.get('name') in room), path.name


def test_the_setting_is_a_row_of_the_appearance():
    """Under Appearance, between Tint artwork and the form of the Han characters; on by default (the bool stores off)."""
    controls = {c.get('id'): c for c in load('SkinSettings.xml').iter('control') if c.get('id')}
    row = controls['607']
    assert row.get('type') == 'radiobutton'
    assert row.findtext('label') == '$LOCALIZE[31799]'
    assert row.findtext('selected') == '!Skin.HasSetting({})'.format(SETTING)
    assert row.findtext('onclick') == 'Skin.ToggleSetting({})'.format(SETTING)
    assert row in list(controls['600'])
    assert (row.findtext('onup'), row.findtext('ondown'), row.findtext('onleft')) == ('606', '605', '9005')


def test_the_rows_around_it_lead_to_it():
    controls = {c.get('id'): c for c in load('SkinSettings.xml').iter('control') if c.get('id')}
    assert controls['606'].findtext('ondown') == '607'
    assert controls['605'].findtext('onup') == '607'


def test_the_setting_has_its_description():
    desc = next(v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable')
                if v.get('name') == 'SkinSettingsDesc')
    assert ('Control.HasFocus(607)', '$LOCALIZE[31800]') in [(v.get('condition'), v.text) for v in desc]
