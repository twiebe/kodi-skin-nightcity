"""Custom rows (a slot that shows a folder of the user's choice) end to end: picked through the
folder dialogs from a video add-on (the fake one in fixtures/), named, then shown on Home; a
library folder shows at once."""
import pathlib
import shutil
import time

import pytest

from conftest import _data, action, builtin, builtins, cond, info, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

ADDON = 'plugin.video.nightcity.fake'
FIXTURE = pathlib.Path(__file__).parent / 'fixtures' / ADDON
CUSTOM = 12  # index of the custom folder in the section dialog of a home slot


def skin(name):
    key = 'Skin.String({})'.format(name)
    return info(key)[key]


def installed():
    try:
        return rpc('Addons.GetAddonDetails', {'addonid': ADDON, 'properties': ['enabled']})['addon']
    except RuntimeError:
        return None


def reset():
    builtins(*('Skin.Reset(nc.{}.slot{}{})'.format(page, n, o) for page in ('home', 'movies', 'shows')
               for n in range(1, 13)
               for o in ('', '.opt', '.path', '.label', '.sort', '.order', '.limit', '.style', '.keep')))


@pytest.fixture(scope='module')
def addon():
    target = _data() / 'kodi' / 'addons' / ADDON
    shutil.copytree(FIXTURE, target, dirs_exist_ok=True)
    builtin('UpdateLocalAddons')
    end = time.time() + 20
    while not installed() and time.time() < end:
        time.sleep(0.5)
    rpc('Addons.SetAddonEnabled', {'addonid': ADDON, 'enabled': True})
    try:
        yield
    finally:
        rpc('Addons.SetAddonEnabled', {'addonid': ADDON, 'enabled': False})
        shutil.rmtree(target, ignore_errors=True)
        builtin('UpdateLocalAddons')


@pytest.fixture
def clean(home):
    reset()
    yield
    builtin('Dialog.Close(all,true)')
    reset()
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def select(heading, label):
    """In the select dialog headed HEADING, the entry LABEL."""
    wait_for('Window.IsActive(selectdialog) + String.IsEqual(Control.GetLabel(1),{})'.format(heading), timeout=15)
    # the folder dialogs are plain lists (3), the section dialog has details (6)
    count = int(info('Container(3).NumItems')['Container(3).NumItems'])
    labels = [info('Container(3).ListItemAbsolute({}).Label'.format(i))['Container(3).ListItemAbsolute({}).Label'.format(i)]
              for i in range(count)]
    assert label in labels, labels
    builtin('SetFocus(3,{},absolute)'.format(labels.index(label)))
    time.sleep(0.3)
    action('select', delay=0.5)


def test_pick_a_folder_of_an_add_on(addon, clean):
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9002)')
    wait_for('String.IsEqual(Window.Property(nc.hp.tab),home)')
    builtin('SetFocus(225)')
    wait_for('Control.HasFocus(225)')
    action('select')
    wait_for('Window.IsActive(selectdialog)', timeout=15)
    builtin('SetFocus(6,{},absolute)'.format(CUSTOM))
    # the help line describes the focused choice
    wait_for('String.StartsWith(Control.GetLabel(9060),A folder of your choice)')
    screenshot('cr-section-dialog')
    time.sleep(0.3)
    action('select', delay=0.5)
    select('Custom folder', 'Video add-ons')
    select('Video add-ons', 'Nightcity test videos')
    select('Video add-ons / Nightcity test videos', 'Neon picks')
    select('Video add-ons / Nightcity test videos / Neon picks', 'Use this folder: Neon picks')
    wait_for('Window.IsActive(virtualkeyboard)', timeout=15)
    rpc('Input.SendText', {'text': 'My picks', 'done': True})
    wait_for('String.IsEqual(Skin.String(nc.home.slot5),custom)', timeout=15)
    # its settings follow, on Sort by; Back leaves them as they are
    wait_for('Window.IsActive(selectdialog) + String.IsEqual(Control.GetLabel(1),My picks)', timeout=15)
    wait_for('Integer.IsEqual(Container(6).CurrentItem,3)')
    screenshot('cr-options-after-pick')
    action('back')
    wait_for('!Window.IsActive(selectdialog)')
    assert skin('nc.home.slot5.path') == 'plugin://{}/?folder=picks'.format(ADDON)
    assert skin('nc.home.slot5.label') == 'My picks'
    wait_for('String.Contains(Control.GetLabel(225),My picks)')
    screenshot('cr-settings')
    builtin('Dialog.Close(all,true)')
    action('back')
    wait_for('Window.IsActive(home)')
    # an add-on starts a few seconds after the page came up
    wait_for('Integer.IsEqual(Container(9205).NumItems,5)', timeout=30)
    assert info('Container(9205).ListItem(0).Label')['Container(9205).ListItem(0).Label'] == 'Neon pick 1'
    builtin('SetFocus(9205)')
    wait_for('Control.HasFocus(9205)')
    time.sleep(1)
    screenshot('cr-home')


