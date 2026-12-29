import sys
import threading
import types
import pytest
import importlib.util
import json
import urllib.parse
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location('nightcity', ROOT / 'scripts' / 'nightcity.py')
nightcity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nightcity)


def ep(season, episode, playcount=0, position=0.0):
    return {'episodeid': season * 100 + episode, 'season': season, 'episode': episode,
            'playcount': playcount, 'resume': {'position': position, 'total': 3000.0}}


def pick(episodes):
    found = nightcity.pick_next_episode(episodes)
    return found and (found['season'], found['episode'])


def test_pick_resumable_first():
    assert pick([ep(1, 1), ep(1, 4, playcount=1), ep(1, 5, position=300), ep(1, 6)]) == (1, 5)


def test_pick_first_unwatched_regular():
    assert pick([ep(0, 1), ep(1, 1, 1), ep(1, 2, 1), ep(1, 3), ep(1, 4)]) == (1, 3)


def test_pick_ignores_order_of_input():
    assert pick([ep(2, 1), ep(1, 2), ep(1, 1, 1)]) == (1, 2)


def test_pick_all_watched():
    assert pick([ep(1, 2, 1), ep(1, 1, 1), ep(2, 1, 1)]) == (1, 1)


def test_pick_only_specials():
    assert pick([ep(0, 2), ep(0, 1)]) == (0, 1)


def test_pick_empty():
    assert nightcity.pick_next_episode([]) is None


def test_index_of_gap():
    items = [ep(1, 1), ep(1, 2), ep(1, 4), ep(1, 5)]
    assert nightcity.index_of(items, 'episodeid', 104) == 2


def test_index_of_missing():
    assert nightcity.index_of([ep(1, 1)], 'episodeid', 999) == 0


def test_top_genres():
    counts = {'Drama': (3, 10), 'Action': (1, 10), 'Comedy': (2, 4), 'Horror': (4, 7)}
    assert nightcity.top_genres(counts) == [(1, 'Action'), (3, 'Drama'), (4, 'Horror')]


def test_top_genres_special_chars():
    counts = {'Action & Adventure': (7, 5), 'Science Fiction': (8, 2)}
    assert nightcity.top_genres(counts, 1) == [(7, 'Action & Adventure')]


def test_genre_counts():
    genres = [{'genreid': 1, 'label': 'Drama'}, {'genreid': 2, 'label': 'Action'}, {'genreid': 3, 'label': 'Empty'}]
    movies = [{'genre': ['Drama', 'Action']}, {'genre': ['Drama']}, {'genre': []}]
    assert nightcity.genre_counts(movies, genres) == {'Drama': (1, 2), 'Action': (2, 1)}


def test_genre_counts_unknown_label():
    assert nightcity.genre_counts([{'genre': ['Ghost']}], [{'genreid': 1, 'label': 'Drama'}]) == {}


def test_find_index_skips_all_seasons_item():
    # the season list starts with "* All seasons" (season -1) when Kodi shows all items
    assert nightcity.find_index(['-1', '1', '2'], '2') == 2


def test_find_index_missing():
    assert nightcity.find_index(['1', '2'], '5') is None


def test_player_open_params_resume_episode():
    assert nightcity.player_open_params('episode', '7', 'resume') == {
        'item': {'episodeid': 7}, 'options': {'resume': True}}


def test_player_open_params_from_start_movie():
    assert nightcity.player_open_params('movie', '3', 'noresume') == {
        'item': {'movieid': 3}, 'options': {'resume': False}}


def test_player_open_params_music_video():
    """OK on a card of the Music videos page plays it (play:musicvideo:<id>:resume:home)."""
    assert nightcity.player_open_params('musicvideo', '12', 'resume') == {
        'item': {'musicvideoid': 12}, 'options': {'resume': True}}


class FakeXbmc:
    """Stands in for the xbmc module: conditions in `true` hold, labels come from `labels`."""
    LOGINFO, LOGWARNING = 1, 2

    def __init__(self, true, labels):
        self.true, self.labels, self.builtins = true, labels, []

    def log(self, message, level=0):
        pass

    def getCondVisibility(self, condition):
        return condition in self.true

    def getInfoLabel(self, label):
        return self.labels.get(label, '')

    def executebuiltin(self, command, wait=False):
        self.builtins.append(command)

    def getLocalizedString(self, id):
        return '#{}'.format(id)

    class Monitor:
        def waitForAbort(self, timeout):
            return True


# the page of episode 9 of show 7, for _select_episode
EPISODE_PAGE = {'ListItem.TvShowDBID': '7', 'ListItem.DBID': '9'}
ON_PAGE = nightcity.PAGE_OF.format(9)
SEASONS_LOADED = nightcity.SEASONS_OF.format(7)
EPISODES_LOADED = nightcity.EPISODES_IN.format(7, 1)


def _on_page(*conditions):
    """The conditions as _wait_on_page asks for them."""
    return {form.format(c, ON_PAGE) for c in conditions for form in ('[{}] | ![{}]', '[{}] + {}')}


def test_select_episode_leaves_focus_alone_after_close(monkeypatch):
    fake = FakeXbmc({'[{}] | ![{}]'.format(SEASONS_LOADED, ON_PAGE)},
                    {**EPISODE_PAGE, 'ListItem.Season': '1', 'ListItem.Episode': '2', 'Container(5200).NumItems': '1',
                     'Container(5200).ListItemAbsolute(0).Season': '1', 'Container(5100).NumItems': '2',
                     'Container(5100).ListItemAbsolute(0).Episode': '1',
                     'Container(5100).ListItemAbsolute(1).Episode': '2'})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    nightcity._select_episode()
    assert not any(b.startswith('SetFocus') for b in fake.builtins), fake.builtins


def test_select_episode_waits_for_the_episodes_not_the_season_folder(monkeypatch):
    """The episode row lists the season folder first (its path before the season tabs chose a
    season): Season matches, Episode is the season's episode count. The episode stayed unselected
    when the lists loaded slowly, right after Kodi started."""
    folder = {'Container(5100).NumItems': '1', 'Container(5100).ListItemAbsolute(0).DBType': 'season',
              'Container(5100).ListItemAbsolute(0).Season': '1', 'Container(5100).ListItemAbsolute(0).Episode': '3'}
    episodes = {'Container(5100).NumItems': '3', 'Container(5100).ListItemAbsolute(0).DBType': 'episode',
                'Container(5100).ListItemAbsolute(0).Season': '1', 'Container(5100).ListItemAbsolute(0).Episode': '1',
                'Container(5100).ListItemAbsolute(1).Episode': '2', 'Container(5100).ListItemAbsolute(2).Episode': '3'}

    class Rows(FakeXbmc):
        """The row holds the folder for the first polls, then the episodes."""
        polls = 0

        def getCondVisibility(self, condition):
            if condition in _on_page(EPISODES_LOADED):
                Rows.polls += 1
                if Rows.polls == 3:
                    self.labels.update(episodes)
                return self.labels['Container(5100).ListItemAbsolute(0).DBType'] == 'episode'
            if condition == 'String.IsEqual(Container(5100).ListItemAbsolute(0).Season,1)':
                return True  # the folder's Season matches too
            return super().getCondVisibility(condition)

        class Monitor:
            def waitForAbort(self, timeout):
                return False

    fake = Rows({'Window.IsActive(movieinformation)'} | _on_page(SEASONS_LOADED),
                dict(folder, **EPISODE_PAGE, **{'ListItem.Season': '1', 'ListItem.Episode': '2', 'Container(5200).NumItems': '1',
                                'Container(5200).ListItemAbsolute(0).Season': '1'}))
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    nightcity._select_episode()
    assert 'SetFocus(5100,1,absolute)' in fake.builtins, fake.builtins


def test_player_open_params_without_dbid():
    assert nightcity.player_open_params('episode', '', 'resume') is None


AUDIO = [{'index': 0, 'language': 'ger', 'name': 'Deutsch - AAC-LC stereo', 'channels': 2},
         {'index': 1, 'language': 'eng', 'name': '', 'channels': 6}]
SUBS = [{'index': 0, 'language': 'ger', 'name': '', 'isforced': False, 'isimpaired': False},
        {'index': 1, 'language': 'eng', 'name': 'Signs', 'isforced': True, 'isimpaired': True}]
NAMES = {'ger': 'German', 'eng': 'English'}.get


def test_audio_rows_mark_current():
    rows = nightcity.audio_rows(AUDIO, {'index': 1}, NAMES)
    assert rows == [{'label': 'Deutsch - AAC-LC stereo', 'tag': 'GER', 'current': ''},
                    {'label': 'English 5.1', 'tag': 'ENG', 'current': '1'}]


def test_subtitle_rows_name_flags_and_off():
    rows = nightcity.subtitle_rows(SUBS, {'index': 1}, True, NAMES)
    assert rows == [{'label': 'German', 'tag': 'GER', 'current': ''},
                    {'label': 'English · Signs · forced · SDH', 'tag': 'ENG', 'current': '1'}]
    assert all(not r['current'] for r in nightcity.subtitle_rows(SUBS, {'index': 1}, False, NAMES))


def test_unknown_language_falls_back_to_code_or_number():
    rows = nightcity.audio_rows([{'index': 3, 'language': '', 'name': '', 'channels': 1}], {}, NAMES)
    assert rows == [{'label': '#4 mono', 'tag': '', 'current': ''}]


WORDS = {'off': 'off', 'more': 'all settings'}


def test_audio_panel_rows_and_actions():
    props = {'audiostreams': AUDIO, 'currentaudiostream': {'index': 1}}
    rows = nightcity.panel('audio', props, NAMES, WORDS)
    assert [r['action'] for r in rows] == [('audio', 0), ('audio', 1), ('settings', 'osdaudiosettings')]
    assert rows[-1]['label'] == '… all settings'
    assert nightcity.current_position(rows) == 1


def test_subtitle_panel_starts_with_off():
    props = {'subtitles': SUBS, 'currentsubtitle': {'index': 0}, 'subtitleenabled': False}
    rows = nightcity.panel('sub', props, NAMES, WORDS)
    assert [r['action'] for r in rows] == [('subtitle', 'off'), ('subtitle', 0), ('subtitle', 1),
                                           ('settings', 'osdsubtitlesettings')]
    assert nightcity.current_position(rows) == 0
    props['subtitleenabled'] = True
    assert nightcity.current_position(nightcity.panel('sub', props, NAMES, WORDS)) == 1


def test_subtitle_panel_without_tracks_is_off():
    rows = nightcity.panel('sub', {'subtitles': [], 'subtitleenabled': True}, NAMES, WORDS)
    assert rows[0]['current'] == '1' and len(rows) == 2


def test_search_paths_escape_term():
    paths = nightcity.search_paths('Blade, "Runner" & co')
    rule = json.loads(urllib.parse.unquote(paths['movies'].split('?xsp=', 1)[1]))
    assert rule == {'rules': {'and': [{'field': 'title', 'operator': 'contains', 'value': ['Blade, "Runner" & co']}]},
                    'type': 'movies'}
    assert paths['movies'].startswith('videodb://movies/titles/?xsp=')
    assert paths['tvshows'].startswith('videodb://tvshows/titles/?xsp=')
    assert paths['episodes'].startswith('videodb://tvshows/titles/-1/-1/?xsp=')
    assert paths['tmdb_movies'] == ('plugin://plugin.video.themoviedb.helper/?info=search&tmdb_type=movie'
                                    '&query=Blade%2C%20%22Runner%22%20%26%20co')
    assert 'tmdb_type=tv&' in paths['tmdb_tvshows']
    assert ',' not in paths['movies'] and ',' not in paths['tmdb_movies']


def test_search_paths_empty_term():
    assert set(nightcity.search_paths('').values()) == {''}


def test_remember_puts_term_first_once():
    assert nightcity.remember(['dune', 'alien', 'heat'], 'Alien') == ['Alien', 'dune', 'heat']
    assert nightcity.remember(['a', 'b', 'c', 'd', 'e'], 'f') == ['f', 'a', 'b', 'c', 'd']
    assert nightcity.remember(['a'], '  ') == ['a']


def _many(n):
    return [{'index': i, 'language': 'eng', 'name': 'Track {}'.format(i), 'channels': 2,
             'isforced': False, 'isimpaired': False} for i in range(n)]


WORDS = {'off': 'off', 'more': 'all settings'}


def test_panel_caps_long_subtitle_lists():
    """The panel has PANEL_SLOTS rows: long lists keep "off", the playing track and the
    settings row."""
    props = {'subtitles': _many(20), 'currentsubtitle': {'index': 17}, 'subtitleenabled': True}
    rows = nightcity.panel('sub', props, NAMES, WORDS)
    assert len(rows) == nightcity.PANEL_SLOTS
    assert rows[0]['action'] == ('subtitle', 'off') and rows[-1]['action'][0] == 'settings'
    assert [r['action'] for r in rows if r['current']] == [('subtitle', 17)]


def test_panel_caps_long_audio_lists():
    props = {'audiostreams': _many(20), 'currentaudiostream': {'index': 0}}
    rows = nightcity.panel('audio', props, NAMES, WORDS)
    assert len(rows) == nightcity.PANEL_SLOTS and rows[-1]['action'][0] == 'settings'
    assert [r['action'] for r in rows if r['current']] == [('audio', 0)]


def test_playback_over_waits_longer_after_an_end():
    """A stop ends the playback at once; after a file ended, the next episode may take a while
    to start (NAS spin-up, plugin, refresh-rate switch)."""
    assert nightcity.playback_over(idle=0.1, stopped=True)
    assert not nightcity.playback_over(idle=5.0, stopped=False)
    assert nightcity.playback_over(idle=15.0, stopped=False)


def test_power_runs_in_the_quick_menu_without_script():
    """The power commands run as builtins in the quick menu (Custom_1170_QuickMenu.xml)."""
    assert 'power' not in nightcity.COMMANDS and not hasattr(nightcity, 'POWER_CONDITIONS')


def test_audio_rows_without_channels_or_with_title():
    """No "Nonech" for a missing channel count; a title keeps the layout."""
    streams = [{'index': 0, 'language': 'eng', 'name': ''},
               {'index': 1, 'language': 'eng', 'name': 'Commentary', 'channels': 2},
               {'index': 2, 'language': 'eng', 'name': 'Main 5.1', 'channels': 6}]
    labels = [r['label'] for r in nightcity.audio_rows(streams, {}, NAMES)]
    assert labels == ['English', 'Commentary · stereo', 'Main 5.1']


def test_row_is_current_out_of_range():
    """The stream list may shrink between the panel and the click."""
    rows = [{'current': ''}, {'current': '1'}]
    assert nightcity.row_is_current(rows, 2)
    assert not nightcity.row_is_current(rows, 1)
    assert not nightcity.row_is_current(rows, 5)


def follow(steps, dbid=1):
    """Feed (seconds, has_media, has_video, is_episode, playing_dbid, stopped) steps."""
    follower = nightcity.EpisodeFollower(dbid)
    result = 'follow'
    for seconds, media, video, episode, playing, stopped in steps:
        for _ in range(int(seconds / 0.5)):
            result = follower.tick(media, video, episode, playing, stopped, 0.5)
            if result != 'follow':
                return result, follower.last
    return result, follower.last


def test_follower_stop_returns_to_last_episode():
    assert follow([(5, True, True, True, '7', False), (2, False, False, False, '', True)]) == ('done', 7)


def test_follower_survives_intro_before_episode():
    """Jellyfin intros or a trailer play first: not an episode, but the episode comes."""
    steps = [(6, True, True, False, '', False), (5, True, True, True, '8', False), (2, False, False, False, '', True)]
    assert follow(steps) == ('done', 8)


def test_follower_survives_stop_while_next_starts():
    """A plugin path stops its placeholder and starts the resolved file; media stays loaded."""
    steps = [(3, True, True, True, '7', False), (3, True, False, False, '', True), (4, True, True, True, '9', False),
             (2, False, False, False, '', True)]
    assert follow(steps) == ('done', 9)


def test_follower_waits_after_an_end():
    steps = [(3, True, True, True, '7', False), (6, False, False, False, '', False), (3, True, True, True, '8', False),
             (16, False, False, False, '', False)]
    assert follow(steps) == ('done', 8)


def test_follower_gives_up_on_a_movie():
    assert follow([(3, True, True, True, '7', False), (15, True, True, False, '', False)]) == ('abort', 7)


def test_search_batches_start_tmdb_one_after_the_other():
    """Two TMDb Helper searches starting at once start two Python interpreters at once, which
    crashes Kodi: the tv search comes in a second batch."""
    paths = nightcity.search_paths('dune')
    first, second = nightcity.search_batches('dune')
    assert first == dict(paths, tmdb_tvshows='')
    assert second == {'tmdb_tvshows': paths['tmdb_tvshows']}


def test_info_claimed_while_another_script_opens_one():
    """A script opening an info page claims it for a few seconds: two info pages opening at once
    crash Kodi, so the return after a stop stands back."""
    assert nightcity.info_claimed('100.0', now=102.0)
    assert not nightcity.info_claimed('100.0', now=100.0 + nightcity.INFO_CLAIM)
    assert not nightcity.info_claimed('', now=100.0)
    assert not nightcity.info_claimed('junk', now=100.0)


class FakeWindow:
    def __init__(self):
        self.props = {}

    def getProperty(self, key):
        return self.props.get(key, '')

    def setProperty(self, key, value):
        self.props[key] = value


def _startup_env(monkeypatch, done=False, rpc_error=False, profile='/nonexistent'):
    fake = FakeXbmc({'Skin.HasSetting(nc.selectaction.done)'} if done else set(), {})
    window = FakeWindow()
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    xbmcvfs = __import__('types').SimpleNamespace(
        translatePath=lambda p: p.replace('special://profile', str(profile)))
    monkeypatch.setitem(__import__('sys').modules, 'xbmcvfs', xbmcvfs)
    monkeypatch.setattr(nightcity, '_home', lambda: window)

    def rpc(method, **params):
        if rpc_error:
            raise RuntimeError(method)
    monkeypatch.setattr(nightcity, '_rpc', rpc)
    fake.keymaps = 0

    def home_keymap():
        fake.keymaps += 1
    monkeypatch.setattr(nightcity, 'home_keymap', home_keymap)
    return fake, window


def test_startup_applies_the_home_keymap(monkeypatch):
    """Startup writes the Home key keymap (or removes it when switched off), in its own run."""
    fake, _ = _startup_env(monkeypatch, done=True)
    nightcity.startup()
    assert fake.keymaps == 1


RETROWAVE_SETTINGS = """<settings>
    <setting id="rw.menu.hide.shows" type="bool">true</setting>
    <setting id="rw.menu.hide.search" type="bool">false</setting>
    <setting id="rw.home.slot1" type="string">genres,movies</setting>
    <setting id="rw.home.slot2" type="string">say "hi" \\ there</setting>
    <setting id="rw.home.slot3" type="string"></setting>
    <setting id="glowoff" type="bool">true</setting>
</settings>"""


def test_retrowave_settings_as_builtins():
    """The skin was skin.retrowave before 0.4.45, its settings were rw.*: the same values as
    nc.*, other names as they are. Unset settings stay at their default."""
    assert nightcity.old_settings_builtins(RETROWAVE_SETTINGS) == [
        'Skin.SetBool(nc.menu.hide.shows)',
        'Skin.SetString(nc.home.slot1,"genres,movies")',
        'Skin.SetString(nc.home.slot2,"say \\"hi\\" \\\\ there")',
        'Skin.SetBool(glowoff)']


def test_broken_retrowave_settings_take_nothing():
    assert nightcity.old_settings_builtins('<settings><setting') == []


def test_startup_takes_the_retrowave_settings_once(monkeypatch, tmp_path):
    old = tmp_path / 'addon_data' / 'skin.retrowave' / 'settings.xml'
    old.parent.mkdir(parents=True)
    old.write_text(RETROWAVE_SETTINGS)
    fake, _ = _startup_env(monkeypatch, done=True, profile=tmp_path)
    nightcity.startup()
    taken = [b for b in fake.builtins if 'menu.hide' in b or 'nc.migrated)' in b]
    assert taken == ['Skin.SetBool(nc.menu.hide.shows)', 'Skin.SetBool(nc.migrated)']
    fake.true.add('Skin.HasSetting(nc.migrated)')
    fake.builtins.clear()
    nightcity.startup()
    assert not [b for b in fake.builtins if 'menu.hide' in b or 'nc.migrated)' in b]


def test_startup_without_retrowave_marks_nothing_to_take(monkeypatch):
    fake, _ = _startup_env(monkeypatch, done=True)
    nightcity.startup()
    assert 'Skin.SetBool(nc.migrated)' in fake.builtins


def test_startup_drops_the_unwatched_rows_once(monkeypatch):
    """Startup turns slots of the dropped Unwatched section into new movies or new episodes,
    unwatched only, once (nc.migrated.unwatched)."""
    fake, _ = _startup_env(monkeypatch, done=True)
    fake.labels.update({'Skin.String(nc.home.slot3)': 'toprated', 'Skin.String(nc.home.slot6)': 'unwatched',
                        'Skin.String(nc.home.slot6.opt)': 'shows', 'Skin.String(nc.movies.slot5)': 'unwatched'})
    nightcity.startup()
    writes = [b for b in fake.builtins if b.startswith('Skin.SetString(nc.') or 'nc.migrated.unwatched' in b]
    assert writes == ['Skin.SetString(nc.home.slot6,newepisodes)', 'Skin.SetString(nc.home.slot6.opt,unwatched)',
                      'Skin.SetString(nc.movies.slot5,none)', 'Skin.SetString(nc.movies.slot5.opt,)',
                      'Skin.SetBool(nc.migrated.unwatched)']
    fake.true.add('Skin.HasSetting(nc.migrated.unwatched)')
    fake.builtins.clear()
    nightcity.startup()
    assert not [b for b in fake.builtins if 'slot' in b or 'unwatched' in b]


def test_startup_signals_ready(monkeypatch):
    fake, window = _startup_env(monkeypatch)
    nightcity.startup()
    assert 'Skin.SetBool(nc.selectaction.done)' in fake.builtins
    assert window.props == {'nc.startup.ready': '1'}


def test_startup_signals_ready_when_already_done(monkeypatch):
    _, window = _startup_env(monkeypatch, done=True)
    nightcity.startup()
    assert window.props == {'nc.startup.ready': '1'}


def test_startup_signals_ready_after_an_error(monkeypatch):
    """Startup waits for the flag: a failing setting must not keep it up until the timeout."""
    _, window = _startup_env(monkeypatch, rpc_error=True)
    try:
        nightcity.startup()
    except RuntimeError:
        pass
    assert window.props == {'nc.startup.ready': '1'}


# Home pages: catalogue, defaults and the section dialog

def test_catalogue_per_page():
    keys = {page: [key for key, _ in sections] for page, sections in nightcity.CATALOGUE.items()}
    assert keys == {
        'home': ['continue', 'nextup', 'combo', 'newmovies', 'newepisodes', 'genres', 'random',
                 'toprated', 'favourites', 'trending', 'recent', 'custom'],
        'movies': ['continue', 'newmovies', 'random', 'toprated', 'genres', 'sets', 'trending', 'custom'],
        'shows': ['nextup', 'combo', 'newepisodes', 'inprogress', 'genres', 'trending', 'custom'],
        # today's fixed rows of the Music and Music videos pages, now in slots
        'music': ['newalbums', 'playedalbums', 'randomalbums', 'artists', 'musicgenres'],
        'musicvideos': ['newmusicvideos', 'mvunwatched', 'mvartists', 'moreby', 'musicgenres'],
    }
    # a genre row of the media pages: tabs first, so tabs is the default
    assert [value for value, _ in dict(nightcity.CATALOGUE['music'])['musicgenres']] == ['tabs', 'cards']
    assert nightcity.default_slots('musicvideos')[:5] == ['newmusicvideos', 'mvunwatched', 'mvartists', 'moreby', 'musicgenres']
    assert nightcity.default_slots('music')[:5] == ['newalbums', 'playedalbums', 'randomalbums', 'artists', 'musicgenres']
    assert 'unwatched' not in nightcity.SECTIONS  # new movies and new episodes have it as option
    options = {key: [value for value, _ in opts] for key, opts in nightcity.CATALOGUE['home']}
    assert options['continue'] == ['both', 'movies', 'shows']
    assert options['combo'] == ['both', 'shows']  # next up is shows only: no movies alone
    assert options['recent'] == ['both', 'movies', 'shows']
    assert options['newmovies'] == options['random'] == ['all', 'unwatched']
    assert options['genres'] == options['toprated'] == options['trending'] == ['movies', 'shows']
    assert options['nextup'] == options['favourites'] == []
    for page, sections in nightcity.CATALOGUE.items():
        for key, _ in sections:
            assert key in nightcity.SECTIONS, (page, key)


def _xsp(path):
    prefix = 'videodb://tvshows/titles/?xsp='
    assert path.startswith(prefix)
    return json.loads(urllib.parse.unquote(path[len(prefix):]))


def test_combo_next_up_leaves_out_shows_with_a_started_episode():
    """The combo row (continue watching + next up): a show whose episode stands in the continue
    part already would open that same episode (pick_next_episode), so next up leaves it out."""
    rules = [{'field': 'inprogress', 'operator': 'true', 'value': []}]
    assert _xsp(nightcity.combo_nextup_path([])) == {
        'type': 'tvshows', 'rules': {'and': rules}, 'order': {'method': 'lastplayed', 'direction': 'descending'},
        'limit': 25}
    xsp = _xsp(nightcity.combo_nextup_path(['Kdev Show', 'A & "B" #1?']))
    assert xsp['rules']['and'] == rules + [{'field': 'title', 'operator': 'isnot', 'value': ['Kdev Show', 'A & "B" #1?']}]
    # the same order and limit as next up alone (playlists/WidgetContinueShows.xsp)
    playlist = (ROOT / 'playlists' / 'WidgetContinueShows.xsp').read_text()
    assert '<limit>25</limit>' in playlist and '<order direction="descending">lastplayed</order>' in playlist


def test_started_shows():
    episodes = [{'showtitle': 'B', 'resume': {'position': 12.0}}, {'showtitle': 'A', 'resume': {'position': 0}},
                {'showtitle': 'B', 'resume': {'position': 3.0}}, {'showtitle': 'C', 'resume': {'position': 1.0}}, {}]
    assert nightcity.started_shows(episodes) == ['B', 'C']


def test_combo_sets_the_next_up_path(monkeypatch):
    window = FakeWindow()
    calls = []
    monkeypatch.setattr(nightcity, '_home', lambda: window)

    def rpc(method, **params):
        calls.append((method, params))
        return {'episodes': [{'showtitle': 'Kdev Show', 'resume': {'position': 30.0}}]}
    monkeypatch.setattr(nightcity, '_rpc', rpc)
    nightcity.combo()
    assert calls == [('VideoLibrary.GetEpisodes', {'filter': {'field': 'inprogress', 'operator': 'true', 'value': ''},
                                                   'properties': ['showtitle', 'resume']})]
    assert window.props[nightcity.COMBO_NEXTUP] == nightcity.combo_nextup_path(['Kdev Show'])


def test_combo_keeps_an_unchanged_path(monkeypatch):
    """A new path reloads the row: only when it changes."""
    window = FakeWindow()
    window.props[nightcity.COMBO_NEXTUP] = nightcity.combo_nextup_path([])
    window.setProperty = lambda key, value: pytest.fail('set again')
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: {'limits': {'total': 0}})
    nightcity.combo()


def test_default_slots_are_todays_rows():
    """On Deck (continue watching and next up in one row) leads home and shows."""
    assert nightcity.default_slots('home') == ['combo', 'newmovies', 'newepisodes'] + ['none'] * 9
    assert nightcity.default_slots('movies') == ['newmovies', 'continue', 'genres'] + ['none'] * 9
    assert nightcity.default_slots('shows') == ['combo', 'newepisodes'] + ['none'] * 10


def test_slot_values_hide_the_old_unwatched_row():
    """A slot that still holds the dropped section is an empty slot (a hidden placeholder)."""
    raw = [('', ''), ('unwatched', 'shows')] + [('', '')] * 6
    assert nightcity.slot_values('home', raw)[1] == ('none', '')


def raw_slots(*pairs):
    return list(pairs) + [('', '')] * (8 - len(pairs))


@pytest.mark.parametrize('opt,key', [('', 'newmovies'), ('movies', 'newmovies'), ('both', 'newmovies'),
                                     ('shows', 'newepisodes')])
def test_unwatched_on_home_becomes_new_unwatched_only(opt, key):
    """Unwatched (movies, the first option, or both) becomes new movies, unwatched only; its
    shows option new episodes. The page's other row of that section is elsewhere."""
    raw = raw_slots(('', ''), ('toprated', 'movies'), ('favourites', ''), ('', ''), ('unwatched', opt))
    assert nightcity.unwatched_writes('home', raw) == {5: (key, 'unwatched')}


@pytest.mark.parametrize('page,key', [('movies', 'newmovies'), ('shows', 'newepisodes')])
def test_unwatched_on_its_page_becomes_new_unwatched_only(page, key):
    raw = raw_slots(('trending', ''), ('none', ''), ('genres', ''), ('none', ''), ('unwatched', ''))
    assert nightcity.unwatched_writes(page, raw) == {5: (key, 'unwatched')}


def test_unwatched_next_to_its_new_row_goes():
    """A page shows a section once: next to new movies or new episodes the row just goes."""
    raw = raw_slots(('', ''), ('', ''), ('', ''), ('', ''), ('unwatched', 'both'))
    assert nightcity.unwatched_writes('home', raw) == {5: ('none', '')}
    raw = raw_slots(('newmovies', ''), ('continue', ''), ('unwatched', ''), ('genres', ''))
    assert nightcity.unwatched_writes('movies', raw) == {3: ('none', '')}  # the settings filled it


@pytest.mark.parametrize('page', ['home', 'movies', 'shows'])
def test_defaults_need_no_writes(page):
    """Who never changed a slot follows the new defaults: the unwatched row goes, the rows after it
    move up."""
    assert nightcity.unwatched_writes(page, raw_slots()) == {}


def test_empty_slots_follow_the_new_defaults():
    """Only slots set to Unwatched change: an empty slot follows the defaults, also where they
    changed (On Deck on home and shows), and nothing is written for it."""
    assert nightcity.unwatched_writes('movies', raw_slots(('', ''), ('', ''), ('', ''), ('toprated', ''))) == {}
    assert nightcity.unwatched_writes('shows', raw_slots(('', ''), ('', ''), ('genres', ''))) == {}


def test_slot_values_fill_defaults():
    raw = [('', ''), ('none', ''), ('toprated', 'shows'), ('bogus', 'x')] + [('', '')] * 4
    slots = nightcity.slot_values('home', raw)
    assert slots[:4] == [('combo', ''), ('none', ''), ('toprated', 'shows'), ('none', '')]
    assert slots[4:] == [('none', '')] * 4


def home_slots():
    return nightcity.slot_values('home', [('', '')] * 8)


def test_section_rows_mark_the_slot_of_a_genre_row():
    slots = home_slots()
    slots[4] = ('genres', '')
    rows = nightcity.section_rows('home', slots, 1)
    assert rows[0] == ('none', None) and rows[-1] == ('move', None)
    assert {key: used for key, used in rows if used} == {'genres': 5}
    assert dict(nightcity.section_rows('home', slots, 5))['genres'] is None  # the slot itself
    assert [k for k, _ in rows[1:-1]] == [k for k, _ in nightcity.CATALOGUE['home']]


