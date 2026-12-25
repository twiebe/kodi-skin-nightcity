"""The levels of the context menu: Right goes into the focused entry, Left and Back come back from
the select dialog it opened to the menu of the same title, on the same entry. With the add-on in
fixtures/context.nightcity.fake, whose entries open a select dialog, a second one, or none."""
import pathlib
import shutil
import time

import pytest

from conftest import _data, action, builtin, cond, info, rpc, screenshot, select_dialog, wait_for

from test_tmdb_chain import _click_opens, _info_and_person, _page, matrix  # noqa: F401 (a fixture)

pytestmark = pytest.mark.e2e

ADDON = 'context.nightcity.fake'
FIXTURE = pathlib.Path(__file__).parent / 'fixtures' / ADDON
SEEN = 'Window(Home).Property(nc.test.ctx)'
MOVIES = 'videodb://movies/titles/'
NOTHING_OPEN = '!System.HasActiveModalDialog + !System.HasVisibleModalDialog'


def _installed():
    try:
        return rpc('Addons.GetAddonDetails', {'addonid': ADDON, 'properties': ['enabled']})['addon']
    except RuntimeError:
        return None


@pytest.fixture(scope='module')
def addon():
    target = _data() / 'kodi' / 'addons' / ADDON
    shutil.copytree(FIXTURE, target, dirs_exist_ok=True)
    builtin('UpdateLocalAddons')
    end = time.time() + 20
    while not _installed() and time.time() < end:
        time.sleep(0.5)
    rpc('Addons.SetAddonEnabled', {'addonid': ADDON, 'enabled': True})
    try:
        yield
    finally:
        rpc('Addons.SetAddonEnabled', {'addonid': ADDON, 'enabled': False})
        shutil.rmtree(target, ignore_errors=True)
        builtin('UpdateLocalAddons')


@pytest.fixture
def clean(home, addon):
    builtin('ClearProperty(nc.test.ctx,home)')
    builtin('ClearProperty(nc.test.ctx.delay,home)')
    yield
    builtin('Dialog.Close(all,true)')
    builtin('ClearProperty(nc.test.ctx.delay,home)')
    builtin('ActivateWindow(home)')
    wait_for('Window.IsActive(home)')


@pytest.fixture
def movies(clean):
    builtin('ActivateWindow(videos,{},return)'.format(MOVIES))
    wait_for('Window.IsActive(videos) + !Container.IsUpdating + Integer.IsGreater(Container.NumItems,2)')
    builtin('Container.SetViewMode(50)')
    builtin('SetFocus(50,2,absolute)')
    wait_for('Control.HasFocus(50) + !String.IsEmpty(ListItem.DBID)')


def _label(label):
    return info(label)[label]


def seen():
    return _label(SEEN).split()


def wait_seen(*steps):
    end = time.time() + 10
    while seen() != list(steps) and time.time() < end:
        time.sleep(0.1)
    assert seen() == list(steps)


def menu():
    """The labels of the open context menu, once it has the focus."""
    wait_for('Window.IsActive(contextmenu) + Control.IsVisible(1001)')
    labels = []
    for cid in range(1001, 1041):
        visible = 'Control.IsVisible({})'.format(cid)
        if not cond(visible)[visible]:
            return labels
        labels.append(_label('Control.GetLabel({})'.format(cid)))


def focus_entry(label):
    cid = 1001 + menu().index(label)
    builtin('SetFocus({})'.format(cid))
    wait_for('Control.HasFocus({})'.format(cid))
    return cid


def open_menu():
    action('contextmenu')
    menu()


def into(label, key='right'):
    """Open the context menu and go into an entry; its id."""
    open_menu()
    cid = focus_entry(label)
    action(key)
    return cid


def at_entry(cid, label):
    """The menu is open again with the entry focused."""
    wait_for('Window.IsActive(contextmenu) + Control.HasFocus({})'.format(cid))
    assert menu()[cid - 1001] == label


def hold_right(seconds):
    """As a held key repeats."""
    end = time.time() + seconds
    while time.time() < end:
        rpc('Input.ExecuteAction', {'action': 'right'})
        time.sleep(0.1)


def let_go():
    """A second without a key, then up to half a one until Kodi looks at the skin's timers."""
    time.sleep(1.6)


def test_right_opens_the_entry(movies):
    into('Nightcity nothing')
    wait_seen('nothing')
    wait_for(NOTHING_OPEN)


