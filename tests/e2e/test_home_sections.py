"""Home pages in the skin settings (SkinSettings.xml, categories Home, Movies, Shows, Menu) end
to end: defaults, picking, swapping, moving, options, spotlight off and empty slots, each checked
on Home after the change; the page itself walks like Kodi's settings pages."""
import pytest

from conftest import action, builtin, builtins, choose, cond, info, screenshot, select_dialog, wait_for

pytestmark = pytest.mark.e2e

PAGES = ('home', 'movies', 'shows')
CATALOGUE_HOME = ['none', 'continue', 'nextup', 'combo', 'newmovies', 'newepisodes', 'genres', 'random',
                  'toprated', 'favourites', 'trending', 'recent', 'custom', 'move']


def skin(name):
    key = 'Skin.String({})'.format(name)
    return info(key)[key]


def true(condition):
    return cond(condition)[condition]


def reset():
    names = ['SpotlightSource', 'SpotlightInterval', 'nc.movies.spotlight', 'nc.shows.spotlight',
             'nc.movies.interval', 'nc.shows.interval', 'nc.search.forget']
    names += ['nc.{}.interval.{}'.format(p, end) for p in PAGES for end in ('from', 'to')]
    names += ['nc.{}.slot{}{}'.format(p, n, o) for p in PAGES for n in range(1, 9) for o in ('', '.opt')]
    builtins(*('Skin.Reset({})'.format(name) for name in names))


@pytest.fixture
def settings(home):
    reset()
    open_category(9002, 'home')
    yield
    builtin('Dialog.Close(all,true)')
    reset()
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')


def open_category(cid, tab):
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus({})'.format(cid))
    wait_for('Control.HasFocus({}) + String.IsEqual(Window.Property(nc.hp.tab),{})'.format(cid, tab))


def back_home():
    builtin('Dialog.Close(all,true)')
    action('back')
    wait_for('Window.IsActive(home)')


def pick(slot_id, value):
    builtin('SetFocus({})'.format(slot_id))
    wait_for('Control.HasFocus({})'.format(slot_id))
    action('select')
    wait_for('Window.IsActive(selectdialog)', timeout=15)
    builtin('SetFocus(6,{},absolute)'.format(CATALOGUE_HOME.index(value)))
    action('select')
    wait_for('!Window.IsActive(selectdialog)')


def test_defaults_are_todays_pages(home):
    reset()
    builtin('ReplaceWindow(Home)')
    wait_for('Integer.IsGreater(Container(9202).NumItems,0)')  # new movies, slot 2
    wait_for('Integer.IsGreater(Container(9203).NumItems,0)')  # new episodes, slot 3
    assert not true('Control.IsVisible(9205)')
    builtin('SetFocus(9102)')
    wait_for('Integer.IsGreater(Container(9401).NumItems,0)')  # movies: new movies first
    assert not true('Control.IsVisible(9404)')  # the genre row is third, nothing after it
    screenshot('hs-default-movies')
    builtin('SetFocus(9103)')
    wait_for('Integer.IsGreater(Container(9502).NumItems,0)')  # shows: new episodes second
    builtin('SetFocus(9101)')


def test_page_fills_defaults_and_labels(settings):
    assert [skin('nc.home.slot{}'.format(n)) for n in range(1, 9)] == \
        ['combo', 'newmovies', 'newepisodes', 'none', 'none', 'none', 'none', 'none']
    assert skin('nc.movies.slot3') == 'genres' and skin('nc.movies.slot4') == 'none'
    assert skin('nc.movies.spotlight') == 'all'
    assert skin('nc.shows.interval') == '15' and skin('nc.movies.interval') == '15'
    assert 'On Deck' in info('Control.GetLabel(221)')['Control.GetLabel(221)']
    screenshot('hs-settings-home')


def test_choose_a_section(settings):
    pick(225, 'random')
    assert skin('nc.home.slot5') == 'random'
    screenshot('hs-settings-picked')
    back_home()
    wait_for('Integer.IsGreater(Container(9205).NumItems,0)')
    screenshot('hs-home-random')


