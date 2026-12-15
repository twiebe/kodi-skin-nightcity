"""The ratings of the spotlight titles (docs/media-info-af3.md, "Ratings source").

The service points TMDb Helper at the hero while a hero button has focus (or always with
nc.ratings.titleonly keeps it off them) and keeps what it fetched per title in nc.kept.<container>.*: the hero's
ratings line stays when focus leaves and when the spotlight comes back to the title. Only The
Matrix resolves in TMDb Helper in kodi-dev (TMDb 8.2, no keys for the online ratings).
"""
import time

import pytest

from conftest import action, builtin, cond, info, movie_rating, rpc, screenshot, wait_for
from test_media_info import MOVIE_RATINGS, _movie, _open_info, _shown, _visible_of

pytestmark = pytest.mark.e2e

WIDGET = 'Window(Home).Property(TMDbHelper.WidgetContainer)'
KEPT = 'Window(Home).Property(nc.kept.9000.TMDb_Rating)'


def _visible(cid):
    key = 'Control.IsVisible({})'.format(cid)
    return cond(key)[key]


def _label(key):
    return info(key)[key]


def _move_to(title):
    """Move the movie spotlight (random order) to TITLE."""
    wait_for('Integer.IsGreater(Container(9000).NumItems,0)', timeout=15)
    n = int(_label('Container(9000).NumItems'))
    for start in range(0, n, 100):
        keys = ['Container(9000).ListItemAbsolute({}).Label'.format(i) for i in range(start, min(n, start + 100))]
        labels = info(*keys)
        for i, key in enumerate(keys):
            if labels[key] == title:
                current = int(_label('Container(9000).CurrentItem')) - 1
                builtin('Control.Move(9000,{})'.format(start + i - current))
                wait_for('String.IsEqual(Container(9000).ListItem.Label,{})'.format(title))
                return
    pytest.skip('no {} in this Kodi'.format(title))


def _reopen_home():
    """Home reads the spotlight's interval when it opens; the focus back on the hero's play button."""
    builtin('ReplaceWindow(Settings)')
    wait_for('Window.IsActive(settings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    builtin('SetFocus(9010)')
    wait_for('Control.HasFocus(9010)')


@pytest.fixture
def no_spotlight_setting():
    """The TMDb source on (off by default, the only one kodi-dev has without keys), and the
    spotlight turning every 60 s: it turns also while its buttons have the focus, and at the
    default 15 s it moved on from The Matrix under load while a test still looked at its ratings."""
    builtin('Skin.Reset(nc.ratings.titleonly)')
    builtin('Skin.SetBool(nc.ratings.show.tmdb)')
    builtin('Skin.SetString(SpotlightInterval,60)')
    _reopen_home()
    yield
    builtin('Skin.Reset(nc.ratings.titleonly)')
    builtin('Skin.Reset(nc.ratings.show.tmdb)')
    builtin('Skin.Reset(SpotlightInterval)')
    _reopen_home()


def test_hero_keeps_its_ratings_once_fetched(home, no_spotlight_setting):
    # the home fixture leaves focus on the play button: TMDb Helper watches the hero
    _move_to('The Matrix')
    wait_for('String.IsEqual({},9000)'.format(WIDGET))
    wait_for('String.IsEqual({},8.2) + Control.IsVisible(9030)'.format(KEPT), timeout=20)
    screenshot('ratings-hero-focused')
    # the top menu takes focus: TMDb Helper stays on the hero, the line too
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101)')
    assert _label(WIDGET) == '9000'
    assert _visible(9030)
    screenshot('ratings-hero-menu')
    # the spotlight moves on and comes back
    builtin('Control.Move(9000,1)')
    wait_for('!String.IsEqual(Container(9000).ListItem.Label,The Matrix)')
    wait_for('!Control.IsVisible(9030)')
    builtin('Control.Move(9000,-1)')
    wait_for('String.IsEqual(Container(9000).ListItem.Label,The Matrix)')
    wait_for('Control.IsVisible(9030)', timeout=2)
    assert _label(KEPT) == '8.2'
    screenshot('ratings-hero-back')