def test_pick_free_section_resets_option():
    slots = home_slots()
    slots[0] = ('continue', 'shows')
    assert nightcity.apply_pick(slots, 1, 'favourites') == {1: ('favourites', '')}


def test_a_section_fits_on_several_slots():
    """Random movies twice, all and unwatched, or twice the same: the other slot stays."""
    slots = home_slots()
    slots[3] = ('random', 'unwatched')
    assert nightcity.apply_pick(slots, 5, 'random') == {5: ('random', '')}
    assert nightcity.apply_pick(slots, 6, 'newmovies') == {6: ('newmovies', '')}


def test_a_genre_row_swaps():
    """Its tabs are there once per page."""
    slots = home_slots()
    slots[0], slots[2] = ('continue', 'movies'), ('genres', 'shows')
    assert nightcity.apply_pick(slots, 1, 'genres') == {1: ('genres', 'shows'), 3: ('continue', 'movies')}
    assert nightcity.apply_pick(slots, 6, 'genres') == {6: ('genres', 'shows'), 3: ('none', '')}


def test_pick_empty_and_same():
    slots = home_slots()
    assert nightcity.apply_pick(slots, 2, 'none') == {2: ('none', '')}
    assert nightcity.apply_pick(slots, 2, 'newmovies') == {}
    assert nightcity.apply_pick(slots, 5, 'none') == {}



def test_chain_paths():
    """Pages pushed into TMDb Helper's window manager: library items by database id (the manager
    builds them itself, no script.skinvariables needed), others by TMDb id."""
    assert nightcity.chain_path('episode', 7) == 'plugin://script.skinvariables/?info=get_dbitem_episode_details&dbid=7'
    assert nightcity.chain_path('movie', '3') == 'plugin://script.skinvariables/?info=get_dbitem_movie_details&dbid=3'


class ChainWindow(FakeWindow):
    def __init__(self, running):
        super().__init__()
        if running:
            self.props['TMDbHelper.Instance'] = 'True'

    def getProperty(self, key):
        return self.props.get(key, '')

    def clearProperty(self, key):
        self.props.pop(key, None)


def test_chain_running():
    assert nightcity.chain_running(ChainWindow(True))
    assert not nightcity.chain_running(ChainWindow(False))


def test_next_episode_joins_a_running_chain(monkeypatch):
    """While the manager runs it owns the info dialog: the episode goes onto its stack instead of
    a second info dialog of our own."""
    window = ChainWindow(True)
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: {'episodes': [
        {'episodeid': 9, 'season': 1, 'episode': 1, 'playcount': 0, 'resume': {}, 'file': 'f', 'title': 't'}]})
    monkeypatch.setitem(__import__('sys').modules, 'xbmcgui', None)  # Dialog().info must not run
    nightcity.next_episode('4')
    assert window.props['TMDbHelper.Path.To.Add'] == nightcity.chain_path('episode', 9)


def test_return_after_stop_leaves_a_running_chain_alone(monkeypatch):
    """After playback the script reopens the episode's info page, not while a chain runs."""
    window = ChainWindow(True)
    fake = FakeXbmc({nightcity.RETURN_WINDOWS}, {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_wait', lambda condition, timeout=5.0: True)
    opened = []
    monkeypatch.setattr(nightcity, '_episode_info', opened.append)
    monkeypatch.setattr(nightcity, '_claim_info', lambda: None)
    monkeypatch.setattr(nightcity, '_log', lambda message: None)

    class Done:
        last = 5

        def tick(self, *args):
            return 'done'
    monkeypatch.setattr(nightcity, 'EpisodeFollower', lambda dbid: Done())

    class Monitor:
        def waitForAbort(self, timeout):
            return False
    assert not nightcity._follow(5, Monitor(), type('P', (), {'stopped': True})(), window)
    assert opened == []


def test_return_after_stop_also_from_the_library_window():
    """An episode picked in All shows (the library window 1110, a custom window) plays from the
    info page above it: after the stop that window is in front, and the info page comes back
    there as over Home or the video window."""
    assert 'Window.IsActive({})'.format(nightcity.LIB_WINDOW) in nightcity.RETURN_WINDOWS
    assert 'Window.IsActive(home)' in nightcity.RETURN_WINDOWS
    assert 'Window.IsActive(videos)' in nightcity.RETURN_WINDOWS


def test_play_ends_a_running_chain_first(monkeypatch):
    """Play on a page of the chain asks the manager to exit and waits until it has, so the info
    dialog it closes is not mistaken for a Back press."""
    window = ChainWindow(True)
    calls = []
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', FakeXbmc(set(), {}))

    def wait(condition, timeout=5.0):
        calls.append(('wait', condition))
        if 'TMDbHelper.Instance' in condition:
            assert window.props.get('TMDbHelper.Command') == 'exit'
        return False  # playback never starts in the test
    monkeypatch.setattr(nightcity, '_wait', wait)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: calls.append((method, params)))
    monkeypatch.setattr(nightcity, '_log', lambda message: None)
    nightcity.play('movie', '3', 'resume')
    assert calls[0] == ('wait', 'String.IsEmpty(Window(Home).Property(TMDbHelper.Instance))')
    assert calls[1][0] == 'Player.Open'


@pytest.mark.parametrize('back,returns', [('', True), ('home', False)])
def test_play_of_an_episode_from_home_stays_home(monkeypatch, back, returns):
    """From its info page an episode's page comes back after playback; from the buttons of a still
    spotlight on Home (back 'home') Home stays, the following episodes are queued all the same."""
    window = ChainWindow(False)
    calls = []
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', FakeXbmc(set(), {}))
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: calls.append(method))
    monkeypatch.setattr(nightcity, '_wait_for_video', lambda: True)
    monkeypatch.setattr(nightcity, '_queue_following', lambda dbid: calls.append('queue'))
    monkeypatch.setattr(nightcity, '_return_to_episode', lambda dbid: calls.append('return'))
    nightcity.play('episode', '4', 'resume', back)
    assert calls == ['Player.Open', 'queue'] + (['return'] if returns else [])


def test_startup_switches_chapter_thumbnails_on_once(monkeypatch):
    """The chapter row shows thumbnails only with Kodi's setting myvideos.extractchapterthumbs;
    switched on once, a user who turns it off again keeps it off."""
    fake = FakeXbmc(set(), {})
    calls = []
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: FakeWindow())
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: calls.append(params))
    monkeypatch.setattr(nightcity, 'home_keymap', lambda: None)
    monkeypatch.setattr(nightcity, 'take_old_settings', lambda: None)
    monkeypatch.setattr(nightcity, 'news_at_start', lambda known: None)
    nightcity.startup()
    assert {'setting': 'myvideos.extractchapterthumbs', 'value': True} in calls
    assert 'Skin.SetBool(nc.chapterthumbs.done)' in fake.builtins
    fake = FakeXbmc({'Skin.HasSetting(nc.selectaction.done)', 'Skin.HasSetting(nc.chapterthumbs.done)'}, {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    calls.clear()
    nightcity.startup()
    assert calls == []


def test_home_keymap_maps_every_home_key():
    """Kodi's own Home keys: homepage on keyboards, IR and Bluetooth remotes, rootmenu on CEC and
    MCE remotes. Global only: window sections (the player's rootmenu = OSD) keep theirs."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.HOME_KEYMAP)
    assert root.find('global/keyboard/homepage').text == 'ActivateWindow(1160)'
    assert root.find('global/remote/rootmenu').text == 'ActivateWindow(1160)'
    assert [w.tag for w in root] == ['global']


def test_home_keymap_long_press_opens_the_quick_menu():
    """Home held: Kodi's power menu, which the skin turns into its quick menu (and closes it when
    it is open). Kodi knows long presses only in the keyboard section (keyboards, IR and Bluetooth
    remotes); a short press then acts when the key is released."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.HOME_KEYMAP)
    held = [k for k in root.find('global/keyboard') if k.get('mod') == 'longpress']
    assert [(k.tag, k.text) for k in held] == [(key, 'ActivateWindow(shutdownmenu)')
                                               for key in ('homepage', 'browser_home', 'home')]
    short = [k for k in root.find('global/keyboard') if k.get('mod') is None]
    assert [(k.tag, k.text) for k in short] == [('homepage', 'ActivateWindow(1160)'),
                                                ('browser_home', 'ActivateWindow(1160)')]


def test_home_keymap_loads_before_the_users_own():
    """Kodi loads userdata keymaps in name order, later ones win: the user's own keymaps
    (keymap editor: gen.xml) override the skin's."""
    name = nightcity.HOME_KEYMAP_NAME
    assert name < 'gen.xml' and name < 'keyboard.xml' and name < 'remote.xml'


@pytest.mark.parametrize('off, before, after, changed', [
    (False, None, 'map', True), (False, 'map', 'map', False), (False, 'old', 'map', True),
    (True, 'map', None, True), (True, None, None, False)])
def test_write_home_keymap(tmp_path, off, before, after, changed):
    """Writes the keymap unless switched off, removes it when off, and reports a change only
    when the file changed (Kodi then reloads its keymaps)."""
    path = tmp_path / 'keymaps' / nightcity.HOME_KEYMAP_NAME
    content = {'map': nightcity.HOME_KEYMAP, 'old': '<keymap/>'}
    if before:
        path.parent.mkdir()
        path.write_text(content[before])
    assert nightcity.write_home_keymap(str(path), off) == changed
    assert (path.read_text() if path.exists() else None) == (content[after] if after else None)


@pytest.mark.parametrize('off', [False, True])
def test_home_keymap_reloads_keymaps_on_change(monkeypatch, tmp_path, off):
    import types
    ran = []
    xbmc = types.SimpleNamespace(getCondVisibility=lambda c: off, executebuiltin=ran.append)
    xbmcvfs = types.SimpleNamespace(translatePath=lambda p: str(tmp_path / p.split('//')[1]))
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', xbmc)
    monkeypatch.setitem(__import__('sys').modules, 'xbmcvfs', xbmcvfs)
    if off:
        (tmp_path / 'profile' / 'keymaps').mkdir(parents=True)
        (tmp_path / 'profile' / 'keymaps' / nightcity.HOME_KEYMAP_NAME).write_text('x')
    nightcity.home_keymap()
    assert ran == ['Action(reloadkeymaps)']
    nightcity.home_keymap()
    assert ran == ['Action(reloadkeymaps)']


def test_home_keymap_removes_the_keymaps_of_retrowave(monkeypatch, tmp_path):
    """The skin was skin.retrowave before: its keymaps outlive it in the profile and would map
    the same keys again."""
    import types
    ran = []
    xbmc = types.SimpleNamespace(getCondVisibility=lambda c: False, executebuiltin=ran.append)
    xbmcvfs = types.SimpleNamespace(translatePath=lambda p: str(tmp_path / p.split('//')[1]))
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', xbmc)
    monkeypatch.setitem(__import__('sys').modules, 'xbmcvfs', xbmcvfs)
    keymaps = tmp_path / 'profile' / 'keymaps'
    keymaps.mkdir(parents=True)
    for name in ('0_skin.retrowave.xml', '0_skin.retrowave.back.xml', 'keyboard.xml'):
        (keymaps / name).write_text('x')
    nightcity.home_keymap()
    assert sorted(p.name for p in keymaps.iterdir()) == sorted(
        [nightcity.HOME_KEYMAP_NAME, nightcity.BACK_KEYMAP_NAME, 'keyboard.xml'])
    assert ran == ['Action(reloadkeymaps)']


def test_back_keymap_turns_previous_menu_into_back_on_info_pages():
    """Esc, a gamepad's back button and a right click send PreviousMenu, which <onback> never
    sees. On info pages they are Back."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.BACK_KEYMAP)
    # the library grid: test_library_bar.py; the player's chapter and cast rows: Back held only
    assert [w.tag for w in root] == ['movieinformation', 'videobookmarks', 'videoosd', 'window1141', 'window1110', 'home', 'music',
                                     'videos', 'fullscreenvideo', 'fullscreenlivetv'] + SETTINGS_WINDOWS
    keys = {(device.tag, key.tag, key.get('mod')): key.text for device in root.find('movieinformation') for key in device}
    assert {k: v for k, v in keys.items() if not k[2] and 'play_key' not in v} == {
        ('keyboard', 'escape', None): 'Back', ('gamepad', 'back', None): 'Back', ('mouse', 'rightclick', None): 'Back'}
    name = nightcity.BACK_KEYMAP_NAME
    assert name < 'gen.xml' and name < 'keyboard.xml' and name != nightcity.HOME_KEYMAP_NAME


def test_back_keymap_long_back_goes_back_to_where_the_browsing_started():
    """Back held on an info page: back to where a TMDb chain started (back_to_start). Kodi knows
    long presses only in the keyboard section: backspace (keyboards, IR remotes on Linux),
    browser_back (remotes), escape."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.BACK_KEYMAP)
    held = {(device.tag, key.tag): key.text for device in root.find('movieinformation') for key in device
            if key.get('mod') == 'longpress'}
    assert held == {('keyboard', k): 'NotifyAll(nightcity,back_to_start)' for k in ('backspace', 'browser_back', 'escape')}
    assert nightcity.COMMANDS['back_to_start'] is nightcity.back_to_start


@pytest.mark.parametrize('window', ['videobookmarks', 'window1141'])
def test_back_keymap_long_back_in_the_player_rows(window):
    """Back held in the player's chapter row (videobookmarks) and cast row (1141) goes back to
    the player's controls as from a chain started there. Without a section of their own Kodi took
    the global long press (Back, or none for backspace): one step up, like a single Back. Only
    the long presses: a single press keeps Kodi's own mapping, one row up."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.BACK_KEYMAP)
    keys = {(device.tag, key.tag, key.get('mod')): key.text for device in root.find(window) for key in device}
    held = {('keyboard', k, 'longpress'): 'NotifyAll(nightcity,back_to_start)' for k in ('backspace', 'browser_back', 'escape')}
    # Esc in the chapter panel is Back: on the panel's stand-in for its button Back closes the OSD
    assert keys == ({**held, ('keyboard', 'escape', None): 'Back'} if window == 'videobookmarks' else held)


def test_back_keymap_in_the_player_controls():
    """Back in a panel of the controls goes back onto its button (<onback>, VideoOSD.xml), so
    Esc, a gamepad's back and a right click are Back there too, as on info pages (they send
    PreviousMenu, which <onback> never sees). Back held keeps closing the controls from anywhere
    in them: a long press with no mapping of its own came as a plain Back."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.BACK_KEYMAP)
    keys = {(device.tag, key.tag, key.get('mod')): key.text for device in root.find('videoosd') for key in device}
    held = {('keyboard', k, 'longpress'): 'Dialog.Close(videoosd)' for k in ('backspace', 'browser_back', 'escape')}
    assert keys == {**held, ('keyboard', 'escape', None): 'Back', ('gamepad', 'back', None): 'Back',
                    ('mouse', 'rightclick', None): 'Back'}


@pytest.mark.parametrize('window', ['home', 'movieinformation', 'window1110'])
def test_play_key_starts_the_focused_title(window):
    """OK shows, Play starts (DESIGN.md): on Home, info pages and the library window a remote's
    Play (remote.xml: PlayPause), a keyboard's play/pause media key and P go to play_key, which
    knows the key Kodi would have sent."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.BACK_KEYMAP)
    keys = {(device.tag, key.tag, key.get('mod')): key.text for device in root.find(window) for key in device
            if 'play_key' in key.text}
    assert keys == {('keyboard', 'p', None): 'NotifyAll(nightcity,play_key:play)',
                    ('keyboard', 'play_pause', None): 'NotifyAll(nightcity,play_key:playpause)',
                    ('remote', 'play', None): 'NotifyAll(nightcity,play_key:playpause)'}
    assert nightcity.COMMANDS['play_key'] is nightcity.play_key
    assert set(nightcity.KODI_PLAY_ACTIONS) == {'play', 'playpause'}


def test_play_key_keeps_the_keys_over_the_video():
    """The player's own sections keep Kodi's play/pause: only cards and info pages take them."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.back_keymap(True))
    taken = {w.tag for w in root if any('play_key' in (key.text or '') for device in w for key in device)}
    assert taken == set(nightcity.PLAY_KEY_WINDOWS)


@pytest.mark.parametrize('item, choice', [
    (('movie', '7', 'videodb://movies/titles/7', False), ('play', 'movie', 7)),
    (('episode', '12', '/media/e.mkv', False), ('play', 'episode', 12)),
    (('tvshow', '3', 'videodb://tvshows/titles/3/', True), ('next', 'tvshow', 3)),
    (('season', '5', 'videodb://tvshows/titles/3/1/', True), ('next', 'season', 5)),
    # no library copy: the file itself, a folder (a person, a set without an id) not
    (('movie', '', 'plugin://plugin.video.themoviedb.helper/?info=play', False),
     ('file', 'plugin://plugin.video.themoviedb.helper/?info=play')),
    (('', '', 'plugin://plugin.video.jellyfin/?mode=play&id=1', False), ('file', 'plugin://plugin.video.jellyfin/?mode=play&id=1')),
    (('', '', 'plugin://plugin.video.themoviedb.helper/?info=details&type=person', True), None),
    (('set', '', 'videodb://movies/sets/2/', True), None),
    (('', '', '', False), None),
])
def test_play_key_choice(item, choice):
    assert nightcity.play_key_choice(*item) == choice


def test_play_key_quotes_the_path():
    assert nightcity._quoted('plugin://x/?a="b"\\c') == '"plugin://x/?a=\\"b\\"\\\\c"'


def test_ok_held_on_home_is_kodis():
    """OK on Home's movies and shows tabs opens all of them (Includes_Home.xml): the skin takes
    no long press of OK on Home, Kodi's own mapping (the context menu) stays."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.BACK_KEYMAP)
    keys = {key.tag for device in root.find('home') for key in device}
    assert not keys & {'return', 'enter'}
    assert 'home_ok_held' not in nightcity.COMMANDS and not hasattr(nightcity, 'home_ok_held')


SETTINGS_WINDOWS = ['settings', 'systemsettings', 'servicesettings', 'playersettings', 'mediasettings',
                    'interfacesettings', 'pvrsettings', 'gamesettings', 'profiles', 'skinsettings', 'systeminfo',
                    'addonbrowser', 'addonsettings', 'addoninformation', 'eventlog']
BACK_KEYS = ('backspace', 'browser_back', 'escape')


@pytest.mark.parametrize('window', SETTINGS_WINDOWS + ['home'])
def test_back_held_in_the_settings_is_one_command(window):
    """Back held in Kodi's settings, however deep, and on Home (its settings page): back to where
    the quick menu's settings link was chosen (settings_return)."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.BACK_KEYMAP)
    keys = {(device.tag, key.tag, key.get('mod')): key.text for device in root.find(window) for key in device}
    held = {k: v for k, v in keys.items() if k[1] in BACK_KEYS}
    assert held == {('keyboard', k, 'longpress'): 'NotifyAll(nightcity,settings_return:{})'.format(k) for k in BACK_KEYS}
    assert nightcity.COMMANDS['settings_return'] is nightcity.settings_return


def _settings_return(monkeypatch, key, origin, true=(), item='', reopened=None):
    fake = FakeXbmc(set(true), {})
    window = FakeWindow()
    window.clearProperty = lambda k: window.props.pop(k, None)
    if origin:
        window.props['nc.settings.from'] = origin
    if item:
        window.props['nc.settings.info'] = item
    if reopened is not None:
        monkeypatch.setattr(nightcity, '_wait', lambda condition, timeout=5.0: reopened.append(('wait', condition)))
        monkeypatch.setattr(nightcity, 'music_info', lambda kind, dbid: reopened.append(('music_info', kind, dbid)))
        monkeypatch.setattr(nightcity, 'info', lambda kind, dbid: reopened.append(('info', kind, dbid)))
        monkeypatch.setattr(nightcity, '_episode_info', lambda dbid: reopened.append(('episode', dbid)))
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    nightcity.settings_return(key)
    return fake.builtins, window.props


ON_SETTINGS_PAGE = ('Window.IsActive(home)', 'String.IsEqual(Window(Home).Property(nc.page),system)')


def test_back_held_goes_back_to_the_home_page_and_focus_it_came_from(monkeypatch):
    done, props = _settings_return(monkeypatch, 'backspace', 'home|movies|9102')
    assert done == ['Dialog.Close(all,true)', 'ActivateWindow(home)', 'SetProperty(nc.page,movies,home)',
                    'SetFocus(9102)']
    assert 'nc.settings.from' not in props


def test_back_held_on_the_settings_page_of_home_goes_back_too(monkeypatch):
    done, _ = _settings_return(monkeypatch, 'escape', 'home|movies|9102', ON_SETTINGS_PAGE)
    assert done[0] == 'Dialog.Close(all,true)' and 'SetFocus(9102)' in done


def test_back_goes_back_to_the_album_page_over_the_music_page(monkeypatch):
    """Seen on the box: an album's page over the Music page, the quick menu, Settings, Back."""
    reopened = []
    done, props = _settings_return(monkeypatch, 'back', 'home|music|9002', ON_SETTINGS_PAGE, 'album|7', reopened)
    assert done == ['Dialog.Close(all,true)', 'ActivateWindow(home)', 'SetProperty(nc.page,music,home)',
                    'SetFocus(9002)']
    assert reopened[0][0] == 'wait' and 'Window.IsActive(home)' in reopened[0][1]
    assert reopened[1:] == [('music_info', 'album', '7')]
    assert 'nc.settings.from' not in props and 'nc.settings.info' not in props


@pytest.mark.parametrize('item, call', [('movie|3', ('info', 'movie', '3')), ('episode|12', ('episode', 12)),
                                        ('artist|2', ('music_info', 'artist', '2'))])
def test_back_opens_the_info_page_again_over_the_window_under_it(monkeypatch, item, call):
    reopened = []
    _settings_return(monkeypatch, 'backspace', 'library|movies', (), item, reopened)
    assert 'Window.IsActive(1110)' in reopened[0][1]
    assert reopened[1:] == [call]


@pytest.mark.parametrize('item', ['tvshow|4', 'album|', '|', 'movie|x'])
def test_back_leaves_out_an_info_page_it_cannot_open_again(monkeypatch, item):
    reopened = []
    _settings_return(monkeypatch, 'backspace', 'music|musicdb://albums/', (), item, reopened)
    assert reopened == []


def test_back_to_the_video_opens_no_info_page(monkeypatch):
    reopened = []
    done, _ = _settings_return(monkeypatch, 'backspace', 'player', ['Player.HasVideo'], 'movie|3', reopened)
    assert done[-1] == 'ActivateWindow(fullscreenvideo)' and reopened == []


def _settings_open(monkeypatch, origin, true=(), focus=9853):
    fake = FakeXbmc(set(true), {'$VAR[SettingsFrom]': origin})
    window = FakeWindow()
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: window)

    class HomeWindow:
        def __init__(self, wid):
            assert wid == 10000

        def getFocusId(self):
            if focus is None:
                raise RuntimeError('No control in this window has focus')
            return focus
    gui = __import__('types').SimpleNamespace(Window=HomeWindow)
    monkeypatch.setitem(__import__('sys').modules, 'xbmcgui', gui)
    nightcity.settings_open()
    return fake.builtins, window.props


def test_settings_open_takes_homes_focus_under_the_menu_dialog(monkeypatch):
    """The menu over an album's page on Home: nc.quick.from is stale there (it was Search's tab on
    the box), Home's own focus is the way back."""
    done, props = _settings_open(monkeypatch, 'home|music|9105', ['Window.IsActive(1170)'])
    assert props['nc.settings.from'] == 'home|music|9853'
    assert done == ['Dialog.Close(1170,true)', 'SetProperty(nc.go,system,home)', 'ActivateWindow(1160)']


def test_settings_open_keeps_the_panels_way_back_on_home(monkeypatch):
    """Home's own quick menu panel: no dialog, nc.quick.from is where the panel was entered from."""
    _, props = _settings_open(monkeypatch, 'home|movies|9102')
    assert props['nc.settings.from'] == 'home|movies|9102'


def test_settings_open_without_a_focus_on_home(monkeypatch):
    _, props = _settings_open(monkeypatch, 'home|music|9105', ['Window.IsActive(1170)'], None)
    assert props['nc.settings.from'] == 'home|music|'


def test_settings_open_keeps_other_windows_as_they_are(monkeypatch):
    _, props = _settings_open(monkeypatch, 'music|musicdb://albums/1/', ['Window.IsActive(1170)'])
    assert props['nc.settings.from'] == 'music|musicdb://albums/1/'


def test_back_held_goes_back_to_the_library(monkeypatch):
    done, _ = _settings_return(monkeypatch, 'backspace', 'library|tvshows')
    assert done == ['Dialog.Close(all,true)', 'SetProperty(nc.library,tvshows,home)', 'ActivateWindow(1110)']


@pytest.mark.parametrize('kind, window', [('videos', 'Videos'), ('music', 'Music')])
def test_back_held_goes_back_to_the_folder(monkeypatch, kind, window):
    path = 'videodb://movies/genres/12/?xsp={"a":1,"b":2}'
    done, _ = _settings_return(monkeypatch, 'backspace', '{}|{}'.format(kind, path))
    assert done == ['Dialog.Close(all,true)', 'ActivateWindow({},"{}",return)'.format(window, path)]


def test_back_held_goes_back_to_the_video(monkeypatch):
    done, _ = _settings_return(monkeypatch, 'backspace', 'player', ['Player.HasVideo'])
    assert done == ['Dialog.Close(all,true)', 'ActivateWindow(fullscreenvideo)']


def test_back_held_goes_home_when_the_video_ended(monkeypatch):
    done, _ = _settings_return(monkeypatch, 'backspace', 'player')
    assert done == ['Dialog.Close(all,true)', 'ActivateWindow(home)']


@pytest.mark.parametrize('key, kodi', [('escape', ['Action(Back)']), ('browser_back', ['ActivateWindow(Home)']),
                                       ('backspace', [])])
def test_back_held_without_a_way_back_is_kodis(monkeypatch, key, kodi):
    """Settings not opened from the quick menu: what Kodi's own keymap does with the long press."""
    done, _ = _settings_return(monkeypatch, key, '')
    assert done == kodi


@pytest.mark.parametrize('key, kodi', [('escape', ['Action(Back)']), ('browser_back', ['ActivateWindow(Home)']),
                                       ('backspace', ['ActivateWindow(ShutdownMenu)'])])
def test_back_held_on_another_page_of_home_is_kodis(monkeypatch, key, kodi):
    """On Home only the settings page goes back: elsewhere Back held stays Kodi's (Home's backspace
    held opens the power menu, which the skin turns into its quick menu)."""
    done, props = _settings_return(monkeypatch, key, 'library|movies', ['Window.IsActive(home)'])
    assert done == kodi
    assert props['nc.settings.from'] == 'library|movies'


def test_keymaps_are_always_written(monkeypatch, tmp_path):
    """No setting switches them off: the Home key's keymap and the back keymap with the player keys
    (over the bare video Up does nothing, Down opens the OSD, OK pauses)."""
    import types
    xbmc = types.SimpleNamespace(getCondVisibility=lambda c: True, executebuiltin=lambda c: None)
    xbmcvfs = types.SimpleNamespace(translatePath=lambda p: str(tmp_path / p.split('//')[1]))
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', xbmc)
    monkeypatch.setitem(__import__('sys').modules, 'xbmcvfs', xbmcvfs)
    nightcity.home_keymap()
    keymaps = tmp_path / 'profile' / 'keymaps'
    assert (keymaps / nightcity.HOME_KEYMAP_NAME).read_text() == nightcity.HOME_KEYMAP
    text = (keymaps / nightcity.BACK_KEYMAP_NAME).read_text()
    video = text[text.index('<fullscreenvideo>'):text.index('</fullscreenvideo>')]
    for key in ('<up>noop</up>', '<down>OSD</down>', '<return>Pause</return>', '<select>Pause</select>'):
        assert key in video
    assert '<pageup>' not in video and '<next_track>' not in video


def test_video_start_waits_while_the_info_page_is_open():
    """Kodi can take a minute before the player even has media (a busy box, a slow server,
    a 2160p file over HTTPS and the jump to the resume point): the info page waits for the
    video as long as it is open, instead of staying over the video after 60 s."""
    assert nightcity.video_start(fullscreen=True, info_open=True, seconds=0.5) == 'up'
    assert nightcity.video_start(fullscreen=False, info_open=True, seconds=90) == 'wait'
    assert nightcity.video_start(fullscreen=True, info_open=True, seconds=90) == 'up'


def test_video_start_stops_when_the_info_page_is_closed():
    """Closed by the user (Back, another page): nothing left to close, stop waiting."""
    assert nightcity.video_start(fullscreen=False, info_open=False, seconds=2) == 'failed'


def test_video_start_gives_up_at_last():
    assert nightcity.video_start(fullscreen=False, info_open=True, seconds=nightcity.LOAD_TIMEOUT) == 'failed'
    assert nightcity.LOAD_TIMEOUT >= 300


class PropWindow:
    def __init__(self, props):
        self.props = dict(props)

    def getProperty(self, key):
        return self.props.get(key, '')

    def setProperty(self, key, value):
        self.props[key] = value

    def clearProperty(self, key):
        self.props.pop(key, None)


