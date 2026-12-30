"""Quick menu (Custom_1170_QuickMenu.xml): a small panel that slides in at the top right over
whatever is on screen, with the clock, the weather, the power commands and links to the settings
and the system page. Kodi's power menu (shutdownmenu: the S key, power and sleep keys) leads
there, so does a long press on Home (the skin's keymap) and the icon next to the clock in the
top line of Home. It replaces the power page of Home."""
import xml.etree.ElementTree as ET

from conftest import ROOT, parse
from navigation import load

WINDOW = 'Custom_1170_QuickMenu.xml'
POWER = [('Powerdown', 'System.CanPowerDown'), ('Reboot', 'System.CanReboot'),
         ('Suspend', 'System.CanSuspend'), ('RestartApp', '$EXP[CanRestartApp]'),
         ('Quit', None)]


def controls(root):
    return {c.get('id'): c for c in root.iter('control') if c.get('id')}


def actions(el, tag='onclick'):
    return [(a.get('condition') or '', a.text) for a in el.findall(tag)]


def test_window_is_a_dialog_with_focus_on_power_off():
    root = parse(ROOT / '1080i' / WINDOW)
    assert (root.get('type'), root.get('id')) == ('dialog', '1170')
    assert root.findtext('defaultcontrol') == '1220'
    assert root.find('defaultcontrol').get('always') == 'true'


def test_opening_starts_no_script():
    """Two Python interpreters starting at once can crash Kodi: the menu runs none at all."""
    assert 'RunScript' not in (ROOT / '1080i' / WINDOW).read_text(encoding='utf-8')


def test_slides_in_from_the_top_right():
    root = load(WINDOW)
    panel = controls(root)['1200']
    assert int(panel.findtext('left')) + int(panel.findtext('width')) == 1856
    assert panel.findtext('top') == '96'
    opens = [a for a in panel.findall('animation') if (a.get('type') or a.text) == 'WindowOpen']
    assert {a.get('effect') for a in opens} == {'slide', 'fade'}
    slide = next(a for a in opens if a.get('effect') == 'slide')
    x, y = (int(v) for v in slide.get('start').split(','))
    assert x > 0 and y < 0  # from up and right


def test_power_tiles_act_at_once_or_say_why_not():
    """No "are you sure" and no script: each tile runs its builtin where the device can do it,
    else Kodi notes that it cannot. Tiles the device cannot do are dimmed (property can)."""
    items = list(controls(load(WINDOW))['1220'].iter('item'))
    by_command = {}
    for item in items:
        for condition, action in actions(item):
            by_command.setdefault(action.split('(')[0], (item, condition))
    for command, condition in POWER:
        item, cond = by_command[command]
        if condition is None:
            assert cond == '' and item.findtext("property[@name='can']") == '1'
        else:
            assert cond == condition
            assert ('!' + condition if '|' not in condition else '![' + condition + ']',
                    'Notification($LOCALIZE[31089],$LOCALIZE[31154])') in actions(item)
            assert item.findtext("property[@name='can']") == '$VAR[QuickCan{}]'.format(command)
    assert not [i for i in items if i.find('visible') is not None]  # Kodi clicks by position


def test_shutdown_timer_tile_sets_and_cancels():
    items = list(controls(load(WINDOW))['1220'].iter('item'))
    timer = next(i for i in items if any('AlarmClock' in a for _, a in actions(i)))
    assert actions(timer) == [('!System.HasAlarm(shutdowntimer)', 'AlarmClock(shutdowntimer,Shutdown())'),
                              ('System.HasAlarm(shutdowntimer)', 'CancelAlarm(shutdowntimer)')]
    assert len(items) == 6


def test_weather_or_how_to_get_it():
    """With a weather add-on: temperature, conditions and place, OK opens Kodi's weather. Without
    one the tile says so and OK opens the weather settings."""
    weather = controls(load(WINDOW))['1210']
    # Kodi opens no window while a modal dialog is open
    # on Home the focus goes to the icon first: Back from the weather lands there, menu shown
    assert actions(weather) == [('', 'Dialog.Close(1170,true)'), ('!Window.IsActive(1170)', 'SetFocus(9109)'),
                                ('Weather.IsFetched', 'ActivateWindow(weather)'),
                                ('!Weather.IsFetched', 'ActivateWindow(servicesettings,weather)')]
    text = ET.tostring(load(WINDOW), encoding='unicode')
    for label in ('Weather.Temperature', 'Weather.Conditions', 'Weather.Location', '$LOCALIZE[31321]'):
        assert label in text


