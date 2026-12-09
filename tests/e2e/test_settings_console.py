"""Settings console: group tiles on the system page, the rail, previews, levels 2 and 3, Back."""
import pathlib
import shutil
import time

import pytest

from conftest import _data, action, builtin, cond, info, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

FIRST_ENTRY = {1: 9211, 2: 9221, 3: 9231, 4: 9241, 5: 9251}


def label(name):
    return info(name)[name]


def system_tile(n):
    """Focus group tile n on the settings page (nc.page system): the first tile, then right."""
    builtin('SetProperty(nc.page,system,home)')
    builtin('SetFocus(9601,0,absolute)')
    wait_for('Control.HasFocus(9601) + Integer.IsEqual(Container(9601).CurrentItem,1)')
    action(*['right'] * (n - 1))


def settings_level(name):
    builtin('ActivateWindow(PlayerSettings)')
    wait_for('Window.IsActive(playersettings)')
    builtin('SetFocus(20)')
    for _ in range(4):
        if label('Control.GetLabel(20)') == name:
            break
        action('settingslevelchange', delay=0.8)
    assert label('Control.GetLabel(20)') == name
    action('back', delay=1)


@pytest.mark.parametrize('group', [1, 2, 3, 4, 5])
def test_group_tile_opens_console_at_its_first_entry(home, group):
    system_tile(group)
    action('select')
    wait_for('Window.IsActive(settings)')
    wait_for('Control.HasFocus({})'.format(FIRST_ENTRY[group]))
    screenshot('console-group-{}'.format(group))
    action('back')
    wait_for('Window.IsActive(home)')
    wait_for('Control.HasFocus(9601)')


def test_down_on_a_tile_opens_it_as_ok(home):
    """Down on a tile of the settings page opens its group as OK does; the footer names it."""
    system_tile(2)
    wait_for('Control.IsVisible(9196)')
    assert info('Control.GetLabel(9196)') != ''
    screenshot('console-down-hint')
    action('down')
    wait_for('Window.IsActive(settings)')
    wait_for('Control.HasFocus({})'.format(FIRST_ENTRY[2]))
    action('back', delay=1)
    wait_for('Window.IsActive(home)')
    wait_for('Control.HasFocus(9601)')


def test_levels_pick_on_the_left_only(home):
    """OK opens Kodi's page (level 3) with the cursor in its categories, on the first one. Back
    returns to the entry, Back to the system page."""
    system_tile(1)
    action('select')
    wait_for('Control.HasFocus(9211)')
    action('down')
    wait_for('Control.HasFocus(9212)')
    screenshot('console-level-2')
    action('select')
    wait_for('Window.IsActive(mediasettings)')
    wait_for('ControlGroup(3).HasFocus()')
    assert label('System.CurrentControl') == 'Library'
    screenshot('console-level-3')
    action('back')
    wait_for('Control.HasFocus(9212)')
    action('back')
    wait_for('Window.IsActive(home)')


def test_right_and_left_walk_the_levels(home):
    """Right on a rail entry opens its page (level 3, cursor in the categories), Left there goes
    back to the entry (level 2), Left again back to the system page (level 1)."""
    system_tile(1)
    action('select')
    wait_for('Control.HasFocus(9211)')
    action('down')
    wait_for('Control.HasFocus(9212)')
    action('right')
    wait_for('Window.IsActive(mediasettings)')
    wait_for('ControlGroup(3).HasFocus()')
    action('left')
    wait_for('Window.IsActive(settings)')
    wait_for('Control.HasFocus(9212)')
    action('left')
    wait_for('Window.IsActive(home)')
    wait_for('Control.HasFocus(9601)')


ENTRY_WINDOWS = [('9211', 'playersettings'), ('9221', 'interfacesettings'), ('9222', 'skinsettings'),
                 ('9223', 'profiles'), ('9231', 'addonbrowser'), ('9232', 'filemanager'),
                 ('9241', 'systemsettings'), ('9242', 'servicesettings'), ('9251', 'systeminfo'),
                 ('9252', 'eventlog')]