def test_follower_steps_aside_for_a_newer_playback(monkeypatch):
    """Every play from an info page starts a follower. An older one still following (another
    episode started meanwhile) stops as soon as a newer one took over (nc.follow): followers
    piled up, opened the info page twice at the stop and crashed Kodi (SQL "bad parameter or
    other API misuse", several interpreters at once)."""
    fake = FakeXbmc({'Player.HasMedia', 'Player.HasVideo', 'VideoPlayer.Content(episodes)'}, {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_wait', lambda condition, timeout=5.0: True)
    opened = []
    monkeypatch.setattr(nightcity, '_episode_info', opened.append)
    logs = []
    monkeypatch.setattr(nightcity, '_log', logs.append)
    window = PropWindow({'nc.follow': 'newer', 'nc.returning': '1'})
    ticks = []

    class Monitor:
        def waitForAbort(self, timeout):
            ticks.append(timeout)
            return len(ticks) > 50
    result = nightcity._follow(5, Monitor(), type('P', (), {'stopped': False})(), window, token='older')
    assert result is None
    assert len(ticks) == 1
    assert opened == []
    assert window.props['nc.returning'] == '1'  # the newer follower's
    assert any('newer playback' in line for line in logs)


def test_return_to_episode_claims_the_follow(monkeypatch):
    """The newest follower writes its token to nc.follow before it follows."""
    fake = FakeXbmc(set(), {})

    class Player:
        def __init__(self):
            pass
    fake.Player = Player
    fake.Monitor = type('Monitor', (), {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    window = PropWindow({'nc.follow': 'older'})
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    seen = []
    monkeypatch.setattr(nightcity, '_follow',
                        lambda dbid, monitor, player, home, token=None: seen.append((token, home.props['nc.follow'])))
    nightcity._return_to_episode(5)
    assert seen and seen[0][0] == seen[0][1] != 'older'


def test_the_follower_hears_the_stop_with_read_only_player_attributes(monkeypatch):
    """Kodi 22's bindings refuse to set an attribute of an xbmc.Player subclass: the stop still
    reaches the follower."""
    class ReadOnly(type):
        def __setattr__(cls, name, value):
            raise AttributeError("cannot modify read-only attribute '{}.{}'".format(cls.__qualname__, name))

    class Player(metaclass=ReadOnly):
        def __init__(self):
            pass
    fake = FakeXbmc(set(), {})
    fake.Player = Player
    fake.Monitor = type('Monitor', (), {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: PropWindow({}))
    seen = []

    def follow(dbid, monitor, player, home, token=None):
        seen.append(player.stopped)
        player.onPlayBackStopped()
        seen.append(player.stopped)
        player.onAVStarted()
        seen.append(player.stopped)
    monkeypatch.setattr(nightcity, '_follow', follow)
    nightcity._return_to_episode(5)
    assert seen == [False, True, False]


def test_follower_steps_aside_after_the_wait_for_dialogs(monkeypatch):
    """A newer playback that starts while the old follower waits for dialogs after its stop
    takes over there too: the old one does not open the info page."""
    window = PropWindow({'nc.follow': 'older'})
    fake = FakeXbmc({nightcity.RETURN_WINDOWS}, {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)

    def wait(condition, timeout=5.0):
        if 'HasActiveModalDialog' in condition:
            window.props['nc.follow'] = 'newer'
        return True
    monkeypatch.setattr(nightcity, '_wait', wait)
    opened = []
    monkeypatch.setattr(nightcity, '_episode_info', opened.append)
    monkeypatch.setattr(nightcity, '_log', lambda message: None)

    class Done:
        last = 5

        def tick(self, *args):
            return 'done'
    monkeypatch.setattr(nightcity, 'EpisodeFollower', lambda dbid: Done())

    class Monitor:
        def waitForAbort(self, timeout):
            return False
    assert nightcity._follow(5, Monitor(), type('P', (), {'stopped': True})(), window, token='older') is None
    assert opened == []


class PropWindow:
    def __init__(self, props=None):
        self.props = dict(props or {})

    def setProperty(self, key, value):
        self.props[key] = value

    def getProperty(self, key):
        return self.props.get(key, '')

    def clearProperty(self, key):
        self.props.pop(key, None)


ITEM = '7c2aa04a180f4a1528fb14b1e6632830'


def test_chapter_source_reads_jellyfin_streams():
    """JellyCon and Jellyfin for Kodi (add-on mode) play /Videos/<id>/stream or master.m3u8
    from the server; the server address may have a path."""
    assert nightcity.chapter_source(
        'http://jellyfin:8096/Videos/{}/stream?static=True&MediaSourceId=x'.format(ITEM)) == ('http://jellyfin:8096', ITEM)
    assert nightcity.chapter_source(
        'https://host.example/jf/Videos/{}/master.m3u8?a=1'.format(ITEM)) == ('https://host.example/jf', ITEM)
    assert nightcity.chapter_source('smb://nas/movies/{}.mkv'.format(ITEM)) is None
    assert nightcity.chapter_source('http://other.example/video.mp4') is None
    assert nightcity.chapter_source('') is None


def test_chapter_thumbs_count_from_zero():
    """Kodi numbers chapters from 1, the server's chapter images from 0."""
    assert nightcity.chapter_thumbs(('http://s', 'abc'), 2) == [
        'http://s/Items/abc/Images/Chapter/0', 'http://s/Items/abc/Images/Chapter/1']


def test_server_chapter_images_for_a_jellyfin_stream():
    home = PropWindow()
    asked = []
    url = 'http://jellyfin:8096/Videos/{}/stream?static=True'.format(ITEM)
    nightcity.set_chapter_thumbs(home, url, 3, lambda u: asked.append(u) or True)
    assert asked == ['http://jellyfin:8096/Items/{}/Images/Chapter/0'.format(ITEM)]  # one request
    assert home.props == {
        'nc.chapters.remote': '1',
        'nc.chapter.1': 'http://jellyfin:8096/Items/{}/Images/Chapter/0'.format(ITEM),
        'nc.chapter.2': 'http://jellyfin:8096/Items/{}/Images/Chapter/1'.format(ITEM),
        'nc.chapter.3': 'http://jellyfin:8096/Items/{}/Images/Chapter/2'.format(ITEM)}


def test_a_stream_without_server_images_gets_compact_chapters():
    """Kodi cuts no chapter thumbnails from http streams: without server images the row shows
    compact cards (nc.chapters.remote, no nc.chapter.N)."""
    home = PropWindow({'nc.chapter.1': 'old', 'nc.chapter.5': 'old'})
    nightcity.set_chapter_thumbs(home, 'http://jellyfin:8096/Videos/{}/stream'.format(ITEM), 3, lambda u: False)
    assert home.props == {'nc.chapters.remote': '1'}
    home = PropWindow()
    nightcity.set_chapter_thumbs(home, 'https://cdn.example/clip.mp4', 3, lambda u: True)
    assert home.props == {'nc.chapters.remote': '1'}


def test_local_files_keep_kodis_chapter_thumbnails():
    home = PropWindow({'nc.chapters.remote': '1', 'nc.chapter.2': 'old'})
    nightcity.set_chapter_thumbs(home, 'smb://nas/movies/a.mkv', 3, lambda u: True)
    nightcity.set_chapter_thumbs(home, '/storage/a.mkv', 3, lambda u: True)
    assert home.props == {}


def test_server_chapter_images_stop_at_the_skins_limit():
    home = PropWindow()
    nightcity.set_chapter_thumbs(home, 'http://s/Videos/{}/stream'.format(ITEM), 80, lambda u: True)
    assert sorted(k for k in home.props if k.startswith('nc.chapter.')) == sorted(
        'nc.chapter.{}'.format(n) for n in range(1, nightcity.CHAPTER_THUMBS + 1))


class PlayingXbmc(FakeXbmc):
    """FakeXbmc with a player that plays `playing['file']` (nothing: getPlayingFile raises)."""

    def __init__(self, playing, labels):
        super().__init__(set(), labels)
        outer = playing

        class Player:
            def getPlayingFile(self):
                if not outer.get('file'):
                    raise RuntimeError('Kodi is not playing any file')
                return outer['file']
        self.Player = Player


def test_chapter_images_once_per_stream(monkeypatch):
    """The OSD opens many times during one film: the server is asked once per stream."""
    url = 'http://jellyfin:8096/Videos/{}/stream?PlaySessionId=1'.format(ITEM)
    playing = {'file': url}
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', PlayingXbmc(playing, {'Player.ChapterCount': '03'}))
    asked = []
    monkeypatch.setattr(nightcity, '_image_exists', lambda u: asked.append(u) or True)
    home = PropWindow()
    nightcity.chapter_images(home)
    nightcity.chapter_images(home)
    assert len(asked) == 1
    assert home.props['nc.chapter.3'].endswith('/Images/Chapter/2')
    playing['file'] = url.replace('=1', '=2')  # played again: a new session
    nightcity.chapter_images(home)
    assert len(asked) == 2
    playing['file'] = ''  # playback ended
    nightcity.chapter_images(home)
    assert len(asked) == 2


# --- the skin service: one interpreter for all of the skin's commands -------------------------

def test_skin_message_is_a_command_with_args():
    """NotifyAll(nightcity,play:movie:12:resume) arrives as method Other.play:movie:12:resume."""
    assert nightcity.parse_message('nightcity', 'Other.play:movie:12:resume') == ('play', ['movie', '12', 'resume'])
    assert nightcity.parse_message('nightcity', 'Other.home') == ('home', [])
    assert nightcity.parse_message('nightcity', 'Other.play:movie::resume') == ('play', ['movie', '', 'resume'])


def test_other_messages_are_no_commands():
    assert nightcity.parse_message('xbmc', 'Other.home') is None
    assert nightcity.parse_message('nightcity', 'Player.OnPlay') is None
    assert nightcity.parse_message('nightcity', 'Other.nosuchcommand') is None
    assert nightcity.parse_message('nightcity', 'Other.service') is None  # one service only


class ServiceMonitor:
    """xbmc.Monitor of a Kodi that sends MESSAGES and then aborts."""
    messages = []

    def __init__(self):
        self.waits = 0

    def waitForAbort(self, timeout):
        if self.waits < len(self.messages):
            self.onNotification(*self.messages[self.waits], "null")
        self.waits += 1
        return self.waits > len(self.messages)

    def abortRequested(self):
        return False


def _service_env(monkeypatch, messages, skin='skin.nightcity', tmdb_helper=True, installed='0.4.106'):
    import types
    ServiceMonitor.messages = messages
    xbmc = types.SimpleNamespace(executebuiltin=lambda _: None, Monitor=ServiceMonitor, getSkinDir=lambda: skin, log=lambda *a: None,
                                 LOGERROR=4, getCondVisibility=lambda condition: tmdb_helper,
                                 getInfoLabel=lambda label: installed if label == 'System.AddonVersion({})'.format(skin) else '')
    monkeypatch.setattr(nightcity, 'service_version', lambda: '0.4.106')
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', xbmc)
    monkeypatch.setattr(nightcity, 'QUIT', __import__('threading').Event())
    window = FakeWindow()
    window.getProperty = lambda key: window.props.get(key, '')
    window.clearProperty = lambda key: window.props.pop(key, None)
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    ran = []
    monkeypatch.setitem(nightcity.COMMANDS, 'home', lambda *a: ran.append(('home',) + a))
    monkeypatch.setitem(nightcity.COMMANDS, 'play', lambda *a: ran.append(('play',) + a))
    monkeypatch.setitem(nightcity.COMMANDS, 'startup', lambda *a: ran.append(('startup',) + a))
    monkeypatch.setitem(nightcity.COMMANDS, 'home_keymap', lambda *a: None)
    monkeypatch.setitem(nightcity.COMMANDS, 'combo', lambda *a: None)
    monkeypatch.setitem(nightcity.COMMANDS, 'home_library', lambda *a: None)
    return window, ran


def test_service_runs_the_skins_commands(monkeypatch):
    window, ran = _service_env(monkeypatch, [('nightcity', 'Other.home'),
                                             ('nightcity', 'Other.play:movie:12:resume')])
    seen = []
    monkeypatch.setitem(nightcity.COMMANDS, 'home', lambda *a: seen.append(window.props.get('nc.service')))
    nightcity.service()
    nightcity.wait_for_commands()
    assert seen == ['1']  # the skin sees the service while it runs
    assert ran == [('play', 'movie', '12', 'resume')]
    assert window.props['nc.service'] == '1'  # Kodi ends: no window calls any more


def test_service_runs_its_first_command_before_it_listens(monkeypatch):
    """The Startup screen starts the service with startup, which sets nc.startup.ready."""
    _, ran = _service_env(monkeypatch, [('nightcity', 'Other.home')])
    nightcity.service('startup')
    nightcity.wait_for_commands()
    assert ran == [('startup',), ('home',)]


def test_service_applies_the_home_key_setting_of_its_skin(monkeypatch):
    """After a skin switch Home starts the service, not the Startup screen, and skin settings are
    per skin: without this the keymap stays as the skin before left it."""
    _, ran = _service_env(monkeypatch, [])
    monkeypatch.setitem(nightcity.COMMANDS, 'home_keymap', lambda *a: ran.append(('home_keymap',) + a))
    nightcity.service('home')
    nightcity.wait_for_commands()
    assert ran == [('home',), ('home_keymap',)]


def test_service_keeps_the_combo_row_current(monkeypatch):
    """At its start and once a burst of library changes is over (a scan tells of every item)."""
    _, ran = _service_env(monkeypatch, [('xbmc', 'VideoLibrary.OnUpdate'), ('xbmc', 'VideoLibrary.OnUpdate'),
                                        ('xbmc', 'VideoLibrary.OnScanFinished')])
    monkeypatch.setattr(nightcity, 'COMBO_DELAY', 0.05)
    monkeypatch.setitem(nightcity.COMMANDS, 'combo', lambda *a: ran.append(('combo',) + a))
    monkeypatch.setitem(nightcity.COMMANDS, 'home_library', lambda *a: ran.append(('home_library',) + a))
    nightcity.service()
    import time
    time.sleep(0.3)
    nightcity.wait_for_commands()
    # Home is checked after the burst too (home_library), not at the start
    assert sorted(ran) == [('combo',), ('combo',), ('home_library',)]


def test_home_is_outdated_when_a_spotlight_came_or_went():
    kinds = ('movies', 'tvshows', 'music', 'musicvideos')
    all_there = {kind: True for kind in kinds}
    built = {kind: '1' for kind in kinds}
    assert not nightcity.home_outdated(all_there, built)
    assert nightcity.home_outdated(dict(all_there, movies=False), built)
    assert nightcity.home_outdated(all_there, dict(built, tvshows=''))
    assert not nightcity.home_outdated({kind: False for kind in kinds}, {})
    # the last albums gone, or the first ones come: the Music page was built for the other case
    assert nightcity.home_outdated(dict(all_there, music=False), built)
    assert nightcity.home_outdated(all_there, {'movies': '1', 'tvshows': '1'})
    # the same for the music videos
    assert nightcity.home_outdated(dict(all_there, musicvideos=False), built)
    assert nightcity.home_outdated(all_there, dict(built, musicvideos=''))
    assert not nightcity.home_outdated(dict(all_there, musicvideos=False), dict(built, musicvideos=''))


def test_service_checks_home_after_a_music_scan(monkeypatch):
    """A music scan or clean (Jellybear's music sync ends in an empty scan) checks Home, once the
    burst is over; the combo row is of videos and stays."""
    _, ran = _service_env(monkeypatch, [('xbmc', 'AudioLibrary.OnScanFinished'), ('xbmc', 'AudioLibrary.OnCleanFinished')])
    monkeypatch.setattr(nightcity, 'COMBO_DELAY', 0.05)
    monkeypatch.setitem(nightcity.COMMANDS, 'combo', lambda *a: ran.append(('combo',) + a))
    monkeypatch.setitem(nightcity.COMMANDS, 'home_library', lambda *a: ran.append(('home_library',) + a))
    nightcity.service()
    import time
    time.sleep(0.3)
    nightcity.wait_for_commands()
    assert sorted(ran) == [('combo',), ('home_library',)]  # the combo at the start only


def test_service_opens_home_again_once_after_a_video_and_a_music_scan(monkeypatch):
    """Videos and music synced together: one check of Home, not one per library."""
    _, ran = _service_env(monkeypatch, [('xbmc', 'VideoLibrary.OnScanFinished'), ('xbmc', 'AudioLibrary.OnScanFinished')])
    monkeypatch.setattr(nightcity, 'COMBO_DELAY', 0.05)
    monkeypatch.setitem(nightcity.COMMANDS, 'combo', lambda *a: ran.append(('combo',) + a))
    monkeypatch.setitem(nightcity.COMMANDS, 'home_library', lambda *a: ran.append(('home_library',) + a))
    nightcity.service()
    import time
    time.sleep(0.3)
    nightcity.wait_for_commands()
    assert sorted(ran) == [('combo',), ('combo',), ('home_library',)]


@pytest.mark.parametrize('has, shown, opened', [
    (True, True, True),     # the first movies came while Home is open: open it again
    (False, True, False),   # as Home was built
    (True, False, False),   # a dialog or another window: Home is built when it comes back
])
def test_home_library_opens_home_again(monkeypatch, has, shown, opened):
    import types
    window = FakeWindow()
    window.getProperty = lambda key: window.props.get(key, '')
    window.props['nc.built.tvshows'] = '1'
    window.props['nc.built.music'] = '1'
    window.props['nc.built.musicvideos'] = '1'
    calls = []

    def cond(condition):
        if condition.startswith('Library.HasContent('):
            return has if 'movies' in condition else True
        return shown
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', types.SimpleNamespace(getCondVisibility=cond))
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: calls.append((method, params)))
    nightcity.home_library()
    assert calls == ([('GUI.ActivateWindow', {'window': 'home'})] if opened else [])


@pytest.mark.parametrize('has, built, opened', [
    (True, '', True),      # the first music videos came while Home is open
    (False, '1', True),    # the last ones went
    (True, '1', False),    # as Home was built
    (False, '', False),
])
def test_home_library_opens_home_again_for_music_videos(monkeypatch, has, built, opened):
    import types
    window = FakeWindow()
    window.getProperty = lambda key: window.props.get(key, '')
    window.props.update({'nc.built.movies': '1', 'nc.built.tvshows': '1', 'nc.built.music': '1',
                         'nc.built.musicvideos': built})
    calls = []
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', types.SimpleNamespace(
        getCondVisibility=lambda c: has if 'musicvideos' in c else True))
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: calls.append((method, params)))
    nightcity.home_library()
    assert calls == ([('GUI.ActivateWindow', {'window': 'home'})] if opened else [])


def test_service_survives_a_failing_command(monkeypatch):
    _, ran = _service_env(monkeypatch, [('nightcity', 'Other.play:x'), ('nightcity', 'Other.home')])
    monkeypatch.setitem(nightcity.COMMANDS, 'play', lambda *a: 1 / 0)
    nightcity.service()
    nightcity.wait_for_commands()
    assert ran == [('home',)]


def test_a_second_service_runs_its_command_and_leaves(monkeypatch):
    """Only one service listens: every one more would run each command once more (three
    keyboards at once closed each other)."""
    window, ran = _service_env(monkeypatch, [('nightcity', 'Other.play:movie:1:resume')])
    window.props['nc.service'] = '1'
    nightcity.service('home')
    nightcity.wait_for_commands()
    assert ran == [('home',)]
    assert window.props['nc.service'] == '1'  # the first one still runs


def test_service_leaves_the_gui_alone_when_kodi_ends(monkeypatch):
    """Kodi ending holds the GUI and waits for the scripts: a window call then blocks until Kodi
    kills the script after 5 s. Only a skin switch clears nc.service."""
    window, _ = _service_env(monkeypatch, [])
    window.clearProperty = lambda key: (_ for _ in ()).throw(AssertionError('GUI touched on abort'))
    nightcity.service()
    assert window.props['nc.service'] == '1'


def test_service_ends_when_kodi_quits(monkeypatch):
    """Kodi sends no abort to a script started by its path and kills it after 5 s on quit:
    the service ends on System.OnQuit instead."""
    _, ran = _service_env(monkeypatch, [('xbmc', 'System.OnQuit')] + [('nightcity', 'Other.home')] * 3)
    nightcity.service()
    nightcity.wait_for_commands()
    assert ran == []
    assert nightcity.QUIT.is_set()


def test_waits_end_when_kodi_quits(monkeypatch):
    """The command threads wait with their own monitors: Kodi waits for each of them on quit."""
    import threading
    import time
    import types

    class NoAbort:
        def waitForAbort(self, timeout=None):
            time.sleep(0.001)
            return False

        def abortRequested(self):
            return False

    xbmc = types.SimpleNamespace(Monitor=NoAbort, getCondVisibility=lambda c: False)
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', xbmc)
    monkeypatch.setattr(nightcity, 'QUIT', threading.Event())
    nightcity.QUIT.set()
    start = time.monotonic()
    assert nightcity._wait('Window.IsActive(home)', timeout=600) is False
    assert time.monotonic() - start < 1


def _search_env(monkeypatch, tmp_path, forget=False, history=('old',)):
    fake = FakeXbmc({'Skin.HasSetting(nc.search.forget)'} if forget else set(), {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    window = FakeWindow()
    window.getProperty = lambda key: window.props.get(key, '')
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    path = tmp_path / 'search.json'
    if history is not None:
        path.write_text(json.dumps(list(history)))
    monkeypatch.setattr(nightcity, '_search_file', lambda: str(path))
    monkeypatch.setattr(nightcity, '_show_search', lambda home, term, h, stagger=False: shown.append((term, h)))
    shown = []
    return window, path, shown


def test_search_remembers_the_term(monkeypatch, tmp_path):
    _, path, shown = _search_env(monkeypatch, tmp_path)
    nightcity.search('matrix')
    assert json.loads(path.read_text()) == ['matrix', 'old']
    assert shown == [('matrix', ['matrix', 'old'])]


def test_search_keeps_no_terms_when_switched_off(monkeypatch, tmp_path):
    _, path, shown = _search_env(monkeypatch, tmp_path, forget=True, history=None)
    nightcity.search('matrix')
    assert not path.exists()
    assert shown == [('matrix', [])]


def test_search_clear_forgets_the_terms(monkeypatch, tmp_path):
    window, path, _ = _search_env(monkeypatch, tmp_path)
    window.props.update({'nc.search.recent.1': 'old', 'nc.search.recent.2': 'older'})
    nightcity.search_clear()
    assert not path.exists()
    assert all(not window.props.get('nc.search.recent.{}'.format(n)) for n in range(1, nightcity.RECENT + 1))


def test_search_clear_from_the_search_page_puts_the_focus_on_the_field(monkeypatch, tmp_path):
    """The Clear after the terms on the search page: its row hides, the focus goes to the field;
    from the skin settings the focus stays where it is."""
    window, path, _ = _search_env(monkeypatch, tmp_path)
    fake = __import__('sys').modules['xbmc']
    nightcity.search_clear()
    assert fake.builtins == []
    nightcity.search_clear('home')
    assert fake.builtins == ['SetFocus(9750)']


def test_switching_off_clears_the_terms(monkeypatch, tmp_path):
    _, path, _ = _search_env(monkeypatch, tmp_path, forget=True)
    nightcity.search_forget()
    assert not path.exists()


def test_switching_on_keeps_the_file_alone(monkeypatch, tmp_path):
    _, path, _ = _search_env(monkeypatch, tmp_path)
    nightcity.search_forget()
    assert path.exists()


def test_colour_choices_follow_the_colors_folder():
    """Kodi's lookandfeel.skincolors: SKINDEFAULT for defaults.xml, else the file name."""
    values, labels, current = nightcity.colour_choices(
        ['tokyonight.xml', 'defaults.xml', 'catppuccin.xml', 'notes.txt'], 'tokyonight', 'Netrunner')
    assert values == ['SKINDEFAULT', 'catppuccin', 'tokyonight']
    assert labels == ['Netrunner', 'Catppuccin', 'Tokyo Night']
    assert current == 2


def test_colour_choices_name_each_scheme_as_the_settings_do():
    """The picker's names match ColourSchemeLabel, which shows the current choice."""
    import re
    text = (ROOT / '1080i' / 'Variables.xml').read_text(encoding='utf-8')
    for value, label in nightcity.COLOUR_NAMES.items():
        assert re.search(r'Skin\.CurrentColourTheme,{}\)">{}<'.format(value, re.escape(label)), text)


def test_colour_choices_unknown_current_marks_the_default():
    assert nightcity.colour_choices(['defaults.xml'], 'gone')[2] == 0


# --- the way back into a page of a TMDb chain --------------------------------------------------

def test_return_key_counts_the_page_a_chain_starts_from_as_the_first():
    assert nightcity.return_key('') == 'nc.ret.1'
    assert nightcity.return_key('3') == 'nc.ret.3'


def test_return_point_round_trip():
    text = nightcity.return_point('5500', '4', 'crew', '603', '')
    assert nightcity.parse_return(text) == {'list': '5500', 'index': 3, 'tab': 'crew', 'tmdb_id': '603', 'dbid': ''}


def test_return_point_needs_an_item():
    assert nightcity.return_point('5500', '', '', '603', '') is None
    assert nightcity.return_point('5500', '0', '', '603', '') is None
    assert nightcity.parse_return('') is None
    assert nightcity.parse_return('junk') is None


def test_chain_title_is_the_plain_title():
    assert nightcity.chain_title('The Matrix', 'The Matrix') == 'The Matrix'
    # an unreleased TMDb title comes coloured and in italics
    assert nightcity.chain_title('', '[COLOR=ffcc0000][I]Avengers: Doomsday[/I][/COLOR]') == 'Avengers: Doomsday'
    assert nightcity.chain_title('', 'Keanu Reeves') == 'Keanu Reeves'
    assert nightcity.chain_title('', '') == ''


def test_library_copy_by_imdb_number_else_the_only_one():
    a = {'movieid': 7, 'imdbnumber': 'tt0133093', 'uniqueid': {'imdb': 'tt0133093', 'tmdb': '603'}}
    b = {'movieid': 8, 'imdbnumber': '', 'uniqueid': {'tmdb': '9999'}}
    assert nightcity.library_copy([b, a], 'movieid', 'tt0133093') == '7'
    assert nightcity.library_copy([a], 'movieid', '') == '7'
    # a remake of the same title and year: only the IMDb number tells them apart
    assert nightcity.library_copy([a, b], 'movieid', '') is None
    # the only one, without an IMDb number to tell: it; with another one: not it
    assert nightcity.library_copy([b], 'movieid', 'tt0133093') == '8'
    other = {'movieid': 9, 'imdbnumber': 'tt10838180', 'uniqueid': {'imdb': 'tt10838180'}}
    assert nightcity.library_copy([other], 'movieid', 'tt0133093') is None
    assert nightcity.library_copy([], 'movieid', 'tt0133093') is None


def test_library_copy_reads_the_imdb_number_from_uniqueid_too():
    show = {'tvshowid': 3, 'imdbnumber': '73244', 'uniqueid': {'tvdb': '73244', 'imdb': 'tt0386676'}}
    assert nightcity.library_copy([show], 'tvshowid', 'tt0386676') == '3'


def test_return_matches_the_page_by_tmdb_id_or_library_id():
    tmdb = nightcity.parse_return(nightcity.return_point('5500', '1', '', '603', ''))
    library = nightcity.parse_return(nightcity.return_point('5500', '1', '', '', '807'))
    assert nightcity.return_matches(tmdb, '603', '')
    assert not nightcity.return_matches(tmdb, '604', '')
    assert nightcity.return_matches(library, '', '807')
    assert not nightcity.return_matches(library, '', '808')
    nothing = nightcity.parse_return(nightcity.return_point('5500', '1', '', '', ''))
    assert not nightcity.return_matches(nothing, '', '')


class FakeHome(FakeWindow):
    def getProperty(self, key):
        return self.props.get(key, '')

    def clearProperty(self, key):
        self.props.pop(key, None)


def test_info_leave_keeps_the_way_back_by_chain_position(monkeypatch):
    home = FakeHome()
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setitem(sys.modules, 'xbmc', FakeXbmc(set(), {'ListItem.Title': 'The Matrix'}))
    nightcity.info_leave('5500', '4', 'crew', '', '603', '')
    assert nightcity.parse_return(home.props['nc.ret.1'])['index'] == 3
    # the page after it names this one on its way back (info_back)
    assert home.props['nc.chain.title.1'] == 'The Matrix'
    # the page that parks its focus at once when it opens again (DialogVideoInfo.xml onload)
    assert home.props['nc.ret.top'] == '1'


def test_info_leave_forgets_the_ways_back_past_the_page(monkeypatch):
    """A way back past the page left belongs to a chain that ended there without coming back:
    the next chain through that page took the focus to the item left then."""
    home = FakeHome()
    home.props.update({'nc.ret.1': 'old', 'nc.ret.2': 'old', 'nc.ret.3': 'old'})
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setitem(sys.modules, 'xbmc', FakeXbmc(set(), {}))
    nightcity.info_leave('5500', '1', '', '', '', '1003')
    assert home.props['nc.ret.1'] != 'old'
    assert 'nc.ret.2' not in home.props and 'nc.ret.3' not in home.props
    home.props.update({'nc.ret.3': 'old', 'nc.ret.4': 'old'})
    nightcity.info_leave('5510', '1', '', '2', '6384', '')
    assert home.props['nc.ret.top'] == '2' and 'nc.ret.1' in home.props
    assert 'nc.ret.3' not in home.props and 'nc.ret.4' not in home.props


def test_info_forget_drops_every_way_back(monkeypatch):
    """A chain from the OSD cast row starts on a person page, with no info page left before it:
    every way back is from a chain before."""
    home = FakeHome()
    home.props.update({'nc.ret.1': 'old', 'nc.ret.2': 'old', 'nc.ret.top': '2'})
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    nightcity.info_forget()
    assert home.props == {}
    assert nightcity.COMMANDS['info_forget'] is nightcity.info_forget


def _back_env(monkeypatch, true, labels, record):
    fake = FakeXbmc(true, labels)
    home = FakeHome()
    home.props['nc.ret.2'] = record
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setattr(nightcity, '_monitor', lambda *a: FakeXbmc.Monitor())
    return fake, home


def test_info_back_enters_the_list_on_the_item_left(monkeypatch):
    labels = {'Window(Home).Property(TMDbHelper.Position)': '2', 'ListItem.Property(tmdb_id)': '603',
              'System.CurrentControlId': '9001'}
    true = {'Window.IsActive(movieinformation)', 'Control.HasFocus(5500)'}
    fake, home = _back_env(monkeypatch, true, labels, nightcity.return_point('5500', '4', '', '603', ''))
    home.props['nc.first.id'] = '6384'  # the page's lists start on their first item (ListToStartOnload)
    nightcity.info_back()
    assert 'nc.first.id' not in home.props  # not this one: nc_first_5500 would move it off the item left
    assert home.props['nc.info.enter.from'] == '9098' and home.props['nc.info.enter'] == '5500'
    # out of sight first, not a second on the buttons
    assert fake.builtins == ['SetFocus(9098)', 'SetFocus(5500,3,absolute)']
    assert 'nc.ret.2' not in home.props and 'nc.info.back' not in home.props


def test_info_back_gives_up_on_the_buttons(monkeypatch):
    labels = {'Window(Home).Property(TMDbHelper.Position)': '2', 'ListItem.Property(tmdb_id)': '603'}
    true = {'Window.IsActive(movieinformation)', 'Control.HasFocus(9098)'}
    fake, home = _back_env(monkeypatch, true, labels, nightcity.return_point('5500', '4', '', '603', ''))
    nightcity.info_back()
    assert fake.builtins == ['SetFocus(9098)', 'SetFocus(9000)']


def test_select_episode_parks_the_focus_on_a_page_on_its_way_back(monkeypatch):
    fake = FakeXbmc({'Window.IsActive(movieinformation)', '!String.IsEmpty(Window(Home).Property(nc.info.back))'}
                    | _on_page(SEASONS_LOADED, EPISODES_LOADED),
                    {**EPISODE_PAGE, 'ListItem.Season': '1', 'ListItem.Episode': '1', 'Container(5200).NumItems': '1',
                     'Container(5200).ListItemAbsolute(0).Season': '1', 'Container(5100).NumItems': '1',
                     'Container(5100).ListItemAbsolute(0).Episode': '1'})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    nightcity._select_episode()
    assert fake.builtins[-1] == 'SetFocus(9098)'


def test_info_back_sets_the_tab_left_once_the_lists_rest(monkeypatch):
    labels = {'Window(Home).Property(TMDbHelper.Position)': '2', 'ListItem.Property(tmdb_id)': '603',
              'System.CurrentControlId': '9001'}
    true = {'Window.IsActive(movieinformation)', 'Control.HasFocus(5500)', nightcity.INFO_LISTS_REST['5500']}
    fake, home = _back_env(monkeypatch, true, labels, nightcity.return_point('5500', '1', 'crew', '603', ''))
    nightcity.info_back()
    assert home.props['nc.info.tab'] == 'crew'


def test_info_back_leaves_another_page_alone(monkeypatch):
    labels = {'Window(Home).Property(TMDbHelper.Position)': '2', 'ListItem.Property(tmdb_id)': '604'}
    true = {'Window.IsActive(movieinformation)', 'Control.HasFocus(5500)'}
    fake, home = _back_env(monkeypatch, true, labels, nightcity.return_point('5500', '4', '', '603', ''))
    nightcity.info_back()
    assert fake.builtins == [] and 'nc.info.enter' not in home.props


def test_osd_back_selects_the_person_left(monkeypatch):
    fake = FakeXbmc({'Window.IsActive(1141) + !Container(6501).IsUpdating + Integer.IsGreater(Container(6501).NumItems,2)'
                     ' + String.IsEqual(Container(6501).ListItem(0).Property(param.info),cast)',
                     'Window.IsActive(1141) + Control.HasFocus(6501)'}, {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_monitor', lambda *a: FakeXbmc.Monitor())
    home = FakeHome()
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    nightcity.osd_back('3', '')
    # the skin moves the focus (nc_osd_back): it looks at the focus in the same go
    assert fake.builtins == [] and home.props['nc.osd.back'] == '2'


def test_osd_back_leaves_a_focus_moved_off_the_list_alone(monkeypatch):
    """An Up while the row reloads goes to the tabs: the person left must not pull it back."""
    fake = FakeXbmc({'Window.IsActive(1141) + !Container(6501).IsUpdating + Integer.IsGreater(Container(6501).NumItems,2)'
                     ' + String.IsEqual(Container(6501).ListItem(0).Property(param.info),cast)', 'Window.IsActive(1141)'}, {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_monitor', lambda *a: FakeXbmc.Monitor())
    home = FakeHome()
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    nightcity.osd_back('3', '')
    assert fake.builtins == [] and 'nc.osd.back' not in home.props


def test_info_show_fills_in_the_show_of_a_reopened_episode(monkeypatch):
    """TMDb Helper reopens a library episode of a chain without its show id: the season tabs
    listed every show, the episodes those of another show."""
    fake = FakeXbmc(set(), {'ListItem.DBID': '807', 'ListItem.TvShowDBID': ''})
    home = FakeHome()
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **p: {'episodedetails': {'tvshowid': 42}}
                        if (method, p) == ('VideoLibrary.GetEpisodeDetails', {'episodeid': 807, 'properties': ['tvshowid']}) else None)
    nightcity._info_show()
    assert home.props['nc.info.show'] == '42'


def test_info_show_leaves_an_episode_with_its_show_alone(monkeypatch):
    fake = FakeXbmc(set(), {'ListItem.DBID': '807', 'ListItem.TvShowDBID': '42'})
    home = FakeHome()
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setattr(nightcity, '_rpc', lambda *a, **k: pytest.fail('no lookup'))
    nightcity._info_show()
    assert 'nc.info.show' not in home.props


def test_info_back_hands_the_parking_down_to_the_page_before(monkeypatch):
    labels = {'Window(Home).Property(TMDbHelper.Position)': '2', 'ListItem.Property(tmdb_id)': '603'}
    true = {'Window.IsActive(movieinformation)', 'Control.HasFocus(5500)'}
    fake, home = _back_env(monkeypatch, true, labels, nightcity.return_point('5500', '4', '', '603', ''))
    home.props['nc.ret.1'] = nightcity.return_point('5510', '1', '', '17419', '')
    home.props['nc.ret.top'] = '2'
    nightcity.info_back()
    assert home.props['nc.ret.top'] == '1'


def test_info_back_frees_a_parked_focus_on_another_page(monkeypatch):
    labels = {'Window(Home).Property(TMDbHelper.Position)': '2', 'ListItem.Property(tmdb_id)': '604'}
    true = {'Window.IsActive(movieinformation)', 'Control.HasFocus(9098)'}
    fake, home = _back_env(monkeypatch, true, labels, nightcity.return_point('5500', '4', '', '603', ''))
    home.props['nc.ret.top'] = '2'
    nightcity.info_back()
    assert fake.builtins == ['SetFocus(9000)']
    assert 'nc.ret.top' not in home.props


@pytest.mark.parametrize('current, step, values', [
    ('8', '1', (9, 8, 20, 28)), ('8', '-1', (7, 6, 14, 22)), ('8', '0', (8, 7, 17, 25)),
    ('3', '-1', (3, 2, 0, 8)), ('30', '1', (30, 29, 92, 100)), ('4', '-1', (3, 2, 0, 8)),
    # never set or broken: the default 8 s
    ('', '1', (9, 8, 20, 28)), ('abc', '0', (8, 7, 17, 25)), ('99', '0', (30, 29, 92, 100)),
])
def test_osd_hide_values(current, step, values):
    """(seconds, the timer's wait, the nib's span in percent) for the delay slider of the player controls:
    3 to 30 s; the timer starts counting a second after the last key."""
    assert nightcity.osd_hide_values(current, step) == values


def test_osd_hide_writes_the_skin_strings(monkeypatch):
    fake = FakeXbmc(set(), {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    nightcity.COMMANDS['osd_hide']('8', '1')
    assert fake.builtins == ['Skin.SetString(nc.osd.hide.secs,9)', 'Skin.SetString(nc.osd.hide.wait,8)',
                             'Skin.SetString(nc.osd.hide.from,20)', 'Skin.SetString(nc.osd.hide.to,28)']


# --- music ------------------------------------------------------------------------------------

@pytest.mark.parametrize('kind, dbid, item', [
    ('album', '5', {'albumid': 5}), ('artist', '2', {'artistid': 2}), ('song', '17', {'songid': 17}),
    ('genre', '3', None), ('album', '', None), ('album', '0', None), ('album', 'x', None),
])
def test_music_queue_item(kind, dbid, item):
    assert nightcity.music_queue_item(kind, dbid) == item


@pytest.mark.parametrize('position, start', [('1', 0), ('4', 3), ('', 0), ('0', 0), ('x', 0)])
def test_music_start_position(position, start):
    """The skin sends Container(50).CurrentItem (from 1), the playlist counts from 0."""
    assert nightcity.music_start_position(position) == start


@pytest.mark.parametrize('kind, dbid, path', [
    ('album', '5', 'musicdb://albums/5/'), ('artist', '2', 'musicdb://artists/2/'),
    ('song', '3', None), ('album', '', None),
])
def test_music_info_path(kind, dbid, path):
    assert nightcity.music_info_path(kind, dbid) == path


@pytest.mark.parametrize('on_page, back', [(True, 'album:5'), (False, None)])
def test_music_play_queues_the_album_from_the_track(monkeypatch, on_page, back):
    """Started on the album page, Back on the player screen opens that page again; started on
    Home, it forgets an older way back."""
    fake = FakeXbmc({'Window.IsActive(musicinformation)'} if on_page else set(), {})
    home = FakeHome()
    home.props['nc.music.back'] = 'artist:9'
    calls = []
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: calls.append((method, params)))
    monkeypatch.setattr(nightcity, '_wait', lambda condition, timeout=5.0: True)
    nightcity.COMMANDS['music_play']('album', '5', '3')
    assert calls == [('Playlist.Clear', {'playlistid': 0}),
                     ('Playlist.Add', {'playlistid': 0, 'item': {'albumid': 5}}),
                     ('Player.Open', {'item': {'playlistid': 0, 'position': 2}})]
    assert fake.builtins == ['Dialog.Close(musicinformation,true)', 'ActivateWindow(visualisation)']
    assert home.props.get('nc.music.back') == back


def test_music_start_tells_new_music_from_the_next_track():
    """Kodi clears the music queue before it plays something new, not before the next track."""
    start = nightcity.MusicStart()
    music = {'item': {'type': 'song'}, 'player': {'playerid': 0}}
    assert not start.notice('Player.OnPlay', music, 10.0)  # the next track
    assert not start.notice('Playlist.OnClear', {'playlistid': 0}, 20.0)
    assert start.notice('Player.OnPlay', music, 21.0)  # new music
    assert not start.notice('Player.OnPlay', music, 22.0)  # its next track
    start.notice('Playlist.OnClear', {'playlistid': 0}, 30.0)
    assert not start.notice('Player.OnPlay', music, 30.0 + nightcity.MUSIC_START + 1)  # too late
    start.notice('Playlist.OnClear', {'playlistid': 1}, 40.0)  # the video queue
    assert not start.notice('Player.OnPlay', music, 40.5)
    start.notice('Playlist.OnClear', {'playlistid': 0}, 50.0)
    assert not start.notice('Player.OnPlay', {'item': {'type': 'movie'}, 'player': {'playerid': 1}}, 50.5)
    # an empty queue filled anew: no clear notice, the first item lands at 0
    start.notice('Playlist.OnAdd', {'playlistid': 0, 'position': 0}, 60.0)
    assert start.notice('Player.OnPlay', music, 60.5)
    start.notice('Playlist.OnAdd', {'playlistid': 0, 'position': 7}, 70.0)  # queued at the end
    assert not start.notice('Player.OnPlay', music, 70.5)


@pytest.mark.parametrize('true, opens', [
    ({'Player.HasAudio'}, True),
    ({'Player.HasAudio', 'Window.IsActive(visualisation) | Player.HasVideo'}, False),
    (set(), False),
])
def test_now_playing_opens_the_player_screen(monkeypatch, true, opens):
    fake = FakeXbmc(true, {})
    home = FakeHome()
    home.props['nc.music.back'] = 'album:5'
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setattr(nightcity, '_wait', lambda condition, timeout=5.0: condition in true)
    nightcity.COMMANDS['now_playing']()
    assert fake.builtins == (['ActivateWindow(visualisation)'] if opens else [])
    # music from elsewhere: Back on the player screen goes to Kodi's window before
    assert ('nc.music.back' not in home.props) == opens


@pytest.mark.parametrize('point, reopens', [('album:5', True), ('artist:2', True), ('', False), ('song:3', False)])
def test_music_back_opens_the_page_again(monkeypatch, point, reopens):
    home = FakeHome()
    home.props['nc.music.back'] = point
    opened = []
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setattr(nightcity, '_wait', lambda condition, timeout=5.0: True)
    monkeypatch.setattr(nightcity, 'music_info', lambda kind, dbid: opened.append((kind, dbid)))
    nightcity.COMMANDS['music_back']()
    assert opened == ([tuple(point.split(':'))] if reopens else [])
    assert 'nc.music.back' not in home.props  # once


def test_music_play_ignores_what_is_no_library_item(monkeypatch):
    fake = FakeXbmc(set(), {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: pytest.fail(method))
    nightcity.COMMANDS['music_play']('genre', '5', '1')
    assert fake.builtins == []


def test_music_goto_jumps_in_the_queue(monkeypatch):
    calls = []
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: calls.append((method, params)))
    nightcity.COMMANDS['music_goto']('4')
    assert calls == [('Player.GoTo', {'playerid': 0, 'to': 3})]


def test_music_info_opens_the_album_with_its_art(monkeypatch):
    """The item of a script-opened info page gets its art from the library: Kodi loads only the
    tags from the path."""
    import types
    fake = FakeXbmc(set(), {})
    shown = []

    class Item:
        def __init__(self, path):
            self.path, self.art, self.folder = path, None, False

        def setIsFolder(self, folder):
            self.folder = folder

        def getMusicInfoTag(self):
            return None

        def setArt(self, art):
            self.art = art

    gui = types.SimpleNamespace(ListItem=Item, Dialog=lambda: types.SimpleNamespace(info=shown.append))
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setitem(__import__('sys').modules, 'xbmcgui', gui)
    monkeypatch.setattr(nightcity, '_wait', lambda condition, timeout=5.0: True)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: {
        'albumdetails': {'art': {'thumb': 'c.jpg', 'artist.fanart': 'f.jpg'}}} if (
        method == 'AudioLibrary.GetAlbumDetails' and params == {'albumid': 5, 'properties': ['art']}) else {})
    nightcity.COMMANDS['music_info']('album', '5')
    [item] = shown
    assert (item.path, item.folder, item.art) == ('musicdb://albums/5/', True,
                                                  {'thumb': 'c.jpg', 'artist.fanart': 'f.jpg'})
    assert fake.builtins == ['Dialog.Close(musicinformation,true)']


@pytest.mark.parametrize('items, one', [
    ([{'albumid': 3}, {'albumid': 3}], True),
    ([{'albumid': 3}], True),
    ([{'albumid': 3}, {'albumid': 4}], False),
    ([], False),
    ([{'albumid': 0}, {'albumid': 0}], False),  # not from the library
    ([{'id': 1}], False),
])
def test_queue_one_album(items, one):
    assert nightcity.queue_one_album(items) is one


@pytest.mark.parametrize('playing, current, step', [(0, '1', 0), (4, '1', 4), (2, '5', -2), (3, '', 0), (None, '1', 0)])
def test_queue_move_puts_the_cursor_on_the_playing_track(playing, current, step):
    """Kodi's position counts from 0, the list's CurrentItem from 1."""
    assert nightcity.queue_move(playing, current) == step


def test_music_queue_notes_one_album(monkeypatch):
    home = FakeHome()
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: {'items': [{'albumid': 7}, {'albumid': 7}]})
    nightcity.COMMANDS['music_queue']()
    assert home.props['nc.music.queue.album'] == '1'
    monkeypatch.setattr(nightcity, '_rpc', lambda method, **params: {'items': [{'albumid': 7}, {'albumid': 8}]})
    nightcity.COMMANDS['music_queue']()
    assert 'nc.music.queue.album' not in home.props


def test_music_queue_never_writes_a_stale_read_last(monkeypatch):
    """The service runs music_queue in several threads (the queue's notices, the music OSD): one
    that read the queue between Clear and Add and wrote late cleared the mark another had set
    for the filled queue."""
    import threading
    home = FakeHome()
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    reading, go = threading.Event(), threading.Event()
    queue = {'items': []}

    def rpc(method, **params):
        if threading.current_thread().name == 'stale':
            reading.set()
            go.wait(5)  # its answer comes late
            return {'items': []}
        return queue

    monkeypatch.setattr(nightcity, '_rpc', rpc)
    stale = threading.Thread(target=nightcity.music_queue, name='stale')
    stale.start()
    reading.wait(5)
    queue['items'] = [{'albumid': 7}, {'albumid': 7}]  # Add: the album is in
    fresh = threading.Thread(target=nightcity.music_queue, name='fresh')
    fresh.start()
    fresh.join(0.5)
    go.set()
    stale.join(5)
    fresh.join(5)
    assert home.props.get('nc.music.queue.album') == '1'


def test_debounce_runs_once_after_a_burst():
    import time
    runs = []
    debounce = nightcity.Debounce(lambda: runs.append(1), delay=0.05)
    for _ in range(5):
        debounce.changed()
    time.sleep(0.2)
    assert runs == [1]


@pytest.mark.parametrize('after, presses, taken', [
    (0.5, (0,), True),             # let go of and pressed again
    (0.5, (0, 0.1, 0.2), False),   # held: it repeats
    (0.05, (0,), False),           # the last repeat of a key held while the dialog opened
])
def test_right_again_or_still_held(monkeypatch, after, presses, taken):
    """The dialog Right opened from the context menu locks Right while the key may be held (MenuRight)."""
    now, sent, home = [100.0], [], FakeWindow()
    home.setProperty('nc.menu.held', '1')
    home.clearProperty = lambda key: home.props.pop(key, None)
    monkeypatch.setattr('time.monotonic', lambda: now[0])
    monkeypatch.setitem(sys.modules, 'xbmc', types.SimpleNamespace(
        getCondVisibility=lambda c: True, executebuiltin=sent.append))
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    right = nightcity.MenuRight()
    right.settle = types.SimpleNamespace(changed=lambda: None)
    right.opened()
    for at in presses:
        now[0] = 100.0 + after + at
        right.pressed()
    right._settled()
    assert sent == (['Action(Right)'] if taken else [])
    assert home.getProperty('nc.menu.held') == ('' if taken else '1')


# --- ratings kept per title (hero_tick) ---------------------------------------------------------

MATRIX = {'TMDb_Rating': '8.2', 'IMDb_Rating': '8.7'}
M5 = (('dbtype', 'movie'), ('dbid', '5'))
M6 = (('dbtype', 'movie'), ('dbid', '6'))
M9 = (('dbtype', 'movie'), ('dbid', '9'))
T7 = (('dbtype', 'tvshow'), ('dbid', '7'))


def _ratings(**values):
    return dict({s: '' for s in nightcity.HERO_SOURCES + nightcity.DETAIL_SOURCES}, **values)


def test_hero_ratings_keeps_ratings_that_stay_long_enough():
    """TMDb Helper's properties can still hold the title before for a moment after it took up
    the new one: only ratings that stay HERO_STABLE s count."""
    kept = nightcity.HeroRatings()
    assert not kept.seen(M5, _ratings(**MATRIX), 10.0)
    assert not kept.seen(M5, _ratings(**MATRIX), 10.0 + nightcity.HERO_STABLE / 2)
    assert kept.seen(M5, _ratings(**MATRIX), 10.0 + nightcity.HERO_STABLE)
    assert kept.cache[M5] == _ratings(**MATRIX)


def test_hero_ratings_start_over_when_they_change():
    kept = nightcity.HeroRatings()
    kept.seen(M5, _ratings(TMDb_Rating='6.0'), 10.0)
    kept.seen(M5, _ratings(**MATRIX), 10.5)
    assert not kept.seen(M5, _ratings(**MATRIX), 11.0)
    assert kept.seen(M5, _ratings(**MATRIX), 11.5)
    assert kept.cache[M5]['TMDb_Rating'] == '8.2'


def test_hero_ratings_start_over_after_a_gap():
    """None: TMDb Helper is busy or on another title."""
    kept = nightcity.HeroRatings()
    kept.seen(M5, _ratings(**MATRIX), 10.0)
    kept.seen(None, None, 10.5)
    assert not kept.seen(M5, _ratings(**MATRIX), 11.0)
    assert M5 not in kept.cache


def test_hero_ratings_keep_the_first_ratings_of_a_title():
    """The line does not swap its content: later ratings of the same title are left out, unless
    the first had none."""
    kept = nightcity.HeroRatings()
    kept.seen(M5, _ratings(**MATRIX), 0.0)
    kept.seen(M5, _ratings(**MATRIX), 1.0)
    kept.seen(M5, _ratings(TMDb_Rating='8.3'), 2.0)
    assert not kept.seen(M5, _ratings(TMDb_Rating='8.3'), 3.0)
    assert kept.cache[M5] == _ratings(**MATRIX)
    kept.seen(T7, _ratings(), 0.0)
    assert kept.seen(T7, _ratings(), 1.0)
    kept.seen(T7, _ratings(TMDb_Rating='7.0'), 2.0)
    assert kept.seen(T7, _ratings(TMDb_Rating='7.0'), 3.0)
    assert kept.cache[T7]['TMDb_Rating'] == '7.0'


def test_hero_ratings_publish_hides_the_line_before_it_changes_the_title():
    """The line shows while nc.kept.<container>.* name the item on screen: the last key field
    goes first and comes back last, so it never shows the ratings of one title on another."""
    kept = nightcity.HeroRatings()
    kept.cache = {M5: _ratings(**MATRIX), M6: _ratings(TMDb_Rating='7.1')}
    first = kept.changes('9000', M5)
    assert first == [('nc.kept.9000.IMDb_Rating', '8.7'), ('nc.kept.9000.TMDb_Rating', '8.2'),
                     ('nc.kept.9000.dbtype', 'movie'), ('nc.kept.9000.dbid', '5')]
    assert kept.changes('9000', M5) == []
    second = kept.changes('9000', M6)
    assert second[0] == ('nc.kept.9000.dbid', '')
    assert second[1:] == [('nc.kept.9000.IMDb_Rating', ''), ('nc.kept.9000.TMDb_Rating', '7.1'),
                          ('nc.kept.9000.dbid', '6')]
    # a title without kept ratings: nothing of the one before stays
    assert kept.changes('9000', M9) == [('nc.kept.9000.dbid', ''), ('nc.kept.9000.TMDb_Rating', ''),
                                        ('nc.kept.9000.dbtype', '')]
    assert kept.changes('9001', None) == []


def test_kept_episodes_name_label_season_and_episode():
    """Episodes of the info page's list (5100) need no library id: a TMDb Helper chain lists its
    own. The episode guards the line, so it changes last."""
    kept = nightcity.HeroRatings()
    one = (('label', 'Pilot'), ('season', '1'), ('episode', '1'))
    two = (('label', "Cat's in the Bag..."), ('season', '1'), ('episode', '2'))
    kept.cache = {one: _ratings(TMDb_Rating='8.5'), two: _ratings(TMDb_Rating='8.3')}
    assert kept.changes('5100', one) == [('nc.kept.5100.TMDb_Rating', '8.5'), ('nc.kept.5100.label', 'Pilot'),
                                         ('nc.kept.5100.season', '1'), ('nc.kept.5100.episode', '1')]
    assert kept.changes('5100', two) == [('nc.kept.5100.episode', ''), ('nc.kept.5100.TMDb_Rating', '8.3'),
                                         ('nc.kept.5100.label', "Cat's in the Bag..."),
                                         ('nc.kept.5100.episode', '2')]


def test_episode_ratings_are_the_episodes_own():
    """For an episode TMDb Helper's TMDb_Rating, Rotten Tomatoes, Metacritic, Letterboxd and
    MDbList are the show's; IMDb (MDbList) and Trakt are the episode's, and TMDb's vote of the
    episode is its Rating, one decimal like the others."""
    props = _ratings(TMDb_Rating='8.9', IMDb_Rating='9.0', RottenTomatoes_Rating='96', Trakt_Rating='8.7',
                     MetaCritic_Rating='85', MDBList_Rating='90', Top250='1')
    props['Rating'] = '8.523'
    assert nightcity.episode_ratings(props) == {s: '' for s in nightcity.HERO_SOURCES} | dict(
        TMDb_Rating='8.5', IMDb_Rating='9.0', Trakt_Rating='8.7')
    props['Rating'] = ''
    assert nightcity.episode_ratings(props)['TMDb_Rating'] == ''




def _hero_env(monkeypatch, true, labels, props=None):
    fake = FakeXbmc(set(true), dict(labels))
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    home = FakeHome()
    home.props.update(props or {})
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    return home


HOME = nightcity.HERO_ON_HOME
MOVIE_HERO = nightcity.HERO_SHOWN.format('9304')
MOVIE_FOCUS = 'ControlGroup(9050).HasFocus()'
MATRIX_ITEM = {'Container(9000).ListItem.DBID': '5', 'Container(9000).ListItem.DBType': 'movie',
               'Container(9000).ListItem.Label': 'The Matrix'}
TH_MATRIX = {'TMDbHelper.WidgetContainer': '9000', 'TMDbHelper.ListItem.base_dbid': '5',
             'TMDbHelper.ListItem.base_dbtype': 'movie', 'TMDbHelper.ListItem.base_label': 'The Matrix',
             'TMDbHelper.ListItem.TMDb_Rating': '8.2'}


def test_hero_tick_points_tmdb_helper_at_the_focused_hero(monkeypatch):
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO, MOVIE_FOCUS}, MATRIX_ITEM)
    nightcity.hero_tick(nightcity.HeroRatings(), 0.0)
    assert home.props['TMDbHelper.WidgetContainer'] == '9000'


def test_hero_tick_points_tmdb_helper_at_the_movies_page_spotlight(monkeypatch):
    """The movies page has a spotlight of its own (9003, marked by 9305)."""
    item = {'Container(9003).ListItem.DBID': '5', 'Container(9003).ListItem.DBType': 'movie',
            'Container(9003).ListItem.Label': 'The Matrix'}
    home = _hero_env(monkeypatch, {HOME, nightcity.HERO_SHOWN.format('9305')}, item)
    nightcity.hero_tick(nightcity.HeroRatings(), 0.0)
    assert home.props['TMDbHelper.WidgetContainer'] == '9003'


FOLLOW = nightcity.HERO_SHOWN.format(nightcity.FOLLOW_GROUP)
SHOW_CARD = {'ListItem.DBID': '7', 'ListItem.DBType': 'tvshow', 'ListItem.Label': 'Breaking Bad'}
TH_SHOW = {'TMDbHelper.ListItem.base_dbid': '7', 'TMDbHelper.ListItem.base_dbtype': 'tvshow',
           'TMDbHelper.ListItem.base_label': 'Breaking Bad', 'TMDbHelper.ListItem.TMDb_Rating': '9.5'}


def test_hero_tick_while_following_lets_tmdb_helper_watch_the_focused_card(monkeypatch):
    """The hero shows the card, TMDb Helper must not stay on the spotlight."""
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO, FOLLOW}, dict(MATRIX_ITEM, **SHOW_CARD),
                     {'TMDbHelper.WidgetContainer': '9000'})
    nightcity.hero_tick(nightcity.HeroRatings(), 0.0)
    assert 'TMDbHelper.WidgetContainer' not in home.props


ROW = {'System.CurrentControlId': '9202'}
MOVIE_CARD = {'ListItem.DBID': '11', 'ListItem.DBType': 'movie', 'ListItem.Label': 'Inception',
              'ListItem.Year': '2010'}
TH_RATING = 'TMDbHelper.ListItem.TMDb_Rating'
SETTLE = nightcity.FOLLOW_SETTLE


def _follow_env(monkeypatch, card, props=None):
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO, FOLLOW}, dict(MATRIX_ITEM, **ROW, **card), props)
    return home, __import__('sys').modules['xbmc']