def test_links_to_settings_and_files():
    """Static items, so more links (later the user's own) are one item more. One settings link:
    the settings page of Home (nc.page system), which holds the machine facts and Kodi's settings
    groups; Kodi's own settings window and a system page beside it were one too many."""
    links = controls(load(WINDOW))['1230']
    items = links.findall('content/item')
    clicks = [[a for _, a in actions(i)] for i in items]
    # through the Home key window: it closes an info page, the OSD or a TMDb chain first, the
    # link alone would open its window under a dialog
    # the settings link keeps where it was chosen first (tests/static/test_settings_return.py)
    assert clicks[1] == ['Dialog.Close(1170,true)', 'SetProperty(nc.go,files,home)', 'ActivateWindow(1160)']
    assert clicks[0][-3:] == ['Dialog.Close(1170,true)', 'SetProperty(nc.go,system,home)', 'ActivateWindow(1160)']
    assert (items[0].findtext('label'), items[0].findtext('icon')) == ('$LOCALIZE[5]', 'ui/qm_settings.png')
    assert (items[1].findtext('label'), items[1].findtext('icon')) == ('$LOCALIZE[744]', 'ui/qm_files.png')
    assert (ROOT / 'media' / 'ui' / 'qm_files.png').exists()
    # the links fill the row, and the list reaches 10 px past them for the glow (test_glow.py)
    assert int(links.findtext('width')) == 192 * len(items) + 2 * 10


def test_rows_lead_into_each_other():
    c = controls(load(WINDOW))
    assert c['1210'].findtext('ondown') == '1220'
    assert c['1220'].findtext('onup') == '1210' and c['1220'].findtext('ondown') == '1230'
    assert c['1230'].findtext('onup') == '1220'


def test_up_from_the_top_goes_to_the_hamburger():
    """Up on the top row leaves the menu (DESIGN.md), onto the icon it opens from when Home is
    behind it; over another window it just closes."""
    weather = controls(load(WINDOW))['1210']
    assert actions(weather, 'onup') == [('', 'Dialog.Close(1170)'), ('Window.IsActive(home)', 'SetFocus(9109)')]


def test_kodis_power_menu_leads_here():
    """Like Arctic Fuse: the power menu (the S key, power and sleep keys, Home held) closes at once
    and hands over to nc_quick_key. Its own onload cannot tell whether Home is alone under it:
    Kodi evaluates all of a window's onload conditions while that window is the topmost modal
    dialog."""
    root = parse(ROOT / '1080i' / 'DialogButtonMenu.xml')
    assert actions(root, 'onload') == [('', 'Close'), ('', 'SetProperty(nc.quick.key,1,home)')]
    assert not list(root.iter('control'))


HOME_ALONE = 'Window.IsActive(home) + !System.HasActiveModalDialog'
PANEL_UP = '[Control.HasFocus(9109) | ControlGroup(9180).HasFocus]'
FROM = 'Window(Home).Property(nc.quick.from)'


def test_one_menu_on_home():
    """A frame later, the power menu gone: on Home with nothing modal over it the keys use the
    panel of Home, not the dialog (one menu, not two that behave a little differently). They
    go to the icon next to the clock, which shows it, remembering where the focus was; the same key
    again closes the menu like Back (the stand-in 9189).
    Over any other window the dialog opens and closes as before."""
    timer = next(t for t in parse(ROOT / '1080i' / 'Timers.xml').iter('timer') if t.findtext('name') == 'nc_quick_key')
    assert timer.findtext('start') == '!String.IsEmpty(Window(Home).Property(nc.quick.key))'
    assert timer.find('start').get('reset') == 'true'
    assert timer.findtext('stop') == 'true'
    assert actions(timer, 'onstop') == [
        ('', 'ClearProperty(nc.quick.key,home)'),
        ('Window.IsActive(1170)', 'Dialog.Close(1170)'),
        ('!Window.IsActive(1170) + ![{}]'.format(HOME_ALONE), 'ActivateWindow(1170)'),
        ('{} + !{}'.format(HOME_ALONE, PANEL_UP), 'SetProperty(nc.quick.from,$INFO[System.CurrentControlId],home)'),
        ('{} + !{}'.format(HOME_ALONE, PANEL_UP), 'SetFocus(9109)'),
        ('{} + {}'.format(HOME_ALONE, PANEL_UP), 'SetFocus(9189)'),
    ]


