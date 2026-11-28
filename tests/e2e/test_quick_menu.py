"""Quick menu (Custom_1170_QuickMenu.xml) with real key events: Home held (the skin's keymap),
Kodi's power menu (S key), the icon next to the clock; Back or the same key closes it."""
import time

import pytest
from PIL import Image

from conftest import action, builtin, cond, info, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

OPEN = 'Window.IsActive(1170)'
ON_HOME_PAGE = ('Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),home) + '
                'Control.HasFocus(9101) + !System.HasActiveModalDialog')
MOVIE_ID = 1


def is_open():
    return cond(OPEN)[OPEN]


def press(button='homepage', keymap='KB', hold=0):
    """A key through Kodi's keymaps; a hold over Kodi's threshold (500 ms) is a long press."""
    rpc('Input.ButtonEvent', {'button': button, 'keymap': keymap, 'holdtime': hold})


def open_menu():
    builtin('ActivateWindow(1170)')
    wait_for('Control.HasFocus(1220)')
    time.sleep(0.3)  # a key in the first moment after opening gets lost


def closed():
    wait_for('!' + OPEN + ' + !Window.IsActive(shutdownmenu)')


@pytest.fixture
def quick(home):
    builtin('NotifyAll(nightcity,home_keymap)')
    builtin('ClearProperty(nc.quick.from,home)')
    time.sleep(1)
    yield
    if is_open():
        action('back', delay=0.5)
    closed()


PANEL = 'Control.IsVisible(9180)'
START = 9010  # where `home` leaves the focus


def on_panel(cid):
    """On Home the keys use the panel of Home, not the dialog."""
    return 'Control.HasFocus({}) + {} + !{}'.format(cid, PANEL, OPEN)


@pytest.mark.parametrize('button', ['homepage', 'browser_home', 'home'])
def test_home_held_opens_and_closes(quick, button):
    """Home keys go by several names: IR remotes on CoreELEC are keyboards, some send home. On
    Home the key goes to the icon next to the clock, which shows the menu; the same key again
    goes back to where the focus was."""
    press(button, hold=1500)
    wait_for(on_panel(9109))
    time.sleep(0.5)
    screenshot('quick-menu')
    press(button, hold=1500)
    wait_for('Control.HasFocus({}) + !{}'.format(START, PANEL))
    assert not is_open()


def test_home_short_still_goes_home(quick):
    builtin('SetFocus(9102)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),movies)')
    press()
    wait_for(ON_HOME_PAGE, timeout=5)
    assert not is_open()


def test_power_menu_toggles(quick):
    """Kodi's power menu leads here, again closes it (as an add-on or the power key opens it)."""
    rpc('GUI.ActivateWindow', {'window': 'shutdownmenu'})
    wait_for(on_panel(9109))
    rpc('GUI.ActivateWindow', {'window': 'shutdownmenu'})
    wait_for('Control.HasFocus({}) + !{}'.format(START, PANEL))


def test_s_key(quick):
    press('s')
    wait_for(on_panel(9109))
    press('s')
    wait_for('Control.HasFocus({}) + !{}'.format(START, PANEL))


@pytest.mark.parametrize('entry, page', [(9102, 'movies'), (9103, 'shows'), (9104, 'search')])
def test_keys_on_every_home_page(quick, entry, page):
    """The icon is on every page of Home: the keys use the panel there too."""
    builtin('SetFocus({})'.format(entry))
    wait_for('String.IsEqual(Window(Home).Property(nc.page),{})'.format(page))
    press('s')
    wait_for(on_panel(9109))
    press('s')
    wait_for('Control.HasFocus({}) + !{}'.format(entry, PANEL))


def test_key_on_the_icon_reached_by_hand_goes_to_the_page(quick):
    """With the menu shown because the cursor went to the icon, the key goes to the shown page's
    entry of the top menu: nothing to go back to."""
    builtin('SetFocus(9103)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),shows)')
    builtin('SetFocus(9109)')
    wait_for(on_panel(9109))
    press('s')
    wait_for('Control.HasFocus(9103) + !' + PANEL)