def test_the_menu_shows_both_ways(movies):
    open_menu()
    focus_entry('Nightcity submenu')
    screenshot('ctx-levels')
    number = len(menu())
    for hint in (9100 + number, 9120 + number):
        assert cond('Control.IsVisible({})'.format(hint))['Control.IsVisible({})'.format(hint)], hint


@pytest.mark.parametrize('into_key', ['right', 'select'])
@pytest.mark.parametrize('back_key', ['left', 'back'])
def test_back_from_the_submenu_to_its_entry(movies, into_key, back_key):
    title = _label('ListItem.Label')
    cid = into('Nightcity submenu', into_key)
    select_dialog(0)
    action(back_key)
    at_entry(cid, 'Nightcity submenu')
    # the add-on got its cancel before the menu came back
    wait_seen('first=-1')
    assert _label('ListItem.Label') == title
    # and once more, then out
    action('right')
    select_dialog(0)
    action(back_key)
    at_entry(cid, 'Nightcity submenu')
    action(back_key)
    wait_for(NOTHING_OPEN + ' + Window.IsActive(videos)')
    assert _label('ListItem.Label') == title


def test_back_from_the_buttons_of_the_submenu(movies):
    cid = into('Nightcity submenu')
    select_dialog(0)
    action('up')
    wait_for('Control.HasFocus(7)')
    action('back')
    at_entry(cid, 'Nightcity submenu')


def test_a_slow_add_on_still_leads_back(movies):
    builtin('SetProperty(nc.test.ctx.delay,4000,home)')
    cid = into('Nightcity submenu')
    wait_for('Window.IsActive(selectdialog)', timeout=15)
    select_dialog(0)
    action('left')
    at_entry(cid, 'Nightcity submenu')


def test_a_held_right_stops_at_the_submenu(movies):
    into('Nightcity submenu')
    hold_right(3)
    select_dialog(0)
    assert seen() == []
    let_go()
    action('right')
    wait_seen('first=0')


def test_a_quick_choice_in_the_submenu(movies):
    """Right, Down, Right without a pause: Right was let go in between."""
    into('Nightcity submenu')
    select_dialog(0)
    action('down', 'down', 'right')
    wait_seen('first=2')


@pytest.mark.parametrize('back_key', ['left', 'back'])
def test_the_second_select_only_closes(movies, back_key):
    into('Nightcity submenu')
    select_dialog(0)
    action('down', 'select')
    wait_for('String.Contains({},first=1) + Window.IsActive(selectdialog)'.format(SEEN))
    select_dialog(0)
    action(back_key)
    wait_seen('first=1', 'second=-1')
    time.sleep(1.5)
    assert cond(NOTHING_OPEN)[NOTHING_OPEN]


def _foreign_select():
    """A select dialog nobody chose in the menu, opened by the script itself, after a key."""
    builtin('ClearProperty(nc.test.ctx,home)')
    builtin('ClearProperty(nc.test.ctx.delay,home)')
    action('noop')
    builtin('RunScript(special://home/addons/{}/menu.py)'.format(ADDON))
    select_dialog(0)


@pytest.mark.parametrize('pause', [1.2, 3])
def test_an_entry_without_a_dialog_leaves_nothing_behind(movies, pause):
    into('Nightcity nothing', 'select')
    wait_seen('nothing')
    time.sleep(pause)
    _foreign_select()
    action('left')
    wait_seen('first=-1')
    time.sleep(1.5)
    assert cond(NOTHING_OPEN)[NOTHING_OPEN]


def test_the_information_page_leaves_nothing_behind(movies):
    open_menu()
    entry = next(label for label in menu() if label in ('Information', 'Movie information'))
    focus_entry(entry)
    action('select')
    wait_for('Window.IsActive(movieinformation)')
    time.sleep(1.2)
    action('back')
    wait_for('!Window.IsActive(movieinformation)')
    _foreign_select()
    action('left')
    wait_seen('first=-1')
    time.sleep(1.5)
    assert cond(NOTHING_OPEN)[NOTHING_OPEN]


def test_a_chosen_submenu_entry_ends_there(movies):
    into('Nightcity submenu')
    select_dialog(0)
    action('select')
    wait_seen('first=0')
    time.sleep(1.5)
    assert cond(NOTHING_OPEN)[NOTHING_OPEN]
    _foreign_select()
    action('left')
    wait_seen('first=-1')
    time.sleep(1.5)
    assert cond(NOTHING_OPEN)[NOTHING_OPEN]