def test_leaving_the_icon_forgets_where_the_keys_came_from():
    """Off the icon to the menu the panel hides: a later key on the icon reached by hand goes to
    the page's entry, not to where an earlier key came from."""
    anchor = controls(load('Home.xml'))['9109']
    for d in ('onleft', 'onright'):
        assert ('', 'ClearProperty(nc.quick.from,home)') in actions(anchor, d), d


def test_icon_next_to_the_clock_shows_it():
    """Focus applies, OK goes (DESIGN.md): with the cursor on the icon the menu shows on Home,
    Down goes into it, Left and Right leave it. A panel of Home, not the dialog: a modal
    dialog would take the focus from the icon."""
    home = controls(load('Home.xml'))
    anchor = home['9109']
    assert anchor.findtext('ondown') == '1210'
    assert ('', '9109') in actions(home['9100'], 'onright')
    row = home['9190']
    assert row.get('type') == 'grouplist' and row.findtext('align') == 'right'
    # first entry: what plays while music plays (test_music.py), then the icon
    assert row.findall('control')[1].find("control[@type='radiobutton']").get('id') == '9109'
    panel = home['9180']
    assert panel.findtext('visible') == 'Control.HasFocus(9109) | ControlGroup(9180).HasFocus'
    # inside the menu the icon stays marked in the accent colour: Up and Back lead there
    assert anchor.findtext('selected') == 'ControlGroup(9180).HasFocus'
    assert anchor.find('textureradioonnofocus').get('colordiffuse') == 'accent'


def test_same_menu_on_home_and_as_dialog():
    """One body (QuickMenuBody) for both: the panel of Home and the dialog that the held Home
    key, the S key and the power menu open over any window."""
    def body(group):
        return [(c.tag, c.get('type'), c.get('id'), c.findtext('label')) for c in group.iter()
                if c.tag == 'control']
    dialog = controls(load(WINDOW))['1200']
    panel = controls(load('Home.xml'))['9180']
    assert body(dialog)[1:] == body(panel)[1:]
    for el in (dialog, panel):
        assert [el.findtext(k) for k in ('left', 'top', 'width', 'height')] == ['1216', '96', '640', '788']


def test_menu_on_home_over_the_page():
    """Drawn after the top line and the rows: over everything of Home but the backdrop that hides
    Home while an info page comes back."""
    root = load('Home.xml').find('controls')
    ids = [c.get('id') for c in root.findall('control')]
    assert ids.index('9180') == len(ids) - 3  # and the one as a chain starts (ChainCover)
    assert ids.index('9190') < ids.index('9180')


SHOWN = 'Control.HasFocus(9109) | ControlGroup(9180).HasFocus'


def test_dim_covers_the_top_line_but_the_icon():
    """The whole screen dims under the menu, the top line too. The layer lies under the top
    line, whose entries fade like the page: all but the icon with the focus, which stays clear."""
    root = load('Home.xml').find('controls')
    ids = [c.get('id') for c in root.findall('control')]
    assert ids.index('9188') < ids.index('9190') < ids.index('9100')
    dim = controls(root)['9188']
    assert dim.findtext('top') in (None, '0') and dim.findtext('height') == '1080'
    assert dim.findtext('width') == '1920'
    assert dim.findtext('visible') == SHOWN

    def fades(el):
        return [(a.get('start'), a.get('end')) for a in el.findall('animation')
                if a.text == 'Conditional' and a.get('effect') == 'fade' and SHOWN in a.get('condition')]
    home = controls(root)
    entries = [e for e in home['9190'].findall('control') if e.get('id') != '9199']
    assert len(entries) == 4  # what plays, the weather icon and temperature, the clock
    for el in entries + [home['9100']]:
        assert fades(el) == [('100', '45')], (el.get('id'), el.findtext('label'))
    assert not any(fades(el) for el in home['9199'].iter('control'))