def test_left_leaves_the_section_dialog(clean):
    """The section dialog of a slot is a level of the skin settings: Left goes back to them, with
    its hint; Right picks."""
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9002)')
    wait_for('String.IsEqual(Window.Property(nc.hp.tab),home)')
    builtin('SetFocus(225)')
    wait_for('Control.HasFocus(225)')
    before = skin('nc.home.slot5')
    action('select')
    wait_for('Window.IsActive(selectdialog) + Control.HasFocus(6)', timeout=15)
    assert cond('Control.IsVisible(9059)')['Control.IsVisible(9059)']
    assert cond('Control.IsVisible(9058)')['Control.IsVisible(9058)']
    screenshot('cr-section-hints')
    action('left')
    wait_for('!Window.IsActive(selectdialog) + Window.IsActive(skinsettings)')
    assert skin('nc.home.slot5') == before


def test_library_folder_shows_at_once(clean):
    builtins('Skin.SetString(nc.home.slot4,custom)', 'Skin.SetString(nc.home.slot4.path,videodb://movies/titles/)',
             'Skin.SetString(nc.home.slot4.label,All films)')
    # Home picks its slots' rows when it loads
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    wait_for('Integer.IsGreater(Container(9204).NumItems,0)', timeout=5)
    builtin('Dialog.Close(all,true)')


def test_back_at_the_top_picks_nothing(clean):
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9002)')
    wait_for('String.IsEqual(Window.Property(nc.hp.tab),home)')
    builtin('SetFocus(226)')
    wait_for('Control.HasFocus(226)')
    action('select')
    wait_for('Window.IsActive(selectdialog)', timeout=15)
    builtin('SetFocus(6,{},absolute)'.format(CUSTOM))
    time.sleep(0.3)
    action('select', delay=0.5)
    select('Custom folder', 'Library')
    # Right one folder down, Left one up
    wait_for('Window.IsActive(selectdialog) + String.IsEqual(Control.GetLabel(1),Library)', timeout=15)
    screenshot('cr-folder-dialog')
    action('left')
    wait_for('Window.IsActive(selectdialog) + String.IsEqual(Control.GetLabel(1),Custom folder)', timeout=15)
    action('right')
    wait_for('Window.IsActive(selectdialog) + String.IsEqual(Control.GetLabel(1),Video add-ons)', timeout=15)
    action('left')
    wait_for('Window.IsActive(selectdialog) + String.IsEqual(Control.GetLabel(1),Custom folder)', timeout=15)
    action('left')
    wait_for('!Window.IsActive(selectdialog)', timeout=15)
    assert skin('nc.home.slot6') == 'none' and skin('nc.home.slot6.path') == ''


def test_cancel_below_the_list_ends_the_pick(clean):
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9002)')
    wait_for('String.IsEqual(Window.Property(nc.hp.tab),home)')
    builtin('SetFocus(226)')
    wait_for('Control.HasFocus(226)')
    action('select')
    wait_for('Window.IsActive(selectdialog)', timeout=15)
    builtin('SetFocus(6,{},absolute)'.format(CUSTOM))
    time.sleep(0.3)
    action('select', delay=0.5)
    select('Custom folder', 'Library')
    wait_for('Window.IsActive(selectdialog) + String.IsEqual(Control.GetLabel(1),Library)', timeout=15)
    # Down past the last entry reaches Cancel, not Right
    count = int(info('Container(3).NumItems')['Container(3).NumItems'])
    builtin('SetFocus(3,{},absolute)'.format(count - 1))
    time.sleep(0.3)
    action('down')
    wait_for('Control.HasFocus(15)')
    action('select')
    wait_for('!Window.IsActive(selectdialog)', timeout=15)
    assert skin('nc.home.slot6') == 'none'
    assert cond("String.IsEmpty(Window(Home).Property(nc.select.cancelled))")["String.IsEmpty(Window(Home).Property(nc.select.cancelled))"]