def closed_on(cid):
    """Back closed the menu: back where it was opened from, the panel hidden."""
    return 'Control.HasFocus({}) + !{} + !{}'.format(cid, PANEL, OPEN)


def test_back_goes_back_where_the_key_came_from(quick):
    press(hold=1500)
    wait_for(on_panel(9109))
    action('down', 'down')
    wait_for(on_panel(1220))
    action('back')
    wait_for(closed_on(START))
    assert info('Window(Home).Property(nc.page)')['Window(Home).Property(nc.page)'] == 'home'


def _settings_page():
    open_menu()
    action('down', 'down', delay=0.3)
    wait_for('Integer.IsEqual(Container(1230).CurrentItem,1)')
    action('select')
    closed()
    wait_for('Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),system) + '
             'Control.HasFocus(9601)')
    time.sleep(0.5)


@pytest.mark.parametrize('inside', [True, False], ids=['in-the-menu', 'on-the-icon'])
def test_back_on_the_settings_page(quick, inside):
    """Up from a settings row to the icon (and Down into the menu): Back lands on that row, the
    settings page still shown."""
    _settings_page()
    action('up')
    wait_for(on_panel(9109))
    if inside:
        action('down')
        wait_for(on_panel(1210))
    action('back')
    wait_for(closed_on(9601))
    assert info('Window(Home).Property(nc.page)')['Window(Home).Property(nc.page)'] == 'system'


@pytest.mark.parametrize('entry, way, inside', [(9101, 'left', True), (9104, 'right', False)])
def test_back_to_the_top_menu(quick, entry, way, inside):
    """Left off the first entry of the top menu, Right off the last: Back returns to it."""
    builtin('SetFocus({})'.format(entry))
    wait_for('Control.HasFocus({})'.format(entry))
    time.sleep(0.5)
    action(way)
    wait_for(on_panel(9109))
    if inside:
        action('down')
        wait_for(on_panel(1210))
    action('back')
    wait_for(closed_on(entry))




def test_icon_next_to_the_clock(quick):
    """The cursor on the icon shows the menu on Home (no dialog), Left and Right off it hide it,
    OK opens the settings page; Back held there returns to where the focus came onto the icon
    from, as Back on the icon does."""
    builtin('SetFocus(9104)')
    wait_for('Control.HasFocus(9104) + !' + PANEL)
    action('right')
    wait_for('Control.HasFocus(9109) + ' + PANEL)
    assert not is_open()
    time.sleep(0.5)
    screenshot('quick-anchor')
    action('left')
    wait_for('Control.HasFocus(9104) + !' + PANEL)
    action('right')
    wait_for('Control.HasFocus(9109) + ' + PANEL)
    action('right')
    wait_for('Control.HasFocus(9101) + !' + PANEL)
    action('left')
    wait_for('Control.HasFocus(9109)')
    action('select')
    wait_for('Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),system) + '
             'Control.HasFocus(9601)', timeout=5)
    assert not is_open()
    time.sleep(0.5)
    builtin('NotifyAll(nightcity,settings_return:backspace)')  # Back held
    wait_for('Window.IsActive(home) + Control.HasFocus(9101) + !' + PANEL, timeout=5)


def test_menu_on_home_by_focus(quick):
    """Down goes into the menu, Up from its top comes out onto the icon, the menu still shown,
    Back closes it; the rows lead into each other as in the dialog."""
    builtin('SetFocus(9109)')
    wait_for('Control.HasFocus(9109) + ' + PANEL)
    action('down')
    wait_for('Control.HasFocus(1210)')
    action('down')
    wait_for('Control.HasFocus(1220) + ' + PANEL)
    time.sleep(0.5)
    screenshot('quick-panel-inside')
    action('down', 'down')  # two rows of tiles
    wait_for('Control.HasFocus(1230)')
    action('back')  # reached by no way that remembers: the shown page's own entry
    wait_for(closed_on(9101))
    builtin('SetFocus(9109)')
    wait_for('Control.HasFocus(9109) + ' + PANEL)
    action('down', 'down')
    wait_for('Control.HasFocus(1220)')
    builtin('SetFocus(1220,0,absolute)')
    action('up')
    wait_for('Control.HasFocus(1210)')
    action('up')
    wait_for('Control.HasFocus(9109) + ' + PANEL)
    assert not is_open()


