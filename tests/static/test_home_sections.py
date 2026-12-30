"""Configurable home pages: 8 slots per page (Home, Movies, Shows) filled from a fixed catalogue
(scripts/nightcity.py CATALOGUE), the spotlight per page, the main menu entries, and the skin
settings (SkinSettings.xml, categories Home, Movies, Shows and Menu) that edit them. Home builds
only the chosen rows through conditional includes, so these tests build the window for given
skin settings."""
import importlib.util
import itertools
import random
import re
import sys

import pytest

from conftest import ROOT, layout_files, parse
from navigation import dead_ends, evaluate, load, unreachable

_spec = importlib.util.spec_from_file_location('nightcity', ROOT / 'scripts' / 'nightcity.py')
nightcity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nightcity)

PAGES = {'home': '92', 'movies': '94', 'shows': '95', 'music': '98', 'musicvideos': '99'}  # page -> id base of its rows
PL = 'special://skin/playlists/{}.xsp'
HERO_UP = {'home': '9050', 'movies': '9050', 'shows': '9550'}
SPOTLIGHT = {'home': 'SpotlightSource', 'movies': 'nc.movies.spotlight', 'shows': 'nc.shows.spotlight'}
SETTINGS_BASE = {'home': 200, 'movies': 300, 'shows': 400, 'music': 1000, 'musicvideos': 1300}


def controls(window):
    return {c.get('id'): c for c in window.iter('control') if c.get('id')}


def rows(page, skin=None):
    """[(list id, [content paths])] of the rows the page's grouplist holds, empty slots as
    (group id, None)."""
    base = PAGES[page]
    grouplist = controls(load('Home.xml', skin))[base + '10']
    found = []
    for group in grouplist.findall('control'):
        lst = next((c for c in group.iter('control') if c.get('type') == 'list'), None)
        if lst is None:
            assert group.findtext('visible') == 'false', group.get('id')
            found.append((group.get('id'), None))
        else:
            found.append((lst.get('id'), [c.text for c in lst.findall('content') if c.text]))
    return found


def slot_skin(page, n, key, opt=''):
    return {'nc.{}.slot{}'.format(page, n): key, 'nc.{}.slot{}.opt'.format(page, n): opt}


# --- Home: rows per slot ---------------------------------------------------------------------

def test_defaults_are_todays_rows():
    """Without any setting: home and shows lead with On Deck (continue watching and next up in
    one row), movies as before."""
    genre = 'videodb://movies/genres/$INFO[Window(Home).Property(nc.genre.id)]/'
    assert rows('home') == [
        ('9201', [PL.format('WidgetInProgressMovies'), PL.format('WidgetInProgressEpisodes'), '$VAR[ComboNextUp]']),
        ('9202', [PL.format('WidgetNewMovies')]), ('9203', [PL.format('WidgetNewShows')]),
        ('9214', None), ('9215', None), ('9216', None), ('9217', None), ('9218', None), ('9219', None),
        ('92110', None), ('92111', None), ('92112', None)]
    assert rows('movies')[:3] == [
        ('9401', [PL.format('WidgetNewMovies')]), ('9402', [PL.format('WidgetInProgressMovies')]),
        ('9403', [genre])]
    assert rows('shows')[:2] == [
        ('9501', [PL.format('WidgetInProgressEpisodes'), '$VAR[ComboNextUp]']), ('9502', [PL.format('WidgetNewShows')])]
    assert [r[1] for r in rows('movies')[3:] + rows('shows')[2:]] == [None] * 19


def variants():
    for page, sections in nightcity.CATALOGUE.items():
        for key, opts in sections:
            for opt in [o for o, _ in opts] or ['']:
                yield page, key, opt


@pytest.mark.parametrize('page,key,opt', list(variants()))
def test_every_section_builds_in_any_slot(page, key, opt):
    base = PAGES[page]
    stored = '' if opt == next(iter([o for o, _ in dict(nightcity.CATALOGUE[page])[key]]), '') else opt
    skin = {'nc.{}.slot{}'.format(page, n): 'none' for n in range(1, 9)}
    skin.update(slot_skin(page, 6, key, stored))
    found = rows(page, skin)
    assert found[5][0] == base + '06' and found[5][1], (page, key, opt)
    window = load('Home.xml', skin)
    ids = [c.get('id') for c in window.iter('control') if c.get('id') not in (None, '', '0')]
    assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1]


EXPECTED_PATHS = {
    ('home', 'continue', 'movies'): [PL.format('WidgetInProgressMovies')],
    ('home', 'continue', 'shows'): [PL.format('WidgetInProgressEpisodes')],
    ('home', 'newmovies', 'unwatched'): [PL.format('WidgetNewMoviesUnwatched')],
    ('home', 'newepisodes', 'unwatched'): [PL.format('WidgetNewShowsUnwatched')],
    ('home', 'genres', 'shows'): ['videodb://tvshows/genres/$INFO[Window(Home).Property(nc.tvgenre.id)]/'],
    ('home', 'random', 'all'): [PL.format('WidgetRandomMovies')],
    ('home', 'random', 'unwatched'): [PL.format('WidgetRandomMoviesUnwatched')],
    ('home', 'toprated', 'movies'): [PL.format('WidgetTopRatedMovies')],
    ('home', 'toprated', 'shows'): [PL.format('WidgetTopRatedShows')],
    ('home', 'favourites', ''): ['favourites://'],
    ('home', 'trending', 'movies'): ['$VAR[TmdbTrendingHomeMovies]'],
    ('home', 'trending', 'shows'): ['$VAR[TmdbTrendingHomeShows]'],
    ('home', 'recent', 'both'): [PL.format('WidgetRecentMovies'), PL.format('WidgetRecentEpisodes')],
    ('movies', 'sets', ''): ['videodb://movies/sets/'],
    ('movies', 'trending', ''): ['$VAR[TmdbTrendingMoviesMovies]'],
    ('shows', 'genres', ''): ['videodb://tvshows/genres/$INFO[Window(Home).Property(nc.tvgenre.id)]/'],
    ('shows', 'trending', ''): ['$VAR[TmdbTrendingShowsShows]'],
    # continue watching, then next up (without the shows a started episode stands for already)
    ('home', 'combo', 'both'): [PL.format('WidgetInProgressMovies'), PL.format('WidgetInProgressEpisodes'),
                                '$VAR[ComboNextUp]'],
    ('home', 'combo', 'shows'): [PL.format('WidgetInProgressEpisodes'), '$VAR[ComboNextUp]'],
    ('shows', 'combo', ''): [PL.format('WidgetInProgressEpisodes'), '$VAR[ComboNextUp]'],
}


@pytest.mark.parametrize('variant', list(EXPECTED_PATHS))
def test_section_contents(variant):
    page, key, opt = variant
    first = next(iter([o for o, _ in dict(nightcity.CATALOGUE[page])[key]]), '')
    found = rows(page, slot_skin(page, 2, key, '' if opt == first else opt))
    assert found[1][1] == EXPECTED_PATHS[variant]


def test_empty_slots_and_stray_values():
    skin = dict(slot_skin('home', 1, 'none'), **slot_skin('home', 3, 'bogus'))
    found = rows('home', skin)
    assert found[0] == ('9211', None) and found[2] == ('9213', None)
    assert found[1][0] == '9202' and found[3] == ('9214', None)  # slot 4 has no default row
    skin = {'nc.home.slot{}'.format(n): 'none' for n in range(1, 13)}
    assert rows('home', skin) == [('921{}'.format(n), None) for n in range(1, 13)]


