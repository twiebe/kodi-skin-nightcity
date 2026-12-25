"""Show the key hints (SkinSettings.xml 607, Main menu under Appearance): on by default, off it
hides every hint at once (HintsShown), on Home, in a dialog, in the tour, and in the skin
settings themselves. The dialogs that keep room for a side hint narrow to 40 without them
(DialogFrameSides), the context menu drops its strip: screenshots of each kind on and off."""
import pytest

from conftest import action, builtin, builtins, cond, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

OFF = 'Skin.HasSetting(nc.hints.off)'


def shows(condition):
    return cond(condition)[condition]


def hints(on):
    builtin('Skin.Reset(nc.hints.off)' if on else 'Skin.SetBool(nc.hints.off)')
    wait_for(('!' if on else '') + OFF)


@pytest.fixture
def clean(home):
    yield
    builtin('Dialog.Close(all,true)')
    builtins('Skin.Reset(nc.hints.off)', 'Skin.SetString(nc.onboard,done)',
             'ClearProperty(nc.onboard.pending,home)', 'ClearProperty(nc.onboard.mode,home)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def skin_settings_menu():
    builtin('ActivateWindow(skinsettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9005)')
    wait_for('String.IsEqual(Window.Property(nc.hp.tab),menu)')


def test_on_by_default_and_the_row_switches_it(clean):
    assert not shows(OFF)
    skin_settings_menu()
    assert shows('Control.IsVisible(9059)') and shows('Control.IsVisible(9058)')
    builtin('SetFocus(607)')
    wait_for('Control.HasFocus(607)')
    action('select')
    wait_for(OFF)
    wait_for('!Control.IsVisible(9059) + !Control.IsVisible(9058)')
    assert shows('Control.HasFocus(607)')
    action('select')
    wait_for('!' + OFF)
    wait_for('Control.IsVisible(9059)')


def test_the_row_sits_between_tint_and_the_han_forms(clean):
    skin_settings_menu()
    builtin('SetFocus(602)')
    wait_for('Control.HasFocus(602)')
    # Tint artwork is disabled outside the phosphor schemes: Down goes past it
    action('down')
    if shows('Control.HasFocus(606)'):
        action('down')
    wait_for('Control.HasFocus(607)')
    action('down')
    wait_for('Control.HasFocus(605)')
    action('up')
    wait_for('Control.HasFocus(607)')


@pytest.mark.parametrize('on', [True, False], ids=['on', 'off'])
def test_home_footer(clean, on):
    hints(on)
    builtin('SetFocus(9102)')
    wait_for('Control.HasFocus(9102)')
    wait_for('Control.IsVisible(9195)' if on else '!Control.IsVisible(9195)')
    screenshot('hints-home-{}'.format('on' if on else 'off'))


@pytest.mark.parametrize('on', [True, False], ids=['on', 'off'])
def test_select_dialog(clean, on):
    """The section dialog of a slot keeps its room for ← and → either way."""
    hints(on)
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9002)')
    wait_for('String.IsEqual(Window.Property(nc.hp.tab),home)')
    builtin('SetFocus(225)')
    wait_for('Control.HasFocus(225)')
    action('select')
    wait_for('Window.IsActive(selectdialog) + Control.HasFocus(6)', timeout=15)
    if on:
        wait_for('Control.IsVisible(9059) + Control.IsVisible(9058)')
    else:
        wait_for('!Control.IsVisible(9059) + !Control.IsVisible(9058)')
    screenshot('hints-select-{}'.format('on' if on else 'off'))
    action('back')
    wait_for('!Window.IsActive(selectdialog)')


@pytest.mark.parametrize('on', [True, False], ids=['on', 'off'])
def test_tour(clean, on):
    hints(on)
    builtin('ActivateWindow(skinsettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9008)')
    wait_for('Control.IsVisible(900)')
    builtin('SetFocus(913)')
    wait_for('Control.HasFocus(913)')
    action('select')
    wait_for('Window.IsVisible(1120)')
    wait_for('Control.HasFocus(1125)')
    # page 2: both sides lead somewhere
    action('right')
    wait_for('Integer.IsEqual(Container(1121).CurrentItem,2)')
    if on:
        wait_for('Control.IsVisible(1126) + Control.IsVisible(1127)')
    else:
        wait_for('!Control.IsVisible(1126) + !Control.IsVisible(1127)')
    screenshot('hints-tour-{}'.format('on' if on else 'off'))


@pytest.mark.parametrize('on', [True, False], ids=['on', 'off'])
def test_addon_settings(clean, on):
    hints(on)
    builtin('Addon.OpenSettings(plugin.video.jellyfin)')
    wait_for('Window.IsActive(addonsettings)')
    builtin('SetFocus(3)')
    wait_for('ControlGroup(3).HasFocus()')
    wait_for('Control.IsVisible(9058)' if on else '!Control.IsVisible(9058)')
    screenshot('hints-addonsettings-{}'.format('on' if on else 'off'))
    action('back')
    wait_for('!Window.IsActive(addonsettings)')


@pytest.mark.parametrize('on', [True, False], ids=['on', 'off'])
def test_text_viewer(clean, on):
    """The viewer of a plot (scripts/nightcity.py plot), here the spotlight's."""
    hints(on)
    builtin('SetFocus(9102)')
    wait_for('Integer.IsGreater(Container(9000).NumItems,0)', timeout=15)
    builtin('NotifyAll(nightcity,plot:Container(9000).ListItem)')
    wait_for('Window.IsActive(textviewer)', timeout=10)
    wait_for('Control.IsVisible(9059)' if on else '!Control.IsVisible(9059)')
    screenshot('hints-textviewer-{}'.format('on' if on else 'off'))
    action('back')
    wait_for('!Window.IsActive(textviewer)')


@pytest.mark.parametrize('on', [True, False], ids=['on', 'off'])
def test_context_menu(clean, on):
    hints(on)
    builtin('SetFocus(9102)')
    wait_for('Control.HasFocus(9102)')
    action('down')
    wait_for('!ControlGroup(9100).HasFocus()')
    rpc('Input.ContextMenu')
    wait_for('Window.IsVisible(contextmenu)')
    wait_for('Control.HasFocus(1001)')
    shown = ' | '.join('Control.IsVisible({})'.format(9100 + n) for n in range(1, 18))
    assert shows(shown) == on
    screenshot('hints-contextmenu-{}'.format('on' if on else 'off'))
    action('back')
    wait_for('!Window.IsVisible(contextmenu)')