def _found_after_pointing(home, kept, **props):
    """The cursor stands, TMDb Helper is pointed at the row and finds PROPS."""
    nightcity.hero_tick(kept, 0.0)
    nightcity.hero_tick(kept, SETTLE)
    assert home.props['TMDbHelper.WidgetContainer'] == '9202'
    home.props.update(props)
    nightcity.hero_tick(kept, SETTLE + 0.25)
    nightcity.hero_tick(kept, SETTLE + 0.25 + nightcity.HERO_STABLE + 0.01)
    nightcity.hero_tick(kept, SETTLE + 2.0)


def test_hero_tick_keeps_the_ratings_of_the_followed_card(monkeypatch):
    home, _ = _follow_env(monkeypatch, SHOW_CARD, TH_SHOW)
    _found_after_pointing(home, nightcity.HeroRatings(), **{TH_RATING: '9.5'})
    assert home.props['nc.kept.follow.TMDb_Rating'] == '9.5'
    assert home.props['nc.kept.follow.dbid'] == '7'
    assert home.props['nc.kept.follow.dbtype'] == 'tvshow'
    assert 'nc.kept.9000.TMDb_Rating' not in home.props


def test_follow_asks_tmdb_helper_only_after_the_cursor_stood_still(monkeypatch):
    home, _ = _follow_env(monkeypatch, MOVIE_CARD)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 10.0)
    assert 'TMDbHelper.WidgetContainer' not in home.props
    nightcity.hero_tick(kept, 10.0 + SETTLE - 0.01)
    assert 'TMDbHelper.WidgetContainer' not in home.props
    nightcity.hero_tick(kept, 10.0 + SETTLE)
    assert home.props['TMDbHelper.WidgetContainer'] == '9202'


def test_follow_settle_is_short_enough_for_two_seconds_at_worst():
    """A look of ours every HERO_POLL s, one of TMDb Helper's every 0.2 s."""
    assert nightcity.FOLLOW_SETTLE + nightcity.HERO_POLL + 0.2 <= 2.0


def test_follow_moving_on_lets_go_at_once_and_starts_over(monkeypatch):
    home, fake = _follow_env(monkeypatch, MOVIE_CARD)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    nightcity.hero_tick(kept, SETTLE)
    fake.labels.update({'ListItem.DBID': '12', 'ListItem.Label': 'Arrival'})
    nightcity.hero_tick(kept, SETTLE + 0.25)
    assert 'TMDbHelper.WidgetContainer' not in home.props
    nightcity.hero_tick(kept, 2 * SETTLE)
    assert 'TMDbHelper.WidgetContainer' not in home.props
    nightcity.hero_tick(kept, 2 * SETTLE + 0.25)
    assert home.props['TMDbHelper.WidgetContainer'] == '9202'


def test_follow_same_card_in_another_row_starts_over(monkeypatch):
    home, fake = _follow_env(monkeypatch, MOVIE_CARD)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    nightcity.hero_tick(kept, SETTLE)
    fake.labels['System.CurrentControlId'] = '9203'
    nightcity.hero_tick(kept, SETTLE + 0.25)
    assert 'TMDbHelper.WidgetContainer' not in home.props


def test_follow_clears_the_old_ratings_before_it_points_tmdb_helper_at_a_new_title(monkeypatch):
    """TMDb Helper changes its base_* with the title, its ratings only when the new ones arrive,
    and not at all when the cursor left meanwhile: they must not be taken for the new title's."""
    home, _ = _follow_env(monkeypatch, MOVIE_CARD, TH_SHOW)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    assert home.props[TH_RATING] == '9.5'
    nightcity.hero_tick(kept, SETTLE)
    assert TH_RATING not in home.props


def test_follow_interrupted_lookup_leaves_nothing_of_the_title_before(monkeypatch):
    """Left while TMDb Helper is busy: it drops the ratings it gets, base_* name the card it left
    with the ratings of the title before it. Coming back none of those may be kept for that card."""
    card = {'ListItem.DBID': '7', 'ListItem.DBType': 'tvshow', 'ListItem.Label': 'Breaking Bad'}
    helper = dict(TH_SHOW, **{'TMDbHelper.WidgetContainer': '9202', 'TMDbHelper.IsUpdatingRatings': 'True'})
    home, fake = _follow_env(monkeypatch, card, helper)
    kept = nightcity.HeroRatings()
    kept.card = ('9202', 'tvshow', '7', 'Breaking Bad')
    kept.card_since = 0.0
    fake.labels.update(MOVIE_CARD)
    nightcity.hero_tick(kept, 1.0)
    assert TH_RATING not in home.props
    del home.props['TMDbHelper.IsUpdatingRatings']
    fake.labels.update(card)
    for now in (1.25, 2.25, 3.25):
        nightcity.hero_tick(kept, now)
    assert not any(kept.cache.get((('dbtype', 'tvshow'), ('dbid', '7')), {}).values())
    assert 'nc.kept.follow.TMDb_Rating' not in home.props


def test_follow_entering_from_a_busy_spotlight_drops_its_ratings(monkeypatch):
    """Down from the spotlight's button mid lookup, onto a card of the very title it looked up."""
    helper = dict(TH_SHOW, **{'TMDbHelper.IsUpdatingRatings': 'True'})
    home, _ = _follow_env(monkeypatch, SHOW_CARD, helper)
    nightcity.hero_tick(nightcity.HeroRatings(), 0.0)
    assert TH_RATING not in home.props


def test_follow_kept_card_needs_no_lookup(monkeypatch):
    home, _ = _follow_env(monkeypatch, MOVIE_CARD, TH_SHOW)
    kept = nightcity.HeroRatings()
    kept.cache[(('dbtype', 'movie'), ('dbid', '11'))] = _ratings(TMDb_Rating='8.4')
    nightcity.hero_tick(kept, 0.0)
    nightcity.hero_tick(kept, SETTLE)
    assert 'TMDbHelper.WidgetContainer' not in home.props
    assert home.props[TH_RATING] == '9.5'
    assert home.props['nc.kept.follow.TMDb_Rating'] == '8.4'


