"""Skin settings, Fonts for all languages (experimental): the fontset of a region, whose fonts come from the font
add-on resource.font.nightcity.<region>.

Needs the add-ons in the Kodi under test: build them (tools/build_fonts.py in kodi-font-nightcity)
and mount each folder of its _build/addons with kdev pool up ... --addon DIR."""
import pytest

from conftest import action, builtin, info, kodi_log, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

ADDON = 'resource.font.nightcity.{}'


def label(i):
    key = 'Container(3).ListItemAbsolute({}).Label'.format(i)
    return info(key)[key]


@pytest.fixture
def font_addons(home):
    for region in ('jp', 'sc', 'tc'):
        try:
            rpc('Addons.GetAddonDetails', {'addonid': ADDON.format(region)})
        except RuntimeError:
            pytest.skip('no {} in this Kodi: mount it with --addon'.format(ADDON.format(region)))
    yield
    for region in ('jp', 'sc', 'tc'):
        rpc('Addons.SetAddonEnabled', {'addonid': ADDON.format(region), 'enabled': True})
    builtin('Dialog.Close(all,true)')
    if info('Skin.Font')['Skin.Font'] != 'Default':
        rpc('Settings.SetSettingValue', {'setting': 'lookandfeel.font', 'value': 'Default'})
        wait_for('String.IsEqual(Skin.Font,Default)', timeout=30)


def pick(index):
    builtin('NotifyAll(nightcity,all_scripts)')
    wait_for('Window.IsVisible(selectdialog)')
    builtin('SetFocus(3,{},absolute)'.format(index))
    action('select')


def test_all_scripts_picks_a_region(font_addons):
    builtin('NotifyAll(nightcity,all_scripts)')
    wait_for('Window.IsVisible(selectdialog)')
    assert [label(i) for i in range(4)] == ['Off', 'Japanese forms', 'Simplified Chinese', 'Traditional Chinese']
    builtin('Dialog.Close(all,true)')
    wait_for('!Window.IsVisible(selectdialog)')
    for index, region in ((1, 'JP'), (2, 'SC'), (3, 'TC')):
        pick(index)
        wait_for('String.IsEqual(Skin.Font,Nightcity all languages {})'.format(region), timeout=30)
    builtin('ActivateWindow(skinsettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9005)')
    builtin('SetFocus(604)')
    wait_for('Control.HasFocus(604)')
    screenshot('all-scripts-tc')
    # the fonts load from the add-ons, not arial.ttf in their place
    assert 'NightcityHybrid' not in kodi_log('Unable to load font')
    pick(0)
    wait_for('String.IsEqual(Skin.Font,Default)', timeout=30)


def test_all_scripts_enables_a_disabled_font_addon(font_addons):
    rpc('Addons.SetAddonEnabled', {'addonid': ADDON.format('jp'), 'enabled': False})
    pick(1)
    wait_for('String.IsEqual(Skin.Font,Nightcity all languages JP)', timeout=30)
    assert rpc('Addons.GetAddonDetails', {'addonid': ADDON.format('jp'), 'properties': ['enabled']})['addon']['enabled']
