"""The file browser's thumbs view: Choose thumbnail on a favourite of Home's favourites row.

Kodi opens its file browser with the current thumb, no thumb and browse for image and shows it in
the thumbs view 451. That view was parked off screen, so the dialog showed only its path line.
"""
import pytest

from conftest import action, builtin, cond, info, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

FAVOURITE = {'title': 'NC thumb browser', 'type': 'window', 'window': 'videos',
             'windowparameter': 'videodb://movies/titles/',
             'thumbnail': 'special://skin/resources/icon.png'}


def true(condition):
    return cond(condition)[condition]


def favourites():
    return [f['title'] for f in rpc('Favourites.GetFavourites')['favourites'] or []]


def reload_home():
    """Home builds its rows from the skin settings when it loads: through another window, as
    ReplaceWindow(Home) on Home keeps it as it is."""
    builtin('ActivateWindow(FileManager)')
    wait_for('Window.IsActive(filemanager)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def cleanup():
    builtin('Dialog.Close(all,true)')
    builtin('Skin.Reset(nc.home.slot1)')
    if FAVOURITE['title'] in favourites():
        rpc('Favourites.AddFavourite', FAVOURITE)
    reload_home()


@pytest.fixture
def favourite_row(home, request):
    request.addfinalizer(cleanup)
    if FAVOURITE['title'] not in favourites():
        rpc('Favourites.AddFavourite', FAVOURITE)  # adds or, when it is there, removes
    builtin('Skin.SetString(nc.home.slot1,favourites)')
    reload_home()
    builtin('SetFocus(9201)')
    wait_for('Integer.IsGreater(Container(9201).NumItems,0)', timeout=20)


def choose_thumbnail():
    """Open the context menu on the test's favourite and pick Kodi's Choose thumbnail."""
    wait_for('Control.HasFocus(9201)')
    for _ in range(20):
        if info('Container(9201).ListItem.Label')['Container(9201).ListItem.Label'] == FAVOURITE['title']:
            break
        action('right', delay=0.4)
    assert info('Container(9201).ListItem.Label')['Container(9201).ListItem.Label'] == FAVOURITE['title']
    rpc('Input.ContextMenu')
    wait_for('Window.IsVisible(contextmenu)')
    wait_for('Control.HasFocus(1001)')
    wanted = 'Choose thumbnail'  # Kodi's 20019, the runs are in English
    seen = []
    for _ in range(30):
        label = info('System.CurrentControl')['System.CurrentControl']
        if label == wanted:
            break
        seen.append(label)
        action('down', delay=0.3)
    else:
        pytest.fail('no Choose thumbnail in the context menu: {}'.format(seen))
    action('select')
    wait_for('Window.IsActive(filebrowser)')


def test_choose_thumbnail_shows_the_choices(favourite_row):
    """The choices show as cards with the focus on them; Right moves along them. The buttons
    close their round: Up from them to the last card, Down to the first."""
    choose_thumbnail()
    wait_for('Control.HasFocus(451) + Control.IsVisible(451)')
    assert not true('Control.IsVisible(450)')
    count = int(info('Container(451).NumItems')['Container(451).NumItems'])
    assert count >= 2
    screenshot('file-browser-thumbs')
    first = info('Container(451).CurrentItem')['Container(451).CurrentItem']
    action('right', delay=0.5)
    assert info('Container(451).CurrentItem')['Container(451).CurrentItem'] != first
    assert true('Control.HasFocus(451)')
    builtin('SetFocus(451,{},absolute)'.format(count - 1))
    wait_for('Integer.IsEqual(Container(451).CurrentItem,{})'.format(count))
    action('down')
    wait_for('ControlGroup(9000).HasFocus')
    action('down')
    wait_for('Control.HasFocus(451) + Integer.IsEqual(Container(451).CurrentItem,1)')
    action('up')
    wait_for('ControlGroup(9000).HasFocus')
    action('up')
    wait_for('Control.HasFocus(451) + Integer.IsEqual(Container(451).CurrentItem,{})'.format(count))
    action('back')
    wait_for('!Window.IsActive(filebrowser)')


def test_folder_browsing_keeps_the_list(home):
    """Browsing for a folder (the path of a new source) stays the list 450 with its buttons."""
    builtin('ActivateWindow(Videos,sources://video/,return)')
    wait_for('Window.IsActive(videos) + Integer.IsGreater(Container.NumItems,0)')
    try:
        for n in range(int(info('Container.NumItems')['Container.NumItems']) + 1):
            builtin('SetFocus(50,{},absolute)'.format(n))
            if info('Container(50).ListItem.FolderPath')['Container(50).ListItem.FolderPath'] == 'add':
                break
        else:
            pytest.fail('no Add videos... in the sources')
        action('select')
        wait_for('Window.IsActive(mediasource)')
        builtin('SetFocus(11)')
        wait_for('Control.HasFocus(11)')
        action('select')
        wait_for('Window.IsActive(filebrowser)')
        wait_for('Control.HasFocus(450) + Control.IsVisible(450)')
        assert not true('Control.IsVisible(451)')
        assert int(info('Container(450).NumItems')['Container(450).NumItems']) >= 1
        action('down', delay=0.3)
        assert true('Control.HasFocus(450)')
    finally:
        builtin('Dialog.Close(all,true)')
        builtin('ReplaceWindow(Home)')
        wait_for('Window.IsActive(home)')
