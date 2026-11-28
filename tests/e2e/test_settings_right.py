"""Right on a settings row that opens or switches does as OK: the skin settings, Kodi's own
settings and an add-on's settings."""
import pytest

from conftest import action, builtin, cond, rpc, wait_for

pytestmark = pytest.mark.e2e


def true(condition):
    return cond(condition)[condition]


def skin_settings(category, row):
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus({})'.format(category))
    wait_for('Control.HasFocus({})'.format(category))
    builtin('SetFocus({})'.format(row))
    wait_for('Control.HasFocus({})'.format(row))


def leave():
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def test_right_on_colours_opens_the_picker(home):
    try:
        skin_settings(9005, 602)
        action('right')
        wait_for('Window.IsVisible(selectdialog)')
    finally:
        leave()


def test_right_on_a_skin_check_box_switches_it(home):
    builtin('Skin.Reset(nc.menu.hide.movies)')
    try:
        skin_settings(9005, 511)
        action('right')
        wait_for('Skin.HasSetting(nc.menu.hide.movies)')
        assert true('Control.HasFocus(511)')
        action('right')
        wait_for('!Skin.HasSetting(nc.menu.hide.movies)')
    finally:
        builtin('Skin.Reset(nc.menu.hide.movies)')
        leave()


def _focus_row(window, category_steps, text):
    builtin('ActivateWindow({})'.format(window))
    wait_for('Window.IsActive({})'.format(window))
    wait_for('ControlGroup(3).HasFocus()')
    for _ in range(category_steps):
        action('down', delay=0.4)
    builtin('SetFocus(5)')
    wait_for('ControlGroup(5).HasFocus()')
    condition = 'String.Contains(System.CurrentControl,{})'.format(text)
    for _ in range(20):
        if true(condition):
            return
        action('down', delay=0.3)
    raise AssertionError('no row ' + text)


def test_right_on_a_kodi_list_setting_opens_it(home):
    try:
        _focus_row('interfacesettings', 0, 'Colours')
        action('right')
        wait_for('Window.IsVisible(selectdialog)')
    finally:
        leave()


def test_right_on_a_kodi_check_box_switches_it(home):
    key = 'filelists.showextensions'
    before = rpc('Settings.GetSettingValue', {'setting': key})['value']
    try:
        _focus_row('mediasettings', 1, 'extensions')
        action('right', delay=0.8)
        assert rpc('Settings.GetSettingValue', {'setting': key})['value'] is (not before)
        assert true('ControlGroup(5).HasFocus()')
    finally:
        rpc('Settings.SetSettingValue', {'setting': key, 'value': before})
        leave()


def _addon_row(text):
    builtin('Addon.OpenSettings(plugin.video.jellyfin)')
    wait_for('Window.IsActive(addonsettings)')
    builtin('SetFocus(5)')
    wait_for('ControlGroup(5).HasFocus()')
    condition = 'String.Contains(System.CurrentControl,{})'.format(text)
    for _ in range(10):
        if true(condition):
            return
        action('down', delay=0.3)
    raise AssertionError('no row ' + text)


def test_right_on_an_add_on_check_box_switches_it(home):
    """Kodi keeps an add-on's changes until OK (28) saves them; Back cancels."""
    setting = 'Addon.SettingBool(plugin.video.jellyfin,sslverify)'
    before = true(setting)
    try:
        for want in (not before, before):
            _addon_row('Verify connection')
            action('right', delay=0.5)
            builtin('SetFocus(28)')
            wait_for('Control.HasFocus(28)')
            action('select', delay=1)
            wait_for('!Window.IsActive(addonsettings)')
            wait_for(setting if want else '!' + setting)
    finally:
        builtin('Dialog.Close(all,true)')
        leave()