@pytest.mark.parametrize('entry,window', ENTRY_WINDOWS)
def test_right_in_left_out_on_every_entry(home, entry, window):
    builtin('ActivateWindow(settings)')
    wait_for('Window.IsActive(settings)')
    builtin('SetFocus({})'.format(entry))
    wait_for('Control.HasFocus({})'.format(entry))
    action('right')
    wait_for('Window.IsActive({})'.format(window))
    action('left')
    wait_for('Window.IsActive(settings)')
    wait_for('Control.HasFocus({})'.format(entry))
    builtin('ReplaceWindow(Home)')


CATEGORY_WINDOWS = ['playersettings', 'interfacesettings', 'mediasettings', 'systemsettings', 'servicesettings',
                    'pvrsettings', 'gamesettings']


@pytest.mark.parametrize('window', CATEGORY_WINDOWS)
def test_right_hint_only_in_the_categories(home, window):
    """→ select shows while the focus is in the categories and goes once Right took it into the
    settings, where Right leads nowhere (Kodi keeps the category focused there too)."""
    builtin('ActivateWindow({})'.format(window))
    wait_for('Window.IsActive({}) + ControlGroup(3).HasFocus()'.format(window))
    wait_for('Control.IsVisible(9058)')
    action('right')
    wait_for('ControlGroup(5).HasFocus()')
    wait_for('!Control.IsVisible(9058)')
    # back into the categories (Left on a text setting, the services' device name, moves its cursor)
    builtin('SetFocus(3)')
    wait_for('Control.IsVisible(9058)')
    builtin('ReplaceWindow(Home)')


def test_right_hint_in_add_on_settings(home):
    """The same in an add-on's settings dialog: → select in the categories, none in the settings."""
    builtin('Addon.OpenSettings(plugin.video.jellyfin)')
    wait_for('Window.IsActive(addonsettings)')
    builtin('SetFocus(3)')
    wait_for('Control.IsVisible(9058)')
    action('right')
    wait_for('ControlGroup(5).HasFocus()')
    wait_for('!Control.IsVisible(9058)')
    action('back')
    wait_for('!Window.IsActive(addonsettings)')


def test_rail_skips_headings(home):
    builtin('SetProperty(nc.settings.group,1,home)')
    builtin('ActivateWindow(settings)')
    wait_for('Control.HasFocus(9211)')
    entries = ['9211', '9212', '9213', '9221', '9222', '9223', '9231', '9232', '9241', '9242', '9251', '9252']
    if not cond('System.HasPVRAddon')['System.HasPVRAddon']:
        entries.remove('9213')  # live TV only with a PVR client
    seen = []
    for _ in entries:
        seen.append(label('System.CurrentControlID'))
        action('down')
    assert seen == entries
    wait_for('Control.HasFocus(9211)')  # Down on the last entry wraps to the first, as in Kodi


def test_event_log_from_the_rail(home):
    system_tile(5)
    action('select')
    wait_for('Control.HasFocus(9251)')
    action('down', 'select')
    wait_for('Window.IsActive(eventlog)')
    screenshot('eventlog')
    action('right')
    wait_for('Control.HasFocus(21)')
    assert label('Control.GetLabel(21)').startswith('Level')
    action('back')
    wait_for('Control.HasFocus(9252)')


def test_logging_link_lands_in_its_category(home):
    """Runs last: the button row of the event log keeps the logging button focused."""
    builtin('ActivateWindow(eventlog)')
    wait_for('Window.IsActive(eventlog)')
    builtin('SetFocus(9001)')
    action('select')
    wait_for('Window.IsActive(systemsettings)')
    wait_for('ControlGroup(3).HasFocus() + String.IsEqual(System.CurrentControl,Logging)')
    builtin('ReplaceWindow(Home)')


ELEC = 'service.coreelec.settings'
ELEC_FIXTURE = pathlib.Path(__file__).parent / 'fixtures' / ELEC
ELEC_WINDOW = 'Window.IsActive(service-CoreELEC-Settings-mainWindow.xml)'
ELEC_ENTRY = 9243