def test_a_section_on_two_slots(settings):
    """The same section twice, with its own option each."""
    pick(225, 'random')
    pick(226, 'random')
    assert skin('nc.home.slot5') == skin('nc.home.slot6') == 'random'
    builtin('SetFocus(226)')
    wait_for('Control.HasFocus(226)')
    action('right')
    choose(1, focused=0)  # all, unwatched
    wait_for('String.IsEqual(Skin.String(nc.home.slot6.opt),unwatched)')
    assert skin('nc.home.slot5.opt') == ''
    back_home()
    wait_for('Integer.IsGreater(Container(9205).NumItems,0) + Integer.IsGreater(Container(9206).NumItems,0)')
    builtin('SetFocus(9205)')
    wait_for('Control.HasFocus(9205)')
    screenshot('hs-home-random-twice')
    action('down')
    wait_for('Control.HasFocus(9206)')
    screenshot('hs-home-random-twice-below')


def test_a_genre_row_swaps(settings):
    pick(225, 'genres')
    pick(221, 'genres')
    assert skin('nc.home.slot1') == 'genres' and skin('nc.home.slot5') == 'combo'


def test_move_a_slot(settings):
    pick(221, 'move')
    wait_for('String.IsEqual(Window.Property(nc.hp.grab),home.1)')
    screenshot('hs-settings-grab')
    action('down', 'down')
    wait_for('Control.HasFocus(223)')
    assert [skin('nc.home.slot{}'.format(n)) for n in (1, 2, 3)] == ['newmovies', 'newepisodes', 'combo']
    action('select')
    wait_for('String.IsEmpty(Window.Property(nc.hp.grab))')
    action('up')
    wait_for('Control.HasFocus(222)')
    assert skin('nc.home.slot2') == 'newepisodes'  # without a grab up only moves the focus
    back_home()
    wait_for('Integer.IsGreater(Container(9201).NumItems,0)')  # new movies now in slot 1
    screenshot('hs-home-moved')


def test_options_from_a_list(settings):
    """Right on a slot opens the list of its section's options, the current one focused; Back
    leaves it, Left goes back to the category."""
    builtin('SetFocus(222)')
    wait_for('Control.HasFocus(222)')
    action('right')
    choose(1, focused=0)  # all, unwatched
    wait_for('String.IsEqual(Skin.String(nc.home.slot2.opt),unwatched) + Control.HasFocus(222)')
    action('right')
    select_dialog(1)
    action('back')
    wait_for('!Window.IsActive(selectdialog) + Control.HasFocus(222)')
    assert skin('nc.home.slot2.opt') == 'unwatched'
    action('left')
    wait_for('Control.HasFocus(9002)')  # left goes back to the category, the option stays
    assert skin('nc.home.slot2.opt') == 'unwatched'
    back_home()
    wait_for('Integer.IsGreater(Container(9202).NumItems,0)')


def test_interval_slider(settings):
    """The spotlight's change interval: OK takes the slider, Left and Right step through 10, 15,
    30, 60 s and still, OK lets go; Left goes back to the category while it is not taken."""
    builtin('SetFocus(212)')
    wait_for('Control.HasFocus(212)')
    action('right')  # Right takes it, as OK
    wait_for('!String.IsEmpty(Window.Property(nc.hp.slide))')
    action('right')
    wait_for('String.IsEqual(Skin.String(SpotlightInterval),30)')
    action('right', 'right', 'right')
    wait_for('String.IsEqual(Skin.String(SpotlightInterval),off)')
    wait_for('String.IsEqual(Skin.String(nc.home.interval.to),100)')
    action('left')
    wait_for('String.IsEqual(Skin.String(SpotlightInterval),60) + Control.HasFocus(212)')
    action('select')
    wait_for('String.IsEmpty(Window.Property(nc.hp.slide))')
    action('left')
    wait_for('Control.HasFocus(9002)')
    assert skin('SpotlightInterval') == '60'


