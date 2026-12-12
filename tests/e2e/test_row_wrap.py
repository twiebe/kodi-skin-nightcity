"""Lists and rows wrap round on the axis they move along (DESIGN.md Navigation): the library's
menu, the quick menu's tiles and links."""
import time

import pytest

from conftest import action, builtin, info, wait_for

pytestmark = pytest.mark.e2e


@pytest.fixture
def library(home):
    builtin('SetProperty(nc.library,movies,home)')
    builtin('ActivateWindow(1110)')
    wait_for('Window.IsActive(1110)')
    wait_for('Integer.IsGreater(Container(5000).NumItems,0) + !Container(5000).IsUpdating', timeout=20)
    yield
    builtin('Dialog.Close(all,true)')
    builtin('ActivateWindow(home)')


def test_library_menu_wraps(library):
    """Up on the menu's first pill goes to its last, Down there back to the first."""
    builtin('SetFocus(5101)')
    wait_for('Control.HasFocus(5101)')
    action('up')
    wait_for('ControlGroup(5100).HasFocus() + !Control.HasFocus(5101)')
    action('down')
    wait_for('Control.HasFocus(5101)')


@pytest.fixture
def quick(home):
    builtin('ActivateWindow(1170)')
    wait_for('Control.HasFocus(1220)')
    time.sleep(0.3)  # a key in the first moment after opening gets lost
    yield
    builtin('Dialog.Close(1170)')
    wait_for('!Window.IsActive(1170)')


def _at(list_id, position):
    return 'Control.HasFocus({0}) + Integer.IsEqual(Container({0}).CurrentItem,{1})'.format(list_id, position)


def test_quick_menu_tiles_wrap_along_their_row(quick):
    """Left on a row's first tile goes to its last tile, Right there back to the first."""
    builtin('SetFocus(1220,0,absolute)')
    wait_for(_at(1220, 1))
    action('left')
    wait_for(_at(1220, 3))
    action('right')
    wait_for(_at(1220, 1))


def test_quick_menu_links_wrap(quick):
    builtin('SetFocus(1230,0,absolute)')
    wait_for(_at(1230, 1))
    last = info('Container(1230).NumItems')['Container(1230).NumItems']
    action('left')
    wait_for(_at(1230, last))
    action('right')
    wait_for(_at(1230, 1))