def test_follow_lets_go_once_the_ratings_are_kept(monkeypatch):
    """Pointed at the row TMDb Helper would look up the next card itself at the next move, before
    our next look: it is pointed only as long as the lookup takes."""
    helper = {'TMDbHelper.ListItem.base_dbid': '11', 'TMDbHelper.ListItem.base_dbtype': 'movie',
              'TMDbHelper.ListItem.base_label': 'Inception'}
    home, _ = _follow_env(monkeypatch, MOVIE_CARD, helper)
    kept = nightcity.HeroRatings()
    _found_after_pointing(home, kept, **{TH_RATING: '8.4'})
    assert kept.cache[(('dbtype', 'movie'), ('dbid', '11'))]['TMDb_Rating'] == '8.4'
    assert 'TMDbHelper.WidgetContainer' not in home.props
    nightcity.hero_tick(kept, SETTLE + 4.0)  # no lookup again while it stands there
    assert 'TMDbHelper.WidgetContainer' not in home.props


RELOAD = 'TMDbHelper.Service.Reload'


def test_follow_pointing_makes_tmdb_helper_drop_what_it_was_doing(monkeypatch):
    """Its check whether a result still belongs to what it watches reads the container it was
    last pointed at: a lookup of the spotlight still running writes its ratings after ours were
    cleared. Service.Reload is part of the name of its item: the old lookup no longer belongs,
    and also the title it holds is looked up anew."""
    home, _ = _follow_env(monkeypatch, MOVIE_CARD, TH_SHOW)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    assert RELOAD not in home.props
    nightcity.hero_tick(kept, SETTLE)
    first = home.props[RELOAD]
    assert first and TH_RATING not in home.props
    assert home.props['TMDbHelper.WidgetContainer'] == '9202'


def test_follow_each_pointing_is_a_new_reload(monkeypatch):
    home, fake = _follow_env(monkeypatch, MOVIE_CARD)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    nightcity.hero_tick(kept, SETTLE)
    first = home.props[RELOAD]
    fake.labels.update({'ListItem.DBID': '12', 'ListItem.Label': 'Arrival'})
    nightcity.hero_tick(kept, SETTLE + 0.25)
    nightcity.hero_tick(kept, 2 * SETTLE + 0.25)
    assert home.props[RELOAD] != first


def test_follow_keeps_nothing_before_tmdb_helper_was_pointed_at_the_card(monkeypatch):
    """It may hold the card's title with the ratings of the title before: a lookup left in the
    middle never replaces those. The real rating was 7.6, 7.5 was the spotlight's."""
    helper = {'TMDbHelper.ListItem.base_dbid': '11', 'TMDbHelper.ListItem.base_dbtype': 'movie',
              'TMDbHelper.ListItem.base_label': 'Inception', TH_RATING: '7.5'}
    home, _ = _follow_env(monkeypatch, MOVIE_CARD, helper)
    kept = nightcity.HeroRatings()
    for now in (0.0, 0.5, 1.0, SETTLE - 0.01):
        nightcity.hero_tick(kept, now)
    assert not kept.cache
    nightcity.hero_tick(kept, SETTLE)
    assert home.props['TMDbHelper.WidgetContainer'] == '9202'
    assert TH_RATING not in home.props


def test_follow_stays_pointed_while_only_an_empty_result_is_kept(monkeypatch):
    """TMDb Helper's poller may still be in another lookup: empty for HERO_STABLE s is no answer yet.
    Pointed a while longer, the real ratings still get kept."""
    helper = {'TMDbHelper.ListItem.base_dbid': '11', 'TMDbHelper.ListItem.base_dbtype': 'movie',
              'TMDbHelper.ListItem.base_label': 'Inception'}
    home, _ = _follow_env(monkeypatch, MOVIE_CARD, helper)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    nightcity.hero_tick(kept, SETTLE)
    for now in (SETTLE + 0.1, SETTLE + 0.1 + nightcity.HERO_STABLE, SETTLE + 2.0):
        nightcity.hero_tick(kept, now)
    assert home.props['TMDbHelper.WidgetContainer'] == '9202'
    home.props[TH_RATING] = '8.4'
    for now in (SETTLE + 2.5, SETTLE + 2.5 + nightcity.HERO_STABLE + 0.01):
        nightcity.hero_tick(kept, now)
    assert kept.cache[(('dbtype', 'movie'), ('dbid', '11'))]['TMDb_Rating'] == '8.4'
    nightcity.hero_tick(kept, SETTLE + 3.5)
    assert 'TMDbHelper.WidgetContainer' not in home.props  # the real ones: let go at once


def test_follow_lets_go_of_a_title_with_no_ratings_after_a_while(monkeypatch):
    helper = {'TMDbHelper.ListItem.base_dbid': '11', 'TMDbHelper.ListItem.base_dbtype': 'movie',
              'TMDbHelper.ListItem.base_label': 'Inception'}
    home, _ = _follow_env(monkeypatch, MOVIE_CARD, helper)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    nightcity.hero_tick(kept, SETTLE)
    nightcity.hero_tick(kept, SETTLE + 1.0)
    nightcity.hero_tick(kept, SETTLE + 2.0)
    nightcity.hero_tick(kept, SETTLE + nightcity.FOLLOW_EMPTY)
    assert 'TMDbHelper.WidgetContainer' not in home.props


def test_spotlight_pointed_again_drops_old_ratings_and_looks_anew(monkeypatch):
    """Back from a row: a lookup left there has the same two ways to land on the wrong title."""
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO}, MATRIX_ITEM,
                     {k: v for k, v in TH_MATRIX.items() if k != 'TMDbHelper.WidgetContainer'})
    nightcity.hero_tick(nightcity.HeroRatings(), 0.0)
    assert home.props['TMDbHelper.WidgetContainer'] == '9000'
    assert home.props[RELOAD]
    assert TH_RATING not in home.props


def test_follow_off_a_card_and_back_starts_over(monkeypatch):
    home, fake = _follow_env(monkeypatch, MOVIE_CARD)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    fake.true.discard(FOLLOW)
    nightcity.hero_tick(kept, 1.0)
    fake.true.add(FOLLOW)
    nightcity.hero_tick(kept, 2.0)
    nightcity.hero_tick(kept, 2.0 + SETTLE - 0.01)
    assert 'TMDbHelper.WidgetContainer' not in home.props
    nightcity.hero_tick(kept, 2.0 + SETTLE)
    assert home.props['TMDbHelper.WidgetContainer'] == '9202'


def test_follow_card_without_dbid_is_named_by_type_year_and_label(monkeypatch):
    """A Trending card: no library id. The label guards the line."""
    card = {'ListItem.DBType': 'movie', 'ListItem.Label': 'Dune', 'ListItem.Year': '2021'}
    helper = {'TMDbHelper.ListItem.base_dbtype': 'movie', 'TMDbHelper.ListItem.base_label': 'Dune',
              TH_RATING: '8.1'}
    home, _ = _follow_env(monkeypatch, card, helper)
    kept = nightcity.HeroRatings()
    _found_after_pointing(home, kept, **{TH_RATING: '8.1'})
    assert kept.cache[(('dbtype', 'movie'), ('year', '2021'), ('label', 'Dune'))]['TMDb_Rating'] == '8.1'
    assert home.props['nc.kept.follow.label'] == 'Dune'
    assert home.props['nc.kept.follow.TMDb_Rating'] == '8.1'


def test_hero_tick_keeps_nothing_for_a_card_when_tmdb_helper_is_on_another_title(monkeypatch):
    """The spotlight's ratings never go to the card."""
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO, FOLLOW}, dict(MATRIX_ITEM, **SHOW_CARD), TH_MATRIX)
    kept = nightcity.HeroRatings()
    for now in (0.0, 1.0, 2.0):
        nightcity.hero_tick(kept, now)
    assert 'nc.kept.follow.TMDb_Rating' not in home.props


def test_hero_tick_does_not_give_the_spotlight_the_cards_ratings(monkeypatch):
    """Off the card the spotlight's own title is named again, TMDb Helper's card is not its."""
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO}, MATRIX_ITEM, TH_SHOW)
    kept = nightcity.HeroRatings()
    for now in (0.0, 1.0, 2.0):
        nightcity.hero_tick(kept, now)
    assert 'nc.kept.9000.TMDb_Rating' not in home.props


def test_hero_tick_points_tmdb_helper_at_the_spotlight_without_focus(monkeypatch):
    """The cursor in the top menu, the spotlight rotates: it has ratings too."""
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO}, MATRIX_ITEM)
    nightcity.hero_tick(nightcity.HeroRatings(), 0.0)
    assert home.props['TMDbHelper.WidgetContainer'] == '9000'


TITLE_ONLY = nightcity.HERO_TITLE_ONLY


def test_title_only_setting_leaves_tmdb_helper_alone_on_the_spotlight(monkeypatch):
    """Also on its buttons."""
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO, MOVIE_FOCUS, TITLE_ONLY}, MATRIX_ITEM,
                     {'TMDbHelper.WidgetContainer': '9000'})
    nightcity.hero_tick(nightcity.HeroRatings(), 0.0)
    assert 'TMDbHelper.WidgetContainer' not in home.props


def test_title_only_setting_leaves_tmdb_helper_alone_on_a_card(monkeypatch):
    home, fake = _follow_env(monkeypatch, MOVIE_CARD)
    fake.true.add(TITLE_ONLY)
    kept = nightcity.HeroRatings()
    for now in (0.0, SETTLE, SETTLE + 1.0):
        nightcity.hero_tick(kept, now)
    assert 'TMDbHelper.WidgetContainer' not in home.props


def test_title_only_setting_takes_what_is_shown_and_keeps_nothing(monkeypatch):
    """Switched on while ratings are up. TMDb Helper's properties of the title stay: nothing of
    them may get kept."""
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO}, MATRIX_ITEM, TH_MATRIX)
    fake = __import__('sys').modules['xbmc']
    kept = nightcity.HeroRatings()
    for now in (0.0, 1.0, 2.0):
        nightcity.hero_tick(kept, now)
    assert home.props['nc.kept.9000.TMDb_Rating'] == '8.2'
    fake.true.add(TITLE_ONLY)
    cached = dict(kept.cache)
    for now in (3.0, 4.0, 5.0):
        nightcity.hero_tick(kept, now)
    assert not [name for name in home.props if name.startswith('nc.kept.')]
    assert kept.cache == cached
    fake.true.discard(TITLE_ONLY)  # kept for the session: back at once when it goes off again
    nightcity.hero_tick(kept, 6.0)
    assert home.props['nc.kept.9000.TMDb_Rating'] == '8.2'


def test_title_only_setting_leaves_the_episode_list_of_an_info_page_alone(monkeypatch):
    """A title's page goes on as it was: TMDb Helper's, the episodes' kept ratings."""
    fake_props = {'TMDbHelper.WidgetContainer': ''}
    home = _hero_env(monkeypatch, {nightcity.INFO_EPISODES, TITLE_ONLY},
                     {'Container(5100).ListItem.Label': 'Pilot', 'Container(5100).ListItem.Season': '1',
                      'Container(5100).ListItem.Episode': '1', 'Container(5100).ListItem.DBType': 'episode'},
                     dict(fake_props, **{'TMDbHelper.ListItem.base_dbtype': 'episode', 'TMDbHelper.ListItem.base_label': 'Pilot',
                                         'TMDbHelper.ListItem.Rating': '8.5'}))
    kept = nightcity.HeroRatings()
    for now in (0.0, 1.0, 2.0):
        nightcity.hero_tick(kept, now)
    assert home.props['nc.kept.5100.TMDb_Rating'] == '8.5'


def test_hero_tick_leaves_everything_alone_under_a_dialog(monkeypatch):
    home = _hero_env(monkeypatch, {HOME, nightcity.HERO_DIALOG, MOVIE_HERO}, MATRIX_ITEM,
                     {'TMDbHelper.WidgetContainer': '9000'})
    nightcity.hero_tick(nightcity.HeroRatings(), 0.0)
    assert home.props == {'TMDbHelper.WidgetContainer': '9000'}


def test_hero_tick_lets_tmdb_helper_go_off_home(monkeypatch):
    home = _hero_env(monkeypatch, set(), {}, {'TMDbHelper.WidgetContainer': '9001'})
    nightcity.hero_tick(nightcity.HeroRatings(), 0.0)
    assert 'TMDbHelper.WidgetContainer' not in home.props


def test_hero_tick_keeps_the_ratings_once_focus_leaves(monkeypatch):
    home = _hero_env(monkeypatch, {HOME, MOVIE_HERO, MOVIE_FOCUS}, MATRIX_ITEM, TH_MATRIX)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    nightcity.hero_tick(kept, nightcity.HERO_STABLE)
    assert home.props['nc.kept.9000.TMDb_Rating'] == '8.2'
    assert home.props['nc.kept.9000.dbid'] == '5'
    # focus on a row: TMDb Helper lets go and clears its properties, the hero keeps them
    sys_xbmc = __import__('sys').modules['xbmc']
    sys_xbmc.true.discard(MOVIE_FOCUS)
    for key in list(TH_MATRIX):
        home.props.pop(key, None)
    nightcity.hero_tick(kept, 2.0)
    assert home.props['nc.kept.9000.TMDb_Rating'] == '8.2'
    # it rotates on and back
    sys_xbmc.labels.update({'Container(9000).ListItem.DBID': '6', 'Container(9000).ListItem.Label': 'Other'})
    nightcity.hero_tick(kept, 3.0)
    assert 'nc.kept.9000.dbid' not in home.props
    sys_xbmc.labels.update(MATRIX_ITEM)
    nightcity.hero_tick(kept, 4.0)
    assert home.props['nc.kept.9000.TMDb_Rating'] == '8.2'
    assert home.props['nc.kept.9000.dbid'] == '5'


def test_hero_tick_waits_for_tmdb_helper(monkeypatch):
    """Busy, or still on the title before: nothing is kept."""
    for busy in ({'TMDbHelper.IsUpdating': 'True'}, {'TMDbHelper.IsUpdatingRatings': 'True'},
                 {'TMDbHelper.ListItem.base_dbid': '4'}):
        home = _hero_env(monkeypatch, {HOME, MOVIE_HERO, MOVIE_FOCUS}, MATRIX_ITEM, dict(TH_MATRIX, **busy))
        kept = nightcity.HeroRatings()
        nightcity.hero_tick(kept, 0.0)
        nightcity.hero_tick(kept, nightcity.HERO_STABLE)
        assert kept.cache == {}, busy
        assert 'nc.kept.9000.dbid' not in home.props


def test_hero_tick_keeps_the_ratings_of_an_info_page(monkeypatch):
    """A page opens while TMDb Helper still has the title before: nothing shows until its lookup is
    done. A title kept on Home shows on its page at once."""
    page = {'ListItem.DBID': '11', 'ListItem.DBType': 'movie', 'ListItem.Label': 'Inception'}
    home = _hero_env(monkeypatch, {HOME, nightcity.HERO_DIALOG, nightcity.INFO_PAGE}, page, TH_MATRIX)
    kept = nightcity.HeroRatings()
    kept.cache[M5] = _ratings(**MATRIX)
    for now in (0.0, 1.0):
        nightcity.hero_tick(kept, now)
    assert not [name for name in home.props if name.startswith('nc.kept.')]
    home.props.update({'TMDbHelper.ListItem.base_dbid': '11', 'TMDbHelper.ListItem.TMDb_Rating': '8.4'})
    for now in (2.0, 2.01 + nightcity.HERO_STABLE):
        nightcity.hero_tick(kept, now)
    assert (home.props['nc.kept.info.dbid'], home.props['nc.kept.info.TMDb_Rating']) == ('11', '8.4')
    __import__('sys').modules['xbmc'].labels.update({'ListItem.DBID': '5', 'ListItem.Label': 'The Matrix'})
    nightcity.hero_tick(kept, 4.0)
    assert (home.props['nc.kept.info.dbid'], home.props['nc.kept.info.TMDb_Rating']) == ('5', '8.2')


def test_hero_tick_keeps_the_ratings_of_an_info_page_without_a_library_id(monkeypatch):
    """A page of a TMDb Helper chain, over a window that is not Home."""
    page = {'ListItem.DBType': 'movie', 'ListItem.Label': 'The Matrix', 'ListItem.Year': '1999'}
    props = {k: v for k, v in TH_MATRIX.items() if not k.endswith(('base_dbid', 'WidgetContainer'))}
    home = _hero_env(monkeypatch, {nightcity.INFO_PAGE}, page, props)
    kept = nightcity.HeroRatings()
    for now in (0.0, nightcity.HERO_STABLE):
        nightcity.hero_tick(kept, now)
    assert (home.props['nc.kept.info.label'], home.props['nc.kept.info.TMDb_Rating']) == ('The Matrix', '8.2')


def test_hero_tick_keeps_budget_and_box_office_of_an_info_page(monkeypatch):
    """TMDb Helper names the new title before its lookup is done: the budget of the title before
    never shows on the new page, the page's own once the lookup is done."""
    page = {'ListItem.DBID': '11', 'ListItem.DBType': 'movie', 'ListItem.Label': 'Inception'}
    before = dict(TH_MATRIX, **{'TMDbHelper.ListItem.Budget': '$63,000,000',
                                'TMDbHelper.ListItem.Revenue': '$463,517,383'})
    home = _hero_env(monkeypatch, {HOME, nightcity.HERO_DIALOG, nightcity.INFO_PAGE}, page, before)
    kept = nightcity.HeroRatings()
    home.props.update({'TMDbHelper.ListItem.base_dbid': '11', 'TMDbHelper.IsUpdating': 'True'})
    for now in (0.0, 1.0):
        nightcity.hero_tick(kept, now)
    assert 'nc.kept.info.Budget' not in home.props
    del home.props['TMDbHelper.IsUpdating']
    home.props.update({'TMDbHelper.ListItem.Budget': '$160,000,000', 'TMDbHelper.ListItem.Revenue': '',
                       'TMDbHelper.ListItem.TMDb_Rating': '8.4'})
    for now in (2.0, 2.01 + nightcity.HERO_STABLE):
        nightcity.hero_tick(kept, now)
    assert home.props['nc.kept.info.Budget'] == '$160,000,000'
    assert 'nc.kept.info.Revenue' not in home.props


EPISODE_ITEM = {'Container(5100).ListItem.DBID': '806', 'Container(5100).ListItem.DBType': 'episode',
                'Container(5100).ListItem.Label': "Cat's in the Bag...", 'Container(5100).ListItem.Season': '1',
                'Container(5100).ListItem.Episode': '2'}
TH_EPISODE = {'TMDbHelper.ListItem.base_dbid': '806', 'TMDbHelper.ListItem.base_dbtype': 'episode',
              'TMDbHelper.ListItem.base_label': "Cat's in the Bag...", 'TMDbHelper.ListItem.TMDb_Rating': '8.9',
              'TMDbHelper.ListItem.Rating': '8.312'}


def test_hero_tick_keeps_the_ratings_of_the_focused_episode(monkeypatch):
    """On an episode's info page TMDb Helper watches the episode list (5100, the page sets its
    TMDbHelper.WidgetContainer): the service keeps what it has for the focused episode."""
    home = _hero_env(monkeypatch, {HOME, nightcity.HERO_DIALOG, nightcity.INFO_EPISODES}, EPISODE_ITEM, TH_EPISODE)
    kept = nightcity.HeroRatings()
    nightcity.hero_tick(kept, 0.0)
    nightcity.hero_tick(kept, nightcity.HERO_STABLE)
    assert home.props['nc.kept.5100.TMDb_Rating'] == '8.3'
    assert home.props['nc.kept.5100.episode'] == '2'
    assert 'TMDbHelper.WidgetContainer' not in home.props
    # TMDb Helper still on the episode before: nothing kept for this one
    sys_xbmc = __import__('sys').modules['xbmc']
    sys_xbmc.labels.update({'Container(5100).ListItem.DBID': '807', 'Container(5100).ListItem.Label': 'Pilot',
                            'Container(5100).ListItem.Episode': '1'})
    nightcity.hero_tick(kept, 2.0)
    nightcity.hero_tick(kept, 3.0)
    assert 'nc.kept.5100.episode' not in home.props


PLAYING_MATRIX = {'VideoPlayer.Title': 'The Matrix', 'VideoPlayer.IMDBNumber': 'tt0133093',
                  'Player.FilenameAndPath': 'http://jellyfin:8096/Videos/1/stream.mkv'}
TH_PLAYER_MATRIX = {'TMDbHelper.Player.DBType': 'movie', 'TMDbHelper.Player.Title': 'The Matrix',
                    'TMDbHelper.Player.imdb_id': 'tt0133093', 'TMDbHelper.Player.TMDb_Rating': '8.2',
                    'TMDbHelper.Player.Top250': '16'}


@pytest.mark.parametrize('props, playing, same', [
    ({'DBType': 'movie', 'imdb_id': 'tt1', 'Title': 'A'}, {'IMDBNumber': 'tt1', 'Title': 'B'}, True),
    ({'DBType': 'movie', 'imdb_id': 'tt1', 'Title': 'A'}, {'IMDBNumber': 'tt2', 'Title': 'A'}, False),
    ({'DBType': 'movie', 'imdb_id': '', 'Title': 'A'}, {'IMDBNumber': 'tt2', 'Title': 'A'}, True),
    ({'DBType': 'movie', 'imdb_id': 'tt1', 'Title': 'A'}, {'IMDBNumber': '', 'Title': 'B'}, False),
    ({'DBType': 'episode', 'Season': '1', 'Episode': '2', 'Title': 'Cat', 'TVShowTitle': 'BB'},
     {'Season': '1', 'Episode': '2', 'Title': 'Katze', 'TVShowTitle': 'BB'}, True),
    ({'DBType': 'episode', 'Season': '1', 'Episode': '1', 'Title': 'Pilot', 'TVShowTitle': 'BB'},
     {'Season': '1', 'Episode': '2', 'Title': 'Cat', 'TVShowTitle': 'BB'}, False),
    ({'DBType': 'episode', 'Season': '1', 'Episode': '2', 'Title': 'Cat', 'TVShowTitle': 'BB'},
     {'Season': '1', 'Episode': '2', 'Title': 'Other', 'TVShowTitle': 'Other show'}, False),
    ({'DBType': '', 'Title': 'A'}, {'Title': 'A'}, False),
])
def test_player_same_title(props, playing, same):
    """TMDb Helper's player properties belong to what plays: it sets them again for a new item
    only once that has started, before that they are the last item's."""
    assert nightcity.player_same_title(props, playing) is same


def _player_env(monkeypatch, labels, props):
    return _hero_env(monkeypatch, {nightcity.PLAYER_VIDEO}, labels, props)


def test_player_tick_keeps_the_ratings_of_what_plays(monkeypatch):
    home = _player_env(monkeypatch, PLAYING_MATRIX, TH_PLAYER_MATRIX)
    kept = nightcity.HeroRatings()
    nightcity.player_tick(kept, 0.0)
    assert 'nc.kept.player.file' not in home.props
    nightcity.player_tick(kept, nightcity.HERO_STABLE)
    assert home.props['nc.kept.player.TMDb_Rating'] == '8.2'
    assert home.props['nc.kept.player.Top250'] == '16'
    assert home.props['nc.kept.player.file'] == PLAYING_MATRIX['Player.FilenameAndPath']
    # the next item starts: TMDb Helper still has the last one's until it has started
    sys_xbmc = __import__('sys').modules['xbmc']
    sys_xbmc.labels.update({'VideoPlayer.Title': 'Other', 'VideoPlayer.IMDBNumber': 'tt9',
                            'Player.FilenameAndPath': 'http://jellyfin:8096/Videos/2/stream.mkv'})
    nightcity.player_tick(kept, 2.0)
    nightcity.player_tick(kept, 3.0)
    assert 'nc.kept.player.file' not in home.props
    assert 'nc.kept.player.TMDb_Rating' not in home.props
    # back to the first: its ratings at once
    sys_xbmc.labels.update(PLAYING_MATRIX)
    for key in list(TH_PLAYER_MATRIX):
        home.props.pop(key)
    nightcity.player_tick(kept, 4.0)
    assert home.props['nc.kept.player.TMDb_Rating'] == '8.2'
    # playback ends
    sys_xbmc.true.discard(nightcity.PLAYER_VIDEO)
    nightcity.player_tick(kept, 5.0)
    assert not [k for k in home.props if k.startswith('nc.kept.player.')]


def test_player_tick_keeps_an_episodes_own_ratings(monkeypatch):
    """For an episode the episode's own: TMDb from its vote; Top250 and the rest are the show's."""
    playing = {'VideoPlayer.Title': 'Pilot', 'VideoPlayer.TVShowTitle': 'Breaking Bad', 'VideoPlayer.Season': '1',
               'VideoPlayer.Episode': '1', 'Player.FilenameAndPath': 'http://jellyfin:8096/Videos/3/stream.mkv'}
    props = {'TMDbHelper.Player.DBType': 'episode', 'TMDbHelper.Player.Title': 'Pilot',
             'TMDbHelper.Player.TVShowTitle': 'Breaking Bad', 'TMDbHelper.Player.Season': '1',
             'TMDbHelper.Player.Episode': '1', 'TMDbHelper.Player.TMDb_Rating': '8.9',
             'TMDbHelper.Player.Top250': '1', 'TMDbHelper.Player.Rating': '8.44'}
    home = _player_env(monkeypatch, playing, props)
    kept = nightcity.HeroRatings()
    nightcity.player_tick(kept, 0.0)
    nightcity.player_tick(kept, nightcity.HERO_STABLE)
    assert home.props['nc.kept.player.TMDb_Rating'] == '8.4'
    assert 'nc.kept.player.Top250' not in home.props


@pytest.mark.parametrize('item, labels, heading', [
    ('ListItem', {'ListItem.Plot': 'Long text', 'ListItem.Title': 'The Matrix', 'ListItem.Label': 'The Matrix'},
     'The Matrix'),
    # a TMDb person has a name and no title
    ('ListItem', {'ListItem.Plot': 'Long text', 'ListItem.Label': 'Keanu Reeves'}, 'Keanu Reeves'),
    # an episode page reads the episode of its list
    ('Container(5100).ListItem', {'Container(5100).ListItem.Plot': 'Long text',
                                  'Container(5100).ListItem.Title': 'Pilot', 'ListItem.Title': 'Breaking Bad'},
     'Pilot'),
])
def test_plot_opens_the_whole_text_in_the_viewer(monkeypatch, item, labels, heading):
    import types
    shown = []
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', FakeXbmc(set(), labels))
    monkeypatch.setitem(__import__('sys').modules, 'xbmcgui', types.SimpleNamespace(
        Dialog=lambda: types.SimpleNamespace(textviewer=lambda h, t: shown.append((h, t)))))
    nightcity.COMMANDS['plot'](item)
    assert shown == [(heading, 'Long text')]


def test_plot_reads_the_page_item_by_default(monkeypatch):
    import types
    shown = []
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', FakeXbmc(set(), {'ListItem.Plot': 'x', 'ListItem.Label': 'y'}))
    monkeypatch.setitem(__import__('sys').modules, 'xbmcgui', types.SimpleNamespace(
        Dialog=lambda: types.SimpleNamespace(textviewer=lambda h, t: shown.append((h, t)))))
    nightcity.COMMANDS['plot']()
    assert shown == [('y', 'x')]


# --- Back held: back to where the browsing started ---------------------------------------------

def _start_env(monkeypatch, labels, props):
    fake = FakeXbmc(set(), labels)
    home = FakeHome()
    home.props.update(props)
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    return fake, home


def test_back_to_start_outside_a_chain_is_a_back(monkeypatch):
    fake, home = _start_env(monkeypatch, {}, {})
    nightcity.back_to_start()
    assert fake.builtins == ['Action(Back)'] and home.props == {}


def test_back_to_start_ends_a_chain_from_a_tmdb_title(monkeypatch):
    """Deep in a chain whose first page the skin cannot open by itself the chain just ends: back
    under its first page, every way back gone with its pages."""
    fake, home = _start_env(monkeypatch, {'Window(Home).Property(TMDbHelper.Position)': '4'}, {
        'TMDbHelper.Instance': 'True', 'nc.ret.1': 'first', 'nc.ret.2': 'x', 'nc.ret.3': 'y', 'nc.ret.top': '3'})
    nightcity.back_to_start()
    assert fake.builtins == []
    assert home.props == {'TMDbHelper.Instance': 'True', 'TMDbHelper.Command': 'exit'}


def test_back_to_start_opens_a_library_first_page_again(monkeypatch):
    """A chain from a library title's page: the chain ends and the skin opens that page again,
    the first page's way back kept for it, the later ones gone."""
    fake, home = _start_env(monkeypatch, {'Window(Home).Property(TMDbHelper.Position)': '3'}, {
        'TMDbHelper.Instance': 'True', 'nc.ret.1': 'first', 'nc.ret.2': 'x', 'nc.ret.top': '2',
        'TMDbHelper.Path.1': 'plugin://script.skinvariables/?info=get_dbitem_movie_details&dbid=7'})
    calls = []
    monkeypatch.setattr(nightcity, 'reopen_first_page', lambda h, *a: calls.append(a))
    nightcity.back_to_start()
    assert calls == [('movie', '7')] and fake.builtins == []


def test_reopen_first_page_covers_home_and_keeps_the_first_way_back(monkeypatch):
    fake, home = _start_env(monkeypatch, {}, {'TMDbHelper.Instance': 'True', 'nc.ret.1': 'first',
                                              'nc.ret.2': 'x', 'nc.ret.top': '2'})
    details = {'movieid': 7, 'file': '/m.mkv', 'title': 'M', 'art': {'fanart': 'f.jpg'}}
    monkeypatch.setattr(nightcity, '_library_details', lambda t, i: details)
    monkeypatch.setattr(nightcity, '_chain_exit', lambda h: True)
    opened = []
    monkeypatch.setattr(nightcity, 'library_info', lambda t, d: opened.append((t, d, dict(home.props))))
    nightcity.reopen_first_page(home, 'movie', '7')
    (kind, got, props), = opened
    assert (kind, got) == ('movie', details)
    assert props.pop('nc.info.opening')  # claimed from the start
    assert props == {'TMDbHelper.Instance': 'True', 'nc.ret.1': 'first', 'nc.returning': '1',
                     'nc.returning.fanart': 'f.jpg', 'nc.chain.reopen': '1'}
    # the page closed (or never showed): no cover, no reopen mark left
    assert 'nc.returning' not in home.props and 'nc.chain.reopen' not in home.props


def test_back_to_start_opens_no_second_page_while_one_is_on_its_way(monkeypatch):
    import time
    fake, home = _start_env(monkeypatch, {'Window(Home).Property(TMDbHelper.Position)': '3'}, {
        'TMDbHelper.Instance': 'True', 'nc.info.opening': str(time.time()),
        'TMDbHelper.Path.1': 'plugin://script.skinvariables/?info=get_dbitem_movie_details&dbid=7'})
    monkeypatch.setattr(nightcity, 'reopen_first_page', lambda h, *a: pytest.fail('reopened'))
    nightcity.back_to_start()
    assert fake.builtins == [] and 'TMDbHelper.Command' not in home.props