def test_weather_tile_on_home_comes_back_to_the_icon(quick):
    """OK on the weather tile of the panel opens the weather (or its settings); Back lands on the
    icon with the menu shown, Back again where the menu was opened from."""
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101)')
    time.sleep(0.5)
    action('left')
    wait_for('Control.HasFocus(9109)')
    action('down')
    wait_for('Control.HasFocus(1210)')
    action('select')
    wait_for('Window.IsActive(weather) | Window.IsActive(servicesettings)')
    time.sleep(0.5)
    action('back', delay=1)
    wait_for('Window.IsActive(home) + Control.HasFocus(9109) + ' + PANEL)
    action('back')  # where the menu was opened from before
    wait_for(closed_on(9101))


def content_brightest(path):
    """Brightest pixel of the page left of the panel, below the top line (x 40 to 1180, y 120
    to 1000 of 1920 x 1080): the dimmed spotlight and rows still show, a black layer does not."""
    img = Image.open(path).convert('L')
    w, h = img.size
    box = img.crop((int(w * 40 / 1920), int(h * 120 / 1080), int(w * 1180 / 1920), int(h * 1000 / 1080)))
    return box.getextrema()[1]


def test_page_stays_dimmed_after_the_weather(quick):
    """Home held, the weather tile, Back: the page under the menu is dimmed as before, not
    covered. Home comes back with the menu already shown, the dim layer plays no fade in then."""
    press(hold=1500)
    wait_for(on_panel(9109))
    time.sleep(0.5)
    before = content_brightest(screenshot('quick-dim-before-weather'))
    action('down')
    wait_for('Control.HasFocus(1210)')
    action('select')
    wait_for('Window.IsActive(weather) | Window.IsActive(servicesettings)')
    time.sleep(0.5)
    action('back', delay=1)
    wait_for(on_panel(9109))
    time.sleep(1)
    after = content_brightest(screenshot('quick-dim-after-weather'))
    assert before > 40
    assert after > 40, (before, after)


def test_tiles_and_rows(quick):
    open_menu()
    assert info('Container(1220).NumItems')['Container(1220).NumItems'] == '6'
    for pos, condition in ((0, 'System.CanPowerDown'), (1, 'System.CanReboot'), (2, 'System.CanSuspend')):
        can = info('Container(1220).ListItemAbsolute({}).Property(can)'.format(pos))
        assert (list(can.values())[0] == '1') == cond(condition)[condition], condition
    action('up')
    wait_for('Control.HasFocus(1210)')
    screenshot('quick-weather')
    action('down', 'down', 'down')  # two rows of tiles
    wait_for('Control.HasFocus(1230)')
    action('right')
    wait_for('Control.HasFocus(1230) + Integer.IsEqual(Container(1230).CurrentItem,2)')
    screenshot('quick-links')


def test_power_off_unavailable_says_so(quick):
    if cond('System.CanPowerDown')['System.CanPowerDown']:
        pytest.skip('this Kodi can power off')
    open_menu()
    action('select', delay=1)
    wait_for('Window.IsActive(notification)')
    assert not cond('Window.IsActive(yesnodialog)')['Window.IsActive(yesnodialog)']
    screenshot('quick-cannot')


def test_timer_sets_and_cancels(quick):
    open_menu()
    action('right', 'right', 'down', delay=0.3)
    wait_for('Integer.IsEqual(Container(1220).CurrentItem,6)')
    action('select')
    wait_for('Window.IsActive(numericinput)')
    action('back', delay=0.5)  # no minutes: no timer
    wait_for(OPEN)
    builtin('AlarmClock(shutdowntimer,Shutdown(),30,silent)')
    try:
        wait_for('System.HasAlarm(shutdowntimer)')
        time.sleep(1.2)
        screenshot('quick-timer')
        action('select')
        wait_for('!System.HasAlarm(shutdowntimer)')
    finally:
        builtin('CancelAlarm(shutdowntimer,true)')


