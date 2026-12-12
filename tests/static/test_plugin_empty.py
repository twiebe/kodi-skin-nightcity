"""Jellybear's empty folder (it adds no "Nothing here" line since 0.4.2): the video and music
windows say the list is empty, or that the filter matches nothing."""
from conftest import ROOT, parse

JELLYBEAR = 'String.StartsWith(Container.FolderPath,plugin://plugin.video.jellybear/)'
EMPTY = 'Integer.IsEqual(Container.NumItems,0)'


def _expressions():
    root = parse(ROOT / '1080i' / 'Includes_Base.xml')
    return {e.get('name'): e.text for e in root.iter('expression')}


def _strings(language):
    text = (ROOT / 'language' / ('resource.language.' + language) / 'strings.po').read_text(encoding='utf-8')
    return text


def test_the_condition_is_jellybear_empty_and_settled():
    cond = _expressions()['PluginListEmpty']
    for part in (JELLYBEAR, EMPTY, '!Container.IsUpdating'):
        assert part in cond


def test_both_windows_show_the_hint():
    for name in ('MyVideoNav.xml', 'MyMusicNav.xml'):
        root = parse(ROOT / '1080i' / name)
        assert 'PluginListEmpty' in [i.get('content') or i.text for i in root.iter('include')], name


def test_a_filter_says_no_matches_else_the_list_is_empty():
    include = next(i for i in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('include')
                   if i.get('name') == 'PluginListEmpty')
    labels = {c.findtext('label'): c.findtext('visible') for c in include.iter('control')}
    filtered = '!String.IsEmpty(Container.Property(filter.active))'
    assert labels['$LOCALIZE[31835]'] == '$EXP[PluginListEmpty] + ' + filtered
    assert labels['$LOCALIZE[31834]'] == '$EXP[PluginListEmpty] + String.IsEmpty(Container.Property(filter.active))'
    de = _strings('de_de')
    assert 'msgstr "Diese Liste ist leer."' in de and 'msgstr "Keine Treffer für diesen Filter."' in de