def test_empty_folder_keeps_its_row(addon, clean):
    """A folder that gives nothing: the row stays with its heading, its card says loading, then
    that nothing came; OK on the card changes nothing."""
    builtins('Skin.SetString(nc.home.slot4,custom)',
             'Skin.SetString(nc.home.slot4.path,plugin://{}/?folder=empty)'.format(ADDON),
             'Skin.SetString(nc.home.slot4.label,Nothing here)')
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    wait_for('Control.IsVisible(9214)')
    wait_for('Control.IsVisible(92049)')
    # the only add-on row starts a second after the page came up, then gives nothing
    wait_for('Skin.TimerIsRunning(nc_home_cs4) + Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_home_cs4),1)'
             ' + !Container(9224).IsUpdating', timeout=20)
    time.sleep(1)
    assert cond('Control.IsVisible(9214)')['Control.IsVisible(9214)']
    builtin('SetFocus(9214)')
    wait_for('Control.HasFocus(92049)')
    time.sleep(1)  # the page scrolls to the row
    screenshot('cr-empty')
    # OK changes nothing: the folder is changed in the skin settings only
    action('select', delay=1)
    assert cond('Window.IsActive(home)')['Window.IsActive(home)']
    assert not cond('Window.IsActive(selectdialog)')['Window.IsActive(selectdialog)']
    assert skin('nc.home.slot4.path') == 'plugin://{}/?folder=empty'.format(ADDON)


def test_a_row_still_loading_takes_the_focus_then_hands_it_to_its_cards(addon, clean):
    """A move onto a row whose list waits for its loader went on to the next row: its loading card
    takes the focus now, and the row's first card once the titles are in."""
    builtins('Skin.SetString(nc.home.slot4,custom)',
             'Skin.SetString(nc.home.slot4.path,plugin://{}/?folder=slow)'.format(ADDON),
             'Skin.SetString(nc.home.slot4.label,Slow picks)')
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    wait_for('Container(9224).IsUpdating', timeout=20)
    builtin('SetFocus(9214)')
    wait_for('Control.HasFocus(92049)')
    assert cond('!Control.IsVisible(9204)')['!Control.IsVisible(9204)']
    wait_for('Control.HasFocus(9204) + Integer.IsGreater(Container(9204).NumItems,0)', timeout=20)
    assert info('Container(9204).ListItem.Label')['Container(9204).ListItem.Label'] == 'Neon pick 1'


def test_a_dialog_over_a_loading_row_still_hands_the_focus_on(addon, clean):
    """A modal dialog answers for its own focus: the wait ended with it, and the loading card
    stayed over the row's cards once they were in."""
    builtins('Skin.SetString(nc.home.slot5,custom)',
             'Skin.SetString(nc.home.slot5.path,plugin://{}/?folder=slow)'.format(ADDON),
             'Skin.SetString(nc.home.slot5.label,Slow picks)')
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    wait_for('Container(9225).IsUpdating', timeout=20)
    builtin('SetFocus(9215)')
    wait_for('Control.HasFocus(92059)')
    # a modal dialog that leaves the page's rows alone (the quick menu counts as leaving the page)
    builtin('ActivateWindow(yesnodialog)')
    wait_for('Window.IsVisible(yesnodialog)')
    time.sleep(1)
    builtin('Dialog.Close(yesnodialog)')
    wait_for('!Window.IsVisible(yesnodialog)')
    wait_for('Control.HasFocus(9205) + Integer.IsGreater(Container(9205).NumItems,0)', timeout=20)


def pick_detail(heading, label):
    """In the select dialog with details headed HEADING, the entry LABEL."""
    wait_for('Window.IsActive(selectdialog) + String.IsEqual(Control.GetLabel(1),{})'.format(heading), timeout=15)
    count = int(info('Container(6).NumItems')['Container(6).NumItems'])
    labels = [info('Container(6).ListItemAbsolute({}).Label'.format(i))['Container(6).ListItemAbsolute({}).Label'.format(i)]
              for i in range(count)]
    assert label in labels, labels
    builtin('SetFocus(6,{},absolute)'.format(labels.index(label)))
    time.sleep(0.3)
    action('select', delay=0.5)