def test_weather_without_addon_opens_its_settings(quick):
    if cond('Weather.IsFetched')['Weather.IsFetched']:
        pytest.skip('a weather add-on is set up')
    open_menu()
    action('up')
    wait_for('Control.HasFocus(1210)')
    action('select')
    wait_for('Window.IsActive(servicesettings)')
    time.sleep(1)
    screenshot('quick-weather-settings')
    action('back', delay=1)


def test_up_from_the_top_to_the_icon(quick):
    """Up from the weather tile goes onto the icon next to the clock, also when the held Home key
    showed the menu from a row."""
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101)')
    press(hold=1500)
    wait_for(on_panel(9109))
    action('down')
    wait_for('Control.HasFocus(1210)')
    action('up')
    wait_for(on_panel(9109))


def test_settings_link(quick):
    """The settings page, on its first settings group; Up goes to the quick menu icon."""
    open_menu()
    action('down', 'down', delay=0.3)
    wait_for('Integer.IsEqual(Container(1230).CurrentItem,1)')
    action('select')
    closed()
    wait_for('Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),system) + '
             'Control.HasFocus(9601)')
    time.sleep(1)
    screenshot('settings-page')
    action('up')
    wait_for('Control.HasFocus(9109)')
    assert info('Window(Home).Property(nc.page)')['Window(Home).Property(nc.page)'] == 'system'


def _over_the_info_page():
    builtin('ActivateWindow(movieinformation,videodb://movies/titles/{}/,return)'.format(MOVIE_ID))
    wait_for('Window.IsActive(movieinformation)')
    time.sleep(0.5)
    press(hold=1500)
    wait_for(OPEN)
    wait_for('Control.HasFocus(1220)')
    time.sleep(0.3)


@pytest.mark.parametrize('item, target', [
    (0, 'Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),system) + Control.HasFocus(9601)'),
    (1, 'Window.IsActive(filemanager)')])
def test_links_over_the_info_page(quick, item, target):
    """The info page is a modal dialog: the link closes it, the target window opens in front."""
    _over_the_info_page()
    builtin('SetFocus(1230,{},absolute)'.format(item))
    wait_for('Integer.IsEqual(Container(1230).CurrentItem,{})'.format(item + 1))
    action('select')
    closed()
    wait_for(target + ' + !Window.IsActive(movieinformation)', timeout=5)
    assert not info('Window(Home).Property(nc.go)')['Window(Home).Property(nc.go)']
    if item != 1:
        action('back', delay=1)


def test_over_the_player(quick):
    rpc('Player.Open', {'item': {'movieid': MOVIE_ID}})
    try:
        wait_for('Player.HasVideo', timeout=20)
        wait_for('Window.IsActive(fullscreenvideo)')
        time.sleep(1)
        press(hold=1500)
        wait_for(OPEN)
        time.sleep(0.5)
        screenshot('quick-player')
        action('back')
        closed()
        assert cond('Window.IsActive(fullscreenvideo)')['Window.IsActive(fullscreenvideo)']
    finally:
        rpc('Player.Stop', {'playerid': 1})
        time.sleep(1)
        rpc('VideoLibrary.SetMovieDetails', {'movieid': MOVIE_ID, 'resume': {'position': 0, 'total': 0}})


# --- Back held in the settings: back to where the settings link was chosen -----------------------

FROM = 'Window(Home).Property(nc.settings.from)'


def _link_settings():
    """The quick menu is open: its settings link, then a settings window deeper in."""
    builtin('SetFocus(1230,0,absolute)')
    wait_for('Control.HasFocus(1230) + Integer.IsEqual(Container(1230).CurrentItem,1)')
    action('select')
    closed()
    wait_for('Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),system)', timeout=5)
    builtin('ActivateWindow(systemsettings)')
    wait_for('Window.IsActive(systemsettings)')
    time.sleep(1.5)  # longer than the timer that forgets the way back outside the settings
    assert info(FROM)[FROM]