def test_dim_does_not_rest_on_a_fade():
    """Home comes back with the menu shown (Back from the weather): the layer is visible from
    the start and plays no fade in. Its strength is in its colour, the fades only go to and
    from it, so it never stays at the full black of bg."""
    dim = controls(load('Home.xml'))['9188']
    assert dim.find('texture').get('colordiffuse') == 'dim'
    for a in dim.findall('animation'):
        assert {a.get('start'), a.get('end')} == {'0', '100'}, a.attrib
    for palette in (ROOT / 'colors').glob('*.xml'):
        colors = {c.get('name'): c.text for c in parse(palette).iter('color')}
        assert colors['dim'] == '8C' + colors['bg'][2:], palette.name


def test_back_closes_the_menu_on_home():
    """Back inside the panel of Home and Back on the icon close the menu: the focus goes to the
    stand-in 9189, which passes it to where it came from. A numeric target, so Kodi counts Back as
    done (Home's own Back would go to the window before). In the dialog the condition does not
    hold: Kodi's own Back closes it."""
    for window in ('Home.xml', WINDOW):
        c = controls(load(window))
        for cid in ('1210', '1220', '1230'):
            assert actions(c[cid], 'onback') == [('!Window.IsActive(1170)', '9189')], (window, cid)
    assert actions(controls(load('Home.xml'))['9109'], 'onback') == [('', '9189')]


def test_stand_in_returns_to_where_the_menu_was_opened_from():
    """Out of sight, outside the panel (taking the focus hides the panel). It passes the focus to
    nc.quick.from, else to the shown page's own entry (the settings page: its first row), and
    forgets it."""
    home = controls(load('Home.xml'))
    stand = home['9189']
    assert stand.get('type') == 'button'
    assert int(stand.findtext('left')) < 0 and int(stand.findtext('top')) < 0
    assert '9189' not in {c.get('id') for c in home['9180'].iter('control')}
    page = 'String.IsEqual(Window(Home).Property(nc.page),{})'.format
    empty = 'String.IsEmpty({})'.format(FROM)
    assert actions(stand, 'onfocus') == [
        ('!' + empty, 'SetFocus($INFO[{}])'.format(FROM)),
        ('{} + {}'.format(empty, page('movies')), 'SetFocus(9102)'),
        ('{} + {}'.format(empty, page('shows')), 'SetFocus(9103)'),
        ('{} + {}'.format(empty, page('search')), 'SetFocus(9104)'),
        ('{} + {}'.format(empty, page('music')), 'SetFocus(9107)'),
        ('{} + {}'.format(empty, page('musicvideos')), 'SetFocus(9120)'),
        ('{} + {}'.format(empty, page('tv')), 'SetFocus(9130)'),
        ('{} + {}'.format(empty, page('system')), 'SetFocus(9601)'),
        ('{} + ![{} | {} | {} | {} | {} | {} | {}]'.format(empty, page('movies'), page('shows'), page('search'), page('music'),
                                                       page('musicvideos'), page('tv'), page('system')),
         'SetFocus(9101)'),
        ('', 'ClearProperty(nc.quick.from,home)'),
    ]
    # should a target refuse the focus, the keys lead on to the top menu
    assert {stand.findtext(d) for d in ('onup', 'ondown', 'onleft', 'onright')} == {'9100'}


def test_every_way_onto_the_icon_remembers_where_it_came_from():
    """From the page onto the icon (Up from the settings page's first row, Left or Right off the
    top menu): the control it came from goes to nc.quick.from, Back returns there. Inside the
    menu Up leads to the icon without it: the origin stays."""
    import re
    home = load('Home.xml')
    panel = {c.get('id') for c in controls(home)['9180'].iter('control')}
    remember = ('', 'SetProperty(nc.quick.from,$INFO[System.CurrentControlId],home)')
    onto = []
    for c in home.iter('control'):
        if c.get('id') in panel or c.get('id') in ('9109', '9189'):
            continue
        for d in ('onup', 'ondown', 'onleft', 'onright'):
            texts = [(e.text or '').strip() for e in c.findall(d)]
            if any(t == '9109' or re.match(r'SetFocus\(9109[,)]', t) for t in texts):
                onto.append((c.get('id'), d))
                assert remember in actions(c, d), (c.get('id'), d)
    assert {('9100', 'onleft'), ('9100', 'onright'), ('9601', 'onup')} <= set(onto)