def test_options_of_a_custom_row(addon, clean):
    """Custom folder on a custom slot opens its settings: sorted by name the other way round, three
    titles and More..., wide cards."""
    builtins('Skin.SetString(nc.home.slot5,custom)',
             'Skin.SetString(nc.home.slot5.path,plugin://{}/?folder=picks)'.format(ADDON),
             'Skin.SetString(nc.home.slot5.label,My picks)')
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9002)')
    wait_for('String.IsEqual(Window.Property(nc.hp.tab),home)')
    builtin('SetFocus(225)')
    wait_for('Control.HasFocus(225)')
    action('select')
    wait_for('Window.IsActive(selectdialog)', timeout=15)
    builtin('SetFocus(6,{},absolute)'.format(CUSTOM))
    time.sleep(0.3)
    action('select')
    # OK instead of Cancel (Back keeps the changes), the hints at the sides
    wait_for('String.IsEqual(Control.GetLabel(1),My picks) + Control.IsVisible(9) + !Control.IsVisible(7)'
             ' + Control.IsVisible(9058) + Control.IsVisible(9059)', timeout=15)
    # Right opens the folder dialogs, which go up with Left, and up again from the top
    builtin('SetFocus(6,0,absolute)')
    time.sleep(0.3)
    action('right')
    wait_for('String.IsEqual(Control.GetLabel(1),Custom folder) + Control.IsVisible(15) + Control.IsVisible(9059)', timeout=15)
    action('left')
    wait_for('String.IsEqual(Control.GetLabel(1),My picks)', timeout=15)
    pick_detail('My picks', 'Sort by')
    pick_detail('Sort by', 'Name')
    pick_detail('My picks', 'Reverse order')
    wait_for('String.IsEqual(Container(6).ListItem.Label2,On)')
    pick_detail('My picks', 'Limit')
    wait_for('Window.IsActive(numericinput)', timeout=15)
    rpc('Input.SendText', {'text': '3', 'done': True})
    pick_detail('My picks', 'Style')
    wait_for('String.StartsWith(Control.GetLabel(9060),Posters) + String.IsEqual(Container(6).ListItem.Label2,Wide)')
    screenshot('cr-options')
    action('back')
    wait_for('String.IsEqual(Skin.String(nc.home.slot5.style),wide)', timeout=15)
    assert [skin('nc.home.slot5.' + f) for f in ('sort', 'order', 'limit')] == ['label', 'descending', '3']
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    # three titles and Kodi's More... for the rest
    wait_for('Integer.IsEqual(Container(9205).NumItems,4)', timeout=30)
    assert info('Container(9205).ListItem(0).Label')['Container(9205).ListItem(0).Label'] == 'Neon pick 5'
    builtin('SetFocus(9205)')
    wait_for('Control.HasFocus(9205)')
    time.sleep(1)
    screenshot('cr-wide')


@pytest.mark.parametrize('style', ['', 'wide'])
def test_more_card_shows_three_dots(clean, style):
    """A row with a limit ends with Kodi's More... (node.type target_folder): three dots in the
    accent on it, not an empty card."""
    builtins('Skin.SetString(nc.home.slot4,custom)', 'Skin.SetString(nc.home.slot4.path,videodb://movies/titles/)',
             'Skin.SetString(nc.home.slot4.label,All films)', 'Skin.SetString(nc.home.slot4.limit,2)',
             'Skin.SetString(nc.home.slot4.style,{})'.format(style) if style else 'Skin.Reset(nc.home.slot4.style)')
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    wait_for('Integer.IsEqual(Container(9204).NumItems,3)', timeout=15)
    assert info('Container(9204).ListItem(2).Property(node.type)') == {
        'Container(9204).ListItem(2).Property(node.type)': 'target_folder'}
    builtin('SetFocus(9204,2,absolute)')
    wait_for('Control.HasFocus(9204) + String.IsEqual(Container(9204).ListItem.Property(node.type),target_folder)')
    time.sleep(1)
    screenshot('cr-more' + ('-' + style if style else ''))


PICKS = 'plugin://{}/?folder=picks'.format(ADDON)


