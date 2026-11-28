"""Up on the top row of a video window's grid goes to the last row, Down on the last row to the
first, the column kept; a folder of empty video files in the profile gives the grid its rows."""
import pytest

from conftest import _data, action, builtin, info, wait_for

pytestmark = pytest.mark.e2e

PANEL, PER_ROW = 51, 6
FOLDER = 'wraptest'


@pytest.fixture
def grid(home):
    folder = _data() / 'kodi' / FOLDER
    folder.mkdir(exist_ok=True)
    for n in range(1, 15):
        (folder / 'Wrap {:02}.mkv'.format(n)).write_bytes(b'')
    builtin('ActivateWindow(Videos,special://home/{}/,return)'.format(FOLDER))
    wait_for('Window.IsActive(videos)')
    builtin('Container.SetViewMode({})'.format(PANEL))
    wait_for('Integer.IsGreater(Container({0}).NumItems,12) + !Container({0}).IsUpdating'.format(PANEL), timeout=20)
    # the grid's entries by position: Kodi's .. first where it shows one, which CurrentItem leaves out
    key, parent = 'Container({}).NumItems'.format(PANEL), 'Container({}).ListItemAbsolute(0).Label'.format(PANEL)
    values = info(key, parent)
    yield int(values[key]) + (values[parent] == '..'), values[parent] == '..'
    builtin('Container.SetViewMode(50)')
    builtin('ActivateWindow(home)')
    for path in folder.iterdir():
        path.unlink()
    folder.rmdir()


def at(position, parent):
    """The condition that the grid's cursor is on the entry at POSITION (0 the first)."""
    return 'Control.HasFocus({0}) + Integer.IsEqual(Container({0}).CurrentItem,{1})'.format(
        PANEL, position + (0 if parent else 1))


def test_grid_wraps_up_and_down_in_its_column(grid):
    entries, parent = grid
    last_row = (entries - 1) // PER_ROW * PER_ROW
    for column in (2, 5):
        builtin('SetFocus({},{},absolute)'.format(PANEL, column))
        wait_for(at(column, parent))
        action('up')
        expected = min(last_row + column, entries - 1)
        wait_for(at(expected, parent))
        action('down')
        wait_for(at(expected % PER_ROW, parent))


@pytest.fixture
def albums(home):
    path = 'musicdb://albums/'
    builtin('ActivateWindow(Music,{},return)'.format(path))
    wait_for('Window.IsActive(music) + !Container.IsUpdating', timeout=20)
    builtin('Container.Update({},replace)'.format(path))
    wait_for('String.IsEqual(Container.FolderPath,{}) + !Container.IsUpdating'.format(path), timeout=20)
    builtin('Container.SetViewMode({})'.format(PANEL))
    key, parent = 'Container({}).NumItems'.format(PANEL), 'Container({}).ListItemAbsolute(0).Label'.format(PANEL)
    wait_for('Integer.IsGreater({},0)'.format(key), timeout=20)
    values = info(key, parent)
    entries = int(values[key]) + (values[parent] == '..')
    if not 6 < entries <= 12:
        pytest.skip('the music grid needs 7 to 12 entries for its short case, it has {}'.format(entries))
    yield entries, values[parent] == '..'
    builtin('Container.SetViewMode(50)')
    builtin('ActivateWindow(home)')


def test_music_grid_shorter_than_its_page_wraps_to_its_last_row(albums):
    """A page holds 3 rows of albums: in a grid of 2 Kodi's own wrap would aim at the third, so
    Up on the top row goes down one row instead, to the last entry where that row is shorter."""
    entries, parent = albums
    for column in (0, 4):
        builtin('SetFocus({},{},absolute)'.format(PANEL, column))
        wait_for(at(column, parent))
        action('up')
        wait_for(at(min(PER_ROW + column, entries - 1), parent))