def test_reopen_first_page_lifts_the_cover_when_the_chain_stays(monkeypatch):
    fake, home = _start_env(monkeypatch, {}, {'TMDbHelper.Instance': 'True'})
    monkeypatch.setattr(nightcity, '_library_details', lambda t, i: {'movieid': 7, 'file': '', 'title': '', 'art': {}})
    monkeypatch.setattr(nightcity, '_chain_exit', lambda h: False)
    monkeypatch.setattr(nightcity, 'library_info', lambda t, d: pytest.fail('opened'))
    nightcity.reopen_first_page(home, 'movie', '7')
    assert 'nc.returning' not in home.props and 'nc.chain.reopen' not in home.props


@pytest.mark.parametrize('path, expected', [
    ('plugin://script.skinvariables/?info=get_dbitem_movie_details&dbid=7', ('movie', '7')),
    ('plugin://script.skinvariables/?info=get_dbitem_episode_details&dbid=12', ('episode', '12')),
    ('plugin://script.skinvariables/?info=get_dbitem_tvshow_details&dbid=3', ('tvshow', '3')),
    ('plugin://script.skinvariables/?info=get_dbitem_season_details&dbid=4', None),
    ('plugin://plugin.video.themoviedb.helper/?info=details&tmdb_type=movie&tmdb_id=603', None),
    ('', None),
])
def test_chain_first_page(path, expected):
    assert nightcity.chain_first_page(path) == expected


def test_back_to_start_ends_a_chain_from_the_player(monkeypatch):
    """A chain from the OSD cast row has no page before its first: it ends, and the player comes
    back with its controls on their own first button (play or resume), the quick way back to the
    video; not on the cast row's person, where a plain Back walks back to (nc.osd.ret)."""
    fake, home = _start_env(monkeypatch, {'Window(Home).Property(TMDbHelper.Position)': '3'}, {
        'TMDbHelper.Instance': 'True', 'nc.osd.ret': '2', 'nc.osd.ret.tab': 'crew', 'nc.ret.2': 'x',
        'nc.chain.return': 'osd'})
    nightcity.back_to_start()
    assert fake.builtins == []
    assert home.props['TMDbHelper.Command'] == 'exit' and home.props['nc.chain.return'] == 'controls'
    assert 'nc.osd.ret' not in home.props and 'nc.osd.ret.tab' not in home.props


ROWS = '!Window.IsActive(movieinformation) + [Window.IsActive(videobookmarks) | Window.IsActive(1141)]'


@pytest.mark.parametrize('chain', [{}, {'TMDbHelper.Instance': 'True'}])
def test_back_to_start_in_the_player_rows_goes_to_the_controls(monkeypatch, chain):
    """Back held in the chapter or cast row of the player: the rows close and the controls take
    the focus on their own first button (play or resume, 602 in VideoOSD.xml), where Back held
    in a chain from the cast row ends too. Whatever a chain still ends meanwhile: no Back, no
    command to TMDb Helper."""
    fake, home = _start_env(monkeypatch, {}, dict(chain))
    fake.true.add(ROWS)
    nightcity.back_to_start()
    assert fake.builtins == ['Dialog.Close(1141,true)', 'Dialog.Close(videobookmarks,true)', 'SetFocus(602)']
    assert home.props == chain


def test_back_to_start_on_the_first_page_is_a_back(monkeypatch):
    fake, home = _start_env(monkeypatch, {'Window(Home).Property(TMDbHelper.Position)': '1'}, {
        'TMDbHelper.Instance': 'True', 'nc.ret.1': 'first'})
    nightcity.back_to_start()
    assert fake.builtins == ['Action(Back)'] and 'TMDbHelper.Command' not in home.props


# --- trailer ------------------------------------------------------------------------------------

@pytest.mark.parametrize('wanted, video, info_open, started, seconds, state', [
    (True, False, True, False, 0.0, 'wait'),
    (True, True, True, False, 1.0, 'play'),
    (True, True, True, True, 90.0, 'play'),
    # it ended, Back or the stop key stopped it
    (True, False, True, True, 90.0, 'over'),
    (False, True, True, True, 9.0, 'over'),
    # the page closed (a chain page left, Info pressed)
    (True, True, False, True, 9.0, 'over'),
    # the plugin never started it
    (True, False, True, False, nightcity.TRAILER_START, 'over'),
])
def test_trailer_state(wanted, video, info_open, started, seconds, state):
    assert nightcity.trailer_state(wanted, video, info_open, started, seconds) == state


def test_play_windowed_quotes_the_path():
    """The trailer plays without the switch to the player (,1): over its page, which shows it in
    full screen; no question to resume a trailer file."""
    assert nightcity.play_windowed('plugin://plugin.video.youtube/play/?video_id=a,b"c') == \
        'PlayMedia("plugin://plugin.video.youtube/play/?video_id=a,b\\"c",1,noresume)'


def test_play_windowed_or_in_the_player():
    assert nightcity.play_windowed('x', windowed=False) == 'PlayMedia("x",noresume)'


@pytest.mark.parametrize('adjust, full', [(0, False), (None, False), (1, True), (2, True)])
def test_trailer_full_screen_when_the_refresh_rate_follows_the_video(adjust, full):
    """Kodi gives the display the video's refresh rate only in its player window: over the page a
    24p trailer judders at 60 Hz."""
    assert nightcity.trailer_full_screen(adjust) is full


@pytest.mark.parametrize('dbid, tmdb_id, page', [
    ('5', '603', ('movie', '5')), ('', '603', ('tmdb', '603')), ('-1', '603', ('tmdb', '603')),
    ('', '', None), ('', 'x', None),
])
def test_trailer_page(dbid, tmdb_id, page):
    assert nightcity.trailer_page(dbid, tmdb_id) == page


class FullScreenXbmc(FakeXbmc):
    """The trailer plays once started, for `end` polls; the page is back after it."""

    def __init__(self, labels, end=3, true=()):
        super().__init__(set(true) | {'System.HasAddon(plugin.video.youtube)', 'System.AddonIsEnabled(plugin.video.youtube)',
                                      'Window.IsActive(movieinformation)'}, labels)
        self.polls, self.end, self.played = 0, end, False

    def executebuiltin(self, command, wait=False):
        self.played = self.played or command.startswith('PlayMedia')
        super().executebuiltin(command)

    def getCondVisibility(self, condition):
        if condition in ('Player.HasVideo', 'Player.HasMedia'):
            return self.played and self.polls < self.end
        if condition == '!Window.IsActive(fullscreenvideo) + !Window.IsActive(movieinformation)':
            return self.played and self.polls >= self.end
        return super().getCondVisibility(condition)


def test_trailer_in_the_player_opens_a_library_page_again(monkeypatch):
    """With the refresh rate following the video the trailer plays in the player window, the page
    closes (Kodi leaves it open when another dialog is on top) and opens again afterwards, its
    trailer button in focus."""
    fake = FullScreenXbmc({'ListItem.Trailer': 'plugin://plugin.video.youtube/play/?video_id=x', 'ListItem.DBID': '5'})
    home = _trailer_env(monkeypatch, fake, refresh_rate=2)
    opened = []
    monkeypatch.setattr(nightcity, 'info', lambda kind, dbid: opened.append((kind, dbid)))
    nightcity.trailer()
    assert fake.builtins == ['SetFocus(9008)', 'PlayMedia("plugin://plugin.video.youtube/play/?video_id=x",noresume)',
                             'Dialog.Close(movieinformation,true)', 'ActivateWindow(fullscreenvideo)']
    assert opened == [('movie', '5')]
    assert 'nc.trailer' not in home.props and home.props['nc.trailer.back'] == '1'


def test_trailer_in_the_player_opens_a_tmdb_page_in_a_new_chain(monkeypatch):
    fake = FullScreenXbmc({'ListItem.Trailer': 'x', 'ListItem.UniqueID(tmdb)': '27205'}, true={nightcity.CHAIN_FREE})
    _trailer_env(monkeypatch, fake, refresh_rate=1)
    nightcity.trailer()
    assert fake.builtins[-2:] == ['RunScript(plugin.video.themoviedb.helper,add_tmdb=27205,tmdb_type=movie,call_auto=1190)',
                                  'SetProperty(nc.chain.claim,1,home)']


def test_trailer_in_the_player_that_never_starts_leaves_the_page(monkeypatch):
    fake = FullScreenXbmc({'ListItem.Trailer': 'x', 'ListItem.DBID': '5'}, end=0)
    _trailer_env(monkeypatch, fake, refresh_rate=2)
    monkeypatch.setattr(nightcity, 'info', lambda *a: pytest.fail('page opened'))
    nightcity.trailer()
    assert fake.builtins == ['SetFocus(9008)', 'PlayMedia("x",noresume)']


class TrailerXbmc(FakeXbmc):
    """The trailer starts after `start` polls and ends after `end` more."""

    def __init__(self, labels, start=2, end=3, true=()):
        super().__init__(set(true) | {'Window.IsActive(movieinformation)', 'Control.HasFocus(9099)'}, labels)
        self.polls, self.start, self.end = 0, start, end

    def getCondVisibility(self, condition):
        if condition == 'Player.HasVideo':
            return self.start <= self.polls < self.start + self.end
        return super().getCondVisibility(condition)


def _trailer_env(monkeypatch, fake, props=None, refresh_rate=0):
    home = FakeHome()
    home.props.update(props or {'nc.trailer': '1'})
    monkeypatch.setattr(nightcity, '_setting', {'videoplayer.adjustrefreshrate': refresh_rate}.get)

    class Monitor:
        def waitForAbort(self, timeout):
            fake.polls += 1
            return False

    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    monkeypatch.setattr(nightcity, '_monitor', lambda *a: Monitor())
    return home


def test_trailer_plays_over_the_page_and_hands_the_focus_back(monkeypatch):
    fake = TrailerXbmc({'ListItem.Trailer': 'plugin://plugin.video.youtube/play/?video_id=x'},
                       true={'System.HasAddon(plugin.video.youtube)', 'System.AddonIsEnabled(plugin.video.youtube)'})
    home = _trailer_env(monkeypatch, fake)
    nightcity.trailer()
    assert fake.builtins == ['PlayMedia("plugin://plugin.video.youtube/play/?video_id=x",1,noresume)', 'SetFocus(9008)']
    assert 'nc.trailer' not in home.props
    assert nightcity.COMMANDS['trailer'] is nightcity.trailer


def test_trailer_that_comes_after_back_is_stopped(monkeypatch):
    """Back while the plugin still resolves the trailer: once it starts, under a page that no
    longer shows it, it stops. A library title started meanwhile (it has a database id) plays."""
    fake = TrailerXbmc({'ListItem.Trailer': 'x'}, start=3, end=50)
    home = _trailer_env(monkeypatch, fake)
    original = fake.getCondVisibility

    def visible(condition):
        if fake.polls == 1:
            home.clearProperty('nc.trailer')  # Back
        if condition == 'Player.HasVideo + String.IsEmpty(VideoPlayer.DBID)':
            return original('Player.HasVideo')
        return original(condition)
    fake.getCondVisibility = visible
    nightcity.trailer()
    assert fake.builtins[-1] == 'PlayerControl(Stop)'


def test_trailer_needs_a_trailer_and_no_video(monkeypatch):
    fake = TrailerXbmc({'ListItem.Trailer': 'x'}, true={'Player.HasVideo'})
    fake.getCondVisibility = FakeXbmc.getCondVisibility.__get__(fake)
    home = _trailer_env(monkeypatch, fake)
    nightcity.trailer()
    fake2 = TrailerXbmc({})
    home2 = _trailer_env(monkeypatch, fake2)
    nightcity.trailer()
    assert fake.builtins == fake2.builtins == ["SetFocus(9008)"]
    assert 'nc.trailer' not in home.props and 'nc.trailer' not in home2.props


@pytest.mark.parametrize('true, asked', [
    (set(), 'InstallAddon(plugin.video.youtube)'),
    ({'System.HasAddon(plugin.video.youtube)'}, 'EnableAddon(plugin.video.youtube)'),
])
def test_trailer_without_the_youtube_add_on_offers_it(monkeypatch, true, asked):
    """A YouTube trailer (Jellyfin for Kodi and TMDb Helper store them so) needs the YouTube
    add-on: without it the click offers to install it (Kodi asks first), a disabled one to
    enable it; nothing plays."""
    fake = TrailerXbmc({'ListItem.Trailer': 'plugin://plugin.video.youtube/play/?video_id=x'}, true=true)
    home = _trailer_env(monkeypatch, fake)
    nightcity.trailer()
    assert fake.builtins == [asked, 'SetFocus(9008)']
    assert 'nc.trailer' not in home.props


@pytest.mark.parametrize('path, installed, enabled, builtin', [
    ('plugin://plugin.video.youtube/play/?video_id=x', False, False, 'InstallAddon(plugin.video.youtube)'),
    ('plugin://plugin.video.youtube/play/?video_id=x', True, False, 'EnableAddon(plugin.video.youtube)'),
    ('plugin://plugin.video.youtube/play/?video_id=x', True, True, None),
    ('plugin://plugin.video.jellyfin/trailer?id=1&mode=play', False, False, None),
    ('/movies/Alien-trailer.mkv', False, False, None),
])
def test_trailer_addon_builtin(path, installed, enabled, builtin):
    assert nightcity.trailer_addon_builtin(path, installed, enabled) == builtin


SHOW = [{'episodeid': 20, 'season': 2, 'episode': 1}, {'episodeid': 1, 'season': 0, 'episode': 1},
        {'episodeid': 11, 'season': 1, 'episode': 1}, {'episodeid': 13, 'season': 1, 'episode': 3},
        {'episodeid': 12, 'season': 1, 'episode': 2}, {'episodeid': 2, 'season': 0, 'episode': 2}]


def test_following_episodes_in_season_and_episode_order():
    """An episode played from its page queues the rest of the show (Kodi plays a playlist's next
    item on its own, Player.Open with one item plays only that one). Specials stay out."""
    assert nightcity.following_episodes(12, SHOW) == [13, 20]
    assert nightcity.following_episodes(20, SHOW) == []


def test_following_episodes_after_a_special_are_specials():
    assert nightcity.following_episodes(1, SHOW) == [2]


def test_following_episodes_of_an_unknown_episode():
    assert nightcity.following_episodes(99, SHOW) == []


def test_autoplay_episodes_follows_kodis_setting():
    """Kodi's "Play next video automatically" (videoplayer.autoplaynextitem): 2 is episodes."""
    assert nightcity.autoplay_episodes([2, 3])
    assert not nightcity.autoplay_episodes([0, 1, 3])
    assert not nightcity.autoplay_episodes(None)


# --- the position bar of the library grid -------------------------------------------------------

@pytest.mark.parametrize('letter,key', [('A', 'A'), ('z', 'Z'), ('Ä', 'A'), ('É', 'E'), ('1', '#'), ('', '#'), ('日', '#')])
def test_bar_letter(letter, key):
    assert nightcity.bar_letter(letter) == key


@pytest.mark.parametrize('value,key', [('1994', '1994'), ('', 'none'), ('0', 'none')])
def test_bar_year(value, key):
    assert nightcity.bar_year(value) == key


@pytest.mark.parametrize('value,key', [('2026-11-04 21:50:00', 'Nov 26'), ('2019-01-31', 'Jan 19'), ('', 'none'),
                                       ('garbage', 'none'), ('2019-13-01', 'none')])
def test_bar_month(value, key):
    assert nightcity.bar_month(value) == key


@pytest.mark.parametrize('value,key', [('8.3', '8'), ('8,3', '8'), ('10.0', '10'), ('0.5', '0'), ('0.0', 'none'),
                                       ('', 'none'), ('n/a', 'none')])
def test_bar_rating(value, key):
    assert nightcity.bar_rating(value) == key


@pytest.mark.parametrize('value,key', [('95', '1:30'), ('90', '1:30'), ('89', '1:00'), ('120', '2:00'), ('29', '0:00'),
                                       ('200', '3:00'), ('', 'none'), ('0', 'none'), ('n/a', 'none')])
def test_bar_runtime(value, key):
    """Half hours, written as a clock: no word to translate."""
    assert nightcity.bar_runtime(value) == key


def test_bar_groups_keep_the_first_title_of_each_key_in_list_order():
    assert nightcity.bar_groups(['#', 'A', 'A', 'C', 'C', 'Z']) == [('#', 0), ('A', 1), ('C', 3), ('Z', 5)]


def test_bar_groups_follow_a_descending_list():
    assert nightcity.bar_groups(['Z', 'Z', 'B', 'A']) == [('Z', 0), ('B', 2), ('A', 3)]


def test_bar_groups_merge_a_key_that_comes_back():
    """Where Kodi sorts an umlaut is not ours to say: Ä after Z must not make a second A."""
    assert nightcity.bar_groups(['A', 'B', 'A', 'C']) == [('A', 0), ('B', 1), ('C', 3)]


def test_bar_groups_of_nothing():
    assert nightcity.bar_groups([]) == []


@pytest.mark.parametrize('index,delta,expected', [(0, 1, 1), (0, -1, 0), (3, 1, 3), (2, -1, 1), (1, 5, 3)])
def test_bar_step_stops_at_the_ends(index, delta, expected):
    assert nightcity.bar_step(index, delta, 4) == expected


def test_bar_y_spaces_the_groups_evenly_over_the_rail():
    ys = [nightcity.bar_y(i, 5) for i in range(5)]
    assert ys[0] == nightcity.BAR_TOP - nightcity.BAR_BUTTON // 2
    assert ys[-1] == nightcity.BAR_TOP + nightcity.BAR_HEIGHT - nightcity.BAR_BUTTON // 2
    assert len({b - a for a, b in zip(ys, ys[1:])}) == 1


def test_bar_y_of_one_group():
    assert nightcity.bar_y(0, 1) == nightcity.BAR_TOP - nightcity.BAR_BUTTON // 2


def test_music_keys_read_no_line_of_a_song_list(monkeypatch):
    import types
    asked = []
    xbmc = types.SimpleNamespace(getCondVisibility=lambda c: c == 'Container.Content(songs)',
                                 getInfoLabel=lambda l: asked.append(l) or '30')
    monkeypatch.setitem(sys.modules, 'xbmc', xbmc)
    assert nightcity._music_keys() == [None] * 30
    assert not [line for line in asked if 'ListItemAbsolute' in line]


def test_bar_groups_leave_out_what_belongs_to_no_group():
    assert nightcity.bar_groups([None, 'A', 'A', None, 'B']) == [('A', 1), ('B', 4)]


@pytest.mark.parametrize('start,goal', [(300, 800), (800, 300), (500, 503)])
def test_bar_glide_reaches_the_goal_without_overshooting_within_a_few_frames(start, goal):
    y, ys = start, []
    while y != goal:
        y = nightcity.bar_glide_step(y, goal)
        ys.append(y)
        assert len(ys) <= 10
    assert ys == sorted(ys, reverse=goal < start)
    assert all(min(start, goal) <= v <= max(start, goal) for v in ys)


def test_bar_width_fits_every_label_and_stays_a_tab():
    assert nightcity.bar_width('S') == 60
    assert nightcity.bar_width('Nov 26') == 124


def test_bar_width_grows_with_the_label():
    assert nightcity.bar_width('S') < nightcity.bar_width('1994') < nightcity.bar_width('Nov 26')


@pytest.mark.parametrize('name,method', [('', 'bar_letter'), ('sorttitle', 'bar_letter'), ('year', 'bar_year'),
                                         ('rating', 'bar_rating'), ('time', 'bar_runtime')])
def test_bar_key_of_the_info_label_sorts(name, method):
    assert nightcity.BAR_INFO[name][1] is getattr(nightcity, method)


def test_service_of_confuse_keeps_running_under_confuse(monkeypatch):
    window, ran = _service_env(monkeypatch, [('nightcity', 'Other.play:movie:1:resume')], skin='skin.confuse')
    nightcity.service()
    nightcity.wait_for_commands()
    assert ran == [('play', 'movie', '1', 'resume')]
    assert window.props['nc.service'] == '1'


def _switching_env(monkeypatch, script_exists=True):
    """A service that starts under skin.nightcity; the skin is skin.confuse from the first wait on,
    and a command arrives during the wait after the switch."""
    window, ran = _service_env(monkeypatch, [])
    skins = ['skin.nightcity']
    xbmc = __import__('sys').modules['xbmc']
    xbmc.getSkinDir = lambda: skins[0]
    started = []
    # only the scripts it starts: the tour's state (onboard_start) is set on the way too
    xbmc.executebuiltin = lambda b: started.append(b) if b.startswith('RunScript') else None

    def wait(self, timeout):
        self.waits += 1
        if self.waits == 1:
            skins[0] = 'skin.confuse'
        else:
            self.onNotification('nightcity', 'Other.play:x', 'null')
        return False

    monkeypatch.setattr(ServiceMonitor, 'waitForAbort', wait)
    monkeypatch.setattr(nightcity, '_skin_script_exists', lambda: script_exists)
    return window, ran, started


def test_no_blur_of_the_fanart_is_left():
    """Struck after the test on the box: the blur came too late. The helper's watch would cost a
    lookup for each item, so nothing switches it on."""
    text = pathlib.Path(nightcity.__file__).read_text(encoding='utf-8')
    assert 'BlurWatch' not in text and 'TMDbHelper.Blur' not in text and 'EnableBlur' not in text


def test_service_ends_when_the_skin_changes(monkeypatch):
    window, ran, _ = _switching_env(monkeypatch)
    nightcity.service()
    nightcity.wait_for_commands()
    assert 'nc.service' not in window.props
    assert ran == []  # the commands after the switch do not run


def test_ending_service_starts_the_next_one(monkeypatch):
    _, _, started = _switching_env(monkeypatch)
    nightcity.service()
    assert started == ['RunScript(special://skin/scripts/nightcity.py,service,home)']


def test_ending_service_leaves_a_started_one_alone(monkeypatch):
    window, _, started = _switching_env(monkeypatch)
    waits = ServiceMonitor.waitForAbort

    def wait(self, timeout):
        result = waits(self, timeout)
        window.props['nc.service'] = '1'  # Home started the next service meanwhile
        return result

    monkeypatch.setattr(ServiceMonitor, 'waitForAbort', wait)
    nightcity.service()
    assert started == []


def test_ending_service_starts_nothing_for_a_skin_without_the_script(monkeypatch):
    _, _, started = _switching_env(monkeypatch, script_exists=False)
    removed = []
    monkeypatch.setattr(nightcity, 'remove_keymaps', lambda: removed.append(1))
    nightcity.service()
    assert started == []
    assert removed == [1]


def test_addon_data_follows_the_active_skin(monkeypatch):
    import types
    paths = []
    xbmcvfs = types.SimpleNamespace(translatePath=lambda p: p, mkdirs=lambda p: paths.append(p))
    monkeypatch.setitem(sys.modules, 'xbmcvfs', xbmcvfs)
    for skin in ('skin.confuse', 'skin.nightcity'):
        monkeypatch.setitem(sys.modules, 'xbmc', types.SimpleNamespace(getSkinDir=lambda skin=skin: skin))
        assert nightcity._search_file() == 'special://profile/addon_data/{}/search.json'.format(skin)


def test_keymap_names_stay_shared():
    assert nightcity.HOME_KEYMAP_NAME == '0_skin.nightcity.xml'
    assert nightcity.BACK_KEYMAP_NAME == '0_skin.nightcity.back.xml'


@pytest.mark.parametrize('skin', ['skin.nightcity', 'skin.confuse'])
def test_service_switches_jellycons_cast_loading_off_for_its_skin(monkeypatch, skin):
    window, _ = _service_env(monkeypatch, [], skin=skin)
    nightcity.service()
    assert window.props['JellyCon.SkipInfoLoad'] == skin


def test_without_tmdb_helper_jellycon_loads_the_cast(monkeypatch):
    window, _ = _service_env(monkeypatch, [], tmdb_helper=False)
    window.props['JellyCon.SkipInfoLoad'] = 'skin.nightcity'
    nightcity.service()
    assert 'JellyCon.SkipInfoLoad' not in window.props


def test_remove_keymaps_leaves_the_users_own(monkeypatch, tmp_path):
    """Another skin has no window 1160 for the Home key: the skin's keymaps go, the user's stay."""
    import types
    ran = []
    xbmc = types.SimpleNamespace(executebuiltin=ran.append)
    xbmcvfs = types.SimpleNamespace(translatePath=lambda p: str(tmp_path / p.split('//')[1]))
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', xbmc)
    monkeypatch.setitem(__import__('sys').modules, 'xbmcvfs', xbmcvfs)
    keymaps = tmp_path / 'profile' / 'keymaps'
    keymaps.mkdir(parents=True)
    for name in (nightcity.HOME_KEYMAP_NAME, nightcity.BACK_KEYMAP_NAME, 'keyboard.xml'):
        (keymaps / name).write_text('x')
    nightcity.remove_keymaps()
    assert sorted(p.name for p in keymaps.iterdir()) == ['keyboard.xml']
    assert ran == ['Action(reloadkeymaps)']
    nightcity.remove_keymaps()
    assert ran == ['Action(reloadkeymaps)']


@pytest.mark.parametrize('script, removed, started', [(False, True, False), (True, False, True)])
def test_start_next_after_a_skin_switch(monkeypatch, script, removed, started):
    import types
    ran, gone = [], []
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', types.SimpleNamespace(executebuiltin=ran.append))
    monkeypatch.setattr(nightcity, '_skin_script_exists', lambda: script)
    monkeypatch.setattr(nightcity, 'remove_keymaps', lambda: gone.append(1))
    monitor = types.SimpleNamespace(waitForAbort=lambda seconds: False)
    home = types.SimpleNamespace(getProperty=lambda name: '')
    nightcity._start_next(monitor, home)
    assert bool(gone) == removed
    assert bool(ran) == started


def test_custom_rows_never_swap():
    """A page can show several custom rows: picking one leaves the others where they are."""
    slots = home_slots()
    slots[3] = ('custom', '')
    assert dict(nightcity.section_rows('home', slots, 1))['custom'] is None
    assert nightcity.apply_pick(slots, 1, 'custom') == {1: ('custom', '')}


def test_folder_entries_keep_folders_and_playlists():
    files = [{'file': 'plugin://plugin.video.a/', 'filetype': 'directory', 'label': 'A'},
             {'file': 'addons://more/video', 'filetype': 'directory', 'label': 'Get more...'},
             {'file': 'special://videoplaylists/mine.xsp', 'filetype': 'file', 'label': 'Mine'},
             {'file': 'plugin://plugin.video.a/play/1', 'filetype': 'file', 'label': 'A film'}]
    assert nightcity.folder_entries(files) == [('A', 'plugin://plugin.video.a/'),
                                               ('Mine', 'special://videoplaylists/mine.xsp')]


def _picker(picks, tree, name=''):
    """folder_pick with SELECT answering PICKS in turn; TREE maps a path to its folders."""
    asked = []

    def files(path):
        return [{'file': p, 'filetype': 'directory', 'label': label} for label, p in tree.get(path, [])]

    def select(heading, labels):
        asked.append((heading, labels))
        return picks.pop(0)
    result = nightcity.folder_pick(files, select, lambda default: name, lambda i: 'T{}'.format(i))
    return result, asked


def test_folder_pick_uses_a_folder_of_an_add_on():
    tree = {'addons://sources/video/': [('A', 'plugin://a/')], 'plugin://a/': [('New', 'plugin://a/new/')]}
    result, asked = _picker([0, 1, 1, 0], tree, name='')
    assert result == ('plugin://a/new/', 'New')
    assert asked[0][1] == ['T1037', 'T14022', 'T136']
    assert asked[-1] == ('T1037 / A / New', ['T31705: New'])


def test_folder_pick_names_the_row_and_goes_back_up():
    tree = {'library://video/': [('Movies', 'library://video/movies/')]}
    # into the library, into movies, back up, back up, the library itself under a name
    result, _ = _picker([1, 1, -1, -1, 1, 0], tree, name='My library')
    assert result == ('library://video/', 'My library')


def test_folder_pick_ends_without_a_pick_at_the_top():
    assert _picker([-1], {})[0] is None


def test_builtin_arg_keeps_commas_and_quotes():
    assert nightcity._builtin_arg('a, "b"\\') == '"a, \\"b\\"\\\\"'


def test_folder_pick_keeps_quotes_out():
    files = [{'file': 'plugin://a/?q="x,y"', 'filetype': 'directory', 'label': 'Q'},
             {'file': 'C:\\V\\', 'filetype': 'directory', 'label': 'V'}]
    assert nightcity.folder_entries(files) == []
    tree = {'library://video/': []}
    assert _picker([1, 0], tree, name='My "best" \\ row')[0] == ('library://video/', 'My best  row')


def test_folder_pick_cancel_ends_at_once():
    tree = {'library://video/': [('Movies', 'library://video/movies/')]}
    result, asked = _picker([1, 1, nightcity.CANCELLED], tree)
    assert result is None and len(asked) == 3


def run_options(fields, picks, folder=None, name='', number='', at=None):
    """custom_options with SELECT answering PICKS in turn (then Back); the headings and rows shown."""
    shown = []

    def select(heading, rows, preselect):
        shown.append((heading, [row[0] for row in rows], preselect))
        return picks.pop(0) if picks else -1
    result = nightcity.custom_options(fields, select, lambda: folder, lambda default: name,
                                      lambda default: number, lambda i: 'T{}'.format(i), at=at)
    return result, shown


def test_custom_options_without_a_change_change_nothing():
    result, shown = run_options({'path': 'plugin://a/', 'label': 'A', 'limit': '25'}, [])
    assert result is None
    # no order for the folder's own order
    assert shown == [('A', ['folder', 'label', 'sort', 'limit', 'style', 'keep'], 0)]


def test_custom_options_sort_reverse_limit_and_style():
    # sort -> date added, then reverse it, a limit of 20, the wide style
    result, shown = run_options({'path': 'plugin://a/', 'label': 'A'}, [2, 2, 3, 4, 5], number='20')
    assert result == {'path': 'plugin://a/', 'label': 'A', 'sort': 'dateadded', 'order': 'descending',
                      'limit': '20', 'style': 'wide', 'keep': ''}
    assert shown[1] == ('T31711', [v for v, _ in nightcity.CUSTOM_SORTS], 0)
    assert shown[2][1] == ['folder', 'label', 'sort', 'order', 'limit', 'style', 'keep']


def test_custom_options_toggle_back_and_clear_the_limit_to_the_default():
    fields = {'path': 'p', 'label': 'A', 'sort': 'label', 'order': 'descending', 'limit': '5', 'style': 'wide'}
    result, _ = run_options(fields, [3, 4, 5], number='0')
    assert result == dict(fields, order='', limit='25', style='', keep='')


def test_custom_options_give_a_row_without_a_limit_the_default():
    """Without a limit Kodi shows every title of the folder: a new row, and an old one at its
    next settings, get CUSTOM_LIMIT, also shown as its value."""
    result, _ = run_options({'path': 'p', 'label': 'A'}, [])
    assert result['limit'] == nightcity.CUSTOM_LIMIT == '25'
    rows = nightcity.custom_option_rows({'path': 'p'}, lambda i: 'T{}'.format(i))
    assert dict((r[0], r[2]) for r in rows)['limit'] == '25'


