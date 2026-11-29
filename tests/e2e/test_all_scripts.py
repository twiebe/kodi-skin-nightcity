"""Skin settings, Fonts for all languages: a switch, and below it while on the form of the Han
characters. The fontset of a form takes its fonts from the add-on resource.font.nightcity.<form>,
and only the chosen form's add-on is offered.

The flow runs on fake font add-ons without fonts, copied into this Kodi as the other fake add-ons
are (no repository has them, so Kodi's InstallAddon finds nothing and the script says so). A Kodi
with the real add-ons mounted (kdev pool up ... --addon DIR, from tools/build_fonts.py in
kodi-font-nightcity) runs the font check instead."""
import shutil
import time

import pytest

from conftest import _data, action, builtin, cond, info, kodi_log, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

ADDON = 'resource.font.nightcity.{}'
FORMS = ('jp', 'sc', 'tc')
FAKE = '.nightcity-e2e-fake'  # marks a folder this module wrote, never a mounted real add-on
FAKE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<addon id="{id}" name="Nightcity e2e fake {form}" version="0.0.1" provider-name="Nightcity e2e">
  <requires><import addon="kodi.resource" version="1.0.0"/></requires>
  <extension point="kodi.resource.font"/>
  <extension point="xbmc.addon.metadata">
    <summary lang="en_GB">A font add-on without fonts, for the e2e tests</summary>
    <platform>all</platform>
  </extension>
</addon>
"""
ON = 'String.StartsWith(Skin.Font,Nightcity all languages)'


def installed(addon):
    try:
        return rpc('Addons.GetAddonDetails', {'addonid': addon, 'properties': ['enabled']})['addon']
    except RuntimeError:
        return None


def folder(form):
    return _data() / 'kodi' / 'addons' / ADDON.format(form)


def fake_install(form):
    target = folder(form)
    (target / 'resources' / 'fonts').mkdir(parents=True, exist_ok=True)
    (target / 'addon.xml').write_text(FAKE_XML.format(id=ADDON.format(form), form=form), encoding='utf-8')
    (target / FAKE).touch()
    builtin('UpdateLocalAddons')
    end = time.time() + 20
    while not installed(ADDON.format(form)) and time.time() < end:
        time.sleep(0.5)
    assert installed(ADDON.format(form))


def remove_fakes():
    gone = False
    for form in FORMS:
        if (folder(form) / FAKE).exists():
            shutil.rmtree(folder(form), ignore_errors=True)
            gone = True
    if gone:
        builtin('UpdateLocalAddons')
        end = time.time() + 20
        while any(installed(ADDON.format(f)) for f in FORMS) and time.time() < end:
            time.sleep(0.5)


def default_fontset():
    builtin('Dialog.Close(all,true)')
    if info('Skin.Font')['Skin.Font'] != 'Default':
        rpc('Settings.SetSettingValue', {'setting': 'lookandfeel.font', 'value': 'Default'})
        wait_for('String.IsEqual(Skin.Font,Default)', timeout=30)


@pytest.fixture
def fake_fonts(home):
    remove_fakes()  # what a stopped run left
    if any(installed(ADDON.format(f)) for f in FORMS):
        pytest.skip('the real font add-ons are in this Kodi: test_real_fonts_load covers it')
    default_fontset()
    try:
        yield
    finally:
        default_fontset()
        remove_fakes()


@pytest.fixture
def real_fonts(home):
    for form in FORMS:
        details = installed(ADDON.format(form))
        if not details or (folder(form) / FAKE).exists():
            pytest.skip('no {} in this Kodi: mount it with --addon'.format(ADDON.format(form)))
    yield
    for form in FORMS:
        rpc('Addons.SetAddonEnabled', {'addonid': ADDON.format(form), 'enabled': True})
    default_fontset()


def offered():
    return [line.rsplit('offering ', 1)[1].split()[0] for line in kodi_log('nightcity: offering ').splitlines()
            if 'offering ' in line]


def settings_on(control):
    """The skin settings, the focus on a row of the appearance group. A new fontset loads the
    skin anew, so this runs again after each change."""
    builtin('Dialog.Close(all,true)')
    if not cond('Window.IsActive(skinsettings)')['Window.IsActive(skinsettings)']:
        builtin('ActivateWindow(skinsettings)')
        wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9005)')
    wait_for('Control.HasFocus(9005)')
    builtin('SetFocus({})'.format(control))
    wait_for('Control.HasFocus({})'.format(control))


def press_switch():
    settings_on(604)
    action('select')


def pick_form(index):
    settings_on(605)
    action('select')
    wait_for('Window.IsVisible(selectdialog)')
    builtin('SetFocus(3,{},absolute)'.format(index))
    action('select')


def label(i):
    key = 'Container(3).ListItemAbsolute({}).Label'.format(i)
    return info(key)[key]


def test_switch_and_form_offer_only_the_chosen_forms_addon(fake_fonts):
    before = len(offered())
    settings_on(604)
    assert cond('!Control.IsVisible(605)', '!' + ON) == {'!Control.IsVisible(605)': True, '!' + ON: True}
    screenshot('fontform-off')

    # on, English Kodi: the Japanese form, whose add-on is in no repository here
    action('select')
    wait_for('Window.IsVisible(notification)', timeout=15)
    assert offered()[before:] == [ADDON.format('jp')]
    assert info('Skin.Font')['Skin.Font'] == 'Default'

    # with the add-on (a copied one comes disabled or enabled, the script enables it)
    fake_install('jp')
    press_switch()
    wait_for(ON + ' + String.IsEqual(Skin.Font,Nightcity all languages JP)', timeout=30)
    assert installed(ADDON.format('jp'))['enabled']
    settings_on(605)
    screenshot('fontform-on')

    # the forms in the picker
    settings_on(605)
    action('select')
    wait_for('Window.IsVisible(selectdialog)')
    assert [label(i) for i in range(3)] == ['Japanese', 'Simplified Chinese', 'Traditional Chinese']
    builtin('Dialog.Close(all,true)')
    wait_for('!Window.IsVisible(selectdialog)')

    # another form: only its add-on is offered, without it the form stays
    pick_form(2)
    wait_for('Window.IsVisible(notification)', timeout=15)
    assert offered()[before:] == [ADDON.format('jp'), ADDON.format('tc')]
    assert info('Skin.Font')['Skin.Font'] == 'Nightcity all languages JP'
    fake_install('tc')
    pick_form(2)
    wait_for('String.IsEqual(Skin.Font,Nightcity all languages TC)', timeout=30)
    settings_on(605)
    assert installed(ADDON.format('sc')) is None
    assert offered()[before:] == [ADDON.format('jp'), ADDON.format('tc')]

    # off: the Default fontset, the form row goes
    press_switch()
    wait_for('String.IsEqual(Skin.Font,Default)', timeout=30)
    settings_on(604)
    wait_for('!Control.IsVisible(605)')


def test_real_fonts_load(real_fonts):
    """The fonts load from the add-ons, not arial.ttf in their place."""
    rpc('Addons.SetAddonEnabled', {'addonid': ADDON.format('jp'), 'enabled': False})
    press_switch()
    wait_for('String.IsEqual(Skin.Font,Nightcity all languages JP)', timeout=30)
    assert installed(ADDON.format('jp'))['enabled']
    for index, form in ((1, 'SC'), (2, 'TC')):
        pick_form(index)
        wait_for('String.IsEqual(Skin.Font,Nightcity all languages {})'.format(form), timeout=30)
    assert 'NightcityHybrid' not in kodi_log('Unable to load font')