def test_spotlight_off(settings):
    builtin('SetFocus(211)')
    wait_for('Control.HasFocus(211)')
    assert true('Control.IsVisible(213)')  # the interval row's group
    action('right')  # Right as OK: the list of all, unwatched, off
    choose(2, focused=0)
    wait_for('String.IsEqual(Skin.String(SpotlightSource),off) + Control.HasFocus(211)')
    assert not true('Control.IsVisible(213)')  # no interval without spotlight
    screenshot('hs-settings-spotlight-off')
    back_home()
    assert not true('Control.IsVisible(9300)')
    wait_for('Integer.IsGreater(Container(9202).NumItems,0)')
    builtin('SetFocus(9101)')
    action('down')
    wait_for('ControlGroup(9210).HasFocus()')
    assert not true('Control.IsVisible(9350)') or not true('Control.IsVisible(93601)')  # no hero at all
    screenshot('hs-home-spotlight-off')
    action('up')
    wait_for('Control.HasFocus(9101)')  # Up from the first row to the menu
    builtin('SetFocus(9102)')
    wait_for('Control.IsVisible(9300)')  # movies keeps its spotlight
    builtin('SetFocus(9101)')


def test_page_with_empty_slots(settings):
    for n in (1, 2, 4):
        pick(220 + n, 'none')
    assert [skin('nc.home.slot{}'.format(n)) for n in range(1, 5)] == ['none', 'none', 'newepisodes', 'none']
    back_home()
    wait_for('Integer.IsGreater(Container(9203).NumItems,0)')
    assert not true('Control.IsVisible(9201)') and not true('Control.IsVisible(9202)')
    builtin('SetFocus(9010)')
    action('down')
    wait_for('Control.HasFocus(9203)')  # past the empty slots
    action('up')
    wait_for('Control.HasFocus(9010)')
    screenshot('hs-home-empty-slots')


def test_menu_entries_hide(settings):
    builtin('SetFocus(9005)')
    wait_for('Control.HasFocus(9005)')
    action('right')
    # Kodi gives the rows back the focus they had when the page closed last (its saved control
    # states), whichever test that was: home first, then the other pages
    wait_for('ControlGroup(500).HasFocus()')
    builtin('SetFocus(510)')
    wait_for('Control.HasFocus(510)')
    action('down')
    wait_for('Control.HasFocus(511)')
    screenshot('hs-settings-menu')
    action('select')
    wait_for('Skin.HasSetting(nc.menu.hide.movies)')
    try:
        back_home()
        assert not true('Control.IsVisible(9102)') and true('Control.IsVisible(9103)')
        screenshot('hs-home-menu')
    finally:
        builtin('Skin.Reset(nc.menu.hide.movies)')


def test_categories_walk_like_kodis_settings(settings):
    """Up/down on the categories shows their rows, right enters them, left comes back. Main menu
    comes first, the colour scheme at the end of its rows; left on the categories goes back to the console."""
    # the row that clears the remembered search terms shows while there are some: Home's onload
    # script puts them up from the file seconds later under load, a search of another test leaves
    # some. Without them the remember switch (514) is the menu's last row
    builtin('NotifyAll(nightcity,search_clear)')
    wait_for('String.IsEmpty(Window(Home).Property(nc.search.recent.1))')
    builtin('SetFocus(9005)')
    wait_for('Control.HasFocus(9005) + Control.IsVisible(500) + Control.IsVisible(602) + !Control.IsVisible(515)')
    assert not true('Control.IsVisible(200)')
    builtin('SetFocus(514)')
    wait_for('Control.HasFocus(514)')
    action('down')
    wait_for('Control.HasFocus(602)')
    screenshot('hs-settings-menu')
    action('up')
    wait_for('Control.HasFocus(514)')
    action('left')
    wait_for('Control.HasFocus(9005)')
    action('down')
    wait_for('Control.HasFocus(9002) + Control.IsVisible(200)')
    action('right')
    wait_for('ControlGroup(200).HasFocus()')  # on the row it had last, as in test_menu_entries_hide
    action('left')
    wait_for('Control.HasFocus(9002)')
    action('down', 'down')
    wait_for('Control.HasFocus(9004) + Control.IsVisible(400)')
    screenshot('hs-settings-shows')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    builtin('SetProperty(nc.settings.group,2,home)')
    builtin('ActivateWindow(settings)')
    builtin('SetFocus(9222)')
    wait_for('Control.HasFocus(9222)')
    action('select')
    wait_for('Window.IsActive(skinsettings) + Control.HasFocus(9005) + Control.IsVisible(500)')
    action('left')
    wait_for('Window.IsActive(settings) + Control.HasFocus(9222)')