@pytest.mark.parametrize('key', ['backspace', 'escape'])
def test_back_held_in_the_settings_goes_back_to_the_library(quick, key):
    builtin('SetProperty(nc.library,tvshows,home)')
    builtin('ActivateWindow(1110)')
    wait_for('Window.IsActive(1110)')
    time.sleep(0.5)
    open_menu()
    _link_settings()
    press(key, hold=1000)
    wait_for('Window.IsActive(1110) + String.IsEqual(Window(Home).Property(nc.library),tvshows) + '
             '!Window.IsActive(systemsettings)', timeout=5)
    assert not info(FROM)[FROM]
    builtin('ActivateWindow(home)')


def test_back_held_in_the_settings_goes_back_to_the_page_of_home(quick):
    builtin('SetFocus(9102)')
    wait_for('Control.HasFocus(9102) + String.IsEqual(Window(Home).Property(nc.page),movies)')
    time.sleep(0.5)
    press(hold=1500)
    wait_for(on_panel(9109))
    action('down', 'down')
    wait_for(on_panel(1220))
    _link_settings()
    press('backspace', hold=1000)
    wait_for('Window.IsActive(home) + !Window.IsActive(systemsettings) + '
             'String.IsEqual(Window(Home).Property(nc.page),movies) + Control.HasFocus(9102)', timeout=5)


def test_back_held_on_the_settings_page_goes_back_too(quick):
    builtin('SetProperty(nc.library,movies,home)')
    builtin('ActivateWindow(1110)')
    wait_for('Window.IsActive(1110)')
    time.sleep(0.5)
    open_menu()
    _link_settings()
    action('back')
    wait_for('Window.IsActive(home) + !Window.IsActive(systemsettings)')
    time.sleep(1.5)
    press('backspace', hold=1000)
    wait_for('Window.IsActive(1110) + String.IsEqual(Window(Home).Property(nc.library),movies)', timeout=5)
    builtin('ActivateWindow(home)')


def test_back_on_the_settings_page_goes_back_to_the_page_of_home(quick):
    """Back on the settings page, the first level of the settings: back where they were opened,
    one level at a time from deeper in."""
    builtin('SetFocus(9102)')
    wait_for('Control.HasFocus(9102) + String.IsEqual(Window(Home).Property(nc.page),movies)')
    time.sleep(0.5)
    open_menu()
    _link_settings()
    action('back')
    wait_for('Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),system)', timeout=5)
    time.sleep(0.5)
    action('back')
    wait_for('Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),movies)', timeout=5)
    assert not info(FROM)[FROM]


def test_back_held_in_the_settings_goes_back_to_the_video(quick):
    rpc('Player.Open', {'item': {'movieid': MOVIE_ID}})
    try:
        wait_for('Player.HasVideo', timeout=20)
        wait_for('Window.IsActive(fullscreenvideo)')
        time.sleep(1)
        press(hold=1500)
        wait_for(OPEN)
        time.sleep(0.5)
        _link_settings()
        press('escape', hold=1000)
        wait_for('Window.IsActive(fullscreenvideo) + !Window.IsActive(systemsettings)', timeout=5)
    finally:
        rpc('Player.Stop', {'playerid': 1})
        time.sleep(1)
        rpc('VideoLibrary.SetMovieDetails', {'movieid': MOVIE_ID, 'resume': {'position': 0, 'total': 0}})


def test_the_way_back_goes_once_the_settings_are_left(quick):
    builtin('SetProperty(nc.library,movies,home)')
    builtin('ActivateWindow(1110)')
    wait_for('Window.IsActive(1110)')
    time.sleep(0.5)
    open_menu()
    _link_settings()
    builtin('ActivateWindow(1110)')
    wait_for('Window.IsActive(1110)')
    wait_for('String.IsEmpty({})'.format(FROM), timeout=5)
    builtin('ActivateWindow(home)')


def _settings_page():
    """The quick menu is open: its settings link, onto the settings page of Home."""
    builtin('SetFocus(1230,0,absolute)')
    wait_for('Control.HasFocus(1230) + Integer.IsEqual(Container(1230).CurrentItem,1)')
    action('select')
    closed()
    wait_for('Window.IsActive(home) + String.IsEqual(Window(Home).Property(nc.page),system) + '
             '!System.HasActiveModalDialog', timeout=5)
    time.sleep(1.5)  # longer than the timer that forgets the way back outside the settings
    assert info(FROM)[FROM]