def test_startup_gives_old_custom_rows_the_default_limit():
    stored = {('home', 2, ''): 'custom', ('home', 2, '.path'): 'p', ('movies', 1, ''): 'custom',
              ('movies', 1, '.path'): 'q', ('movies', 1, '.limit'): '40', ('shows', 3, ''): 'custom',
              ('home', 4, ''): 'genres'}
    assert nightcity.custom_limits(lambda page, n, field: stored.get((page, n, field), '')) == [('home', 2)]


def test_custom_options_keep_loaded_only_for_an_add_on():
    """Keep loaded: only for an add-on's folder, an hour unless set; its choices in a list."""
    _, shown = run_options({'path': 'videodb://movies/titles/', 'label': 'A', 'limit': '25'}, [])
    assert 'keep' not in shown[0][1]
    rows = nightcity.custom_option_rows({'path': 'plugin://a/', 'label': 'A'}, lambda i: 'T{}'.format(i))
    assert rows[-1][:3] == ('keep', 'T31790', 'T31795')
    # Keep loaded (the last entry) > 3 minutes
    keep = len(rows) - 1
    values = [v for v, _ in nightcity.CUSTOM_KEEPS]
    result, shown = run_options({'path': 'plugin://a/', 'label': 'A', 'limit': '25'}, [keep, values.index('180')])
    assert result['keep'] == '180'
    assert shown[1] == ('T31790', values, values.index(''))
    assert values == ['kodi', '86400', '21600', '', '900', '180', 'off']


def test_custom_options_no_order_for_random():
    _, shown = run_options({'path': 'p', 'label': 'A', 'sort': 'random'}, [])
    assert 'order' not in shown[0][1]


def test_custom_options_start_on_sort_after_a_new_pick():
    """A folder just picked and named: its settings open on Sort by."""
    result, shown = run_options({'path': 'p', 'label': 'A'}, [], at='sort')
    assert result == {'path': 'p', 'label': 'A', 'sort': '', 'order': '', 'limit': '25', 'style': '', 'keep': ''}
    assert shown == [('A', ['folder', 'label', 'sort', 'limit', 'style'], 2)]


def test_custom_options_new_folder_and_name():
    result, _ = run_options({'path': 'p', 'label': 'A', 'limit': '3'}, [0, 1], folder=('q', 'B'), name='C "x"')
    assert result == {'path': 'q', 'label': 'C x', 'sort': '', 'order': '', 'limit': '3', 'style': '', 'keep': ''}


NEWS = ('0.4.106 - New thing.[CR]Second paragraph.[CR]0.4.105 - Fix.[CR]0.4.104 - Older.'
        '[CR]0.4.49 - First public release.')


def test_news_entries_split_by_version():
    entries = nightcity.news_entries(NEWS)
    assert [v for v, _ in entries] == ['0.4.106', '0.4.105', '0.4.104', '0.4.49']
    assert entries[0][1] == ['New thing.', 'Second paragraph.']


def test_news_since_the_version_seen():
    entries = nightcity.news_entries(NEWS)
    assert [v for v, _ in nightcity.news_since(entries, '0.4.104', '0.4.106')] == ['0.4.106', '0.4.105']
    assert nightcity.news_since(entries, '0.4.106', '0.4.106') == []
    # a downgrade shows nothing, a beta counts as its version
    assert nightcity.news_since(entries, '0.4.106', '0.4.105') == []
    assert [v for v, _ in nightcity.news_since(entries, '0.4.105', '0.4.106~beta3')] == ['0.4.106']
    # without a version seen only the newest
    assert [v for v, _ in nightcity.news_since(entries, '', '0.4.106')] == ['0.4.106']


def test_version_key_compares_numbers():
    assert nightcity.version_key('0.4.100') > nightcity.version_key('0.4.99')
    assert nightcity.version_key('0.4.106~beta17') == (0, 4, 106)
    assert nightcity.version_key('') == ()


def test_news_text_marks_the_versions():
    text = nightcity.news_text(nightcity.news_entries(NEWS)[:2])
    assert text == ('[COLOR accent]0.4.106[/COLOR][CR]• New thing.[CR]• Second paragraph.'
                    '[CR][CR][COLOR accent]0.4.105[/COLOR][CR]• Fix.')


def test_news_of_the_skins_parse():
    import xml.etree.ElementTree as ET
    for path in (ROOT / 'addon.xml', ROOT / 'skins' / 'confuse' / 'addon.xml'):
        root = ET.parse(path).getroot()
        entries = nightcity.news_entries(root.find('.//news').text)
        assert entries[0][0] == root.get('version'), path
        keys = [nightcity.version_key(v) for v, _ in entries]
        assert keys == sorted(keys, reverse=True) and len(set(keys)) == len(keys), path


# --- the tour (Custom_1120_Onboarding.xml) ---------------------------------------------------

@pytest.mark.parametrize('state, after, show', [
    ('', 'pending', True),  # a new install, a new profile, or an update from a version without the tour
    ('later', 'pending', True),  # Remind me later, or closed without a choice
    ('pending', 'pending', True),  # opened but never answered (a crash, a power cut)
    ('done', 'done', False),  # Done or Skip tour
    ('junk', 'pending', True),
])
def test_the_tour_shows_until_it_is_done(state, after, show):
    assert nightcity.onboard_at_start(state) == (after, show)


def _onboard_env(monkeypatch, state, on=True):
    """on: the tour switched on (ONBOARD_ON), as it will be again"""
    monkeypatch.setattr(nightcity, 'ONBOARD_ON', on)
    fake = FakeXbmc(set(), {'Skin.String(nc.onboard)': state})
    window = FakeWindow()
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: window)
    return fake, window


def test_a_first_start_lines_up_the_tour_and_stores_it(monkeypatch):
    """Stored at first sight: a tour put off survives the markers startup() sets afterwards."""
    fake, window = _onboard_env(monkeypatch, '')
    nightcity.onboard_start()
    assert fake.builtins == ['Skin.SetString(nc.onboard,pending)']
    assert window.props['nc.onboard.pending'] == '1'


def test_a_tour_done_stays_away(monkeypatch):
    fake, window = _onboard_env(monkeypatch, 'done')
    nightcity.onboard_start()
    assert fake.builtins == []
    assert 'nc.onboard.pending' not in window.props


def test_the_tour_from_the_skin_settings_keeps_its_state(monkeypatch):
    fake, window = _onboard_env(monkeypatch, 'done')
    nightcity.onboard()
    assert window.props['nc.onboard.mode'] == 'settings'
    assert fake.builtins == ['ActivateWindow(1120)']


def test_the_tour_is_on():
    assert nightcity.ONBOARD_ON is True


@pytest.mark.parametrize('state', ['', 'later', 'pending', 'done'])
def test_off_the_tour_neither_shows_nor_touches_its_state(monkeypatch, state):
    """Left as it is, so the shorter tour still reaches everyone who never saw one."""
    fake, window = _onboard_env(monkeypatch, state, on=False)
    nightcity.onboard_start()
    nightcity.onboard()
    assert fake.builtins == []
    assert window.props == {}


@pytest.mark.parametrize('first', [('startup',), ('home',)])
def test_service_lines_up_the_tour_before_its_first_command(monkeypatch, first):
    """Both ways the skin starts: Kodi's start (startup) and a new install from the add-on
    manager, which switches the skin while Kodi runs (home) and runs no startup()."""
    _, ran = _service_env(monkeypatch, [])
    monkeypatch.setattr(nightcity, 'onboard_start', lambda: ran.append(('onboard_start',)))
    nightcity.service(*first)
    nightcity.wait_for_commands()
    assert ran[:2] == [('onboard_start',), first]


def test_a_failing_tour_check_does_not_stop_the_service(monkeypatch):
    _, ran = _service_env(monkeypatch, [])
    monkeypatch.setattr(nightcity, 'onboard_start', lambda: 1 / 0)
    nightcity.service('startup')
    nightcity.wait_for_commands()
    assert ran == [('startup',)]


@pytest.mark.parametrize('running, installed, asked, pending', [
    ('0.4.106', '0.4.107', '', '0.4.107'),    # updated while Kodi runs
    ('0.4.107', '0.4.106', '', '0.4.106'),    # a downgrade asks too
    ('0.4.107', '0.4.107', '', ''),           # nothing changed
    ('0.4.106', '0.4.107', '0.4.107', ''),    # asked for this version already
    ('', '0.4.107', '', ''),                  # the version of the script unknown
    ('0.4.106', '', '', ''),                  # the skin's version unreadable
])
def test_update_seen_once_per_version(running, installed, asked, pending):
    window = FakeWindow()
    if asked:
        window.setProperty('nc.update.asked', asked)
    nightcity.update_seen(window, running, installed)
    assert window.getProperty('nc.update.pending') == pending
    if pending:
        assert window.getProperty('nc.update.asked') == installed


@pytest.mark.parametrize('installed, pending', [('0.4.106', None), ('0.4.107', '0.4.107')])
def test_service_notes_its_version_and_sees_an_update(monkeypatch, installed, pending):
    """Before nc.service, so the skin never sees a service without its version; the skin's files
    changing under the running script ask for a restart (Timers.xml nc_update)."""
    window, _ = _service_env(monkeypatch, [('nightcity', 'Other.home')], installed=installed)
    nightcity.service()
    nightcity.wait_for_commands()
    assert window.props['nc.service.version'] == '0.4.106'
    assert window.props.get('nc.update.pending') == pending


class FakeFontKodi:
    """Kodi for han_form: the font setting and the font add-ons, by id: 'enabled', 'disabled' (missing: not installed); `installable` the ids InstallAddon gets."""

    def __init__(self, font, addons, installable=()):
        self.font, self.addons, self.installable, self.notes = font, dict(addons), set(installable), []

    def rpc(self, method, **params):
        if method == 'Settings.GetSettingValue':
            return {'value': {'lookandfeel.font': self.font}[params['setting']]}
        if method == 'Settings.SetSettingValue':
            assert params['setting'] == 'lookandfeel.font'
            self.font = params['value']
            return True
        if method == 'Addons.GetAddonDetails':
            if params['addonid'] not in self.addons:
                raise RuntimeError('Addons.GetAddonDetails: invalid params')
            return {'addon': {'addonid': params['addonid'], 'enabled': self.addons[params['addonid']] == 'enabled'}}
        if method == 'Addons.SetAddonEnabled':
            self.addons[params['addonid']] = 'enabled' if params['enabled'] else 'disabled'
            return 'OK'
        raise AssertionError(method)


def _font_kodi(monkeypatch, font, addons, pick=None, installable=()):
    """han_form with the picker answering `pick` (an index, -1 cancels)."""
    import types
    kodi = FakeFontKodi(font, addons, installable)
    fake = FakeXbmc({'System.HasAddon({})'.format(a) for a, s in addons.items() if s == 'enabled'}, {})

    def executebuiltin(command, wait=False):
        fake.builtins.append(command)
        addon = command[len('InstallAddon('):-1] if command.startswith('InstallAddon(') else None
        if addon in kodi.installable:  # Kodi asks, then installs before the builtin returns
            kodi.addons[addon] = 'enabled'
            fake.true.add('System.HasAddon({})'.format(addon))
    fake.executebuiltin = executebuiltin
    gui = types.SimpleNamespace(NOTIFICATION_WARNING='warning',
                                Dialog=lambda: types.SimpleNamespace(notification=lambda *a: kodi.notes.append(a)))
    picked = []
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    monkeypatch.setitem(sys.modules, 'xbmcgui', gui)
    monkeypatch.setattr(nightcity, '_rpc', kodi.rpc)
    monkeypatch.setattr(nightcity, '_select',
                        lambda heading, labels, index: picked.append((heading, labels, index)) or pick)
    return kodi, fake, picked


JP = 'resource.font.nightcity.jp'
SC = 'resource.font.nightcity.sc'
TC = 'resource.font.nightcity.tc'


OLD_JP = 'Nightcity all languages JP'  # the fontset Default replaced, still set for who had chosen it


@pytest.mark.parametrize('font, form', [('Default', 'jp'), (OLD_JP, 'jp'), ('Nightcity all languages SC', 'sc'),
                                        ('Nightcity all languages TC', 'tc'), ('Arial', None)])
def test_the_fontset_is_the_state(font, form):
    """No skin setting of its own: the fontset Kodi keeps under Interface says which form is shown.
    A name Font.xml lacks shows its first fontset, Default; Arial is Kodi's own font, no form of ours."""
    assert nightcity.han_form_of(font) == form


def test_the_fonts_for_all_languages_have_no_switch():
    assert 'all_scripts' not in nightcity.COMMANDS


@pytest.mark.parametrize('font, index', [('Default', 0), (OLD_JP, 0), ('Nightcity all languages SC', 1),
                                         ('Nightcity all languages TC', 2), ('Arial', 0)])
def test_han_form_picker_starts_on_the_current_form(monkeypatch, font, index):
    kodi, fake, picked = _font_kodi(monkeypatch, font, {}, pick=-1)
    nightcity.COMMANDS['han_form']()
    assert picked == [('#31810', ['#31780', '#31781', '#31782'], index)]
    assert kodi.font == font and fake.builtins == [] and kodi.notes == []


@pytest.mark.parametrize('font', ['Default', OLD_JP, 'Arial'])
@pytest.mark.parametrize('state', ['enabled', 'disabled', None])
def test_han_form_change_brings_only_that_forms_addon(monkeypatch, font, state):
    addons = {JP: 'enabled', **({TC: state} if state else {})}
    kodi, fake, picked = _font_kodi(monkeypatch, font, addons, pick=2, installable={SC, TC})
    nightcity.COMMANDS['han_form']()
    assert kodi.font == 'Nightcity all languages TC' and kodi.addons[TC] == 'enabled'
    assert fake.builtins == ([] if state else ['InstallAddon({})'.format(TC)])
    assert SC not in kodi.addons and kodi.notes == []


@pytest.mark.parametrize('font', ['Nightcity all languages SC', 'Arial'])
def test_the_japanese_form_is_the_default_fontset(monkeypatch, font):
    kodi, fake, picked = _font_kodi(monkeypatch, font, {JP: 'enabled'}, pick=0)
    nightcity.COMMANDS['han_form']()
    assert kodi.font == 'Default' and fake.builtins == [] and kodi.notes == []


@pytest.mark.parametrize('font', ['Default', 'Nightcity all languages TC'])
def test_han_form_without_the_addon_keeps_the_old_form(monkeypatch, font):
    """Declined in Kodi's dialog, or in no repository: the fontset would show arial.ttf."""
    kodi, fake, picked = _font_kodi(monkeypatch, font, {TC: 'enabled'}, pick=1)
    nightcity.COMMANDS['han_form']()
    assert fake.builtins == ['InstallAddon({})'.format(SC)]
    assert kodi.font == font
    assert kodi.notes == [('#31810', '#31777', 'warning')]


@pytest.mark.parametrize('font, pick', [('Default', 0), (OLD_JP, 0), ('Nightcity all languages SC', 1),
                                        ('Nightcity all languages SC', -1), ('Arial', -1)])
def test_han_form_same_or_cancelled_changes_nothing(monkeypatch, font, pick):
    kodi, fake, picked = _font_kodi(monkeypatch, font, {}, pick=pick)
    nightcity.COMMANDS['han_form']()
    assert kodi.font == font and fake.builtins == [] and kodi.notes == []


# --- skip buttons for Jellyfin's media segments (Custom_1155_SkipSegment.xml) ------------------

@pytest.mark.parametrize('end, total, target', [
    ('135.5', 2520.5, 135.5),        # an intro: to its end
    ('2400', 2520.5, 2400.0),        # credits before a scene after them
    ('2520', 2520.5, 2517.5),        # credits to the end: 3 s before it, the file ends by itself
    ('2516', 2520.5, 2517.5),
    ('2600', 2520.5, 2517.5),        # past the end
    ('', 2520.5, None),              # the add-on cleared it meanwhile
    ('x', 2520.5, None),
    ('135.5', 0.0, 135.5),           # no length known
])
def test_segment_skip_target(end, total, target):
    """Never a seek into the last seconds: the file would end while the seek runs (a frozen
    player was reported after the add-on's own skip did that). Never a stop or next either: Kodi
    would keep a resume point instead of counting the file watched."""
    assert nightcity.segment_skip_target(end, total) == target


class FakeSkipPlayer:
    def __init__(self, total):
        self.total, self.calls = total, []

    def getTotalTime(self):
        return self.total

    def seekTime(self, seconds):
        self.calls.append(('seek', seconds))

    def stop(self):
        self.calls.append(('stop',))


def _skip(monkeypatch, properties, total, true=()):
    import types
    player = FakeSkipPlayer(total)
    fake = FakeXbmc(set(true), {})
    fake.Player = lambda: player
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', lambda: types.SimpleNamespace(getProperty=lambda key: properties.get(key, '')))
    return player, fake


def test_segment_skip_seeks_to_the_end_of_the_intro(monkeypatch):
    player, fake = _skip(monkeypatch, {'nc.seg.intro.end': '135.5'}, 2520.5)
    nightcity.COMMANDS['segment_skip']('intro')
    assert player.calls == [('seek', 135.5)] and fake.builtins == []


def test_segment_skip_of_credits_to_the_end_lets_the_file_end(monkeypatch):
    player, fake = _skip(monkeypatch, {'nc.seg.outro.end': '2520'}, 2520.5)
    nightcity.COMMANDS['segment_skip']('outro')
    assert player.calls == [('seek', 2517.5)] and fake.builtins == []


def test_segment_skip_of_an_unknown_kind_does_nothing(monkeypatch):
    player, fake = _skip(monkeypatch, {'nc.seg.intro.end': '135.5'}, 2520.5)
    nightcity.COMMANDS['segment_skip']('nonsense')
    assert player.calls == [] and fake.builtins == []


def test_service_tells_jellyfin_the_skin_shows_the_skip_buttons():
    props = {}
    import types
    home = types.SimpleNamespace(setProperty=props.__setitem__)
    nightcity.segments_skin(home, 'skin.nightcity')
    assert props == {'segments.skin': 'skin.nightcity'}



def _home_with(props):
    home = FakeHome()
    home.props.update(props)
    return home


@pytest.mark.parametrize('method, copy, hidden', [
    ('Player.OnPlay', False, True),       # the next file starts: the item before's segments go
    ('Player.OnAVStart', True, False),     # it has started: hidden buttons and the prompt may come back
    ('Player.OnStop', False, False),
    ('Player.OnPause', True, True),
])
def test_player_notice(method, copy, hidden):
    home = _home_with({'nc.seg.outro.start': '525', 'nc.seg.outro.end': '600', 'nc.seg.done': '1',
                       'nc.seg.hide.intro': '1'})
    nightcity.player_notice(home, method)
    assert ('nc.seg.outro.start' in home.props, 'nc.seg.outro.end' in home.props) == (copy, copy)
    assert ('nc.seg.done' in home.props, 'nc.seg.hide.intro' in home.props) == (hidden, hidden)


def test_segments_accept_copies_what_the_add_on_set(monkeypatch):
    logged = []
    fake = FakeXbmc(set(), {})
    fake.LOGINFO = 1
    fake.log = lambda message, level=0: logged.append(message)
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    home = _home_with({'segments.provider': 'plugin.video.jellyfin', 'segments.item': 'abc',
                       'segments.intro.start': '5',
                       'segments.intro.end': '40.5', 'segments.outro.start': '525',
                       # an end without a start counts as nothing
                       'segments.recap.end': '9',
                       # the item before's, left in the copy
                       'nc.seg.preview.start': '1', 'nc.seg.preview.end': '2'})
    assert nightcity.segments_accept(home, 'plugin.video.jellyfin') == ['intro 5-40.5']
    copy = {k: v for k, v in home.props.items() if k.startswith('nc.seg.')}
    assert copy == {'nc.seg.intro.start': '5', 'nc.seg.intro.end': '40.5'}
    # a user's log tells why no skip button or prompt came up
    assert logged == ['nightcity: segments of plugin.video.jellyfin item abc: intro 5-40.5']


def test_segments_accept_logs_none(monkeypatch):
    logged = []
    fake = FakeXbmc(set(), {})
    fake.LOGINFO = 1
    fake.log = lambda message, level=0: logged.append(message)
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    assert nightcity.segments_accept(FakeHome()) == []
    assert logged == ['nightcity: segments of - item -: none']


def test_segments_accept_takes_only_the_provider_s(monkeypatch):
    """Another add-on's notification leaves the copy alone: the segments are not its."""
    logged = []
    fake = FakeXbmc(set(), {})
    fake.LOGINFO = 1
    fake.log = lambda message, level=0: logged.append(message)
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    home = _home_with({'segments.provider': 'plugin.video.plexkodiconnect', 'segments.intro.start': '5',
                       'segments.intro.end': '40', 'nc.seg.outro.start': '525', 'nc.seg.outro.end': '600'})
    assert nightcity.segments_accept(home, 'plugin.video.jellycon') is None
    assert home.props['nc.seg.outro.start'] == '525' and 'nc.seg.intro.start' not in home.props
    assert logged == ["nightcity: segments from plugin.video.jellycon ignored, they are plugin.video.plexkodiconnect's"]
    assert nightcity.segments_accept(home, 'plugin.video.plexkodiconnect') == ['intro 5-40']


@pytest.mark.parametrize('time, total, ready', [
    (540, 600, True), (597, 600, True), (539, 600, False), (525, 600, False), (10, 0, False)])
def test_play_next_ready(time, total, ready):
    """The next episode prompt goes on once Kodi would count the file watched at a stop."""
    assert nightcity.play_next_ready(time, total) is ready


def test_play_next_is_a_command():
    assert nightcity.parse_message('nightcity', 'Other.play_next') == ('play_next', [])


def test_artist_cards_take_a_wide_picture_without_the_music_library():
    """The artists row of the Music videos page: the artist's fanart (from the music library),
    else a fanart.jpg next to the newest video, else that video's fanart, else its thumb, else the
    artist's own thumb (square, last)."""
    artists = [{'id': 1, 'label': 'Known', 'art': {'fanart': 'known-fanart', 'thumb': 'known-thumb'}},
               {'id': 2, 'label': 'Local', 'art': {}},
               {'id': 3, 'label': 'Plain', 'art': {}},
               {'id': 4, 'label': 'Photo', 'art': {'thumb': 'photo-thumb'}},
               {'id': 5, 'label': 'Nothing'}]
    videos = [{'artist': ['Local'], 'file': '/m/Local/old.mkv', 'dateadded': '2024-01-01 10:00:00',
               'art': {'thumb': 'local-old'}},
              {'artist': ['Local'], 'file': '/m/Local/new.mkv', 'dateadded': '2025-01-01 10:00:00',
               'art': {'thumb': 'local-new'}},
              {'artist': ['Plain', 'Photo'], 'file': 'smb://nas/mv/plain.mkv', 'dateadded': '2025-02-01 10:00:00',
               'art': {'thumb': 'plain-thumb'}},
              {'artist': ['plain'], 'file': 'smb://nas/mv/plain2.mkv', 'dateadded': '2023-02-01 10:00:00',
               'art': {'fanart': 'plain2-fanart', 'thumb': 'plain2-thumb'}}]
    folders = []

    def local(folder):
        folders.append(folder)
        return folder + 'fanart.jpg' if folder == '/m/Local/' else ''
    cards = nightcity.artist_cards(artists, videos, local)
    assert cards == [(1, 'Known', 'known-fanart'), (2, 'Local', '/m/Local/fanart.jpg'),
                     (3, 'Plain', 'plain-thumb'), (4, 'Photo', 'plain-thumb'), (5, 'Nothing', '')]
    assert '/m/Local/' in folders and 'smb://nas/mv/' in folders
    assert len(nightcity.artist_cards(artists, videos, local, n=2)) == 2


