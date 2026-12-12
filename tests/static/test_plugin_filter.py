"""A plugin's list in the video and music windows: the library's filter for a plugin that filters
itself (docs/plugin-filter.md, scripts/nightcity.py plugin_filter) and the jump bar of the music
library in the video window (test_music_bar.py). No add-on is named: the container properties
are the only signal."""
import importlib.util
import re

from conftest import ROOT, parse

VIDEO = 'MyVideoNav.xml'
MUSIC = 'MyMusicNav.xml'
BAR = '5200'
READY = '!String.IsEmpty(Window(Home).Property(nc.lib.bar))'
FILTERABLE = 'String.StartsWith(Container.FolderPath,plugin://) + !String.IsEmpty(Container.Property(filter.groups))'
FILTERED = ('!String.IsEmpty(Window(Home).Property(nc.pluginfilter.path)) + '
            'String.IsEqual(Container.FolderPath,Window(Home).Property(nc.pluginfilter.path))')


def _root(name=VIDEO):
    return parse(ROOT / '1080i' / name)


def _controls(name=VIDEO):
    return {c.get('id'): c for c in _root(name).iter('control') if c.get('id')}


def _pill(cid, name=VIDEO):
    return next(i for i in _root(name).iter('include') if i.get('content') == 'PillButton'
                and any(p.get('name') == 'id' and p.get('value') == cid for p in i.findall('param')))


def _params(call):
    return {p.get('name'): p.get('value') for p in call.findall('param')}


def _actions(element, tag):
    return [(e.get('condition'), (e.text or '').strip()) for e in element.findall(tag)]


def _includes():
    found = {}
    for name in ('Includes_Base.xml', 'Variables.xml', 'Includes_Music.xml'):
        for el in _root(name).iter():
            if el.tag in ('expression', 'variable') and el.get('name'):
                found[el.get('name')] = el
    return found


ATOM = re.compile(r'String\.(StartsWith|IsEmpty|Contains|IsEqual)\(([^,()]+(?:\([^()]*\))?)(?:,([^()]*))?\)')


def holds(condition, info):
    """A condition of String tests over the info labels in INFO, $EXP resolved."""
    expressions = _includes()
    while '$EXP[' in condition:
        condition = re.sub(r'\$EXP\[(\w+)\]', lambda m: '[' + expressions[m.group(1)].text + ']', condition)

    def atom(m):
        test, value, arg = m.group(1), info.get(m.group(2), ''), m.group(3)
        return str({'StartsWith': lambda: value.startswith(arg), 'IsEmpty': lambda: not value,
                    'Contains': lambda: arg in value, 'IsEqual': lambda: value == arg}[test]())
    python = ATOM.sub(atom, condition)
    python = python.replace('[', '(').replace(']', ')').replace('+', ' and ').replace('|', ' or ').replace('!', ' not ')
    assert re.fullmatch(r'[\sA-Za-z()]*', python), python
    return eval(python)