def test_hero_ratings_load_wherever_the_cursor_is(home, no_spotlight_setting):
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101)')
    wait_for('String.IsEqual({},9000)'.format(WIDGET))
    # on a row title the hero shows that card: TMDb Helper lets go of the spotlight until the cursor stands
    builtin('SetFocus(9202)')
    wait_for('Control.HasFocus(9202) + String.IsEmpty({})'.format(WIDGET))
    builtin('SetFocus(9010)')
    wait_for('String.IsEqual({},9000)'.format(WIDGET))


def test_ratings_only_on_title_pages(home, no_spotlight_setting):
    """No lookups and no ratings for spotlight and rows, a title's page has them."""
    _move_to('The Matrix')
    wait_for('String.IsEqual({},8.2) + Control.IsVisible(9030)'.format(KEPT), timeout=20)
    builtin('Skin.SetBool(nc.ratings.titleonly)')
    wait_for('!Control.IsVisible(9030) + String.IsEmpty({}) + String.IsEmpty({})'.format(KEPT, WIDGET))
    builtin('SetFocus(9010)')
    wait_for('Control.HasFocus(9010)')
    time.sleep(0.6)
    assert not _label(WIDGET)
    builtin('SetFocus(9202)')
    wait_for('Control.HasFocus(9202)')
    time.sleep(2.2)  # past the stand of a followed card
    assert not _label(WIDGET)
    assert not _visible(9324)
    screenshot('ratings-title-only-row')
    # the page of The Matrix: TMDb Helper's as ever
    movieid = rpc('VideoLibrary.GetMovies', {'filter': {'field': 'title', 'operator': 'is', 'value': 'The Matrix'}})['movies'][0]['movieid']
    _open_info(movieid)
    try:
        wait_for('String.IsEqual(Window(Home).Property(TMDbHelper.ListItem.TMDb_Rating),8.2)', timeout=20)
        wait_for(_visible_of(MOVIE_RATINGS))
        screenshot('ratings-title-only-info')
    finally:
        builtin('Dialog.Close(all,true)')
        wait_for('!Window.IsActive(movieinformation)')
    builtin('Skin.Reset(nc.ratings.titleonly)')
    builtin('SetFocus(9010)')
    wait_for('String.IsEqual({},9000)'.format(WIDGET))


def test_library_rating_only_with_the_setting(home):
    """Jellyfin's community rating (Kodi's default rating) shows only with "Ratings only from
    TMDb Helper" off. On the info page, which reads the movie afresh (Home keeps its spotlight
    items as loaded); the heroes share the line (tests/static/test_ratings_source.py)."""
    movieid = rpc('VideoLibrary.GetMovies', {'filter': {'field': 'title', 'operator': 'is', 'value': 'Kdev Beta'}})['movies'][0]['movieid']
    rpc('VideoLibrary.SetMovieDetails', {'movieid': movieid, 'rating': 7.4})
    try:
        _open_info(movieid)
        wait_for('String.IsEqual(ListItem.Rating,7.4) + String.IsEmpty(Window(Home).Property(TMDbHelper.IsUpdating))')
        time.sleep(1)
        line = _visible_of(MOVIE_RATINGS)
        assert not _shown(line)
        builtin('Skin.SetBool(nc.ratings.library)')
        wait_for(line, timeout=2)
        screenshot('ratings-info-library')
    finally:
        builtin('Skin.Reset(nc.ratings.library)')
        builtin('Dialog.Close(all,true)')
        movie_rating(movieid, None)