def _set_elec(enabled):
    rpc('Addons.SetAddonEnabled', {'addonid': ELEC, 'enabled': enabled})
    wait_for(('' if enabled else '!') + 'System.AddonIsEnabled({})'.format(ELEC))


def _elec_installed():
    try:
        return rpc('Addons.GetAddonDetails', {'addonid': ELEC, 'properties': ['enabled']})['addon']
    except RuntimeError:
        return None


@pytest.fixture(scope='module')
def elec_addon():
    """kodi-dev runs no CoreELEC: the stand-in in fixtures/ (its id, its window's name) is put
    into this Kodi for the module and taken out after it."""
    target = _data() / 'kodi' / 'addons' / ELEC
    shutil.copytree(ELEC_FIXTURE, target, dirs_exist_ok=True)
    builtin('UpdateLocalAddons')
    end = time.time() + 20
    while not _elec_installed() and time.time() < end:
        time.sleep(0.5)
    try:
        yield
    finally:
        rpc('Addons.SetAddonEnabled', {'addonid': ELEC, 'enabled': False})
        shutil.rmtree(target, ignore_errors=True)
        builtin('UpdateLocalAddons')


@pytest.fixture
def elec(elec_addon, home):
    _set_elec(True)
    yield
    if cond(ELEC_WINDOW)[ELEC_WINDOW]:
        action('back', delay=0.5)
    _set_elec(True)


def rail_group(n):
    """The console, opened from group tile n like a user does, on its first entry."""
    system_tile(n)
    action('select')
    wait_for('Window.IsActive(settings) + Control.HasFocus({})'.format(FIRST_ENTRY[n]))


def test_system_and_network_lists_the_os_settings_add_on(elec):
    """With CoreELEC's Configuration: System, Services, CoreELEC under 04; OK runs the add-on,
    Back returns to the entry."""
    rail_group(4)
    action('down')
    wait_for('Control.HasFocus(9242)')
    action('down')
    wait_for('Control.HasFocus({})'.format(ELEC_ENTRY))
    assert label('Control.GetLabel({})'.format(ELEC_ENTRY)) == 'CoreELEC'
    time.sleep(0.5)  # the preview fades in with the focus
    screenshot('settings-rail-coreelec')
    action('select')
    wait_for(ELEC_WINDOW, timeout=10)
    action('back')
    wait_for('!' + ELEC_WINDOW + ' + Window.IsActive(settings) + Control.HasFocus({})'.format(ELEC_ENTRY))
    action('down')
    wait_for('Control.HasFocus(9251)')


def test_system_and_network_without_the_add_on(elec):
    """Without it (or disabled: RunAddon cannot start it) the group keeps System and Services
    only, and Down from Services goes on to 05."""
    _set_elec(False)
    rail_group(4)
    action('down')
    wait_for('Control.HasFocus(9242)')
    assert not cond('Control.IsVisible({})'.format(ELEC_ENTRY))['Control.IsVisible({})'.format(ELEC_ENTRY)]
    action('down')
    wait_for('Control.HasFocus(9251)')


def test_os_settings_add_on_is_named_on_the_tile_of_04(elec):
    """No tile of its own: it is an entry of 04, so the system page names it on the tile of 04
    (five tiles either way)."""
    system_tile(4)
    wait_for('Integer.IsEqual(Container(9601).NumItems,5) + Integer.IsEqual(Container(9601).CurrentItem,4)')
    assert label('Container(9601).ListItem.Label2').endswith(', CoreELEC')
    screenshot('settings-coreelec-on-04')


def test_os_settings_add_on_unnamed_without_it(elec):
    _set_elec(False)
    system_tile(4)
    wait_for('Integer.IsEqual(Container(9601).NumItems,5) + Integer.IsEqual(Container(9601).CurrentItem,4)')
    # the tile's text is that of the frame drawn last, a slow frame later under load
    try:
        wait_for('!String.Contains(Container(9601).ListItem.Label2,ELEC)', timeout=3)
    except AssertionError:
        pass
    assert 'ELEC' not in label('Container(9601).ListItem.Label2')