def test_power_page_is_gone():
    for name in ('Home.xml', 'Includes_Home.xml', 'Variables.xml'):
        text = (ROOT / '1080i' / name).read_text(encoding='utf-8')
        assert 'nc.page),power)' not in text and 'PowerWidgets' not in text and 'PowerHero' not in text, name
    assert '9106' not in controls(load('Home.xml'))


def test_weather_beside_the_clock():
    """With a weather service set up: its icon and the temperature left of the clock, in the
    clock's colour; without one nothing, the clock stays where it is."""
    row = controls(load('Home.xml'))['9190']
    parts = row.findall('control')
    assert [(c.get('type'), c.findtext('visible')) for c in parts] == [
        ('button', 'Player.HasAudio'), ('group', None), ('image', 'true + Weather.IsFetched'),
        ('label', 'true + Weather.IsFetched'), ('label', None)]
    icon, temperature, clock = parts[2:]
    assert icon.find('texture').text == 'ui/weather/$INFO[Window(Weather).Property(Current.FanartCode)].png'
    assert icon.find('texture').get('fallback') == 'ui/qm_weather.png'
    assert icon.find('texture').get('colordiffuse') == clock.findtext('textcolor')
    assert temperature.findtext('label') == '$INFO[Weather.Temperature]'
    assert temperature.findtext('font') == clock.findtext('font') == 'font_num'
    assert clock.findtext('label') == '$INFO[System.Time]'


def test_top_menu_wraps_around():
    """Left on home reaches the icon next to the clock, right on the icon home again; left on the
    icon goes to the last menu entry shown, not to the page that had the focus last."""
    from focus import Page, State
    page = Page('Home.xml')
    hidden = {'Skin.HasSetting(nc.menu.hide.{})'.format(n): False for n in ('home', 'movies', 'shows', 'music', 'musicvideos', 'tv', 'search')}
    hidden['System.HasPVRAddon'] = False
    hidden['Library.HasContent(music)'] = False
    hidden['Library.HasContent(musicvideos)'] = False
    hidden['Player.HasAudio'] = False
    state = State(extra=hidden)
    assert page.move('9101', 'onleft', state)[0] == '9109'
    assert page.move('9109', 'onright', state)[0] == '9101'
    assert page.move('9109', 'onleft', state)[0] == '9104'
    assert page.move('9104', 'onright', state)[0] == '9109'
    hidden['Skin.HasSetting(nc.menu.hide.search)'] = True
    assert page.move('9109', 'onleft', State(extra=hidden))[0] == '9103'
    # music sits between shows and search, only with music in the library
    assert page.move('9109', 'onleft', State(extra=dict(hidden, **{'Library.HasContent(music)': True})))[0] == '9107'
    assert page.move('9109', 'onleft', State(extra=dict(hidden, **{'Library.HasContent(music)': True,
                                                                 'Skin.HasSetting(nc.menu.hide.music)': True})))[0] == '9103'
    # music videos after music, only with music videos in the library
    assert page.move('9109', 'onleft', State(extra=dict(hidden, **{'Library.HasContent(music)': True,
                                                                 'Library.HasContent(musicvideos)': True})))[0] == '9120'
    assert page.move('9109', 'onleft', State(extra=dict(hidden, **{'Library.HasContent(musicvideos)': True,
                                                                 'Skin.HasSetting(nc.menu.hide.musicvideos)': True})))[0] == '9103'
    # live TV after them, only with a PVR client
    assert page.move('9109', 'onleft', State(extra=dict(hidden, **{'Library.HasContent(music)': True,
                                                                 'System.HasPVRAddon': True})))[0] == '9130'
    hidden.update({'Skin.HasSetting(nc.menu.hide.{})'.format(n): True for n in ('movies', 'shows', 'search')})
    assert page.move('9109', 'onleft', State(extra=hidden))[0] == '9101'
    # without the home page right on the icon goes round to the first page shown
    hidden.update({'Skin.HasSetting(nc.menu.hide.home)': True, 'Skin.HasSetting(nc.menu.hide.shows)': False})
    assert page.move('9109', 'onright', State(extra=hidden))[0] == '9103'