def show_picks(slot, keep=None):
    """The fake add-on's picks as the only add-on row, in SLOT of Home, with Keep loaded KEEP."""
    builtins('Skin.SetString(nc.home.slot{},custom)'.format(slot),
             'Skin.SetString(nc.home.slot{}.path,{})'.format(slot, PICKS),
             'Skin.SetString(nc.home.slot{}.label,Picks)'.format(slot),
             'Skin.SetString(nc.home.slot{}.keep,{})'.format(slot, keep) if keep else 'Skin.Reset(nc.home.slot{}.keep)'.format(slot))
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    started = time.time()
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    wait_for('Integer.IsEqual(Container(920{}).NumItems,5)'.format(slot), timeout=30)
    return time.time() - started


def loaded(slot):
    """When the add-on listed the first title the row shows (the fake add-on's loaded)."""
    key = 'Container(920{}).ListItemAbsolute(0).Property(loaded)'.format(slot)
    return info(key)[key]


def leave_and_return(slot, away=1.0):
    """To the movies page and back after AWAY seconds; whether the row kept its titles: always
    shown, and not listed again within 3 s back (an add-on row starts 1 s after its page)."""
    before = loaded(slot)
    assert before
    builtin('SetFocus(9102)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),movies)')
    time.sleep(away)
    builtin('SetFocus(9101)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),home)')
    row = 'Integer.IsEqual(Container(920{}).NumItems,5)'.format(slot)
    for _ in range(12):
        # never empty: an emptied path leaves the items until the new ones are in
        assert cond(row)[row]
        time.sleep(0.25)
    return loaded(slot) == before


def test_only_add_on_row_starts_at_once_in_any_slot(addon, clean):
    """By order among the add-on rows, not by slot: alone in slot 8 it starts a second after the
    page came up (before: 10 s)."""
    took = show_picks(8)
    assert took < 6, took
    assert cond('Skin.TimerIsRunning(nc_home_cs8)')['Skin.TimerIsRunning(nc_home_cs8)']


def test_second_add_on_row_starts_a_second_after_the_first(addon, clean):
    builtins('Skin.SetString(nc.home.slot4,custom)', 'Skin.SetString(nc.home.slot4.path,{})'.format(PICKS),
             'Skin.SetString(nc.home.slot4.label,First)')
    show_picks(9)
    first = 'Skin.TimerElapsedSecs(nc_home_cs4)'
    second = 'Skin.TimerElapsedSecs(nc_home_cs9)'
    values = info(first, second)
    assert float(values[first]) >= float(values[second]) + 0.9, values


def test_kept_row_is_there_at_once_after_the_page_was_left(addon, clean):
    show_picks(8)
    assert leave_and_return(8)
    # the titles loaded once: its timer ran on
    assert cond('Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_home_cs8),2)')[
        'Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_home_cs8),2)']


def test_row_without_keep_loads_again_on_each_visit(addon, clean):
    show_picks(8, keep='off')
    assert not leave_and_return(8)
    wait_for('Integer.IsEqual(Container(9208).NumItems,5)', timeout=15)


def test_kept_row_loads_again_once_its_time_is_over(addon, clean):
    """Keep loaded is seconds: 3 minutes is 180; 3 s here. Over while away, the row loads again on
    the next visit; never while its page is shown."""
    show_picks(8, keep='3')
    time.sleep(4)
    # its page shown, the row stays though its time is over
    assert cond('Integer.IsEqual(Container(9208).NumItems,5)')['Integer.IsEqual(Container(9208).NumItems,5)']
    assert not leave_and_return(8)
    wait_for('Integer.IsEqual(Container(9208).NumItems,5)', timeout=15)


# --- OK on a title of a custom row opens the page of that title --------------------------------
# a page (and its button on the main menu) and the list of slot 3 there
PAGE_ROWS = {'home': (9101, 9203), 'movies': (9102, 9403), 'shows': (9103, 9503)}


def row_of(page, folder):
    """The fake add-on's FOLDER as slot 3 of PAGE, focused; the id of its list."""
    button, row = PAGE_ROWS[page]
    builtins('Skin.SetString(nc.{}.slot3,custom)'.format(page),
             'Skin.SetString(nc.{}.slot3.path,plugin://{}/?folder={})'.format(page, ADDON, folder),
             'Skin.SetString(nc.{}.slot3.label,Folder)'.format(page))
    # the rows of a page are built as Home loads
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    builtin('SetFocus({})'.format(button))
    wait_for('String.IsEqual(Window(Home).Property(nc.page),{})'.format(page))
    wait_for('Integer.IsEqual(Container({}).NumItems,2)'.format(row), timeout=30)
    builtin('SetFocus({})'.format(row))
    wait_for('Control.HasFocus({})'.format(row))
    return row


