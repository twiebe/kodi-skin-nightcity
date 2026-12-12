"""Buttons under a list close its round (DESIGN.md Navigation): Down on the last row goes to the
buttons, Down on the buttons to the first row, Up on the first row to the buttons, Up on the
buttons to the last row. Kodi's own selects take the focused choice on Right."""
import time

import pytest

from conftest import action, builtin, cond, info, rpc, wait_for

pytestmark = pytest.mark.e2e


def true(condition):
    return cond(condition)[condition]


def focused():
    return info('System.CurrentControlId')['System.CurrentControlId']


def wait_focused(cid, timeout=5):
    """Kodi's settings rows have negative ids, which Control.HasFocus does not take."""
    end = time.time() + timeout
    while focused() != cid:
        assert time.time() < end, 'focus on {}, not {}'.format(focused(), cid)
        time.sleep(0.1)


def leave():
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def _colours_select():
    """Kodi's own select of the interface colours, from its settings page."""
    builtin('ActivateWindow(interfacesettings)')
    wait_for('Window.IsActive(interfacesettings) + ControlGroup(3).HasFocus()')
    action('right', delay=0.5)
    for _ in range(12):
        if true('String.Contains(System.CurrentControl,Colours)'):
            break
        action('down', delay=0.4)
    else:
        raise AssertionError('no Colours setting')
    action('select')
    wait_for('Window.IsActive(selectdialog) + Control.HasFocus(3)')


def _row(container):
    return int(info('Container({}).CurrentItem'.format(container))['Container({}).CurrentItem'.format(container)])


def test_kodis_select_round_and_right_takes_the_choice(home):
    key = 'lookandfeel.skincolors'
    before = rpc('Settings.GetSettingValue', {'setting': key})['value']
    try:
        _colours_select()
        count = int(info('Container(3).NumItems')['Container(3).NumItems'])
        current = _row(3)
        assert count >= 2
        buttons = 'Window.IsActive(selectdialog) + ControlGroup(9001).HasFocus()'
        builtin('SetFocus(3,0,absolute)')
        wait_for('Integer.IsEqual(Container(3).CurrentItem,1)')
        action('up')
        wait_for(buttons)
        action('up')
        wait_for('Control.HasFocus(3) + Integer.IsEqual(Container(3).CurrentItem,{})'.format(count))
        action('down')
        wait_for(buttons)
        action('down')
        wait_for('Control.HasFocus(3) + Integer.IsEqual(Container(3).CurrentItem,1)')
        # Right takes the focused choice, as OK: the current one, so nothing changes
        builtin('SetFocus(3,{},absolute)'.format(current - 1))
        wait_for('Integer.IsEqual(Container(3).CurrentItem,{})'.format(current))
        action('right')
        wait_for('!Window.IsActive(selectdialog) + Window.IsActive(interfacesettings)')
        assert rpc('Settings.GetSettingValue', {'setting': key})['value'] == before
    finally:
        rpc('Settings.SetSettingValue', {'setting': key, 'value': before})
        leave()


def _round(rows, buttons):
    """From the buttons (focused) Down to the first row, Up back, Up to the last row, Down back;
    a row past which Up or Down left the list is its first or last."""
    action('down')
    wait_for('ControlGroup({}).HasFocus()'.format(rows))
    first = focused()
    action('up')
    wait_for(buttons)
    action('up')
    wait_for('ControlGroup({}).HasFocus()'.format(rows))
    last = focused()
    assert last != first
    action('down')
    wait_for(buttons)
    action('down')
    wait_focused(first)


def test_add_on_settings_round(home):
    builtin('Addon.OpenSettings(plugin.video.jellyfin)')
    try:
        wait_for('Window.IsActive(addonsettings)')
        builtin('SetFocus(28)')
        wait_for('Control.HasFocus(28)')
        _round('5', 'ControlGroup(9002).HasFocus()')
    finally:
        leave()


def test_settings_categories_round(home):
    """The categories of a settings page and the level button under them."""
    builtin('ActivateWindow(interfacesettings)')
    try:
        wait_for('Window.IsActive(interfacesettings) + ControlGroup(3).HasFocus()')
        first = focused()
        action('up')
        wait_for('Control.HasFocus(20)')
        action('up')
        wait_for('ControlGroup(3).HasFocus()')
        last = focused()
        assert last != first
        action('down')
        wait_for('Control.HasFocus(20)')
        action('down')
        wait_focused(first)
    finally:
        leave()


def test_kodis_single_select_with_a_button(home):
    """Kodi's choice of an art type shows its button 5 (Add art type) in a single select: Right
    takes the focused type as OK, Left goes back, neither presses the button (a keyboard for a
    new type)."""
    wait_for('Integer.IsGreater(Container(9202).NumItems,0)')
    builtin('SetFocus(9202,0,absolute)')
    action('select')
    chooser = 'Window.IsActive(selectdialog) + Control.IsVisible(5) + Control.HasFocus(6)'
    try:
        wait_for('Window.IsActive(movieinformation)')
        builtin('SendClick(movieinformation,10)')  # Kodi's art button, CONTROL_BTN_GET_THUMB
        wait_for(chooser)
        assert info('Control.GetLabel(5)')['Control.GetLabel(5)'] != 'OK'
        assert true('Control.IsVisible(9058)')  # → select, as in every single select
        action('right')
        # the art of the chosen type, once the select has gone (it stays active while it fades)
        wait_for('Window.IsActive(filebrowser) + !Window.IsActive(selectdialog)', timeout=20)
        action('back')
        wait_for('!Window.IsActive(filebrowser) + ' + chooser)  # Kodi asks for the type again
        action('left')
        wait_for('!Window.IsActive(selectdialog) + Window.IsActive(movieinformation)')
        assert not true('Window.IsActive(virtualkeyboard)')
    finally:
        leave()