def test_settings_page_only_from_the_quick_menu():
    """The settings page is not in the top menu: the quick menu leads there."""
    home = controls(load('Home.xml'))
    assert '9105' not in home and '9118' not in home
    # up from the page: the icon it is reached from, the page stays
    assert ('', '9109') in actions(home['9601'], 'onup')


def test_menu_icon_is_a_hamburger():
    """Three bars of the same length, without the knobs of a slider."""
    from PIL import Image
    alpha = Image.open(ROOT / 'media' / 'ui' / 'qm_menu.png').split()[-1]
    width, height = alpha.size
    rows = [[x for x in range(width) if alpha.getpixel((x, y)) > 128] for y in range(height)]
    bars, spans = [], set()
    for y, row in enumerate(rows):
        if row:
            spans.add((row[0], row[-1]))
            if not rows[y - 1]:
                bars.append(y)
    assert len(bars) == 3
    assert len(spans) == 1, spans
    assert not (ROOT / 'media' / 'ui' / 'qm_anchor.png').exists()
    assert 'ui/qm_menu.png' in (ROOT / '1080i' / 'Includes_Home.xml').read_text(encoding='utf-8')


def test_power_tiles_mirror_the_row_above():
    """The second row mirrors the first, the system over Kodi: power off over exit Kodi, reboot
    over restart Kodi; the timer last."""
    items = list(controls(load(WINDOW))['1220'].iter('item'))
    commands = [actions(i)[0][1].split('(')[0] for i in items]
    assert commands == ['Powerdown', 'Reboot', 'Suspend', 'Quit', 'RestartApp', 'AlarmClock']
    icons = [i.findtext('icon') for i in items]
    assert icons == ['ui/qm_power.png', 'ui/qm_reboot.png', 'ui/qm_standby.png', 'ui/qm_quit.png',
                     'ui/qm_restartapp.png', 'ui/qm_timer.png']


def test_power_icons_come_from_the_texture_tool():
    """Power off is the power symbol, reboot the same with an arrow at the end of its ring,
    suspend the outline of a crescent moon, restart Kodi two arrows round a circle, exit Kodi an
    arrow out of a door frame: one stroke,
    drawn by tools/make_textures.py, square and centred."""
    from PIL import Image
    tool = (ROOT / 'tools' / 'make_textures.py').read_text(encoding='utf-8')
    for name in ('qm_power', 'qm_reboot', 'qm_standby', 'qm_restartapp', 'qm_quit'):
        assert "'{}.png'".format(name) in tool, name
        image = Image.open(ROOT / 'media' / 'ui' / (name + '.png')).convert('RGBA')
        assert image.size == (64, 64), name
        left, top, right, bottom = image.getchannel('A').getbbox()
        assert abs((left + right) - 64) <= 3 and abs((top + bottom) - 64) <= 3, (name, left, top, right, bottom)


def test_ok_on_the_icon_opens_the_settings():
    """OK on the icon opens the settings as the menu's settings link does; Back held there
    returns to where the focus came onto the icon from (settings_return), else to the icon."""
    home = controls(load('Home.xml'))
    link = next(i for i in home['1230'].iter('item') if i.findtext('icon') == 'ui/qm_settings.png')
    assert [a.text for a in link.findall('onclick')][-2:] == ['SetProperty(nc.go,system,home)', 'ActivateWindow(1160)']
    quick = 'String.IsEmpty(Window(Home).Property(nc.quick.from))'
    assert actions(home['9109']) == [
        ('', 'ClearProperty(nc.settings.info,home)'),
        ('!' + quick, 'SetProperty(nc.settings.from,"$VAR[SettingsFrom]",home)'),
        (quick, 'SetProperty(nc.settings.from,"home|$INFO[Window(Home).Property(nc.page)]|9109",home)'),
        ('', 'SetProperty(nc.go,system,home)'),
        ('', 'ActivateWindow(1160)')]


def test_up_closes_the_quick_menu_with_its_fade():
    """Up from the top of the menu closes it as Back does: not forced, so its WindowClose fade
    plays (a forced close skips it, the menu was just gone)."""
    text = (ROOT / '1080i' / 'Includes_Home.xml').read_text(encoding='utf-8')
    assert '<onup>Dialog.Close(1170)</onup>' in text
    assert '<onup>Dialog.Close(1170,true)</onup>' not in text
