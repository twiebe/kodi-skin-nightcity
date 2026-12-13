"""Resume never names a percentage, on Home's spotlight and peek rows neither (owner 2026-12-14).
The info page's play button (owner 2026-12-14): Resume without a percentage, the progress line
under the buttons shows how far; no From start button, Kodi's context menu (…) has Play from
beginning."""
from conftest import ROOT, parse

SKIN = ROOT / '1080i'


def test_resume_names_no_percentage():
    [play] = [v for v in parse(SKIN / 'Variables.xml').iter('variable') if v.get('name') == 'InfoPlayLabel']
    for value in play.findall('value'):
        assert 'PercentPlayed' not in value.text and '%' not in value.text, value.text
    assert '▶ $LOCALIZE[31043]' in [v.text for v in play.findall('value')]


def test_no_from_start_button():
    info = parse(SKIN / 'DialogVideoInfo.xml')
    assert not [c for c in info.iter('control') if c.get('id') == '9002']
    assert not [i for i in info.iter('include') if i.get('content') == 'PillButton'
                and {p.get('name'): p.get('value') for p in i.findall('param')}.get('id') == '9002']
    for path in SKIN.glob('*.xml'):
        assert '$LOCALIZE[31123]' not in path.read_text(encoding='utf-8'), path.name
    english = (ROOT / 'language' / 'resource.language.en_gb' / 'strings.po').read_text(encoding='utf-8')
    assert 'msgctxt "#31123"' not in english


def test_no_resume_names_a_percentage_anywhere():
    for path in SKIN.glob('*.xml'):
        assert 'PercentPlayed]%' not in path.read_text(encoding='utf-8'), path.name
