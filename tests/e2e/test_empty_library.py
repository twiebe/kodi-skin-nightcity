"""Home with an empty video library: a spotlight with nothing to show counts as off (no hero, the
rows start at the top, Down from the menu goes into them), and a page with nothing at all says so.
The Kodi under test starts on a video database of its own, empty (advancedsettings.xml
videodatabase), with two favourites and a favourites row on Home; the module restarts it twice."""
import pytest

from conftest import POOL, _data, _wait_for_service, action, builtin, builtins, cond, info, kdev, screenshot, wait_for

pytestmark = [pytest.mark.e2e, pytest.mark.skipif(not POOL, reason='restarts Kodi: on a pool only')]

EMPTY_DB = 'MyVideosEmpty'
FAVOURITES = '''<favourites>
    <favourite name="Kodi settings">ActivateWindow(10004)</favourite>
    <favourite name="File manager">ActivateWindow(10003)</favourite>
</favourites>
'''


def true(condition):
    return cond(condition)[condition]


def restart():
    kdev('restart')
    _wait_for_service()
    builtins('ClearProperty(nc.news.pending,home)', 'Dialog.Close(1180,true)',
             'ClearProperty(nc.onboard.pending,home)', 'Dialog.Close(all,true)')


@pytest.fixture(scope='module')
def empty_library():
    userdata = _data() / 'kodi' / 'userdata'
    settings, favourites = userdata / 'advancedsettings.xml', userdata / 'favourites.xml'
    kept = {path: path.read_text() if path.exists() else None for path in (settings, favourites)}
    text = kept[settings] or '<advancedsettings version="1.0">\n</advancedsettings>\n'
    settings.write_text(text.replace('</advancedsettings>', '    <videodatabase>\n        <type>sqlite3</type>\n'
                                     '        <name>{}</name>\n    </videodatabase>\n</advancedsettings>'.format(EMPTY_DB)))
    favourites.write_text(FAVOURITES)
    builtins('Skin.SetString(nc.home.slot4,favourites)', 'Dialog.Close(all,true)')
    try:
        restart()
        yield
    finally:
        for path, text in kept.items():
            if text is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(text)
        builtin('Skin.Reset(nc.home.slot4)')
        restart()
        for db in (userdata / 'Database').glob(EMPTY_DB + '*.db'):
            db.unlink()


@pytest.fixture
def empty_home(empty_library):
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101) + String.IsEqual(Window(Home).Property(nc.page),home)')
    wait_for('Integer.IsEqual(Container(9204).NumItems,2)', timeout=15)


def test_the_library_is_empty(empty_home):
    assert not true('Library.HasContent(movies)') and not true('Library.HasContent(tvshows)')


@pytest.mark.parametrize('key', ['down', 'select'])
def test_down_and_ok_on_home_reach_the_favourites(empty_home, key):
    """No hero to stop on: the first row with something in it, here the favourites."""
    assert not true('Control.IsVisible(9300)')  # neither poster plate nor buttons
    screenshot('empty-home')
    action(key)
    wait_for('Control.HasFocus(9204)')
    action('up')
    wait_for('Control.HasFocus(9101)')


def test_ok_on_a_favourite_runs_it(empty_home):
    action('down')
    wait_for('Control.HasFocus(9204)')
    action('select')
    wait_for('Window.IsActive(10004)')  # Kodi settings
    action('back')
    wait_for('Window.IsActive(home) + Control.HasFocus(9204)')


@pytest.mark.parametrize('tab, counter', [(9102, 9490), (9103, 9590)])
def test_an_empty_page_says_so(empty_home, tab, counter):
    """Movies and shows with no titles and only rows of the library: nothing to go down to."""
    builtin('SetFocus({})'.format(tab))
    wait_for('Control.HasFocus({})'.format(tab))
    wait_for('Control.IsVisible(9198)')
    assert not true('Control.IsVisible(9300)') and not true('Control.IsVisible(9301)')
    assert info('Container({}).NumItems'.format(counter))['Container({}).NumItems'.format(counter)] == '0'
    assert not true('Control.IsVisible(9195)')  # no Down hint, there is nowhere to go
    screenshot('empty-page-{}'.format(tab))
    action('down')
    assert true('Control.HasFocus({})'.format(tab))
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101)')
    assert not true('Control.IsVisible(9198)')