def test_source_toggle_hides_its_rating(home, no_spotlight_setting):
    """The hero's line keeps TMDb's rating, the TMDb toggle decides whether it shows."""
    _move_to('The Matrix')
    wait_for('String.IsEqual({},8.2) + Control.IsVisible(9030)'.format(KEPT), timeout=20)
    builtin('Skin.Reset(nc.ratings.show.tmdb)')
    wait_for('!Control.IsVisible(9030)', timeout=2)
    builtin('Skin.SetBool(nc.ratings.show.tmdb)')
    wait_for('Control.IsVisible(9030)', timeout=2)


def test_rating_settings_have_their_category(home):
    """Skin settings > Ratings: the two settings, then one toggle per source with its
    description; OK switches them."""
    builtin('ActivateWindow(SkinSettings)')
    try:
        wait_for('Window.IsActive(skinsettings)')
        builtin('SetFocus(9007)')
        wait_for('Control.HasFocus(9007) + Control.IsVisible(800)')
        action('right')
        wait_for('Control.HasFocus(621) + !Skin.HasSetting(nc.ratings.library)')
        assert 'Jellyfin' in _label('Control.GetLabel(6)')
        action('down')
        wait_for('Control.HasFocus(622) + !Skin.HasSetting(nc.ratings.titleonly)')
        assert 'requests to TMDb' in _label('Control.GetLabel(6)')
        action('down')
        wait_for('Control.HasFocus(631)')
        assert 'Top 250' in _label('Control.GetLabel(6)')
        action('down', 'down', 'down', 'down', 'down')
        wait_for('Control.HasFocus(636)')
        assert 'Trakt account' in _label('Control.GetLabel(6)')
        screenshot('ratings-settings')
        action('select')
        wait_for('Skin.HasSetting(nc.ratings.show.trakt)')
        action('left')
        wait_for('Control.HasFocus(9007)')
    finally:
        builtin('Skin.Reset(nc.ratings.show.trakt)')
        builtin('Dialog.Close(all,true)')
        builtin('ReplaceWindow(Home)')
        wait_for('Window.IsActive(home)')


def test_show_hero_keeps_what_tmdb_helper_had(home, no_spotlight_setting):
    """The show hero (9001): kodi-dev's shows have no TMDb data, so what is kept is the title
    with no ratings, and it stays once focus moves to a row."""
    builtin('SetFocus(9103)')
    wait_for('String.IsEqual(Window(Home).Property(nc.page),shows) + Integer.IsGreater(Container(9001).NumItems,0)',
             timeout=30)
    builtin('SetFocus(9551)')
    wait_for('String.IsEqual({},9001)'.format(WIDGET))
    wait_for('Integer.IsEqual(Container(9001).ListItem.DBID,Window(Home).Property(nc.kept.9001.dbid))', timeout=10)
    builtin('SetFocus(9510)')
    wait_for('String.IsEmpty({})'.format(WIDGET))
    assert _label('Window(Home).Property(nc.kept.9001.dbtype)') == 'tvshow'
    builtin('SetFocus(9101)')


@pytest.fixture
def breaking_bad(home):
    """Breaking Bad's episodes, which TMDb Helper finds by show title, season, episode and air
    year: kodi-dev's Jellyfin gives them 1970, so they get their real air dates for the test."""
    shows = rpc('VideoLibrary.GetTVShows', {'filter': {'field': 'title', 'operator': 'is', 'value': 'Breaking Bad'}})
    if not shows.get('tvshows'):
        pytest.skip('no Breaking Bad in this Kodi')
    tvshowid = shows['tvshows'][0]['tvshowid']
    episodes = rpc('VideoLibrary.GetEpisodes', {'tvshowid': tvshowid,
                                                'properties': ['season', 'episode', 'firstaired']})['episodes']
    aired = {1: '2008-01-20', 2: '2008-01-27', 3: '2008-02-10'}
    for e in episodes:
        rpc('VideoLibrary.SetEpisodeDetails', {'episodeid': e['episodeid'], 'firstaired': aired[e['episode']]})
    builtin('Skin.SetBool(nc.ratings.show.tmdb)')
    yield tvshowid
    builtin('Skin.Reset(nc.ratings.show.tmdb)')
    builtin('Dialog.Close(all,true)')
    for e in episodes:
        rpc('VideoLibrary.SetEpisodeDetails', {'episodeid': e['episodeid'], 'firstaired': e['firstaired']})


