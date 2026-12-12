"""Up on the first row of a settings list goes to its last, Down on the last to the first, as in
Kodi's own settings pages: the categories and rows of the skin settings (SkinSettings.xml) and
the rail of the settings page (Settings.xml)."""
import pytest

from conftest import action, builtin, cond, wait_for

pytestmark = pytest.mark.e2e

# category, first row, last row (the last of the menu depends on the font: menu_last)
AREAS = [('9002', '211', '232'), ('9003', '311', '332'), ('9004', '411', '432'),
         ('9007', '621', '638'), ('9006', '711', '719'), ('9008', '911', '913')]


@pytest.fixture
def skin_settings():
    builtin('ActivateWindow(skinsettings)')
    wait_for('Window.IsActive(skinsettings)')
    yield
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def _wraps(first, last):
    builtin('SetFocus({})'.format(first))
    wait_for('Control.HasFocus({})'.format(first))
    action('up')
    wait_for('Control.HasFocus({})'.format(last), timeout=3)
    action('down')
    wait_for('Control.HasFocus({})'.format(first), timeout=3)


def test_categories_wrap(skin_settings):
    _wraps('9005', '9008')


@pytest.mark.parametrize('category, first, last', AREAS)
def test_rows_wrap(skin_settings, category, first, last):
    builtin('SetFocus({})'.format(category))
    wait_for('Control.HasFocus({})'.format(category))
    _wraps(first, last)


@pytest.mark.parametrize('category, first, last', [('9009', '1021', '1032'), ('9010', '1321', '1332')])
def test_music_slots_wrap(skin_settings, category, first, last):
    """Music and Music videos hold only their slots: the first wraps to the last and back."""
    if not cond('Control.IsVisible({})'.format(category))['Control.IsVisible({})'.format(category)]:
        pytest.skip('the category is hidden in this Kodi')
    builtin('SetFocus({})'.format(category))
    wait_for('Control.HasFocus({})'.format(category))
    _wraps(first, last)


def test_menu_rows_wrap(skin_settings):
    builtin('SetFocus(9005)')
    wait_for('Control.HasFocus(9005)')
    shown = cond('Control.IsVisible(605)', 'Control.IsVisible(604)')
    last = '605' if shown['Control.IsVisible(605)'] else '604' if shown['Control.IsVisible(604)'] else '607'
    _wraps('510', last)


def test_settings_rail_wraps():
    builtin('ActivateWindow(settings)')
    wait_for('Window.IsActive(settings)')
    try:
        _wraps('9211', '9252')
    finally:
        builtin('ReplaceWindow(Home)')
        wait_for('Window.IsActive(home)')