@pytest.mark.e2e
def test_search_terms_switch_off_and_clear(settings):
    recent = '!String.IsEmpty(Window(Home).Property(nc.search.recent.1))'
    builtin('NotifyAll(nightcity,search:Matrix)')
    wait_for(recent)
    open_category(9005, 'menu')
    builtin('SetFocus(515)')
    wait_for('Control.HasFocus(515)')
    screenshot('search_terms_settings')
    action('select')
    wait_for('!' + recent)
    assert not cond('Control.IsVisible(515)')['Control.IsVisible(515)']
    builtin('SetFocus(514)')
    wait_for('Control.HasFocus(514)')
    builtin('NotifyAll(nightcity,search:Matrix)')
    wait_for(recent)
    action('select')
    wait_for('Skin.HasSetting(nc.search.forget) + !' + recent)
    builtin('NotifyAll(nightcity,search:Alien)')
    wait_for('String.IsEqual(Window(Home).Property(nc.search),Alien)')
    assert not cond(recent)[recent]


def test_the_last_page_shown_cannot_be_hidden(settings):
    # music videos too: a Kodi with music videos shows their page
    hidden = ['nc.menu.hide.{}'.format(p) for p in ('home', 'shows', 'music', 'musicvideos', 'search')]
    builtin('SetFocus(9005)')  # the main menu category shows its switches
    wait_for('Control.HasFocus(9005) + Control.IsVisible(511)')
    builtins(*('Skin.SetBool({})'.format(h) for h in hidden))
    try:
        # the last page's switch shows checked and stays so on OK
        builtin('SetFocus(511)')
        wait_for('Control.HasFocus(511) + Control.IsEnabled(511)')
        action('select', delay=0.5)
        assert not true('Skin.HasSetting(nc.menu.hide.movies)')
        builtin('Skin.Reset(nc.menu.hide.home)')
        action('select')
        wait_for('Skin.HasSetting(nc.menu.hide.movies)')
        builtin('Skin.Reset(nc.menu.hide.movies)')
    finally:
        builtins(*('Skin.Reset({})'.format(h) for h in hidden + ['nc.menu.hide.movies']))


def test_old_unwatched_slot_becomes_new_episodes_unwatched_only(home):
    """Up to 0.4.90 there was a section Unwatched: startup turns it once into new episodes (its
    option shows) or new movies, unwatched only (scripts/nightcity.py drop_unwatched)."""
    reset()
    builtins('Skin.SetString(nc.home.slot3,toprated)', 'Skin.SetString(nc.home.slot5,unwatched)',
             'Skin.SetString(nc.home.slot5.opt,shows)', 'Skin.Reset(nc.migrated.unwatched)')
    try:
        assert not true('Control.IsVisible(9205)')  # not in the catalogue: an empty slot
        builtin('RunScript(special://skin/scripts/nightcity.py,startup)')
        wait_for('Skin.HasSetting(nc.migrated.unwatched)', timeout=15)
        assert skin('nc.home.slot5') == 'newepisodes' and skin('nc.home.slot5.opt') == 'unwatched'
        assert skin('nc.home.slot3') == 'toprated'
        builtin('ActivateWindow(Settings)')  # Home builds its rows anew when it opens again
        wait_for('Window.IsActive(settings)')
        action('back')
        wait_for('Window.IsActive(home)')
        wait_for('Integer.IsGreater(Container(9205).NumItems,0)', timeout=15)
        screenshot('hs-home-unwatched-migrated')
    finally:
        reset()
        builtin('Skin.SetBool(nc.migrated.unwatched)')