def test_the_dropped_unwatched_section_is_an_empty_slot():
    """Unwatched was new movies and new episodes, unwatched only, under another name: a slot that
    still holds it is a hidden placeholder, its playlists are gone."""
    for page in PAGES:
        assert rows(page, slot_skin(page, 2, 'unwatched'))[1] == (PAGES[page] + '12', None)
    assert not list((ROOT / 'playlists').glob('WidgetUnwatched*'))


def test_option_values_without_meaning_fall_back_to_the_first():
    assert rows('home', slot_skin('home', 1, 'continue', 'bogus'))[0][1] == rows('home', slot_skin('home', 1, 'continue'))[0][1]


def test_rows_wire_up_and_down_through_empty_slots():
    """A row moves up and down to the neighbouring slot's group; empty slots are hidden groups,
    which pass the move on, the first slot moves up to the hero."""
    window = load('Home.xml', dict(slot_skin('home', 2, 'none'), **slot_skin('home', 4, 'nextup')))
    c = controls(window)
    assert c['9201'].findtext('onup') == '9050' and c['9201'].findtext('ondown') == '9212'
    assert c['9212'].findtext('visible') == 'false'
    assert c['9203'].findtext('onup') == '9212' and c['9204'].findtext('ondown') == '9215'
    assert c['9208'] if '9208' in c else True


def test_genre_row_skips_its_tabs_from_above():
    """DESIGN.md: a selector is skipped from above. The group of a genre row takes the focus
    on its list; up from the list reaches the genre tabs."""
    for page, base, prop, n in (('movies', '94', 'nc.genre', 3), ('home', '92', 'nc.tvgenre', 4)):
        skin = {} if page == 'movies' else slot_skin('home', 4, 'genres', 'shows')
        c = controls(load('Home.xml', skin))
        group = c['{}1{}'.format(base, n)]
        assert group.findtext('defaultcontrol') == '{}0{}'.format(base, n)
        assert c['{}0{}'.format(base, n)].findtext('onup') == base + '30'
        assert group.find('defaultcontrol').get('always') == 'true'
        tabs = c[base + '30']
        assert tabs.findtext('ondown') == '{}0{}'.format(base, n) and tabs.findtext('onup') == '{}1{}'.format(base, n - 1)
        labels = ''.join(t.findtext('label') or '' for t in tabs.iter('control'))
        assert prop + '.1.label' in labels


def test_loaders_for_rows_that_refill():
    """Rows that can empty and fill again (started, next up, recently watched) and the TMDb rows
    take their visibility from an off-screen loader with the same content."""
    for page, key, opt, n in (('home', 'continue', '', 1), ('home', 'nextup', '', 4),
                              ('movies', 'continue', '', 2), ('shows', 'nextup', '', 1),
                              ('home', 'recent', '', 3), ('home', 'trending', 'shows', 5),
                              ('home', 'combo', '', 3), ('shows', 'combo', '', 2)):
        skin = slot_skin(page, n, key, opt)
        c = controls(load('Home.xml', skin))
        base = PAGES[page]
        loader, lst = c['{}2{}'.format(base, n)], c['{}0{}'.format(base, n)]
        assert [x.text for x in loader.findall('content') if x.text] == \
               [x.text for x in lst.findall('content') if x.text]
        assert 'Container({}2{}).NumItems'.format(base, n) in lst.findtext('visible')


def test_combo_next_up_falls_back_to_the_playlist():
    """The service sets the path of next up without the started shows (nightcity.combo); until it
    did, next up as its own row."""
    variables = {v.get('name'): v for v in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('variable')}
    values = variables['ComboNextUp'].findall('value')
    assert [(v.get('condition'), v.text) for v in values] == [
        ('!String.IsEmpty(Window(Home).Property({}))'.format(nightcity.COMBO_NEXTUP),
         '$INFO[Window(Home).Property({})]'.format(nightcity.COMBO_NEXTUP)),
        (None, PL.format('WidgetContinueShows'))]


@pytest.mark.parametrize('page,opt,n,started', [('home', '', 3, ['WidgetInProgressMovies', 'WidgetInProgressEpisodes']),
                                                ('home', 'shows', 6, ['WidgetInProgressEpisodes']),
                                                ('shows', '', 2, ['WidgetInProgressEpisodes'])])
def test_combo_row_marks_where_next_up_starts(page, opt, n, started):
    """The first next-up card draws the split (LookRowSplit): its position is the number of
    started titles plus one, which an off-screen loader of the started ones and one static item
    counts (Kodi compares two numbers, it does not add)."""
    import xml.etree.ElementTree as ET
    base = PAGES[page]
    c = controls(load('Home.xml', slot_skin(page, n, 'combo', opt)))
    split = c['{}7{}'.format(base, n)]
    contents = split.findall('content')
    assert [x.text for x in contents if x.text and x.text.strip()] == [PL.format(s) for s in started]
    assert len(contents[-1].findall('item')) == 1
    lst = c['{}0{}'.format(base, n)]
    first = 'Integer.IsEqual(ListItem.CurrentItem,Container({}7{}).NumItems)'.format(base, n)
    some = 'Integer.IsGreater(Container({}7{}).NumItems,1)'.format(base, n)
    for layout in ('itemlayout', 'focusedlayout'):
        text = ET.tostring(lst.find(layout), encoding='unicode')
        assert first in text and some in text, layout
    # no other row has one
    others = controls(load('Home.xml', slot_skin(page, n, 'nextup')))
    assert 'ListItem.CurrentItem' not in ET.tostring(others['{}0{}'.format(base, n)], encoding='unicode')
    assert '{}7{}'.format(base, n) not in others


def test_tmdb_rows_wait_for_the_page_timer():
    """A TMDb row runs a plugin: it loads only on its page, 2 s after the page came up, so it
    never starts next to Home's own script or another page's TMDb row."""
    variables = {v.get('name'): v for v in parse(ROOT / '1080i' / 'Includes_Sections.xml').iter('variable')}
    timers = {t.findtext('name'): t for t in parse(ROOT / '1080i' / 'Timers.xml').iter('timer')}
    for page in SPOTLIGHT:  # the pages with TMDb rows
        timer = timers['nc_{}_page'.format(page)]
        assert 'nc.page' in timer.findtext('start') and timer.find('start').get('reset') == 'true'
        for kind, tmdb in (('Movies', 'movie'), ('Shows', 'tv')):
            var = variables.get('TmdbTrending{}{}'.format(page.capitalize(), kind))
            if var is None:
                continue
            value = var.find('value')
            assert 'Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_{}_page),2)'.format(page) in value.get('condition')
            assert value.text == 'plugin://plugin.video.themoviedb.helper/?info=trending_week&tmdb_type=' + tmdb