def _nightcity():
    spec = importlib.util.spec_from_file_location('nightcity', ROOT / 'scripts' / 'nightcity.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_plugin_that_filters_itself_is_known_by_its_properties_alone():
    assert _includes()['PluginFilterable'].text == FILTERABLE
    assert _includes()['PluginFiltered'].text == FILTERED
    for text in ('PluginFilterable', 'PluginFiltered'):
        assert 'plugin.video.' not in _includes()[text].text
    folder = 'plugin://plugin.video.example/browse/1'
    assert holds('$EXP[PluginFilterable]', {'Container.FolderPath': folder, 'Container.Property(filter.groups)': 'genre'})
    assert not holds('$EXP[PluginFilterable]', {'Container.FolderPath': folder})
    assert not holds('$EXP[PluginFilterable]', {'Container.FolderPath': 'videodb://movies/titles/',
                                                'Container.Property(filter.groups)': 'genre'})


def test_both_menus_of_the_video_window_have_the_filter():
    """The library's column (9070) for movies and shows, Kodi's menu (9060) for the rest: episodes
    and music videos filter too."""
    for menu, cid in (('9070', '9075'), ('9060', '9061')):
        params = _params(_pill(cid))
        assert params['label'] == '$LOCALIZE[31502]: $VAR[PluginFilterLabel]'
        assert params['visible'] == '$EXP[PluginFilterable]'
        assert params['onclick'] == 'NotifyAll(nightcity,plugin_filter)'
        assert params['width'] == '459'
        ids = [p.get('value') for i in _controls()[menu].iter('include') if i.get('content') == 'PillButton'
               for p in i.findall('param') if p.get('name') == 'id']
        assert ids[-1] == cid, menu


def test_the_header_and_the_pill_name_the_choice_while_its_folder_shows():
    label = _includes()['PluginFilterLabel']
    values = [(v.get('condition'), v.text) for v in label.findall('value')]
    assert values == [('$EXP[PluginFiltered] + !String.IsEmpty(Window(Home).Property(nc.pluginfilter.label))',
                       '$INFO[Window(Home).Property(nc.pluginfilter.label)]'), (None, '$LOCALIZE[31503]')]


def test_the_music_window_filters_a_plugins_folder_by_genre():
    condition = _includes()['MusicFilterable'].text
    assert condition.endswith('| [$EXP[PluginFilterable] + String.Contains(Container.Property(filter.groups),genre)]')
    folder = 'plugin://plugin.audio.example/albums'
    assert holds(condition, {'Container.FolderPath': folder, 'Container.Property(filter.groups)': 'genre'})
    assert not holds(condition, {'Container.FolderPath': folder, 'Container.Property(filter.groups)': 'watched'})
    assert _params(_pill('9061', MUSIC))['onclick'] == 'NotifyAll(nightcity,music_filter)'


def test_the_service_knows_the_commands():
    commands = _nightcity().COMMANDS
    assert 'plugin_filter' in commands and 'video_bar' in commands


# --- the jump bar --------------------------------------------------------------------------------

def test_keys_of_the_video_bar():
    call = _pill(BAR)
    assert _actions(call, 'onup') == [(None, 'NotifyAll(nightcity,video_bar:step:-1)')]
    assert _actions(call, 'ondown') == [(None, 'NotifyAll(nightcity,video_bar:step:1)')]
    assert _actions(call, 'onleft') == [('Control.IsVisible(9070)', '9070'), (None, '9060')]
    assert _actions(call, 'onright') == [(None, 'noop')]
    assert _actions(call, 'onback') == [(None, 'NotifyAll(nightcity,video_bar:cancel)'),
                                        ('Control.IsVisible(51)', '51'), (None, '50')]
    assert _actions(call, 'onunfocus') == [(None, 'NotifyAll(nightcity,video_bar:leave)')]
    params = _params(call)
    assert params['onclick'] == 'NotifyAll(nightcity,video_bar:ok)'
    assert params['onfocus'] == 'NotifyAll(nightcity,video_bar:enter)'
    assert params['visible'] == READY
    assert params['color'] == params['textcolor'] == '00FFFFFF'


def test_both_views_and_menus_reach_the_bar():
    controls = _controls()
    for view in ('50', '51'):
        assert _actions(controls[view], 'onright')[0] == (None, 'NotifyAll(nightcity,video_bar:prepare)')
        assert controls[view].findtext('pagecontrol') == '5900'
    for menu in ('9060', '9070'):
        assert _actions(controls[menu], 'onright')[0] == (READY, BAR)
    assert 'NotifyAll(nightcity,video_bar:changed)' in [o.text for o in _root().findall('onload')]


def test_a_new_sort_reloads_the_bars_groups():
    changed = 'NotifyAll(nightcity,video_bar:changed)'
    for cid in ('2', '3', '4'):
        assert _params(_pill(cid))['onclick'] == changed
    assert _params(_pill('9072'))['onclick2'] == changed
    # the sort pill opens Kodi's chooser: the script reloads the groups once it closed
    assert _params(_pill('9071'))['onclick'] == 'NotifyAll(nightcity,video_sort)'


def test_the_title_comes_in_while_the_bar_has_the_focus():
    nc = _nightcity()
    limit = nc.BAR_RIGHT - nc.bar_width('Nov 26') + 10
    titles = {}
    for group in _root().iter('control'):
        if group.get('type') == 'group' and (group.findtext('description') or '').startswith('title '):
            call = next(i for i in group.iter('include') if i.get('content') == 'LibraryTitle')
            titles[group.findtext('description')] = (group.findtext('visible'), int(_params(call)['width']))
    assert titles['title wide'][0].endswith(' + !Control.HasFocus(5200)') and titles['title wide'][1] == 439
    assert titles['title narrow'][0].endswith(' + Control.HasFocus(5200)')
    assert 1431 + titles['title narrow'][1] <= limit
    assert nc._video_bar.menu_buttons == nc.VIDEO_MENU_BUTTONS
    for cid in nc.VIDEO_MENU_BUTTONS:
        assert _params(_pill(str(cid)))['width'] == str(nc.BAR_MENU_WIDE), cid


def test_every_back_key_reaches_the_bar_and_leaves_the_window_elsewhere():
    keymap = _nightcity().BACK_KEYMAP
    section = keymap[keymap.index('<videos>'):keymap.index('</videos>')]
    for key in ('escape', 'back', 'rightclick'):
        assert '<{0}>NotifyAll(nightcity,video_bar:escape)</{0}>'.format(key) in section