def test_the_next_menu_starts_at_its_first_entry(movies):
    into('Nightcity submenu')
    select_dialog(0)
    action('left')
    wait_for('Window.IsActive(contextmenu)')
    action('back')
    wait_for(NOTHING_OPEN)
    open_menu()
    wait_for('Control.HasFocus(1001)')


@pytest.mark.parametrize('back_key', ['left', 'back'])
def test_a_group_is_a_level_too(movies, back_key):
    """Kodi shows an add-on's group as a second context menu."""
    cid = into('Nightcity group')
    wait_for('Window.IsActive(contextmenu) + Control.HasFocus(1001) + '
             'String.IsEqual(Control.GetLabel(1001),Nightcity grouped nothing)')
    action(back_key)
    at_entry(cid, 'Nightcity group')
    action(back_key)
    wait_for(NOTHING_OPEN)


def test_a_held_right_stops_in_the_group(movies):
    into('Nightcity group')
    hold_right(1.5)
    assert menu()[0] == 'Nightcity grouped nothing'
    assert seen() == []


def test_a_groups_submenu_leads_back_to_the_group(movies):
    """The select dialog of a group's entry: Left opens the menu the group is in, on the group."""
    cid = into('Nightcity group')
    wait_for('String.IsEqual(Control.GetLabel(1001),Nightcity grouped nothing)')
    focus_entry('Nightcity grouped submenu')
    action('select')
    select_dialog(0)
    action('left')
    at_entry(cid, 'Nightcity group')


def _round_trip():
    cid = into('Nightcity submenu')
    select_dialog(0)
    action('left')
    at_entry(cid, 'Nightcity submenu')


def test_from_a_card_of_home(clean):
    builtin('SetFocus(9102)')
    wait_for('Integer.IsGreater(Container(9401).NumItems,0)', timeout=15)
    builtin('SetFocus(9401)')
    wait_for('Control.HasFocus(9401) + !String.IsEmpty(Container(9401).ListItem.Label)')
    _round_trip()


def test_from_the_spotlight(clean):
    builtin('SetFocus(9101)')
    wait_for('Integer.IsGreater(Container(9000).NumItems,0)')
    builtin('SetFocus(9010)')
    wait_for('Control.HasFocus(9010) + Integer.IsGreater(Container(9010).NumItems,0)')
    _round_trip()


def test_from_the_library_grid(clean):
    builtin('SetProperty(nc.library,movies,home)')
    builtin('ActivateWindow(1110)')
    wait_for('Window.IsActive(1110) + Integer.IsGreater(Container(5000).NumItems,0)', timeout=20)
    builtin('SetFocus(5000)')
    wait_for('Control.HasFocus(5000) + !String.IsEmpty(ListItem.DBID)')
    _round_trip()


def test_from_the_info_page(clean):
    builtin('NotifyAll(nightcity,info:movie:1)')
    wait_for('Window.IsActive(movieinformation)')
    builtin('SetFocus(9003)')
    wait_for('Control.HasFocus(9003)')
    action('select')
    cid = focus_entry('Nightcity submenu')
    action('right')
    select_dialog(0)
    action('left')
    at_entry(cid, 'Nightcity submenu')
    action('left')
    wait_for('Window.IsActive(movieinformation) + Control.HasFocus(9003)')


def test_from_a_title_without_library_copy(clean, matrix):
    """Its … loads a list of its own for the menu (Timers.xml nc_info_more), again on the way back."""
    _info_and_person(matrix)
    wait_for('Integer.IsGreater(Container(5510).NumItems,3)', timeout=15)
    builtin('SetFocus(5510,3,absolute)')
    _click_opens(5510, 3)
    _page(3)
    wait_for('!String.IsEmpty(ListItem.Property(tmdb_id)) + String.IsEmpty(ListItem.DBID)')
    wait_for('!Container(5500).IsUpdating + !Container(5901).IsUpdating + Control.IsVisible(9005)', timeout=15)
    builtin('SetFocus(9005)')
    wait_for('Control.HasFocus(9005)')
    let_go()
    action('select')
    wait_for('Window.IsVisible(contextmenu)', timeout=20)
    cid = focus_entry('Nightcity submenu')
    action('right')
    select_dialog(0)
    action('left')
    at_entry(cid, 'Nightcity submenu')
    action('left')
    wait_for('Control.HasFocus(9005)')