def test_generated_includes_are_current():
    spec = importlib.util.spec_from_file_location('make_sections', ROOT / 'tools' / 'make_sections.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (ROOT / '1080i' / 'Includes_Sections.xml').read_text(encoding='utf-8') == module.render()
    assert (ROOT / '1080i' / 'Timers.xml').read_text(encoding='utf-8') == module.render_timers()


# --- spotlight per page ----------------------------------------------------------------------

def test_spotlight_off_removes_the_hero_and_lifts_the_rows():
    """Off is gone: no hero, no buttons, no title from the rows; the rows start at the top, Up
    from the first goes to the menu."""
    on = controls(load('Home.xml'))
    assert on['9210'].findtext('top') == 'LookPageRowsTop' and on['9210'].findtext('onup') == '9050'
    assert '<constant name="LookPageRowsTop">629</constant>' in (ROOT / '1080i' / 'Includes_Look.xml').read_text(encoding='utf-8')
    off = controls(load('Home.xml', {'SpotlightSource': 'off', 'nc.movies.spotlight': 'off', 'nc.shows.spotlight': 'off'}))
    for gone in ('9000', '9001', '9003', '9050', '9550', '9300', '9301'):
        assert gone not in off
    assert not [i for i in off if i[:3] in ('936', '937', '938')]  # nothing of the still hero
    for page in SPOTLIGHT:  # Music and Music videos keep their hero
        rows_ = off[PAGES[page] + '10']
        assert int(rows_.findtext('top')) < 200 and int(rows_.findtext('height')) >= 2 * 468
        assert rows_.findtext('onup') == '9100'
        assert off[PAGES[page] + '01'].findtext('onup') == '9100'
    window = load('Home.xml', {'SpotlightSource': 'off'})
    assert window.findtext('defaultcontrol') == '9101'
    assert '9003' in controls(window) and '9000' not in controls(window)  # movies has its own
    assert load('Home.xml').findtext('defaultcontrol') == '9010'
    assert load('Home.xml', {'SpotlightInterval': 'off'}).findtext('defaultcontrol') == '9010'


EMPTY = {'Library.HasContent(movies)': False, 'Library.HasContent(tvshows)': False}


def test_an_empty_library_is_a_spotlight_off():
    """A spotlight with nothing to show is off: no empty poster plate, no buttons that take no
    focus (the menu's Down stayed on the menu), the rows at the top. Movies for home and movies,
    shows for shows."""
    for skin, gone, kept in (
            (EMPTY, ('9000', '9001', '9003', '9050', '9550', '9300', '9301'), ()),
            ({'Library.HasContent(movies)': False}, ('9000', '9003', '9050', '9300'), ('9001', '9550', '9301')),
            ({'Library.HasContent(tvshows)': False}, ('9001', '9550', '9301'), ('9000', '9003', '9050', '9300'))):
        window = load('Home.xml', skin)
        found = controls(window)
        assert [g for g in gone if g in found] == [] and [k for k in kept if k not in found] == []
        for page in SPOTLIGHT:  # Music and Music videos keep their hero
            empty = not skin.get('Library.HasContent(tvshows)' if page == 'shows' else 'Library.HasContent(movies)', True)
            rows_ = found[PAGES[page] + '10']
            assert (rows_.findtext('onup') == '9100') == empty
            assert (rows_.findtext('top') != 'LookPageRowsTop') == empty
        assert window.findtext('defaultcontrol') == ('9101' if '9050' in gone else '9010')
        downs = [(d.get('condition') or '', d.text) for d in found['9100'].findall('ondown')]
        for page, rows_ in (('home', '9210'), ('movies', '9410'), ('shows', '9510')):
            state = {'Window(Home).Property(nc.page)': page if page != 'home' else ''}
            state.update(skin)
            target = next(t for c, t in downs if not c or evaluate(c, state))
            empty = not skin.get('Library.HasContent(tvshows)' if page == 'shows' else 'Library.HasContent(movies)', True)
            assert (target == rows_) == empty, (skin, page, target)


def test_buttons_without_a_title_lead_on():
    """A spotlight's buttons are lists of its title: without one they take no focus, and Kodi
    follows the group's own way (CGUIWindow::OnMove), Up to the menu, Down into the rows."""
    found = controls(load('Home.xml'))
    for group, downs in (('9050', {'9410', '9210'}), ('9550', {'9510'})):
        assert found[group].findtext('onup') == '9100'
        assert {d.text for d in found[group].findall('ondown')} == downs


def test_home_notes_what_it_was_built_with():
    """For the service, which opens Home again once the library gets or loses its titles
    (scripts/nightcity.py home_library)."""
    window = load('Home.xml')
    onloads = [(o.get('condition'), o.text) for o in window.findall('onload')]
    for kind in ('movies', 'tvshows', 'music', 'musicvideos'):
        assert ('Library.HasContent({})'.format(kind), 'SetProperty(nc.built.{},1,home)'.format(kind)) in onloads
        assert ('!Library.HasContent({})'.format(kind), 'ClearProperty(nc.built.{},home)'.format(kind)) in onloads


def test_music_lists_are_built_only_with_music():
    """Kodi refills a list after a library scan only for the kinds it already holds, and opening
    Home again builds it anew only when one of its include conditions changed. So the lists of the
    Music page come with the library's first albums: Home opened again (nightcity.py home_library)
    builds them anew, not left empty as they loaded."""
    root = parse(ROOT / '1080i' / 'Home.xml')
    includes = {(i.get('content') or i.text, i.get('condition')) for i in root.iter('include')}
    for name in ('MusicSlotLoaders', 'MusicSlots'):
        assert (name, 'Library.HasContent(music)') in includes
    spotlight = next(i for i in root.iter('include')
                     if any(p.get('name') == 'id' and p.get('value') == '9002' for p in i.findall('param')))
    assert spotlight.get('condition') == 'Library.HasContent(music)'


def test_music_video_lists_are_built_only_with_music_videos():
    """The same for the Music videos page: its spotlight (9005), the loaders and the rows come with
    the library's first music videos, Home opened again (nightcity.py home_library) builds them."""
    root = parse(ROOT / '1080i' / 'Home.xml')
    includes = {(i.get('content') or i.text, i.get('condition')) for i in root.iter('include')}
    for name in ('MusicvideosSlotLoaders', 'MusicvideosSlots'):
        assert (name, 'Library.HasContent(musicvideos)') in includes
    spotlight = next(i for i in root.iter('include')
                     if any(p.get('name') == 'id' and p.get('value') == '9005' for p in i.findall('param')))
    assert spotlight.get('condition') == 'Library.HasContent(musicvideos)'


def test_an_empty_page_says_so():
    """Neither hero nor rows on home, movies or shows: a line in the middle says so, and the
    footer names no Down from the menu."""
    window = (ROOT / '1080i' / 'Home.xml').read_text(encoding='utf-8')
    label = controls(load('Home.xml', EMPTY))['9198']
    assert label.findtext('label') == '$LOCALIZE[31798]' and label.findtext('visible') == '$EXP[PageEmpty]'
    empty = parse(ROOT / '1080i' / 'Includes_Home.xml').find("expression[@name='PageEmpty']").text
    for page, counter in (('home', '9290'), ('movies', '9490'), ('shows', '9590')):
        assert 'Integer.IsEqual(Container({}).NumItems,0)'.format(counter) in empty
    assert empty.count('!Library.HasContent(movies)') == 2 and empty.count('!Library.HasContent(tvshows)') == 1
    assert '!$EXP[PageEmpty]' in window


def test_menu_moves_down_past_a_missing_hero():
    """Down from the menu: into the rows of a page without spotlight, else onto the hero's
    buttons, also on a still one."""
    menu = controls(load('Home.xml'))['9100']
    downs = [(d.get('condition') or '', d.text) for d in menu.findall('ondown')]
    for page, rows_ in (('movies', '9410'), ('shows', '9510')):
        cond = next(c for c, t in downs if t == rows_)
        assert 'nc.page),{}'.format(page) in cond and SPOTLIGHT[page] in cond
    cond = next(c for c, t in downs if t == '9210')
    assert 'SpotlightSource),off' in cond
    assert downs.index(next(d for d in downs if d[1] == '9510')) < downs.index(next(d for d in downs if d[1] == '9550'))
    assert downs[-1] == ('', '9050')
    assert [d for d in downs if 'Peek' in d[0] or 'SetFocus' in d[1]] == []


def autoscroll_times(list_id, skin):
    lst = controls(load('Home.xml', skin))[list_id]
    return [a.get('time') for a in lst.findall('autoscroll')]


def test_spotlight_intervals_per_page():
    """Each page has its own spotlight and interval: home 9000, movies 9003, shows 9001. An empty
    interval of movies or shows follows home (as before they had one); one set stays its own."""
    assert autoscroll_times('9000', {}) == ['15000']
    assert autoscroll_times('9003', {}) == ['15000'] and autoscroll_times('9001', {}) == ['15000']
    assert autoscroll_times('9000', {'SpotlightInterval': '30'}) == ['30000']
    for list_id, name in (('9003', 'nc.movies.interval'), ('9001', 'nc.shows.interval')):
        assert autoscroll_times(list_id, {'SpotlightInterval': '30'}) == ['30000']
        assert autoscroll_times(list_id, {'SpotlightInterval': '30', name: '10'}) == ['10000']
        assert autoscroll_times(list_id, {'SpotlightInterval': '60', name: '15'}) == ['15000']
    # one page's change leaves the others alone
    assert autoscroll_times('9000', {'SpotlightInterval': '10', 'nc.movies.interval': '60'}) == ['10000']
    assert autoscroll_times('9003', {'SpotlightInterval': '10', 'nc.movies.interval': '60'}) == ['60000']
    assert autoscroll_times('9001', {'SpotlightInterval': '10', 'nc.movies.interval': '60'}) == ['10000']


def test_a_still_spotlight_loads_no_list():
    """Interval "still": the hero shows a title from the rows (tests/static/test_peek_hero.py),
    the page's spotlight list is not built, its plugin or playlist never loads."""
    for skin, gone, kept in (({'SpotlightInterval': 'off'}, ('9000', '9003', '9001'), ()),
                             ({'SpotlightInterval': 'off', 'nc.movies.interval': '30'}, ('9000', '9001'), ('9003',)),
                             ({'nc.movies.interval': 'off'}, ('9003',), ('9000', '9001')),
                             ({'nc.shows.interval': 'off'}, ('9001',), ('9000', '9003'))):
        c = controls(load('Home.xml', skin))
        assert not [g for g in gone if g in c], skin
        assert [k for k in kept if k in c] == list(kept), skin
    assert autoscroll_times('9003', {'SpotlightInterval': 'off', 'nc.movies.interval': '30'}) == ['30000']


def test_each_movie_spotlight_is_built_with_its_page():
    """Home and movies no longer share list 9000: each is built only while its page has a
    spotlight, with its own source."""
    both = controls(load('Home.xml'))
    assert both['9000'].findtext('content') == '$VAR[SpotlightPath]'
    assert both['9003'].findtext('content') == '$VAR[SpotlightMoviesPath]'
    no_home = controls(load('Home.xml', {'SpotlightSource': 'off'}))
    assert '9000' not in no_home and '9003' in no_home
    no_movies = controls(load('Home.xml', {'nc.movies.spotlight': 'off'}))
    assert '9000' in no_movies and '9003' not in no_movies


def test_spotlight_sources():
    variables = {v.get('name'): v for f in layout_files() for v in parse(f).iter('variable')}
    home = [(v.get('condition') or '', v.text) for v in variables['SpotlightPath'].findall('value')]
    assert home == [('String.IsEqual(Skin.String(SpotlightSource),unwatched)', PL.format('SpotlightUnwatched')),
                    ('', PL.format('SpotlightAll'))]
    movies = [(v.get('condition') or '', v.text) for v in variables['SpotlightMoviesPath'].findall('value')]
    assert any('nc.movies.spotlight),unwatched' in c and t.endswith('SpotlightUnwatched.xsp') for c, t in movies)
    assert not [c for c, _ in movies if 'nc.page' in c]
    # an empty choice follows home, as it did with the shared spotlight
    pick = {'nc.movies.spotlight': '', 'SpotlightSource': 'unwatched'}
    assert next(t for c, t in movies if not c or evaluate(c, pick)) == PL.format('SpotlightUnwatched')
    shows = [(v.get('condition') or '', v.text) for v in variables['SpotlightShowsPath'].findall('value')]
    assert shows[-1] == ('', PL.format('SpotlightShows'))
    assert any('nc.shows.spotlight),unwatched' in c and t == PL.format('SpotlightShowsUnwatched') for c, t in shows)


# --- main menu -------------------------------------------------------------------------------

def test_menu_entries_can_be_hidden():
    c = controls(load('Home.xml'))
    for tab, name in (('9102', 'movies'), ('9103', 'shows'), ('9104', 'search')):
        assert c[tab].findtext('visible') == '!Skin.HasSetting(nc.menu.hide.{})'.format(name)
    assert c['9101'].findtext('visible') == '$EXP[PageShownHome]'  # tests/static/test_home_page_optional.py
    home = parse(ROOT / '1080i' / 'Home.xml')
    loads = [(o.get('condition') or '', o.text) for o in home.findall('onload')]
    for name in ('movies', 'shows', 'search'):
        assert ('String.IsEqual(Window(Home).Property(nc.page),{0}) + Skin.HasSetting(nc.menu.hide.{0})'.format(name),
                'SetProperty(nc.page,home,home)') in loads


# --- navigation for any combination ----------------------------------------------------------

def combos():
    yield {}
    yield {'SpotlightSource': 'off', 'nc.movies.spotlight': 'off', 'nc.shows.spotlight': 'off'}
    yield {'SpotlightInterval': 'off', 'nc.movies.interval': 'off', 'nc.shows.interval': 'off'}
    yield {'nc.{}.slot{}'.format(p, n): 'none' for p in PAGES for n in range(1, 9)}
    rnd = random.Random(7)
    for _ in range(12):
        skin = {}
        for page in PAGES:
            keys = [k for k, _ in nightcity.CATALOGUE[page]]
            chosen = rnd.sample(keys + ['none'] * 4, 8)
            for n, key in enumerate(chosen, 1):
                skin['nc.{}.slot{}'.format(page, n)] = key
            if page in SPOTLIGHT:
                skin[SPOTLIGHT[page]] = rnd.choice(['', 'unwatched', 'off'])
        skin['nc.tv.spotlight'] = rnd.choice(['', 'all', 'group', 'off'])
        for name in ('SpotlightInterval', 'nc.movies.interval', 'nc.shows.interval', 'nc.tv.interval'):
            skin[name] = rnd.choice(['', '30', 'off'])
        yield skin


LOADERS = {'9000', '9001', '9002', '9003', '9721', '9722', '9723', '9724', '9725', '9005'} | \
          {'{}{}{}'.format(b, kind, n) for b in PAGES.values() for kind in (2, 7) for n in range(1, 13)} | \
          {'9290', '9490', '9590', '9890', '9990'} | \
          {'{}0{}9'.format(b, n) for b in PAGES.values() for n in range(1, 13)} | \
          {'970{}9'.format(n) for n in range(1, 6)} | {'8800', '8890'} | \
          {'88{}'.format(n) for n in (31, 32, 33, 34, 35, 219, 229, 239, 249)}  # row counters; a row's loading card (RowLoadingCard), reached while its list waits
# reached by Back in the quick menu only, a numeric target that passes the focus on
STAND_INS = {'9189'}


@pytest.mark.parametrize('skin', list(combos()))
def test_home_navigation_for_any_combination(skin):
    assert set(unreachable('Home.xml', skin)) - LOADERS - STAND_INS == set()
    assert dead_ends('Home.xml', skin) == []


# --- settings page ---------------------------------------------------------------------------

# category button -> (label, tab, first control on the right)
CATEGORIES = {'9005': (31264, 'menu', '500'), '9002': (10000, 'home', '200'), '9003': (342, 'movies', '300'),
              '9004': (20343, 'shows', '400'), '9009': (2, 'music', '1021'), '9010': (20389, 'musicvideos', '1321'),
              '9013': (19020, 'tv', '1411'),
              '9007': (31445, 'ratings', '800'), '9006': (14200, 'player', '700'),
              '9008': (31726, 'news', '900')}
CATEGORY = {'home': '9002', 'movies': '9003', 'shows': '9004', 'music': '9009', 'musicvideos': '9010'}


def page_window(skin=None):
    return load('SkinSettings.xml', skin)


def slot_button(page, n):
    return controls(page_window())[str(SETTINGS_BASE[page] + 20 + n)]


INFO = re.compile(r'\$INFO\[(Skin\.String|Window\.Property)\(([^)]+)\)\]')


def run(control, tag, state):
    """Run the actions of `tag` like Kodi: conditions first, then each builtin in order with its
    $INFO resolved when it runs. state: Skin.String names and 'Window.Property(x)' keys."""
    def value(m):
        key = m.group(2) if m.group(1) == 'Skin.String' else 'Window.Property({})'.format(m.group(2))
        return state.get(key, '')
    chosen = [a.text for a in control.findall(tag)
              if not a.get('condition') or evaluate(a.get('condition'), state)]
    target = None
    for action in chosen:
        if action.isdigit():
            target = target or action
            continue
        action = INFO.sub(value, action)
        # a quoted parameter keeps its commas; Kodi drops the quotes (CUtil::SplitParams)
        m = re.match(r'(Skin\.SetString|SetProperty|Skin\.Reset|ClearProperty)\(([^,)]+)(?:,("(?:[^"\\]|\\.)*"|[^,)]*))?', action)
        if not m:
            continue
        name, key, arg = m.groups()
        if arg and arg.startswith('"'):
            arg = re.sub(r'\\(["\\])', r'\1', arg[1:-1])
        if name == 'Skin.SetString':
            state[key] = arg or ''
        elif name == 'Skin.Reset':
            state[key] = ''
        elif name == 'SetProperty':
            state['Window.Property({})'.format(key)] = arg or ''
        else:
            state['Window.Property({})'.format(key)] = ''
    return target


def test_skin_settings_look_like_kodis_settings_pages():
    """As SettingsCategory.xml: categories on the left (x 120, w 400), the rows of the focused
    category on the right (x 560, w 1240), the description at the bottom right; no window 1111.
    Categories, rows and their grouplists are 10 px larger on each side for the glow of the
    focused row (test_glow.py): the visible columns are where they were."""
    assert not (ROOT / '1080i' / 'Custom_1111_HomePages.xml').exists()
    c = controls(page_window())
    cats = c['9000']
    assert cats.get('type') == 'grouplist'
    assert [cats.findtext(t) for t in ('left', 'top', 'width', 'height')] == ['110', '90', '420', '860']
    assert [b.get('id') for b in cats.findall('control')] == list(CATEGORIES)
    for cid, (label, tab, _) in CATEGORIES.items():
        button = c[cid]
        assert button.get('type') == 'togglebutton'
        assert button.findtext('label') == '$LOCALIZE[{}]'.format(label)
        assert button.findtext('onfocus') == 'SetProperty(nc.hp.tab,{})'.format(tab)
        assert button.findtext('usealttexture') == 'String.IsEqual(Window.Property(nc.hp.tab),{})'.format(tab)
    assert '9001' not in c
    for area, tab in (('200', 'home'), ('300', 'movies'), ('400', 'shows'), ('500', 'menu')):
        assert c[area].findtext('left') == '550' and c[area].findtext('width') == '1260', area
        assert c[area].findtext('visible') == 'String.IsEqual(Window.Property(nc.hp.tab),{})'.format(tab)
    desc = c['6']
    assert [desc.findtext(t) for t in ('left', 'top', 'width', 'height', 'font')] == ['560', '920', '1240', '120', 'font_tiny']
    for page in SETTINGS_BASE:
        assert slot_button(page, 1).findtext('width') == '1260'


def test_left_and_right_between_the_columns():
    """Left on the categories leaves the page; right enters the rows of the category, left in
    the rows comes back to it (except while a slot is grabbed)."""
    c = controls(page_window())
    assert c['9000'].findtext('onleft') == 'Action(Back)'
    for cid, (_, tab, area) in CATEGORIES.items():
        assert run(c['9000'], 'onright', {'Window.Property(nc.hp.tab)': tab}) == area
        assert run(c[area], 'onleft', {}) == cid
    for page, cat in CATEGORY.items():
        for cid in (SETTINGS_BASE[page] + 11, SETTINGS_BASE[page] + 12) if page in SPOTLIGHT else ():
            assert run(c[str(cid)], 'onleft', {}) == cat
        for n in (1, 5, 8):
            button = slot_button(page, n)
            assert run(button, 'onleft', {}) == cat
            grabbed = {'Window.Property(nc.hp.grab)': '{}.{}'.format(page, n)}
            assert run(button, 'onleft', grabbed) == str(SETTINGS_BASE[page] + 20 + n)


def test_opens_on_the_main_menu_category():
    """The console has one entry for the skin; a second one for the home pages only opened the
    same page on another category."""
    assert '9224' not in controls(load('Settings.xml'))
    root = parse(ROOT / '1080i' / 'SkinSettings.xml')
    assert root.findtext('defaultcontrol') == '9000'
    onloads = [(o.get('condition'), o.text) for o in root.findall('onload')]
    assert (None, 'SetProperty(nc.hp.tab,menu)') in onloads
    # the categories keep their last focus otherwise, under the rows of the main menu
    assert (None, 'SetFocus(9005)') in onloads
    assert not [o for o in onloads if 'nc.ss.open' in o[1] or 'nc.ss.open' in (o[0] or '')]
    texts = ''.join(o.text or '' for o in root.iter('onclick'))
    assert 'ActivateWindow(1111)' not in texts


def test_main_menu_category_holds_the_look_under_appearance():
    """The look gets no category of its own: the colour scheme sits at the end of the main menu
    category, under a separator and an Appearance heading. The focus glow has no setting any
    more, it is always on."""
    area = controls(page_window())['500']
    labels = [k.findtext('label') for k in area.iter('control') if k.get('type') == 'label']
    assert '$LOCALIZE[480]' in labels
    ids = [k.get('id') for k in area.iter('control') if k.get('id')]
    assert ids[-4:] == ['602', '606', '607', '605']
    assert '601' not in controls(page_window())


def test_glow_has_no_setting():
    for path in list((ROOT / '1080i').glob('*.xml')) + [ROOT / 'scripts' / 'nightcity.py']:
        assert 'GlowOff' not in path.read_text(encoding='utf-8'), path.name
    for po in ROOT.glob('language/*/strings.po'):
        text = po.read_text(encoding='utf-8')
        assert 'msgctxt "#31007"' not in text and 'msgctxt "#31269"' not in text, po.parent.name
        assert 'focus glow' not in text, po.parent.name


def test_main_menu_category_picks_the_colour_scheme():
    """Kodi keeps the colour scheme under Interface: the last row picks it (script colours) and
    shows the current one."""
    c = controls(page_window())
    row = c['602']
    assert row.findtext('onclick') == 'NotifyAll(nightcity,colours)'
    assert row.findtext('label2') == '$VAR[ColourSchemeLabel]'
    assert [o.text for o in row.findall('onup')] == ['515', '514']
    assert [row.findtext(d) for d in ('ondown', 'onleft')] == ['606', '9005']
    assert len(row.findall('ondown')) == 1


def test_main_menu_category_picks_the_form_of_the_han_characters():
    """The last row, always there (but in Confuse): the fonts for all languages are the skin's fonts
    and have no switch, only the form of the Han characters is a choice (script han_form)."""
    c = controls(page_window())
    row = c['605']
    assert '604' not in c
    assert row.get('type') == 'button'
    assert row.findtext('label') == '$LOCALIZE[31810]'
    assert row.findtext('label2') == '$VAR[HanFormLabel]'
    assert row.findtext('onclick') == 'NotifyAll(nightcity,han_form)'
    assert row.findtext('visible') == '$EXP[LookAllScripts]'
    assert [row.findtext(d) for d in ('onup', 'ondown', 'onleft')] == ['607', '510', '9005']  # wraps to the first row
    assert len(row.findall('ondown')) == 1


def test_appearance_group_ends_with_its_last_row():
    """The rows are 52 apart, the group as high as they need: no gap under them at the end of the page."""
    rows = [controls(page_window())[i] for i in ('602', '606', '607', '605')]
    constants = {k.get('name'): k.text for k in parse(ROOT / '1080i' / 'Includes_Look.xml').iter('constant')}
    tops = [int(constants.get(r.findtext('top'), r.findtext('top'))) for r in rows]
    assert tops == [53, 105, 157, 209]
    height = next(i for i in parse(ROOT / '1080i' / 'Includes_Look.xml').iter('include')
                  if i.get('name') == 'LookAppearanceRows').findtext('height')
    assert int(height) == tops[-1] + 72


def test_han_form_label_names_the_form_of_the_fontset():
    variable = next(v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable')
                    if v.get('name') == 'HanFormLabel')
    assert [(v.get('condition'), v.text) for v in variable.findall('value')] == [
        ('String.IsEqual(Skin.Font,Nightcity all languages {})'.format(r), '$LOCALIZE[{}]'.format(n))
        for r, n in (('SC', 31781), ('TC', 31782))] + [
        ('String.IsEqual(Skin.Font,Arial)', 'Arial'),  # Kodi's own font, set under Interface: no form of ours
        (None, '$LOCALIZE[31780]')]


def test_tint_sits_under_the_colour_scheme():
    row = controls(page_window())['606']
    assert [row.findtext(d) for d in ('onup', 'ondown', 'onleft')] == ['602', '607', '9005']


def test_han_form_row_has_help():
    """The help line under the settings: every form shows every language, and the Chinese ones need
    an add-on of their own."""
    help_values = {v.get('condition'): v.text for v in parse(ROOT / '1080i' / 'Variables.xml').iter('value')}
    assert help_values['Control.HasFocus(605)'] == '$LOCALIZE[31811]'
    assert 'Control.HasFocus(604)' not in help_values


def test_settings_page_fills_the_defaults_on_load():
    """Moving and swapping copy values between slots, so every slot gets its effective value
    when the page opens; a user who never opens it keeps the defaults of the XML."""
    window = page_window()
    state = {'SpotlightSource': 'unwatched', 'SpotlightInterval': '30', 'nc.home.slot2': 'toprated'}
    for onload in window.findall('onload'):
        if not onload.get('condition') or evaluate(onload.get('condition'), state):
            run_one(onload.text, state)
    assert [state['nc.home.slot{}'.format(n)] for n in range(1, 9)] == \
           ['combo', 'toprated', 'newepisodes', 'none', 'none', 'none', 'none', 'none']
    assert state['nc.movies.slot3'] == 'genres' and state['nc.shows.slot2'] == 'newepisodes'
    assert state['nc.movies.slot4'] == state['nc.shows.slot3'] == 'none'
    assert state['nc.movies.spotlight'] == 'unwatched'
    assert state['nc.shows.interval'] == '30'
    # movies has its own interval now: an existing shared one goes on for both until changed
    assert state['nc.movies.interval'] == '30'
    state = {}
    for onload in window.findall('onload'):
        if not onload.get('condition') or evaluate(onload.get('condition'), state):
            run_one(onload.text, state)
    assert state['nc.movies.interval'] == '15' and state['nc.shows.interval'] == '15'


def run_one(action, state):
    holder = parse_actions('<x><a>{}</a></x>'.format(action))
    run(holder, 'a', state)


def parse_actions(text):
    import xml.etree.ElementTree as ET
    return ET.fromstring(text)


def test_slot_click_opens_the_section_dialog():
    for page in SETTINGS_BASE:
        for n in (1, 8):
            button = slot_button(page, n)
            clicks = [(a.get('condition') or '', a.text) for a in button.findall('onclick')]
            assert ('!String.IsEqual(Window.Property(nc.hp.grab),{}.{})'.format(page, n),
                    'NotifyAll(nightcity,section_pick:{}:{})'.format(page, n)) in clicks


def chosen(control, tag, state):
    """The actions of `tag` whose conditions hold in `state` (Kodi checks them all first)."""
    return [a.text for a in control.findall(tag) if not a.get('condition') or evaluate(a.get('condition'), state)]


def test_right_opens_the_option_list():
    """Right on a slot whose section has options opens the list of them (script slot_option),
    nothing on one without options or while a slot is grabbed. Nothing cycles any more."""
    button = slot_button('home', 3)
    for key in ('continue', 'newmovies', 'combo'):
        assert chosen(button, 'onright', {'nc.home.slot3': key}) == ['NotifyAll(nightcity,slot_option:home:3)']
    assert chosen(button, 'onright', {'nc.home.slot3': 'nextup'}) == ['noop']
    assert chosen(button, 'onright', {'nc.home.slot3': 'continue', 'Window.Property(nc.hp.grab)': 'home.3'}) == ['noop']
    assert chosen(slot_button('movies', 2), 'onright', {'nc.movies.slot2': 'newmovies'}) == \
        ['NotifyAll(nightcity,slot_option:movies:2)']
    assert chosen(slot_button('music', 5), 'onright', {'nc.music.slot5': 'musicgenres'}) == \
        ['NotifyAll(nightcity,slot_option:music:5)']
    for page in SETTINGS_BASE:
        for n in range(1, nightcity.SLOTS + 1):
            assert not any('.opt' in (a.text or '') for a in slot_button(page, n).findall('onright'))


def test_move_carries_the_slot():
    """While a slot is grabbed (nc.hp.grab = page.n) up/down swap it with its neighbour and
    the grab moves along; OK drops it. Without a grab up/down only move the focus."""
    state = {'nc.home.slot{}'.format(n): k for n, k in enumerate(nightcity.default_slots('home'), 1)}
    state['nc.home.slot1.opt'] = 'shows'
    state['Window.Property(nc.hp.grab)'] = 'home.1'
    target = run(slot_button('home', 1), 'ondown', state)
    assert target == '222'
    assert state['nc.home.slot1'] == 'newmovies' and state['nc.home.slot2'] == 'combo'
    assert state['nc.home.slot2.opt'] == 'shows' and state['nc.home.slot1.opt'] == ''
    assert state['Window.Property(nc.hp.grab)'] == 'home.2'
    # a custom row takes its folder and name along, commas and all
    state.update({'nc.home.slot3': 'custom', 'nc.home.slot3.path': 'plugin://plugin.video.x/?a=1,2',
                  'nc.home.slot3.label': 'Mine, all mine'})
    state['Window.Property(nc.hp.grab)'] = 'home.3'
    run(slot_button('home', 3), 'ondown', state)
    assert (state['nc.home.slot4'], state['nc.home.slot4.path'], state['nc.home.slot4.label']) == \
        ('custom', 'plugin://plugin.video.x/?a=1,2', 'Mine, all mine')
    assert state['nc.home.slot3.path'] == '' and state['nc.home.slot3'] == 'none'
    state['Window.Property(nc.hp.grab)'] = 'home.2'
    target = run(slot_button('home', 2), 'onup', state)
    assert target == '221' and state['nc.home.slot1'] == 'combo'
    assert run(slot_button('home', 1), 'onup', state) == '221'  # stays at the top
    state['Window.Property(nc.hp.grab)'] = 'home.12'
    assert run(slot_button('home', 12), 'ondown', state) == '232'  # stays at the bottom
    run(slot_button('home', 12), 'onclick', state)
    assert state['Window.Property(nc.hp.grab)'] == ''
    before = dict(state)
    assert run(slot_button('home', 4), 'onup', state) == '223'
    assert state == before
    assert run(slot_button('home', 1), 'onup', state) == '212'


def test_music_slots_wrap():
    """Music and Music videos have no spotlight rows above their slots: Up on the first slot goes
    to the last, Down on the last to the first, as Home, Movies and Shows wrap. A grabbed slot
    stays at the ends."""
    for page in ('music', 'musicvideos'):
        base = SETTINGS_BASE[page] + 20
        assert run(slot_button(page, 1), 'onup', {}) == str(base + 12)
        assert run(slot_button(page, 12), 'ondown', {}) == str(base + 1)
        assert run(slot_button(page, 1), 'onup', {'Window.Property(nc.hp.grab)': page + '.1'}) == str(base + 1)
        assert run(slot_button(page, 12), 'ondown', {'Window.Property(nc.hp.grab)': page + '.12'}) == str(base + 12)


def test_grab_turns_the_slot_dark_blue():
    variables = {v.get('name'): v for v in parse(ROOT / '1080i' / 'Includes_Look.xml').iter('variable')}
    values = [(v.get('condition') or '', v.text) for v in variables['HomePagesFocusColor'].findall('value')]
    # the fill carries its colour (Includes_Raised.xml), so a darker layer over it makes the dark blue;
    # under a dialog the focused slot dims like every setting row (test_one_cursor.py)
    assert values == [('$EXP[FocusUnderDialog]', '4DFFFFFF'),
                      ('!String.IsEmpty(Window.Property(nc.hp.grab))', 'FF9E9E9E'), ('', 'FFFFFFFF')]
    button = slot_button('home', 1)
    assert button.findtext('colordiffuse') == '$VAR[HomePagesFocusColor]'
    assert not button.find('texturefocus').get('colordiffuse')


def test_header_rows():
    """Spotlight source: OK (Right as OK) opens the list of its values (script spot_source). The
    change interval: a slider as the player's (OK takes it, Left and Right step, script
    spot_interval), hidden while the spotlight is off. Each page has its own interval."""
    c = controls(page_window())
    for page, cat in (('home', '9002'), ('movies', '9003'), ('shows', '9004')):
        base = SETTINGS_BASE[page]
        source, interval, group = c[str(base + 11)], c[str(base + 12)], c[str(base + 13)]
        assert chosen(source, 'onclick', {}) == ['NotifyAll(nightcity,spot_source:{})'.format(page)]
        assert chosen(source, 'onright', {}) == ['Action(Select)']
        assert chosen(source, 'onleft', {}) == [cat]
        assert group.get('type') == 'group' and interval in list(group)
        assert group.findtext('visible') == '!String.IsEqual(Skin.String({}),off)'.format(SPOTLIGHT[page])
        assert interval.findtext('label') == '$LOCALIZE[31221]'
        taken = {'Window.Property(nc.hp.slide)': '1'}
        assert chosen(interval, 'onclick', {}) == ['SetProperty(nc.hp.slide,1)']
        assert chosen(interval, 'onclick', taken) == ['ClearProperty(nc.hp.slide)']
        assert chosen(interval, 'onleft', {}) == [cat]
        assert chosen(interval, 'onleft', taken)[:2] == ['NotifyAll(nightcity,spot_interval:{}:-1)'.format(page), str(base + 12)]
        assert chosen(interval, 'onright', {}) == ['Action(Select)']
        assert chosen(interval, 'onright', taken) == ['NotifyAll(nightcity,spot_interval:{}:1)'.format(page)]
        assert interval.findtext('onunfocus') == 'ClearProperty(nc.hp.slide)'
        assert (interval.findtext('onup'), interval.findtext('ondown')) == (str(base + 11), str(base + 21))
        bar = next(x for x in group.iter('control') if x.get('type') == 'progress')
        assert (bar.findtext('info'), bar.findtext('info2')) == \
            ('Skin.Numeric(nc.{}.interval.to)'.format(page), 'Skin.Numeric(nc.{}.interval.from)'.format(page))
        value = next(x for x in group.iter('control') if x.get('type') == 'label')
        assert value.findtext('label') == '$VAR[{}]'.format(
            {'home': 'SpotlightIntervalLabel', 'movies': 'MoviesIntervalLabel', 'shows': 'ShowsIntervalLabel'}[page])
    # the nib stands where the interval is whenever the page opens
    onloads = [o.text for o in page_window().findall('onload') if not o.get('condition')]
    for page in ('home', 'movies', 'shows'):
        assert 'NotifyAll(nightcity,spot_interval:{}:0)'.format(page) in onloads


def test_menu_category_toggles_the_entries():
    c = controls(page_window())
    for cid, name in (('511', 'movies'), ('512', 'shows'), ('513', 'search')):
        assert c[cid].get('type') == 'radiobutton' and c[cid].findtext('width') == '1260'  # padded, test_glow.py
        assert c[cid].findtext('onclick') == 'Skin.ToggleSetting(nc.menu.hide.{})'.format(name)
        assert c[cid].findtext('selected') == '!Skin.HasSetting(nc.menu.hide.{})'.format(name)


@pytest.mark.parametrize('skin', [{}, {'SpotlightSource': 'off', 'nc.movies.spotlight': 'off'}])
@pytest.mark.parametrize('tab', ['home', 'movies', 'shows', 'menu'])
def test_settings_page_navigation(skin, tab):
    skin = dict(skin, **{'Window.Property(nc.hp.tab)': tab})
    assert dead_ends('SkinSettings.xml', skin) == []
    shown = {'home': '2', 'movies': '3', 'shows': '4', 'menu': '5'}[tab]
    assert [i for i in unreachable('SkinSettings.xml', skin) if i[0] == shown] == []


# --- playlists and strings -------------------------------------------------------------------

def rules(name):
    pl = parse(ROOT / 'playlists' / (name + '.xsp'))
    return pl.get('type'), [(r.get('field'), r.get('operator'), [v.text for v in r.iter('value')]) for r in pl.iter('rule')], \
        pl.findtext('order')


def test_new_playlists():
    assert rules('WidgetTopRatedMovies') == ('movies', [('rating', 'greaterthan', ['6.99'])], 'rating')
    assert rules('WidgetTopRatedShows') == ('tvshows', [('rating', 'greaterthan', ['6.99'])], 'rating')
    assert rules('WidgetRandomMovies') == ('movies', [], 'random')
    assert rules('WidgetRandomMoviesUnwatched') == ('movies', [('playcount', 'is', ['0'])], 'random')
    assert rules('WidgetNewMoviesUnwatched') == ('movies', [('playcount', 'is', ['0'])], 'dateadded')
    assert rules('WidgetNewShowsUnwatched') == ('tvshows', [('playcount', 'is', ['0'])], 'dateadded')
    assert rules('WidgetRecentMovies')[0] == 'movies' and rules('WidgetRecentEpisodes')[0] == 'episodes'
    for name in ('WidgetRecentMovies', 'WidgetRecentEpisodes'):
        assert rules(name)[2] == 'lastplayed'
    assert rules('SpotlightShowsUnwatched') == ('tvshows', [('playcount', 'is', ['0'])], 'random')


def po_ids(lang):
    text = (ROOT / 'language' / 'resource.language.{}'.format(lang) / 'strings.po').read_text(encoding='utf-8')
    return {int(i): s for i, s in re.findall(r'msgctxt "#(\d+)"\nmsgid "(?:[^"\\]|\\.)*"\nmsgstr "((?:[^"\\]|\\.)*)"', text)}


def test_skin_strings_exist_in_english():
    """Every string the skin uses is in the English file; the translations follow it
    (test_translations.py)."""
    used = set()
    for path in list(layout_files()) + [ROOT / 'scripts' / 'nightcity.py']:
        used |= {int(i) for i in re.findall(r'LOCALIZE\[(31\d{3})\]', path.read_text(encoding='utf-8'))}
    for name, desc in nightcity.SECTIONS.values():
        used |= {i for i in (name, desc) if i >= 30000}
    en = po_ids('en_gb')
    assert used - set(en) == set()
    for i in range(31222, max(en) + 1):
        assert '–' not in en.get(i, '') and '—' not in en.get(i, ''), i


def test_menu_category_switches_search_history():
    c = controls(page_window())
    toggle = c['514']
    assert toggle.findtext('selected') == '!Skin.HasSetting(nc.search.forget)'
    assert [a.text for a in toggle.findall('onclick')] == ['Skin.ToggleSetting(nc.search.forget)',
                                                          'NotifyAll(nightcity,search_forget)']
    clear = c['515']
    assert clear.get('type') == 'button' and clear.findtext('width') == '1260'  # padded, test_glow.py
    assert clear.findtext('onclick') == 'NotifyAll(nightcity,search_clear)'
    assert clear.findtext('visible') == '!String.IsEmpty(Window(Home).Property(nc.search.recent.1))'


def test_section_dialog_has_a_help_line():
    """The section dialog of a slot describes the focused choice under the list: each entry
    carries its description (nc.desc), DialogSelect.xml shows it left of the buttons."""
    dialog = parse(ROOT / '1080i' / 'DialogSelect.xml')
    help_line = next(c for c in dialog.iter('control') if c.get('id') == '9060')
    assert help_line.get('type') == 'textbox'
    assert help_line.findtext('label') == '$INFO[Container(6).ListItem.Property(nc.desc)]'
    assert int(help_line.findtext('left')) + int(help_line.findtext('width')) <= 30 + 1040 - 260  # clear of Cancel
    source = (ROOT / 'scripts' / 'nightcity.py').read_text()
    assert "item.setProperty('nc.desc', text(descriptions[key]))" in source
    assert "none=31707, move=31708" in source


def test_empty_custom_row_keeps_its_place():
    """A custom row shows without items too: its card says it is loading (the add-on still to
    start, or at work) or that nothing came. OK on it changes nothing."""
    text = (ROOT / '1080i' / 'Includes_Sections.xml').read_text()
    assert '<param name="keep" value="true"/>' in text
    assert 'folder_pick_slot' not in text
    assert '<param name="customwait" value="String.StartsWith(Skin.String(nc.home.slot6.path),plugin://) + ' \
        '!$EXP[CustomStart_home_6] + !$EXP[CustomKept_home_6]"/>' in text
    assert '<param name="waiting" value="$PARAM[customwait]"/>' in text
    card = next(i for i in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('include') if i.get('name') == 'RowLoadingCard')
    labels = {c.findtext('label'): c.findtext('visible') for c in card.iter('control') if c.get('type') == 'textbox'}
    # loading also while its focus waits for the row's own list, once the loader has items
    # Nothing here: any row that came out empty, while its card still has the focus
    assert labels == {'$LOCALIZE[31709]': '[$PARAM[waiting]] | Container($PARAM[loader]).IsUpdating | Integer.IsGreater(Container($PARAM[loader]).NumItems,0)',
                      '$LOCALIZE[31710]': '![$PARAM[waiting]] + !Container($PARAM[loader]).IsUpdating + !Integer.IsGreater(Container($PARAM[loader]).NumItems,0)'}


def test_add_on_rows_start_by_order_and_keep_their_titles():
    """An add-on's custom row starts a second after its page came up and a second after each
    add-on row above it (their timers), not in the TMDb row's second; by order, not by slot. Its
    timer notes the folder loaded, which Keep loaded keeps for its time after the page was left."""
    spec = importlib.util.spec_from_file_location('make_sections', ROOT / 'tools' / 'make_sections.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    first, eighth = module.custom_start('home', 1), module.custom_start('home', 8)
    assert 'Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_home_page),1)' in first
    assert 'nc_home_cs' not in first and '!Integer.IsEqual(Skin.TimerElapsedSecs(nc_home_page),2)' in first
    # slot 8 waits for the add-on rows of slots 1 to 7 only, each a second after it started
    for m in range(1, 8):
        assert 'Skin.TimerIsRunning(nc_home_cs{0}) + Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_home_cs{0}),1)'.format(m) in eighth
    assert 'nc_home_cs8' not in eighth and 'Skin.TimerElapsedSecs(nc_home_page),8' not in eighth
    kept = module.custom_kept('movies', 3)
    assert 'Skin.TimerIsRunning(nc_movies_cs3)' in kept
    assert 'String.IsEqual(Window(Home).Property(nc.movies.kept3),Skin.String(nc.movies.slot3.path))' in kept
    assert 'Integer.IsLess(Skin.TimerElapsedSecs(nc_movies_cs3),3600)' in kept
    timers = parse(ROOT / '1080i' / 'Timers.xml')
    names = {t.findtext('name'): t for t in timers.iter('timer')}
    for page in ('home', 'movies', 'shows'):
        for n in range(1, 13):
            timer = names['nc_{}_cs{}'.format(page, n)]
            assert timer.findtext('onstart') == 'SetProperty(nc.{0}.kept{1},"$INFO[Skin.String(nc.{0}.slot{1}.path)]",home)'.format(page, n)
            assert timer.find('start').get('reset') == 'true'


def test_custom_row_sorts_limits_and_has_two_styles():
    """A custom row's content takes its sort, order and limit from the slot's skin strings, and it
    has a poster and a wide variant (nc.<page>.slot<n>.style)."""
    text = (ROOT / '1080i' / 'Includes_Sections.xml').read_text()
    for page in ('home', 'movies', 'shows'):
        for field, name in (('sort', 'sortby'), ('order', 'sortorder'), ('limit', 'limit')):
            assert '<param name="{}" value="$INFO[Skin.String(nc.{}.slot$PARAM[n].{})]"/>'.format(name, page, field) in text
        style = 'Skin.String(nc.{}.slot$PARAM[n].style)'.format(page)
        assert '!String.IsEqual({},wide)"'.format(style) in text
        assert 'String.IsEqual({},wide)"'.format(style) in text
    assert text.count('<param name="card" value="LookRowLandscapeCard"/>') == 3
    for look in (ROOT / '1080i' / 'Includes_Look.xml',):  # Confuse paused
        names = {i.get('name') for i in parse(look).iter('include')} | {c.get('name') for c in parse(look).iter('constant')}
        assert {'LookRowLandscapeCard', 'LookRowLandscapeItemWidth'} <= names


def test_a_row_of_unwatched_titles_says_so():
    """The same section fits on several slots: all and unwatched tell apart by their title."""
    text = (ROOT / '1080i' / 'Includes_Sections.xml').read_text(encoding='utf-8')
    for string_id in (31235, 31236, 31237):
        assert 'name="label" value="$LOCALIZE[{}]"'.format(string_id) in text
        assert 'name="label" value="$LOCALIZE[{}] · $LOCALIZE[16101]"'.format(string_id) in text
