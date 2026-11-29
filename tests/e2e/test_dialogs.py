import pytest

from conftest import action, builtin, cond, info, kodi_log, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

WINDOWS = ['settings', 'skinsettings', 'systeminfo', 'addonbrowser', 'filemanager', 'eventlog']


def active(window):
    key = 'Window.IsActive({})'.format(window)
    return cond(key)[key]


@pytest.mark.parametrize('window', WINDOWS)
def test_dialogs_open(home, window):
    rpc('GUI.ActivateWindow', {'window': window})
    try:
        wait_for('Window.IsActive({})'.format(window))
        screenshot('window-' + window)
    finally:
        action('back', delay=1)


@pytest.fixture
def movie_list(home):
    builtin('ActivateWindow(Videos,videodb://movies/titles/,return)')
    wait_for('Window.IsActive(videos)')
    wait_for('Integer.IsGreater(Container.NumItems,0)')
    builtin('SetFocus(50,1,absolute)')
    yield
    for _ in range(3):
        if not cond('System.HasActiveModalDialog')['System.HasActiveModalDialog']:
            break
        action('back', delay=1)


def test_contextmenu(movie_list):
    action('contextmenu')
    wait_for('Window.IsActive(contextmenu)')
    # one Left hint, the one of its number of entries
    shown = [n for n in range(1, 19) if cond('Control.IsVisible({})'.format(9100 + n))['Control.IsVisible({})'.format(9100 + n)]]
    assert len(shown) == 1, shown
    screenshot('contextmenu')
    # Left closes it, a level up
    action('left', delay=0.8)
    assert not active('contextmenu')
    assert active('videos')


def test_file_manager_left_moves_between_panes_and_leaves(home):
    """Left and Right move between the two panes, keeping their folders; Left on the left pane
    leaves the window."""
    builtin('ActivateWindow(FileManager)')
    wait_for('Window.IsActive(filemanager) + Control.HasFocus(20)')
    action('right', delay=0.5)
    assert cond('Control.HasFocus(21)')['Control.HasFocus(21)']
    action('left', delay=0.5)
    assert cond('Control.HasFocus(20) + Window.IsActive(filemanager)')['Control.HasFocus(20) + Window.IsActive(filemanager)']
    action('left')
    wait_for('!Window.IsActive(filemanager)')


def test_yesno(movie_list):
    action('delete')
    wait_for('Window.IsActive(yesnodialog)')
    screenshot('yesno')
    action('back', delay=1)
    assert not active('yesnodialog')


def test_notification(home):
    rpc('GUI.ShowNotification', {'title': 'test', 'message': 'nightcity'})
    wait_for('Window.IsVisible(notification)')
    screenshot('notification')


LOG_ERRORS = ['Skin has invalid include', 'Unable to load', 'failed to load', 'CGUIWindowManager::Activate']


@pytest.mark.parametrize('pattern', LOG_ERRORS)
def test_no_skin_errors_in_log(pattern):
    # kdev log -g is a case-insensitive substring match over the current Kodi run
    found = kodi_log(pattern)
    assert not found.strip(), found


def test_keyboard(home):
    builtin('VideoLibrary.Search')
    try:
        wait_for('Window.IsActive(virtualkeyboard)')
        screenshot('keyboard')
    finally:
        action('back', delay=1)


def test_settings_dropdown_marks_value(home):
    """Open a list setting (interface colours): the select dialog puts the cursor on the current
    value, and that row is marked."""
    builtin('ActivateWindow(interfacesettings)')
    try:
        wait_for('Window.IsActive(interfacesettings)')
        action('right', delay=0.5)
        for _ in range(12):
            if cond('String.Contains(System.CurrentControl,Colours)')['String.Contains(System.CurrentControl,Colours)']:
                break
            action('down', delay=0.4)
        else:
            raise AssertionError('no Colours setting')
        action('select')
        wait_for('Window.IsActive(selectdialog)')
        wait_for('Container(3).ListItem.IsSelected')
        # Left goes back in Kodi's own selects too, named
        assert cond('Control.IsVisible(9059)')['Control.IsVisible(9059)']
        screenshot('select-current')
        action('left', delay=0.8)
        assert not active('selectdialog')
        assert active('interfacesettings')
    finally:
        for _ in range(3):
            action('back', delay=0.8)


def test_the_colour_picker_names_the_schemes_as_the_settings_do(home):
    """Skin settings, Colours: the picker lists the schemes under the names the row shows,
    Netrunner rather than Default, Tokyo Night rather than Tokyonight."""
    builtin('NotifyAll(nightcity,colours)')
    try:
        wait_for('Window.IsVisible(selectdialog)')
        labels = [info('Container(3).ListItemAbsolute({}).Label'.format(i))['Container(3).ListItemAbsolute({}).Label'.format(i)]
                  for i in range(int(info('Container(3).NumItems')['Container(3).NumItems']))]
        assert labels[0] == 'Netrunner'
        assert 'Tokyo Night' in labels and 'Default' not in labels
        assert 'Green Phosphor' in labels and 'Amber Phosphor' in labels
    finally:
        builtin('Dialog.Close(all,true)')
        wait_for('!Window.IsVisible(selectdialog)')
