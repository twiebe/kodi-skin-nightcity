"""Skin settings, All scripts (experimental): the fontset of the font add-on resource.font.nightcity.

Needs the add-on in the Kodi under test: mount its folder with
kdev pool up ... --addon /workspaces/kodi-font-nightcity/resource.font.nightcity."""
import pytest

from conftest import builtin, cond, info, kodi_log, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

ADDON = 'resource.font.nightcity'


def font():
    return info('Skin.Font')['Skin.Font']


@pytest.fixture
def font_addon(home):
    try:
        rpc('Addons.GetAddonDetails', {'addonid': ADDON})
    except RuntimeError:
        pytest.skip('no {} in this Kodi: mount it with --addon'.format(ADDON))
    yield
    rpc('Addons.SetAddonEnabled', {'addonid': ADDON, 'enabled': True})
    if font() != 'Default':
        rpc('Settings.SetSettingValue', {'setting': 'lookandfeel.font', 'value': 'Default'})
        wait_for('String.IsEqual(Skin.Font,Default)', timeout=30)


def test_all_scripts_toggles_the_fontset(font_addon):
    builtin('NotifyAll(nightcity,all_scripts)')
    wait_for('String.IsEqual(Skin.Font,All scripts)', timeout=30)
    builtin('ActivateWindow(skinsettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9005)')
    builtin('SetFocus(604)')
    wait_for('Control.HasFocus(604)')
    assert cond('Control.IsVisible(604)')['Control.IsVisible(604)']
    screenshot('all-scripts-on')
    # the fonts load from the add-on, not arial.ttf in their place
    assert 'NightcityHybrid' not in kodi_log('Unable to load font')
    builtin('NotifyAll(nightcity,all_scripts)')
    wait_for('String.IsEqual(Skin.Font,Default)', timeout=30)


def test_all_scripts_enables_a_disabled_font_addon(font_addon):
    rpc('Addons.SetAddonEnabled', {'addonid': ADDON, 'enabled': False})
    builtin('NotifyAll(nightcity,all_scripts)')
    wait_for('String.IsEqual(Skin.Font,All scripts)', timeout=30)
    assert rpc('Addons.GetAddonDetails', {'addonid': ADDON, 'properties': ['enabled']})['addon']['enabled']