def _seek(time_ms, offset_ms):
    def obj(ms):
        sign = -1 if ms < 0 else 1
        ms = abs(ms)
        return {'hours': sign * (ms // 3600000), 'minutes': sign * (ms // 60000 % 60),
                'seconds': sign * (ms // 1000 % 60), 'milliseconds': sign * (ms % 1000)}
    return {'item': {}, 'player': {'playerid': 1, 'speed': 1, 'time': obj(time_ms), 'seekoffset': obj(offset_ms)}}


@pytest.fixture(autouse=True)
def rewind_stash_off(monkeypatch):
    """player_notice reads and writes the rewind stash file: not in these tests."""
    monkeypatch.setattr(nightcity, '_rewind_stash_load', lambda: {})
    monkeypatch.setattr(nightcity, '_rewind_stash_save', lambda stash: None)


@pytest.fixture
def seek_state():
    nightcity.SEEK_UNDO.update(seen=None, until=0.0, undoing=0.0)
    yield
    nightcity.SEEK_UNDO.update(seen=None, until=0.0, undoing=0.0)


def test_seek_notice_arms_at_once_and_waits_for_the_video(seek_state):
    """A jump arms undo at once; the countdown waits while the video caches or has not moved on
    from where the jump landed, then runs 3 s."""
    home = FakeHome()
    nightcity.seek_notice(home, _seek(754000, 600000), 100.0)   # 2:34 -> 12:34
    assert home.props['nc.undo.time'] == '154.000'
    assert home.props['nc.undo.wait'] == '1' and 'nc.undo.n' not in home.props
    nightcity.seek_tick(home, 101.0, True, False, 750.0)         # the server is slow
    nightcity.seek_tick(home, 104.0, False, False, 750.0)        # in, from the key frame before
    nightcity.seek_tick(home, 104.5, False, False, 750.1)        # not playing yet
    assert home.props['nc.undo.wait'] == '1'
    nightcity.seek_tick(home, 105.0, False, False, 750.4)        # plays: the countdown starts
    assert 'nc.undo.wait' not in home.props and home.props['nc.undo.n'] == '1'
    nightcity.seek_tick(home, 107.9, False, False, 753.3)
    assert home.props['nc.undo.time'] == '154.000'
    nightcity.seek_tick(home, 108.0, False, False, 753.4)        # ran out
    assert 'nc.undo.time' not in home.props
    # the hint fades out on that alone: its bar keeps its look, not swapped for a full one
    assert home.props['nc.undo.n'] == '1' and 'nc.undo.wait' not in home.props


class ChapterKodi:
    """A Kodi for seek_watch: its clock runs in the monitor's waits, EVENTS [(seconds, function)]
    happen on the way. `armed` keeps the play times undo was armed with, `seeks` the jumps told to
    rewind_seek as (from, to)."""

    def __init__(self, monkeypatch, playtime, events, secs=15.0):
        self.now, self.end, self.playtime, self.speed = 1000.0, 1000.0 + secs, playtime, 1.0
        self.true = {'Player.HasVideo'}
        self.events = sorted(((1000.0 + at, n, do) for n, (at, do) in enumerate(events)), key=lambda e: e[:2])
        self.home, self.armed, self.seeks, self.players = FakeHome(), [], [], []
        kodi = self

        class Player:
            def __init__(self):
                kodi.players.append(self)

            def getTime(self):
                if kodi.playtime is None:
                    raise RuntimeError('Kodi is not playing any media file')
                return kodi.playtime

            def seekTime(self, to):
                kodi.playtime = to
        fake = FakeXbmc(self.true, {})
        fake.LOGERROR, fake.Player = 4, Player
        monkeypatch.setitem(sys.modules, 'xbmc', fake)
        monkeypatch.setattr(nightcity, '_home', lambda: self.home)
        monkeypatch.setattr(nightcity, '_now', lambda: self.now)
        monkeypatch.setattr(nightcity, '_rewind_notice', lambda method: None)
        monkeypatch.setattr(nightcity, 'rewind_seek', self._seek)
        nightcity.seek_watch(self, threading.Event())

    def _seek(self, data, now, undoing, ctl):
        to, offset = (nightcity._time_ms(data['player'][k]) / 1000.0 for k in ('time', 'seekoffset'))
        self.seeks.append((round(to - offset, 1), round(to, 1)))

    def waitForAbort(self, timeout):
        self.now += timeout
        if self.playtime is not None:
            self.playtime += self.speed * timeout
        while self.events and self.events[0][0] <= self.now:
            self.events.pop(0)[2](self)
        origin = self.home.props.get('nc.undo.time')
        if origin and (not self.armed or self.armed[-1] != float(origin)):
            self.armed.append(float(origin))
        return self.now >= self.end


def _to(playtime, speed=1.0):
    """The play time goes to PLAYTIME (None: nothing plays) and on at SPEED."""
    def do(kodi):
        kodi.playtime, kodi.speed = playtime, speed
    return do


def _hold(kodi):
    kodi.speed = 0.0


def _chapter(kodi):
    """Kodi tells of a chapter jump."""
    kodi.players[0].onPlayBackSeekChapter(2)


def test_chapter_jump_told_before_the_play_time_moves_arms_undo(monkeypatch, seek_state):
    """CoreELEC's player tells of the chapter with the play time still the old one, held until the
    streams are in sync at the chapter: half a second later, or many on a slow stream."""
    for late in (0.5, 8.0, 0.02):
        kodi = ChapterKodi(monkeypatch, 300.0, [(3, _hold), (3.2, _chapter), (3.2 + late, _to(240.0))])
        assert kodi.armed == [pytest.approx(303, abs=0.3)], late
        assert len(kodi.seeks) == 1 and kodi.seeks[0][1] == pytest.approx(240, abs=0.3)
        assert 'nc.undo.time' not in kodi.home.props  # and it ran out
        assert nightcity.CHAPTER.since is None


def test_chapter_jump_told_with_the_play_time_at_the_chapter_arms_undo(monkeypatch, seek_state):
    """Kodi's own player; also with a play time kept between the jump and its word."""
    for told in (3.0, 3.3):
        kodi = ChapterKodi(monkeypatch, 300.0, [(3, _to(480.0)), (told, _chapter)])
        assert kodi.armed == [pytest.approx(303, abs=0.3)], told
        assert len(kodi.seeks) == 1


def test_quick_chapter_jumps_go_back_to_where_the_first_started(monkeypatch, seek_state):
    # the second told before the first landed: one landing for both
    kodi = ChapterKodi(monkeypatch, 700.0, [(3, _hold), (3.1, _chapter), (3.6, _chapter), (4.5, _to(240.0))])
    assert kodi.armed == [pytest.approx(703, abs=0.3)]
    # the first landed, its countdown nearly over; the second lands long after that
    kodi = ChapterKodi(monkeypatch, 700.0, [(3, _hold), (3.1, _chapter), (3.6, _to(480.0)), (6.4, _hold),
                                            (6.5, _chapter), (10.5, _to(240.0))], secs=20.0)
    assert kodi.armed == [pytest.approx(703, abs=0.3)]
    assert len(kodi.seeks) == 2


def test_chapter_jump_while_paused_arms_undo(monkeypatch, seek_state):
    def pause(kodi):
        kodi.speed = 0.0
        kodi.true.add('Player.Paused')
    kodi = ChapterKodi(monkeypatch, 300.0, [(2, pause), (4, _chapter), (4.5, _to(240.0, 0.0))])
    assert kodi.armed == [pytest.approx(302, abs=0.3)]


def test_no_undo_when_the_play_time_never_jumps(monkeypatch, seek_state):
    # it plays on, with a break to buffer; or it stands still
    kodi = ChapterKodi(monkeypatch, 300.0, [(3, _chapter), (4, _hold), (8, _to(304.0))], secs=20.0)
    assert not kodi.armed and nightcity.CHAPTER.since is None
    kodi = ChapterKodi(monkeypatch, 300.0, [(3, _hold), (3.1, _chapter)], secs=40.0)
    assert not kodi.armed and nightcity.CHAPTER.since is None
    # a jump nobody told of (Player.OnSeek tells of its own)
    assert not ChapterKodi(monkeypatch, 300.0, [(3, _to(500.0))]).armed


def test_chapter_jump_is_forgotten_when_the_file_changes(monkeypatch, seek_state):
    def next_file(kodi):
        kodi.playtime, kodi.speed = 0.0, 1.0
        nightcity.player_notice(kodi.home, 'Player.OnPlay')
    assert not ChapterKodi(monkeypatch, 300.0, [(3, _hold), (3.1, _chapter), (4, next_file)]).armed
    # stopped, and another file on before Kodi told of it
    assert not ChapterKodi(monkeypatch, 300.0, [(3, _hold), (3.1, _chapter), (4, _to(None)), (5, _to(20.0))]).armed


def test_undo_drops_a_chapter_jump_on_its_way(monkeypatch, seek_state):
    """Back while a second jump has not landed: the undo's own seek is no jump to undo."""
    def back(kodi):
        nightcity.seek_undo()
        nightcity.seek_notice(kodi.home, _seek(303000, 63000), kodi.now)  # Kodi tells of its seek
    kodi = ChapterKodi(monkeypatch, 300.0, [(3, _hold), (3.1, _chapter), (3.5, _to(240.0)), (5, _hold),
                                            (5.1, _chapter), (5.6, back)])
    assert len(kodi.armed) == 1 and len(kodi.seeks) == 1
    assert kodi.home.props.get('nc.undo.time') is None


def test_chapter_jump_arms_undo_like_a_seek(seek_state):
    home = FakeHome()
    nightcity.seek_notice(home, nightcity.chapter_seek(30.5, 40.0), 100.0)
    assert home.props['nc.undo.time'] == '30.500' and home.props['nc.undo.wait'] == '1'
    back = nightcity.chapter_seek(30.5, 20.0)
    assert nightcity._time_ms(back['player']['seekoffset']) == -10500
    assert nightcity._time_ms(back['player']['time']) == 20000


def test_a_run_of_jumps_keeps_its_start_and_restarts_the_countdown(seek_state):
    home = FakeHome()
    nightcity.seek_notice(home, _seek(754000, 600000), 100.0)
    nightcity.seek_tick(home, 100.2, False, False, 754.0)
    nightcity.seek_tick(home, 100.5, False, False, 754.5)
    nightcity.seek_notice(home, _seek(1354000, 600000), 102.0)  # one more within the countdown
    assert home.props['nc.undo.time'] == '154.000' and home.props['nc.undo.wait'] == '1'
    nightcity.seek_tick(home, 103.6, False, False, 1354.0)       # its countdown has not started
    assert home.props['nc.undo.time'] == '154.000'
    assert home.props['nc.undo.time'] == '154.000'
    nightcity.seek_tick(home, 104.0, False, False, 1354.5)
    assert home.props['nc.undo.n'] == '2'
    nightcity.seek_tick(home, 107.0, False, False, 1357.5)
    assert 'nc.undo.time' not in home.props
    nightcity.seek_notice(home, _seek(4300000, 600000), 109.0)  # a new run
    assert home.props['nc.undo.time'] == '3700.000'


def test_seek_tick_counts_down_at_once_when_paused(seek_state):
    home = FakeHome()
    nightcity.seek_notice(home, _seek(754000, 600000), 100.0)
    nightcity.seek_tick(home, 100.1, False, True, 754.0)
    assert 'nc.undo.wait' not in home.props


def test_seek_notice_ignores_a_seek_to_nowhere(seek_state):
    home = FakeHome()
    nightcity.seek_notice(home, _seek(5000, 0), 100.0)
    assert 'nc.undo.time' not in home.props
    nightcity.seek_notice(home, _seek(2000, -9000), 100.0)  # before the start: from 0
    assert home.props['nc.undo.time'] == '11.000'


def test_seek_undo_goes_back_and_forgets_its_own_seek(monkeypatch, seek_state):
    import types
    home = FakeHome()
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    seeks = []
    fake = FakeXbmc(set(), {})
    fake.Player = lambda: types.SimpleNamespace(seekTime=seeks.append)
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_now', lambda: 200.0)
    nightcity.seek_notice(home, _seek(754000, 600000), 199.0)
    nightcity.seek_undo()
    assert seeks == [154.0]
    assert 'nc.undo.time' not in home.props
    nightcity.seek_notice(home, _seek(154000, -600000), 200.3)  # Kodi tells of the undo's seek
    assert 'nc.undo.time' not in home.props
    nightcity.seek_notice(home, _seek(754000, 600000), 201.0)   # the next jump arms again
    assert home.props['nc.undo.time'] == '154.000'


def test_seek_undo_is_forgotten_when_the_file_changes(seek_state):
    home = FakeHome()
    nightcity.seek_notice(home, _seek(754000, 600000), 100.0)
    nightcity.player_notice(home, 'Player.OnStop')
    assert 'nc.undo.time' not in home.props


def test_back_keymap_back_over_the_bare_video_asks_for_undo_first():
    """Back over the bare video goes to the skin (Custom_1158_PlayerBack.xml): back to where a
    jump started when one was less than 3 s ago, else Stop."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(nightcity.BACK_KEYMAP)
    keys = {(device.tag, key.tag, key.get('mod')): key.text for device in root.find('fullscreenvideo') for key in device}
    back = 'ActivateWindow(1158)'
    assert keys == {('keyboard', 'backspace', None): back, ('keyboard', 'browser_back', None): back,
                    ('keyboard', 'escape', None): back, ('keyboard', 'escape', 'longpress'): 'Stop',
                    ('remote', 'back', None): back}


@pytest.mark.parametrize('current, step, values', [
    ('3', '1', (4, 25, 33)), ('3', '-1', (2, 12, 20)), ('1', '-1', (0, 0, 8)), ('0', '-1', (0, 0, 8)),
    ('0', '1', (1, 6, 14)), ('15', '1', (15, 92, 100)),
    # never set or broken: the default 3 s
    ('', '0', (3, 18, 26)), ('abc', '0', (3, 18, 26)), ('99', '0', (15, 92, 100)),
])
def test_seek_undo_values(current, step, values):
    """(seconds, the nib's span in percent) for the undo slider: off (0) and 1 to 15 s."""
    assert nightcity.seek_undo_values(current, step) == values


def test_seek_undo_secs_writes_the_skin_strings(monkeypatch):
    fake = FakeXbmc(set(), {})
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    nightcity.COMMANDS['undo_secs']('3', '-1')
    assert fake.builtins == ['Skin.SetString(nc.undo.secs,2)', 'Skin.SetString(nc.undo.from,12)',
                             'Skin.SetString(nc.undo.to,20)']


def test_seek_undo_takes_the_setting(seek_state):
    """Off: a jump arms nothing, Back stops. Else the countdown runs the seconds set."""
    home = FakeHome()
    nightcity.seek_notice(home, _seek(754000, 600000), 100.0, secs=0)
    assert not home.props
    nightcity.seek_notice(home, _seek(754000, 600000), 100.0, secs=10)
    nightcity.seek_tick(home, 101.0, False, True, 750.0)
    nightcity.seek_tick(home, 110.9, False, True, 750.0)
    assert home.props['nc.undo.time'] == '154.000'
    nightcity.seek_tick(home, 111.0, False, True, 750.0)
    assert 'nc.undo.time' not in home.props


def test_sub_panel_has_no_rows_for_a_jump_back():
    """The picks for a jump back moved to Kodi's subtitle settings (rewind_rows): the panel keeps
    off, the tracks and all settings."""
    props = {'subtitles': SUBS, 'currentsubtitle': {'index': 0}, 'subtitleenabled': False}
    rows = nightcity.panel('sub', props, NAMES, WORDS)
    assert [r['action'] for r in rows] == [('subtitle', 'off'), ('subtitle', 0), ('subtitle', 1),
                                           ('settings', 'osdsubtitlesettings')]
    assert not hasattr(nightcity, 'rewind_next')


# the e2e clip's streams: 0 eng Signs & Songs, 1 eng Forced (forced), 2 eng SDH (impaired),
# 3 eng English, 4 ger Deutsch, 5 eng Commentary
CLIP_SUBS = [{'index': 0, 'language': 'eng', 'name': 'Signs & Songs', 'isforced': False, 'isimpaired': False},
             {'index': 1, 'language': 'eng', 'name': 'Forced', 'isforced': True, 'isimpaired': False},
             {'index': 2, 'language': 'eng', 'name': 'SDH', 'isforced': False, 'isimpaired': True},
             {'index': 3, 'language': 'eng', 'name': 'English', 'isforced': False, 'isimpaired': False},
             {'index': 4, 'language': 'ger', 'name': 'Deutsch', 'isforced': False, 'isimpaired': False},
             {'index': 5, 'language': 'eng', 'name': 'Commentary', 'isforced': False, 'isimpaired': False}]
REWIND_WORDS = {'off': 'Off', 'auto': 'Auto', 'like': 'Like settings', 'on': 'On'}


def _clip(current=1, enabled=True):
    return {'subtitles': CLIP_SUBS, 'currentsubtitle': CLIP_SUBS[current], 'subtitleenabled': enabled}


def test_rewind_candidates_are_the_full_streams_wanted_language_first():
    """No forced, signs or commentary; the language wanted first, ranked as the run ranks."""
    order = [s['index'] for s in nightcity.rewind_candidates(_clip(), 'English', '', NAMES)]
    assert order == [3, 2, 4]
    order = [s['index'] for s in nightcity.rewind_candidates(_clip(), 'German', 'English', NAMES)]
    assert order == [4, 3, 2]


def test_rewind_rows_name_what_auto_takes_and_the_picks():
    rows = nightcity.rewind_rows(_clip(), NAMES, REWIND_WORDS, 'auto', '', False, 'English', '')
    assert rows == ('Auto (English)', 'Like settings (Off)')
    # the full stream already shown: Auto keeps it
    rows = nightcity.rewind_rows(_clip(2), NAMES, REWIND_WORDS, 'auto', '', True, 'English', '')
    assert rows == ('Auto (English · SDH)', 'Like settings (On)')
    # nothing in the language: Auto alone
    assert nightcity.rewind_rows(_clip(), NAMES, REWIND_WORDS, 'auto', 'on', False, 'French', '')[0] == 'Auto'
    assert nightcity.rewind_rows(_clip(), NAMES, REWIND_WORDS, 'off', 'off', False, 'English', '') == ('Off', 'Off')
    assert nightcity.rewind_rows(_clip(), NAMES, REWIND_WORDS, '4', 'on', False, 'English', '') == (
        'German · Deutsch', 'On')
    # a pick the file does not have: as Auto
    assert nightcity.rewind_rows(_clip(), NAMES, REWIND_WORDS, '9', '', False, 'English', '')[0].startswith('Auto')


def test_rewind_choices_offer_auto_off_and_the_candidates():
    items, at = nightcity.rewind_choices(_clip(), NAMES, REWIND_WORDS, 'auto', 'English', '')
    assert items == [('auto', 'Auto (English)'), ('off', 'Off'), ('3', 'English'),
                     ('2', 'English · SDH'), ('4', 'German · Deutsch')]
    assert at == 0
    assert nightcity.rewind_choices(_clip(), NAMES, REWIND_WORDS, 'off', 'English', '')[1] == 1
    assert nightcity.rewind_choices(_clip(), NAMES, REWIND_WORDS, '4', 'English', '')[1] == 4
    # a stream picked before that is no candidate (forced) stays in the list, marked
    items, at = nightcity.rewind_choices(_clip(), NAMES, REWIND_WORDS, '1', 'English', '')
    assert items[at] == ('1', 'English · Forced')


def test_rewind_label_drops_repeated_words():
    """A title part that repeats the language or an earlier part goes, case ignored."""
    def label(**sub):
        return nightcity.rewind_label(dict({'index': 0, 'language': 'eng', 'name': '', 'isforced': False,
                                            'isimpaired': False}, **sub), NAMES)
    assert label(name='English') == 'English'
    assert label(name='english') == 'English'
    assert label(name='SDH', isimpaired=True) == 'English · SDH'
    assert label(name='sdh', isimpaired=True) == 'English · sdh'
    assert label(name='Forced', isforced=True) == 'English · Forced'
    assert label(name='Deutsch', language='ger') == 'German · Deutsch'
    assert label(name='English SDH', isimpaired=True) == 'English · English SDH · SDH'
    assert label(language='') == '#1'


@pytest.mark.parametrize('command', ['music_bar', 'video_bar'])
def test_escape_off_the_bar_is_back(monkeypatch, command):
    """Esc, a gamepad's back button and a right click in a video or music list: Back, as on info
    pages and the library grid. PreviousMenu left the window from any folder of a plugin (an IR
    remote whose back key sends escape), and its favourite opened that folder again (",return")."""
    fake = FakeXbmc(set(), {})
    monkeypatch.setitem(__import__('sys').modules, 'xbmc', fake)
    getattr(nightcity, command)('escape')
    assert fake.builtins == ['Action(Back)']


# --- values: a slider for the spotlight's interval, a list for every named choice ----------------
# Nothing cycles forward only (DESIGN.md Values): steps are a slider, named values a select dialog
# of all of them with the current one focused; Back in the dialog leaves the value.

def _values_kodi(monkeypatch, labels, true=(), pick=None):
    """The xbmc module with LABELS and the conditions TRUE, the select dialog answering PICK (an
    index; -1 is Back, nightcity.CANCELLED its Cancel button); returns (fake, [(heading, labels,
    preselect)])."""
    fake = FakeXbmc(set(true), labels)
    picked = []
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_select',
                        lambda heading, items, preselect=-1: picked.append((heading, list(items), preselect)) or pick)
    return fake, picked


@pytest.mark.parametrize('current, step, values', [
    ('15', 0, ('15', 23, 31)), ('', 0, ('15', 23, 31)), ('x', 0, ('15', 23, 31)),
    ('10', 0, ('10', 0, 8)), ('10', -1, ('10', 0, 8)), ('10', 1, ('15', 23, 31)),
    ('15', 1, ('30', 46, 54)), ('30', 1, ('60', 69, 77)), ('60', 1, ('off', 92, 100)),
    ('off', 1, ('off', 92, 100)), ('off', -1, ('60', 69, 77))])
def test_spotlight_interval_steps_both_ways_and_still_at_the_top(current, step, values):
    """The spotlight's change interval is a slider of 10, 15, 30, 60 s and still, in that order:
    the ends hold, anything unknown (also empty) is 15 s; the nib as osd_hide_values'."""
    assert nightcity.spot_interval_values(current, step) == values


def test_spotlight_interval_slider_writes_value_and_nib(monkeypatch):
    fake, _ = _values_kodi(monkeypatch, {'Skin.String(nc.movies.interval)': '30'})
    nightcity.COMMANDS['spot_interval']('movies', '1')
    assert fake.builtins == ['Skin.SetString(nc.movies.interval,60)', 'Skin.SetString(nc.movies.interval.from,69)',
                             'Skin.SetString(nc.movies.interval.to,77)']
    # step 0 (the page opens) and a held end only place the nib: an empty interval keeps following
    fake, _ = _values_kodi(monkeypatch, {'Skin.String(SpotlightInterval)': ''})
    nightcity.COMMANDS['spot_interval']('home', '0')
    assert fake.builtins == ['Skin.SetString(nc.home.interval.from,23)', 'Skin.SetString(nc.home.interval.to,31)']
    fake, _ = _values_kodi(monkeypatch, {'Skin.String(nc.shows.interval)': 'off'})
    nightcity.COMMANDS['spot_interval']('shows', '1')
    assert fake.builtins == ['Skin.SetString(nc.shows.interval.from,92)', 'Skin.SetString(nc.shows.interval.to,100)']
    # a nib in place is left alone
    fake, _ = _values_kodi(monkeypatch, {'Skin.String(nc.shows.interval)': '10', 'Skin.String(nc.shows.interval.from)': '0',
                                         'Skin.String(nc.shows.interval.to)': '8'})
    nightcity.COMMANDS['spot_interval']('shows', '0')
    assert fake.builtins == []


@pytest.mark.parametrize('page, name, current, pick, at, done', [
    ('home', 'SpotlightSource', '', 1, 0, ['Skin.SetString(SpotlightSource,unwatched)']),
    ('home', 'SpotlightSource', 'off', 0, 2, ['Skin.Reset(SpotlightSource)']),
    ('home', 'SpotlightSource', 'unwatched', 1, 1, []),
    ('home', 'SpotlightSource', 'unwatched', -1, 1, []),
    ('home', 'SpotlightSource', 'unwatched', nightcity.CANCELLED, 1, []),
    ('movies', 'nc.movies.spotlight', '', 2, 0, ['Skin.SetString(nc.movies.spotlight,off)']),
    ('movies', 'nc.movies.spotlight', 'off', 0, 2, ['Skin.SetString(nc.movies.spotlight,all)']),
    ('shows', 'nc.shows.spotlight', 'unwatched', 0, 1, ['Skin.Reset(nc.shows.spotlight)'])])
def test_spotlight_source_is_chosen_from_a_list(monkeypatch, page, name, current, pick, at, done):
    """All, unwatched or off in a select dialog headed by the row's label, the current one
    focused; Back and Cancel leave it."""
    fake, picked = _values_kodi(monkeypatch, {'Skin.String({})'.format(name): current}, pick=pick)
    nightcity.COMMANDS['spot_source'](page)
    titles = ['#31227', '#31228', '#351'] if page == 'shows' else ['#31003', '#31004', '#351']
    assert picked == [('#31002', titles, at)]
    assert fake.builtins == done


@pytest.mark.parametrize('current, group, pick, at, done', [
    ('', '', 3, 0, ['Skin.SetString(nc.tv.group,"Kino%2c%20Serien@2")', 'Skin.SetString(nc.tv.group.name,"Kino, Serien")',
                    'Skin.SetString(nc.tv.spotlight,"group")']),
    ('group', 'News@2', 1, 2, ['Skin.SetString(nc.tv.spotlight,all)']),
    ('group', 'News@2', 2, 2, []), ('group', 'Gone@2', -1, 0, []),
    ('all', '', 0, 1, ['Skin.Reset(nc.tv.spotlight)']), ('', '', 4, 0, ['Skin.SetString(nc.tv.spotlight,off)'])])
def test_tv_spotlight_source_lists_the_channel_groups(monkeypatch, current, group, pick, at, done):
    """Between all channels and off; without Kodi's own group of all channels."""
    fake, picked = _values_kodi(monkeypatch, {'Skin.String(nc.tv.spotlight)': current, 'Skin.String(nc.tv.group)': group}, pick=pick)
    vfs = types.SimpleNamespace(listdir=lambda path: (['All%20channels@-1', 'News@2', 'Kino%2c%20Serien@2'], []))
    monkeypatch.setitem(sys.modules, 'xbmcvfs', vfs)
    nightcity.COMMANDS['spot_source']('tv')
    assert picked == [('#31002', ['#568', '#19287', 'News', 'Kino, Serien', '#351'], at)]
    assert fake.builtins == done


@pytest.mark.parametrize('current, pick, done', [
    ('', 1, ['Skin.SetString(nc.tv.order,lastplayed)']), ('number', 0, ['Skin.Reset(nc.tv.order)']), ('', -1, [])])
def test_tv_spotlight_order_is_chosen_from_a_list(monkeypatch, current, pick, done):
    fake, picked = _values_kodi(monkeypatch, {'Skin.String(nc.tv.order)': current}, pick=pick)
    nightcity.COMMANDS['spot_order']()
    assert [(heading, items) for heading, items, _ in picked] == [('#31836', ['#590', '#568', '#549'])]
    assert fake.builtins == done


@pytest.mark.parametrize('paths, done', [
    (['pvr://add', 'pvr://timers/1', 'pvr://timers/2'], ['SetFocus(50,2,absolute)']),
    (['pvr://add', 'pvr://timers/rule'], [])])
def test_timer_of_the_tv_page_has_the_cursor_on_its_page(monkeypatch, paths, done):
    """One of a rule is not in the list itself: the cursor stays."""
    import time
    labels = {'Container(8824).ListItem.FileNameAndPath': 'pvr://timers/2', 'Container(50).NumItems': str(len(paths))}
    labels.update({'Container(50).ListItemAbsolute({}).FileNameAndPath'.format(n): path for n, path in enumerate(paths)})
    fake, _ = _values_kodi(monkeypatch, labels, true=['Window.IsActive(tvtimers)'])
    now = iter(range(100))
    monkeypatch.setattr(time, 'monotonic', lambda: next(now))
    fake.sleep = lambda ms: None
    nightcity.COMMANDS['tv_timer']()
    assert fake.builtins == ['ActivateWindow(TVTimers)'] + done


@pytest.mark.parametrize('titles, at, before, step', [
    ('a.b', 1, 0, 1), ('a..b', 1, 0, 2), ('a..b', 2, 3, -2), ('.ab', 0, 1, -1), ('ab.', 2, 0, -1), ('ab.', 2, 1, 1),
    ('...', 1, 0, 0), ('a.', 1, 0, 1), ('a.b', 1, None, 1)])
def test_tv_spotlight_passes_channels_without_a_programme(titles, at, before, step):
    """On in the direction of the last move (a dot has none)."""
    assert nightcity.tv_step([t.strip('.') for t in titles], at, before) == step


def _tv_kodi(monkeypatch, titles, at, order=''):
    labels = {'Container(8800).CurrentItem': str(at + 1), 'Container(8800).NumItems': str(len(titles)),
              'Skin.String(nc.tv.order)': order}
    for n, title in enumerate(titles):
        labels[nightcity.TV_ITEM.format(n, 'Title')] = title
        labels[nightcity.TV_ITEM.format(n, 'ChannelName')] = 'Channel ' + title
    fake, _ = _values_kodi(monkeypatch, labels, true=[nightcity.TV_SPOT])
    home = FakeHome()
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    return fake, home


def test_tv_spotlight_moves_on_and_says_that_others_have_a_programme(monkeypatch):
    fake, home = _tv_kodi(monkeypatch, ['a', '', 'b'], 1)
    nightcity.tv_tick({'at': 0})
    assert fake.builtins == ['Control.Move(8800,1)'] and home.getProperty('nc.tv.guide') == '1'
    fake, home = _tv_kodi(monkeypatch, ['', '', ''], 1)
    home.setProperty('nc.tv.guide', '1')
    nightcity.tv_tick({'at': 0})
    assert fake.builtins == [] and not home.getProperty('nc.tv.guide')


@pytest.mark.parametrize('order, first, done', [
    ('lastplayed', 'Channel b', ['Control.Move(8800,-1)']), ('lastplayed', 'Channel a', []), ('lastplayed', None, []),
    ('', 'Channel b', [])])
def test_tv_spotlight_goes_back_to_a_newly_watched_channel(monkeypatch, order, first, done):
    """Kodi keeps the list on its item when another channel comes first; a random order has no first."""
    fake, _ = _tv_kodi(monkeypatch, ['a', 'b'], 1, order)
    nightcity.tv_tick({'first': first} if first else {})
    assert fake.builtins == done


@pytest.mark.parametrize('library, current, pick, at, done', [
    ('movies', '', 1, 0, 'year'), ('movies', 'sorttitle', 4, 0, 'time'), ('movies', 'time', 0, 4, 'sorttitle'),
    ('movies', 'rating', 3, 3, None), ('movies', 'year', -1, 1, None), ('movies', 'year', nightcity.CANCELLED, 1, None),
    ('tvshows', 'time', 2, 0, 'dateadded'), ('tvshows', 'dateadded', 3, 2, 'rating')])
def test_library_sort_is_chosen_from_a_list(monkeypatch, library, current, pick, at, done):
    """Title, year, added, rating and runtime (Kodi's names, as in its own sort dialog); the shows
    have no runtime, and a runtime chosen for the movies is the title for them. A change reloads
    the jump bar's groups."""
    fake, picked = _values_kodi(monkeypatch, {'Skin.String(nc.sort)': current,
                                              'Window(Home).Property(nc.library)': library}, pick=pick)
    bar = []
    monkeypatch.setattr(nightcity, 'lib_bar', lambda *args: bar.append(args))
    nightcity.COMMANDS['lib_sort']()
    titles = ['#556', '#562', '#570', '#563'] + ([] if library == 'tvshows' else ['#2050'])
    assert picked == [('#39010', titles, at)]
    assert fake.builtins == (['Skin.SetString(nc.sort,{})'.format(done)] if done else [])
    assert bar == ([('changed',)] if done else [])


def test_plugin_sort_opens_kodis_sort_dialog(monkeypatch):
    """A plugin's list sorts by what the plugin offers: Kodi's own sort button (3) opens its
    chooser; the bar's groups follow once it closed."""
    fake, _ = _values_kodi(monkeypatch, {})
    calls = []
    fake.executebuiltin = lambda command, wait=False: calls.append((command, wait))
    monkeypatch.setattr(nightcity, 'video_bar', lambda *args: calls.append(args))
    nightcity.COMMANDS['video_sort']()
    assert calls == [('SendClick(3)', True), ('changed',)]


@pytest.mark.parametrize('kodi, pick, at, done', [
    (False, 1, 0, ['Skin.SetBool(nc.rewind.kodi)']), (True, 0, 1, ['Skin.Reset(nc.rewind.kodi)']),
    (True, 1, 1, []), (False, -1, 0, []), (True, nightcity.CANCELLED, 1, [])])
def test_rewind_language_is_chosen_from_a_list(monkeypatch, kodi, pick, at, done):
    """Subtitle language after a jump back: like the audio or like Kodi."""
    fake, picked = _values_kodi(monkeypatch, {}, {'Skin.HasSetting(nc.rewind.kodi)'} if kodi else (), pick)
    nightcity.COMMANDS['rewind_language']()
    assert picked == [('#31817', ['#31819', '#31820'], at)]
    assert fake.builtins == done


def test_rewind_over_choices_name_the_setting():
    words = {'like': 'Like settings', 'on': 'On', 'off': 'Off'}
    assert nightcity.rewind_over_choices(words, True) == [('', 'Like settings (On)'), ('on', 'On'), ('off', 'Off')]
    assert nightcity.rewind_over_choices(words, False)[0] == ('', 'Like settings (Off)')


@pytest.mark.parametrize('current, pick, at, done', [
    ('', 1, 0, 'on'), ('on', 2, 1, 'off'), ('off', 0, 2, ''), ('on', -1, 1, 'on'), ('off', nightcity.CANCELLED, 2, 'off')])
def test_rewind_over_pick_is_chosen_from_a_list(monkeypatch, current, pick, at, done):
    """Allow switching subtitles in the player's subtitle settings: like the skin setting, on or
    off for this playback, from a list; the block's values are filled again after."""
    fake, picked = _values_kodi(monkeypatch, {'$LOCALIZE[31825]': 'Allow switching subtitles', '$LOCALIZE[31827]': 'Like',
                                              '$LOCALIZE[16041]': 'On', '$LOCALIZE[351]': 'Off'}, pick=pick)
    home = FakeHome()
    home.props['nc.rewind.over.pick'] = current
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    filled = []
    monkeypatch.setattr(nightcity, 'rewind_dialog', lambda: filled.append(True))
    nightcity.COMMANDS['rewind_over_pick']()
    assert picked == [('Allow switching subtitles', ['Like (Off)', 'On', 'Off'], at)]
    assert home.getProperty('nc.rewind.over.pick') == done
    assert filled == [True]


@pytest.mark.parametrize('slot, opt, pick, at, done', [
    ('continue', '', 2, 0, ['Skin.SetString(nc.home.slot3.opt,shows)']),
    ('continue', 'shows', 0, 2, ['Skin.Reset(nc.home.slot3.opt)']),
    ('continue', 'movies', 1, 1, []), ('continue', 'movies', -1, 1, []),
    ('continue', 'movies', nightcity.CANCELLED, 1, []),
    ('newmovies', 'x', 1, 0, ['Skin.SetString(nc.home.slot3.opt,unwatched)'])])
def test_slot_option_is_chosen_from_a_list(monkeypatch, slot, opt, pick, at, done):
    """Right on a slot row: a select dialog of its section's options, headed by the section's
    name, the current option focused (an unknown one is the first)."""
    fake, picked = _values_kodi(monkeypatch, {'Skin.String(nc.home.slot3)': slot, 'Skin.String(nc.home.slot3.opt)': opt},
                                pick=pick)
    nightcity.COMMANDS['slot_option']('home', '3')
    names = {'continue': ('#31233', ['#21475', '#342', '#20343']), 'newmovies': ('#31235', ['#593', '#16101'])}[slot]
    assert picked == [names + (at,)]
    assert fake.builtins == done


def test_slot_option_of_a_default_slot_and_of_a_section_without_options(monkeypatch):
    # an empty slot 1 of Home is its default, On Deck (both or shows)
    fake, picked = _values_kodi(monkeypatch, {}, pick=1)
    nightcity.COMMANDS['slot_option']('home', '1')
    assert picked == [('#31700', ['#21475', '#20343'], 0)]
    assert fake.builtins == ['Skin.SetString(nc.home.slot1.opt,shows)']
    fake, picked = _values_kodi(monkeypatch, {'Skin.String(nc.home.slot2)': 'nextup'}, pick=0)
    nightcity.COMMANDS['slot_option']('home', '2')
    assert picked == [] and fake.builtins == []




ROW_READY = nightcity.ROW_READY.format(row='9501')
NO_DIALOG = '!System.HasActiveModalDialog'
ROW_ENDS = '{} + [!Control.HasFocus(95019) | [{}]]'.format(NO_DIALOG, ROW_READY)
HAND_ON = 'Window.IsActive(home) + {} + Control.HasFocus(95019) + {}'.format(NO_DIALOG, ROW_READY)


def test_row_wait_hands_the_focus_to_the_row_once_its_cards_are_in(monkeypatch):
    fake = FakeXbmc({ROW_ENDS, HAND_ON}, {})
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    nightcity.row_wait('95019', '9501')
    assert fake.builtins == ['SetFocus(9501)']


def test_row_wait_leaves_the_focus_where_the_user_moved_it(monkeypatch):
    fake = FakeXbmc({ROW_ENDS, '{} + !Control.HasFocus(95019)'.format(NO_DIALOG)}, {})
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    nightcity.row_wait('95019', '9501')
    assert fake.builtins == []


def test_row_wait_outlasts_a_dialog_over_home(monkeypatch):
    """A modal dialog answers Control.HasFocus for itself: the wait went on as if the card had
    lost the focus, and the card stayed over the row once it loaded."""
    class Dialog(FakeXbmc):
        polls = 0

        def getCondVisibility(self, condition):
            Dialog.polls += 1
            if Dialog.polls > 3:  # the dialog closed
                self.true |= {ROW_ENDS, HAND_ON}
            return super().getCondVisibility(condition)

        class Monitor:
            def waitForAbort(self, timeout):
                return False

    fake = Dialog(set(), {})
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    nightcity.row_wait('95019', '9501')
    assert fake.builtins == ['SetFocus(9501)']