EPISODE_KEPT = 'Window(Home).Property(nc.kept.5100.{})'


def _episode_line_for(episode):
    """The head's ratings line shows the kept ratings of EPISODE, the focused one."""
    wait_for('Integer.IsEqual(Container(5100).ListItem.Episode,{})'.format(episode))
    wait_for('String.IsEqual({},{}) + !String.IsEmpty({})'.format(
        EPISODE_KEPT.format('episode'), episode, EPISODE_KEPT.format('TMDb_Rating')), timeout=20)
    wait_for(_visible_of(9043), timeout=2)
    return _label(EPISODE_KEPT.format('TMDb_Rating'))


def test_episode_ratings_follow_the_focused_episode(breaking_bad):
    """Moving through the episode list loads the ratings of each episode (TMDb's vote of the
    episode itself), and an episode the list comes back to shows its ratings at once."""
    builtin('ClearProperty(nc.info.ready,home)')
    builtin('NotifyAll(nightcity,next_episode:{})'.format(breaking_bad))
    wait_for('Window.IsActive(movieinformation)')
    wait_for('!String.IsEmpty(Window(Home).Property(nc.info.ready))')
    first = int(_label('Container(5100).ListItem.Episode'))
    ratings = {first: _episode_line_for(first)}
    screenshot('ratings-episode-first')
    builtin('SetFocus(5100)')
    wait_for('Control.HasFocus(5100)')
    position = int(_label('Container(5100).CurrentItem'))
    step, back = ('right', 'left') if position < int(_label('Container(5100).NumItems')) else ('left', 'right')
    action(step)
    wait_for('!Integer.IsEqual(Container(5100).ListItem.Episode,{})'.format(first))
    second = int(_label('Container(5100).ListItem.Episode'))
    ratings[second] = _episode_line_for(second)
    screenshot('ratings-episode-second')
    assert ratings[first] != ratings[second], ratings
    action(back)
    wait_for('Integer.IsEqual(Container(5100).ListItem.Episode,{})'.format(first))
    wait_for(_visible_of(9043), timeout=1)
    assert _label(EPISODE_KEPT.format('TMDb_Rating')) == ratings[first]


HELPER_PAUSE = 'TMDbHelper.ServicePause'  # its monitors stand still while the window on top has it


def test_info_page_never_shows_the_ratings_of_the_title_before(home, no_spotlight_setting):
    """A page opens while TMDb Helper still holds the title before (held there: in use it is a
    moment, until its lookup is done): the line stays away. Back on the title it shows at once."""
    line = _visible_of(MOVIE_RATINGS)
    _open_info(_movie('The Matrix'))
    try:
        wait_for(line, timeout=20)
        for window in ('home', 'movieinformation'):
            builtin('SetProperty({},1,{})'.format(HELPER_PAUSE, window))
        builtin('Dialog.Close(all,true)')
        wait_for('!Window.IsActive(movieinformation)')
        _open_info(_movie('Kdev Beta'))
        assert _label('Window(Home).Property(TMDbHelper.ListItem.TMDb_Rating)') == '8.2'
        end = time.time() + 2
        while time.time() < end:
            assert not _shown(line)
        builtin('Dialog.Close(all,true)')
        wait_for('!Window.IsActive(movieinformation)')
        _open_info(_movie('The Matrix'))
        wait_for(line, timeout=1)
    finally:
        for window in ('home', 'movieinformation'):
            builtin('ClearProperty({},{})'.format(HELPER_PAUSE, window))
        builtin('Dialog.Close(all,true)')
        wait_for('!Window.IsActive(movieinformation)')