def title_label(control):
    """The text of a title control, without the [UPPERCASE] its font look wraps it in."""
    key = 'Control.GetLabel({})'.format(control)
    return info(key)[key].replace('[UPPERCASE]', '').replace('[/UPPERCASE]', '')


def open_card(row, index, title):
    builtin('SetFocus({},{},absolute)'.format(row, index))
    wait_for('String.IsEqual(Container({}).ListItem.Title,{})'.format(row, title))
    action('select')
    wait_for('Window.IsActive(movieinformation)', timeout=15)


def library_episode(show, season, number):
    tvshowid = [item for item in rpc('VideoLibrary.GetTVShows')['tvshows'] if item['label'] == show][0]['tvshowid']
    episodes = rpc('VideoLibrary.GetEpisodes', {'tvshowid': tvshowid, 'season': season,
                                                 'filter': {'field': 'episode', 'operator': 'is', 'value': str(number)}})
    return episodes['episodes'][0]['episodeid']


def visit_other_episode():
    """The page of another show's episode, so the page's lists hold that one's seasons and
    episodes (Kodi keeps a dialog's lists between pages)."""
    show = [show for show in rpc('VideoLibrary.GetTVShows')['tvshows'] if show['label'] == 'Breaking Bad'][0]
    builtin('ClearProperty(nc.info.ready,home)')
    builtin('NotifyAll(nightcity,next_episode:{})'.format(show['tvshowid']))
    wait_for('Window.IsActive(movieinformation)', timeout=15)
    wait_for('!String.IsEmpty(Window(Home).Property(nc.info.ready)) + String.IsEqual(Container(5100).ListItem.TVShowTitle,Breaking Bad)', timeout=30)
    builtin('Dialog.Close(movieinformation,true)')
    wait_for('!Window.IsActive(movieinformation)')


@pytest.mark.parametrize('page', ['shows', 'home'])
def test_ok_on_an_add_on_episode_opens_its_library_copy(addon, clean, page):
    """An add-on lists an episode without a library id (a Jellyfin folder): OK opens the page of
    its library copy, with its show's seasons and episodes, not the lists of the page before."""
    visit_other_episode()
    row = row_of(page, 'episodes')
    open_card(row, 0, 'Second')
    episode = library_episode('Kdev Show', 1, 2)
    wait_for('String.IsEqual(ListItem.DBID,{})'.format(episode), timeout=15)
    wait_for('!String.IsEmpty(Window(Home).Property(nc.info.ready))', timeout=30)
    wait_for('String.IsEqual(Container(5100).ListItem.DBID,{})'.format(episode))
    assert title_label(9020) == 'Second'
    assert info('Container(5200).ListItem.TVShowTitle')['Container(5200).ListItem.TVShowTitle'] == 'Kdev Show'
    screenshot('cr-info-copy-{}'.format(page))


@pytest.mark.parametrize('page', ['shows', 'home'])
def test_ok_on_an_add_on_episode_without_copy_shows_that_episode(addon, clean, page):
    """Without a library copy the page shows the add-on's episode itself and no season or episode
    lists, never those of the page before."""
    visit_other_episode()
    row = row_of(page, 'episodes')
    open_card(row, 1, 'Lost signal')
    wait_for('!String.IsEmpty(Window(Home).Property(nc.info.own))', timeout=15)
    time.sleep(1)
    assert title_label(9030) == 'Lost signal'
    assert 'S03 E07' in title_label(9026)
    # the head of an episode of the lists (9019), the season tabs and episodes (5199)
    shown = cond('Control.IsVisible(9019)', 'Control.IsVisible(5199)')
    assert not any(shown.values()), shown
    screenshot('cr-info-own-{}'.format(page))


def test_ok_on_an_add_on_movie_opens_that_movie(addon, clean):
    """A movie of an add-on folder on the Movies page: its own page, the title of the card."""
    row = row_of('movies', 'movies')
    for index, title in enumerate(('Kdev Beta', 'Neon Drift')):
        open_card(row, index, title)
        wait_for('String.IsEqual(ListItem.Title,{})'.format(title))
        time.sleep(1)
        assert title_label(9030) == title
        builtin('Dialog.Close(movieinformation,true)')
        wait_for('!Window.IsActive(movieinformation)')
        builtin('SetFocus({})'.format(row))
        wait_for('Control.HasFocus({})'.format(row))