def _music():
    if not cond('Library.HasContent(music)')['Library.HasContent(music)']:
        pytest.skip('no music library in this Kodi')


def test_back_on_the_settings_page_goes_back_to_an_album_page(quick):
    """Seen on the box: Music, an album's page with its tracks, the quick menu, Settings, Back
    landed on Search. Back goes to the album's page over the Music page again."""
    _music()
    builtin('SetFocus(9107)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),music)')
    wait_for('Integer.IsGreater(Container(9002).NumItems,0)')
    album = info('Container(9002).ListItem.DBID')['Container(9002).ListItem.DBID']
    builtin('SetFocus(9853)')
    wait_for('Control.HasFocus(9853)')
    action('select')
    wait_for('Window.IsActive(musicinformation)')
    wait_for('Integer.IsGreater(Container(5050).NumItems,0)')
    time.sleep(0.5)
    open_menu()
    _settings_page()
    action('back')
    try:
        wait_for('Window.IsActive(musicinformation) + String.IsEqual(ListItem.DBID,{})'.format(album), timeout=8)
        wait_for('String.IsEqual(Window(Home).Property(nc.page),music)')
        assert not info(FROM)[FROM]
        # and Back from the album's page lands on the Music page
        builtin('Dialog.Close(musicinformation)')
        wait_for('!Window.IsActive(musicinformation) + Window.IsActive(home) + '
                 'String.IsEqual(Window(Home).Property(nc.page),music)')
    finally:
        builtin('Dialog.Close(all,true)')
        builtin('ActivateWindow(home)')


def test_back_on_the_settings_page_goes_back_to_an_album_in_the_music_window(quick):
    """An album's tracks in the music window: Back from the settings page opens them again."""
    _music()
    album = rpc('AudioLibrary.GetAlbums', {'limits': {'end': 1}})['albums'][0]['albumid']
    builtin('ActivateWindow(Music,musicdb://albums/{}/,return)'.format(album))
    wait_for('Window.IsActive(music) + String.Contains(Container.FolderPath,albumid={})'.format(album), timeout=10)
    path = info('Container.FolderPath')['Container.FolderPath']  # Kodi's own form of the album's path
    time.sleep(0.5)
    open_menu()
    _settings_page()
    action('back')
    try:
        wait_for('Window.IsActive(music) + String.IsEqual(Container.FolderPath,{})'.format(path), timeout=8)
        assert not info(FROM)[FROM]
    finally:
        builtin('ActivateWindow(home)')


def test_back_on_the_settings_page_goes_back_to_the_library(quick):
    builtin('SetProperty(nc.library,movies,home)')
    builtin('ActivateWindow(1110)')
    wait_for('Window.IsActive(1110)')
    time.sleep(0.5)
    open_menu()
    _settings_page()
    action('back')
    try:
        wait_for('Window.IsActive(1110) + String.IsEqual(Window(Home).Property(nc.library),movies)', timeout=8)
        assert not info(FROM)[FROM]
    finally:
        builtin('ActivateWindow(home)')


def test_back_on_the_settings_page_goes_back_to_a_movie_page_over_the_library(quick):
    """A movie's page over all movies: Back from the settings page opens it again over them."""
    builtin('SetProperty(nc.library,movies,home)')
    builtin('ActivateWindow(1110)')
    wait_for('Window.IsActive(1110)')
    builtin('NotifyAll(nightcity,info:movie:{})'.format(MOVIE_ID))
    wait_for('Window.IsActive(movieinformation) + String.IsEqual(ListItem.DBID,{})'.format(MOVIE_ID), timeout=10)
    time.sleep(0.5)
    open_menu()
    _settings_page()
    action('back')
    try:
        wait_for('Window.IsActive(movieinformation) + String.IsEqual(ListItem.DBID,{})'.format(MOVIE_ID), timeout=8)
        assert cond('Window.IsActive(1110)')['Window.IsActive(1110)']
        assert not info(FROM)[FROM]
    finally:
        builtin('Dialog.Close(all,true)')
        builtin('ActivateWindow(home)')
