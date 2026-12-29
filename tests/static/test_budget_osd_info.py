"""Budget and box office on a movie's info page, and no info button in the player's controls."""
from conftest import ROOT, parse

SKIN = ROOT / '1080i'
NOT_ZERO = '!String.IsEqual({0},$0)'


def _details():
    row = None
    for g in parse(SKIN / 'DialogVideoInfo.xml').iter('control'):
        if g.get('type') == 'grouplist' and g.findtext('left') == '1400' and g.findtext('top') == '116':
            row = g
    assert row is not None
    return [{p.get('name'): p.get('value') for p in i.findall('param')} for i in row.findall('include')
            if i.get('content') == 'InfoDetail']


def test_budget_and_box_office_after_the_age_rating():
    """TMDb Helper has both, formatted ($63,000,000): a TMDb page carries them on its item, for a
    library movie the skin's service keeps them for the page (nc.kept.info.*, as the ratings line).
    Shown only with a value other than $0."""
    rows = _details()
    keys = [r['key'] for r in rows]
    assert keys[:5] == ['$LOCALIZE[31126]', '$LOCALIZE[31127]', '$LOCALIZE[31128]', '$LOCALIZE[31129]', '$LOCALIZE[31136]']
    for key, prop, service in (('$LOCALIZE[31471]', 'ListItem.Property(budget)', 'Window(Home).Property(nc.kept.info.Budget)'),
                               ('$LOCALIZE[31472]', 'ListItem.Property(revenue)', 'Window(Home).Property(nc.kept.info.Revenue)')):
        own, theirs = [r for r in rows if r['key'] == key]
        assert own['value'] == prop and theirs['value'] == service, key
        assert own['visible'] == '!String.IsEmpty({0}) + {1}'.format(prop, NOT_ZERO.format(prop)), key
        assert theirs['visible'].startswith('String.IsEmpty({0}) + !String.IsEmpty({1}) + {2}'.format(
            prop, service, NOT_ZERO.format(service))), key
    assert keys[5:] == ['$LOCALIZE[31471]'] * 2 + ['$LOCALIZE[31472]'] * 2


def test_strings():
    po = (ROOT / 'language' / 'resource.language.en_gb' / 'strings.po').read_text(encoding='utf-8')
    assert 'msgctxt "#31471"\nmsgid "budget"\n' in po and 'msgctxt "#31472"\nmsgid "box office"\n' in po


def test_no_info_button_in_the_player():
    """The player's controls start with subtitles, in live TV with channels and guide: the plot shows on the OSD, the page of what
    plays is one Back away. The info button (612) and its script command are gone."""
    row = next(g for g in parse(SKIN / 'VideoOSD.xml').iter('control') if g.get('id') == '620')
    pills = [i for i in row.findall('include') if i.get('content') == 'PillButton']
    ids = [next(p.get('value') for p in i.findall('param') if p.get('name') == 'id') for i in pills]
    assert ids[:3] == ['615', '616', '605'] and '612' not in ids  # live TV's buttons are 615 and 616
    assert 'player_info' not in (ROOT / 'scripts' / 'nightcity.py').read_text(encoding='utf-8')


def test_service_values_only_for_the_page_they_belong_to():
    """TMDb Helper's base_dbid and base_label follow the page before its lookup is done: read
    straight from TMDb Helper, going from one film to the next its budget and box office were the
    film's before for a while. The page reads what the service kept for its own title."""
    rows = _details()
    for row in rows:
        assert 'TMDbHelper' not in row['value'] + row.get('visible', ''), row['key']
        if 'nc.kept.info' in row['value']:
            assert row['visible'].endswith(' + $EXP[InfoKeptIsItem]'), row['key']
