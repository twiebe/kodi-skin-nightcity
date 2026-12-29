"""Helpers the skin runs with RunScript(special://skin/scripts/nightcity.py,<command>,...).

They do what skin XML cannot: pick the next episode of a show, preselect items in lists,
count genres and apply one-off settings. The pure functions at the top have no Kodi imports so
they can be tested without Kodi.
"""
import json
import re
import sys
import threading
import urllib.parse


def _key(item):
    return item['season'], item['episode']


def pick_next_episode(episodes):
    """The episode a click on a show should open.

    A started episode wins (the latest one if there are several), then the first unwatched
    episode of a regular season, then the first episode of the first regular season, then the
    first episode at all.
    """
    if not episodes:
        return None
    ordered = sorted(episodes, key=_key)
    started = [e for e in ordered if (e.get('resume') or {}).get('position', 0) > 0]
    if started:
        return started[-1]
    regular = [e for e in ordered if e['season'] >= 1]
    unwatched = [e for e in regular if not e.get('playcount')]
    if unwatched:
        return unwatched[0]
    return regular[0] if regular else ordered[0]


def index_of(items, key, value):
    """Position of the first item whose key equals value, 0 if there is none."""
    for i, item in enumerate(items):
        if item.get(key) == value:
            return i
    return 0


def find_index(labels, target):
    """Position of target in labels, None if it is not there."""
    return labels.index(target) if target in labels else None


def top_genres(counts, n=3):
    """counts maps a genre label to (genreid, number of titles); the n biggest as (id, label)."""
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1][1], kv[0]))
    return [(genreid, label) for label, (genreid, _) in ranked[:n]]


def genre_counts(movies, genres):
    """Number of movies per genre as {label: (genreid, count)}; genres without movies are left out."""
    ids = {g['label']: g['genreid'] for g in genres}
    counts = {}
    for movie in movies:
        for label in movie.get('genre', []):
            if label in ids:
                genreid, n = counts.get(label, (ids[label], 0))
                counts[label] = (genreid, n + 1)
    return counts


def player_open_params(mediatype, dbid, mode):
    """JSON-RPC Player.Open parameters for a library item; mode is resume or noresume. None
    without a database id."""
    if not dbid:
        return None
    return {'item': {'{}id'.format(mediatype): int(dbid)}, 'options': {'resume': mode == 'resume'}}


def following_episodes(episodeid, episodes):
    """The ids of the show's episodes after `episodeid` in season and episode order: after a
    regular episode the regular ones, after a special (season 0) the specials."""
    current = next((e for e in episodes if e['episodeid'] == episodeid), None)
    if current is None:
        return []
    special = current['season'] == 0
    key = (current['season'], current['episode'])
    later = [e for e in episodes if (e['season'] == 0) == special and (e['season'], e['episode']) > key]
    return [e['episodeid'] for e in sorted(later, key=lambda e: (e['season'], e['episode']))]


AUTOPLAY_EPISODES = 2  # videoplayer.autoplaynextitem's value for episodes


def autoplay_episodes(value):
    """Whether Kodi's "Play next video automatically" holds for episodes."""
    return AUTOPLAY_EPISODES in (value or [])


CHANNELS = {1: 'mono', 2: 'stereo', 6: '5.1', 8: '7.1'}
PANEL_ROWS = 8  # rows the track panels of the OSD show at once
PANEL_SLOTS = 14  # rows a track panel has (TrackItem entries in Includes_Player.xml)


def _language(stream, names):
    code = stream.get('language') or ''
    return names(code) or code, code.upper()


def audio_rows(streams, current, names):
    """Rows of the audio panel: label, language tag and '1' for the playing track. Kodi's
    stream name holds the title, the layout is added when the name lacks it; without a name,
    language and layout. The language code is the tag."""
    rows = []
    for stream in streams:
        language, tag = _language(stream, names)
        channels = stream.get('channels')
        layout = CHANNELS.get(channels, '{}ch'.format(channels)) if channels else ''
        name = stream.get('name') or ''
        if name:
            label = name if not layout or layout.lower() in name.lower() else '{} · {}'.format(name, layout)
        else:
            label = ' '.join(p for p in (language or '#{}'.format(stream['index'] + 1), layout) if p)
        rows.append({'label': label, 'tag': tag, 'current': '1' if stream['index'] == current.get('index') else ''})
    return rows


def subtitle_rows(subs, current, enabled, names):
    """Rows of the subtitle panel; no row is current while subtitles are off."""
    rows = []
    for sub in subs:
        language, tag = _language(sub, names)
        parts = [language or '#{}'.format(sub['index'] + 1), sub.get('name') or '']
        parts += ['forced'] if sub.get('isforced') else []
        parts += ['SDH'] if sub.get('isimpaired') else []
        on = enabled and sub['index'] == current.get('index')
        rows.append({'label': ' · '.join(p for p in parts if p), 'tag': tag, 'current': '1' if on else ''})
    return rows


SETTINGS = {'audio': 'osdaudiosettings', 'sub': 'osdsubtitlesettings'}


def _window(rows, n):
    """At most n rows, keeping the current one: from the start, or ending on the current row."""
    at = current_position(rows)
    start = max(0, at - n + 1) if len(rows) > n else 0
    return rows[start:start + n]


def panel(kind, props, names, words):
    """All rows of the OSD track panel `kind` (audio or sub) from Player.GetProperties: tracks,
    for subtitles an "off" row first, and a last row that opens Kodi's full settings. Each row
    has label, tag, current ('1' or '') and the action a click runs. Long lists keep the
    playing track and fit PANEL_SLOTS; the full settings show the rest (also the picks for a
    jump back, rewind_rows)."""
    if kind == 'audio':
        tracks = props.get('audiostreams', [])
        rows = audio_rows(tracks, props.get('currentaudiostream') or {}, names)
        for row, track in zip(rows, tracks):
            row['action'] = ('audio', track['index'])
        rows = _window(rows, PANEL_SLOTS - 1)
    else:
        tracks = props.get('subtitles', [])
        enabled = bool(props.get('subtitleenabled') and tracks)
        rows = subtitle_rows(tracks, props.get('currentsubtitle') or {}, enabled, names)
        for row, track in zip(rows, tracks):
            row['action'] = ('subtitle', track['index'])
        rows = _window(rows, PANEL_SLOTS - 2)
        rows.insert(0, {'label': words['off'], 'tag': '', 'current': '' if enabled else '1',
                        'action': ('subtitle', 'off')})
    rows.append({'label': '… ' + words['more'], 'tag': '', 'current': '', 'action': ('settings', SETTINGS[kind])})
    return rows


def row_is_current(rows, n):
    """Whether row n (1 = first) exists and is the current one."""
    return 1 <= n <= len(rows) and bool(rows[n - 1]['current'])


def current_position(rows):
    """List position of the current row, 0 without one."""
    return next((n for n, row in enumerate(rows) if row['current']), 0)


SEARCH_KINDS = (('movies', 'videodb://movies/titles/'), ('tvshows', 'videodb://tvshows/titles/'),
                ('episodes', 'videodb://tvshows/titles/-1/-1/'))
TMDB_SEARCH = 'plugin://plugin.video.themoviedb.helper/?info=search&tmdb_type={}&query={}'
RECENT = 5  # remembered search terms


def search_paths(term):
    """Content paths of the search page rows for `term`: library titles containing it and
    TMDb Helper's online search. All empty without a term."""
    keys = [kind for kind, _ in SEARCH_KINDS] + ['tmdb_movies', 'tmdb_tvshows']
    if not term:
        return dict.fromkeys(keys, '')
    paths = {}
    for kind, base in SEARCH_KINDS:
        rule = {'rules': {'and': [{'field': 'title', 'operator': 'contains', 'value': [term]}]}, 'type': kind}
        paths[kind] = base + '?xsp=' + urllib.parse.quote(json.dumps(rule), safe='')
    query = urllib.parse.quote(term, safe='')
    paths['tmdb_movies'] = TMDB_SEARCH.format('movie', query)
    paths['tmdb_tvshows'] = TMDB_SEARCH.format('tv', query)
    return paths


def search_batches(term):
    """search_paths in two batches: the TMDb tv search after the movie search, as two TMDb Helper
    searches starting at once start two Python interpreters at once, which crashes Kodi."""
    paths = search_paths(term)
    return dict(paths, tmdb_tvshows=''), {'tmdb_tvshows': paths['tmdb_tvshows']}


TMDB_STAGGER = 2.0  # s between the two TMDb searches (the search page's timer waits as long)


def remember(history, term, n=RECENT):
    """History with `term` in front, without a second copy (any case), at most n terms."""
    term = term.strip()
    if not term:
        return history
    return ([term] + [t for t in history if t.lower() != term.lower()])[:n]


# Home pages (skin settings, SkinSettings.xml; tools/make_sections.py builds the rows from this): the
# sections each page offers, in dialog order, with their options as (value, label id). Slot n of a
# page is Skin.String(nc.<page>.slot<n>): a section key, none for an empty slot, empty for the
# slot's default. Its option is nc.<page>.slot<n>.opt, empty for the first option.
SLOTS = 12
BOTH, MOVIES, SHOWS = ('both', 21475), ('movies', 342), ('shows', 20343)
ALL, UNWATCHED = ('all', 593), ('unwatched', 16101)
SECTIONS = {  # key: (name, description) string ids
    'continue': (31233, 31241), 'nextup': (31234, 31242), 'newmovies': (31235, 31243),
    'newepisodes': (31236, 31244), 'genres': (135, 31245), 'random': (31237, 31246),
    'toprated': (31238, 31248), 'favourites': (1036, 31249),
    'trending': (31239, 31250), 'recent': (31240, 31251), 'sets': (20434, 31252),
    'inprogress': (575, 31253), 'combo': (31700, 31701), 'custom': (31703, 31704),
    # the Music and Music videos pages
    'newalbums': (31400, 31487), 'playedalbums': (31401, 31488), 'randomalbums': (31402, 31489),
    'artists': (31403, 31490), 'mvartists': (31403, 31495), 'musicgenres': (135, 31494),
    'newmusicvideos': (31483, 31491), 'mvunwatched': (16101, 31492), 'moreby': (31498, 31493),
}
# a genre row of the Music and Music videos pages: tabs (the biggest genres and a picker) or a
# card per genre
TABS, CARDS = ('tabs', 31485), ('cards', 31486)
CATALOGUE = {
    'home': [('continue', (BOTH, MOVIES, SHOWS)), ('nextup', ()), ('combo', (BOTH, SHOWS)), ('newmovies', (ALL, UNWATCHED)),
             ('newepisodes', (ALL, UNWATCHED)), ('genres', (MOVIES, SHOWS)), ('random', (ALL, UNWATCHED)),
             ('toprated', (MOVIES, SHOWS)), ('favourites', ()),
             ('trending', (MOVIES, SHOWS)), ('recent', (BOTH, MOVIES, SHOWS)), ('custom', ())],
    'movies': [('continue', ()), ('newmovies', (ALL, UNWATCHED)), ('random', (ALL, UNWATCHED)),
               ('toprated', ()), ('genres', ()), ('sets', ()), ('trending', ()), ('custom', ())],
    'shows': [('nextup', ()), ('combo', ()), ('newepisodes', (ALL, UNWATCHED)), ('inprogress', ()), ('genres', ()),
              ('trending', ()), ('custom', ())],
    'music': [('newalbums', ()), ('playedalbums', ()), ('randomalbums', ()), ('artists', ()),
              ('musicgenres', (TABS, CARDS))],
    'musicvideos': [('newmusicvideos', ()), ('mvunwatched', ()), ('mvartists', ()), ('moreby', ()),
                    ('musicgenres', (TABS, CARDS))],
}
# sections a page can show once only, a pick of one shown elsewhere swaps: the tabs of a genre row
# have one set of ids per page and one chosen genre. Every other section fits on any number of slots
UNIQUE = ('genres', 'musicgenres')
# a custom slot keeps its folder in nc.<page>.slot<n>.path, the row's name in .label, how its
# titles are sorted in .sort and .order (Kodi's sortby and sortorder of the row's content), at most
# how many it shows in .limit, its cards in .style (wide: 16:9) and in .keep how long a row of an
# add-on keeps its titles after they loaded (CUSTOM_KEEPS)
CUSTOM_FIELDS = ('path', 'label', 'sort', 'order', 'limit', 'style', 'keep')
# (value of .keep, string id) Keep loaded can be: until Kodi loads the row again by itself (a
# library change, playback), a number of seconds after which the row loads again the next time it
# is not shown (make_sections.py custom_kept), or off: again on every visit. Empty is an hour.
CUSTOM_KEEPS = (('kodi', 31792), ('86400', 31793), ('21600', 31794), ('', 31795), ('900', 31796),
                ('180', 31797), ('off', 16039))
# titles a custom row shows when no limit is set: without one Kodi shows all a folder has, every
# title of the library or of an add-on's list
CUSTOM_LIMIT = '25'
# (sortby, string id) a custom row can sort by: empty keeps the folder's own order
CUSTOM_SORTS = (('', 571), ('label', 551), ('dateadded', 570), ('lastplayed', 568), ('playcount', 567),
                ('year', 562), ('rating', 563), ('random', 590))
# (style, string id) of the cards of a custom row
CUSTOM_STYLES = (('', 31715), ('wide', 31716))
# the rows of a page that nobody changed: what an empty Skin.String stands for
DEFAULTS = {'home': ('combo', 'newmovies', 'newepisodes'),
            'movies': ('newmovies', 'continue', 'genres'),
            'shows': ('combo', 'newepisodes'),
            'music': ('newalbums', 'playedalbums', 'randomalbums', 'artists', 'musicgenres'),
            'musicvideos': ('newmusicvideos', 'mvunwatched', 'mvartists', 'moreby', 'musicgenres')}


def default_slots(page):
    return list(DEFAULTS[page]) + ['none'] * (SLOTS - len(DEFAULTS[page]))


def slot_values(page, raw):
    """(key, option) of the slots from their raw Skin.String pairs: empty is the slot's default,
    an unknown key an empty slot."""
    keys = [key for key, _ in CATALOGUE[page]]
    slots = []
    for (key, opt), default in zip(raw, default_slots(page)):
        key = key or default
        slots.append((key, opt) if key in keys else ('none', ''))
    return slots


# Up to 0.4.90 a section Unwatched: the same rows as new movies and new episodes, unwatched only
UNWATCHED_AS = {'home': {'shows': 'newepisodes'}, 'movies': {}, 'shows': {'': 'newepisodes'}}


def unwatched_writes(page, raw):
    """Slots to change once {slot: (key, option)}: a slot set to Unwatched becomes new movies or new
    episodes, unwatched only, or empty where the page shows that section already. Empty slots
    follow the defaults, also where those changed."""
    shown = {key for key, _ in slot_values(page, raw) if key != 'none'}
    writes = {}
    for n, (key, opt) in enumerate(raw, 1):
        if key != 'unwatched':
            continue
        target = UNWATCHED_AS.get(page, {}).get(opt, 'newmovies')
        writes[n] = ('none', '') if target in shown else (target, 'unwatched')
        shown.add(target)
    return writes


def section_rows(page, slots, n):
    """Entries of the dialog for slot n: (value, slot that already shows it or None), empty
    first and move last."""
    used = {key: i for i, (key, _) in enumerate(slots, 1) if key in UNIQUE}
    rows = [('none', None)]
    rows += [(key, used[key] if used.get(key, n) != n else None) for key, _ in CATALOGUE[page]]
    return rows + [('move', None)]


def apply_pick(slots, n, value):
    """Slots to change when `value` is picked for slot n: {slot: (key, option)}. One of UNIQUE
    shown elsewhere swaps places with slot n."""
    current = slots[n - 1]
    if value == current[0]:
        return {}
    for m, slot in enumerate(slots, 1):
        if m != n and slot[0] == value and value in UNIQUE:
            return {n: slot, m: current}
    return {n: (value, '')}


# The combo row (continue watching, then next up): a show with a started episode stands in the
# first part with that episode, which its next-up card would open too (pick_next_episode). So the
# service gives next up a path without those shows, Window(Home).Property(nc.combo.nextup), at its
# start and after library changes; nothing runs while the row scrolls.
COMBO_NEXTUP = 'nc.combo.nextup'
COMBO_DELAY = 2.0  # s without a library change before the path is made anew (a scan tells of every item)


def started_shows(episodes):
    """Titles of the shows of the started EPISODES, each once, in their order."""
    titles = []
    for episode in episodes:
        title = episode.get('showtitle')
        if title and (episode.get('resume') or {}).get('position', 0) > 0 and title not in titles:
            titles.append(title)
    return titles


def combo_nextup_path(skip):
    """Next up (playlists/WidgetContinueShows.xsp) without the shows titled SKIP, as a library path
    with its smart playlist inline."""
    rules = [{'field': 'inprogress', 'operator': 'true', 'value': []}]
    if skip:
        rules.append({'field': 'title', 'operator': 'isnot', 'value': list(skip)})
    xsp = {'type': 'tvshows', 'rules': {'and': rules}, 'order': {'method': 'lastplayed', 'direction': 'descending'},
           'limit': 25}
    return 'videodb://tvshows/titles/?xsp=' + urllib.parse.quote(json.dumps(xsp, separators=(',', ':')), safe='')


def combo():
    episodes = _rpc('VideoLibrary.GetEpisodes', filter={'field': 'inprogress', 'operator': 'true', 'value': ''},
                    properties=['showtitle', 'resume']).get('episodes', [])
    path = combo_nextup_path(started_shows(episodes))
    home = _home()
    if home.getProperty(COMBO_NEXTUP) != path:
        home.setProperty(COMBO_NEXTUP, path)


# Home builds a spotlight only with titles of its kind in the library (Includes_Home.xml), and
# the lists of the Music and Music videos pages only with their kind (Home.xml); its onload notes
# what it was built with in nc.built.<kind>
BUILT_KINDS = ('movies', 'tvshows', 'music', 'musicvideos')


def home_outdated(has, built):
    """HAS: Library.HasContent of each kind now, BUILT: the nc.built.<kind> Home noted when it was
    built ('1' or ''). True when a spotlight, the music or the music videos came or went since."""
    return any(bool(has[kind]) != bool(built.get(kind)) for kind in BUILT_KINDS)


def home_library():
    """After a library change (scan, clean, a sync of jellyfin-kodi or Jellybear, which ends in a
    scan): the library got its first movies, shows, albums or music videos, or lost its last, while
    Home stays open. Kodi builds a window anew only when it opens, so open Home again, through
    JSON-RPC: the builtin ActivateWindow leaves an open window alone. Not over a dialog or another
    window: Home is built when it comes back."""
    import xbmc
    home = _home()
    has = {kind: xbmc.getCondVisibility('Library.HasContent({})'.format(kind)) for kind in BUILT_KINDS}
    built = {kind: home.getProperty('nc.built.' + kind) for kind in BUILT_KINDS}
    if not home_outdated(has, built):
        return
    if not xbmc.getCondVisibility('Window.IsActive(home) + !System.HasActiveModalDialog + !Window.IsActive(fullscreenvideo)'):
        return
    _rpc('GUI.ActivateWindow', window='home')


def _rpc(method, **params):
    import xbmc
    request = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    response = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
    if 'error' in response:
        raise RuntimeError('{}: {}'.format(method, response['error']))
    return response['result']


INFO_CLAIM = 5.0  # s an info page opened by a script counts as on its way


def info_claimed(value, now):
    """Whether nc.info.opening (the time a script began to open an info page) is recent: two
    info pages opening at once crash Kodi."""
    try:
        return now - float(value) < INFO_CLAIM
    except ValueError:
        return False


def _claim_info():
    import time
    _home().setProperty('nc.info.opening', str(time.time()))


CHAIN_DBITEM = 'plugin://script.skinvariables/?info=get_dbitem_{}_details&dbid={}'


def chain_path(mediatype, dbid):
    """The page of a library item on TMDb Helper's window manager stack. In direct mode
    (TMDbHelper.DirectCallAuto) the manager builds these items itself, script.skinvariables is
    not needed."""
    return CHAIN_DBITEM.format(mediatype, dbid)


def chain_running(home):
    """Whether TMDb Helper's window manager runs a chain of info pages; it owns the info dialog
    then, a second one opened by a script would crash Kodi or confuse its Back handling."""
    return bool(home.getProperty('TMDbHelper.Instance'))


def _chain_push(home, path):
    """Put a page on the running chain: the manager's loop picks the property up."""
    home.setProperty('TMDbHelper.Path.To.Add', path)


CHAIN_EXIT = 10.0  # s to wait for the manager to close its pages


def _chain_exit(home):
    """Ask a running chain to close all its pages and wait until it has; whether it did."""
    home.setProperty('TMDbHelper.Command', 'exit')
    return _wait('String.IsEmpty(Window(Home).Property(TMDbHelper.Instance))', timeout=CHAIN_EXIT)


def next_episode(tvshowid):
    """Open the info page of the episode a click on a show should open (pick_next_episode); in a
    running chain it goes onto the manager's stack instead."""
    home = _home()
    running = chain_running(home)
    if not running:
        _claim_info()
    episodes = _rpc('VideoLibrary.GetEpisodes', tvshowid=int(tvshowid),
                    properties=['season', 'episode', 'playcount', 'resume', 'file', 'title'])
    found = pick_next_episode(episodes.get('episodes', []))
    if not found:
        return
    if running:
        _chain_push(home, chain_path('episode', found['episodeid']))
        return
    import xbmcgui
    item = xbmcgui.ListItem(found['title'], path=found['file'])
    tag = item.getVideoInfoTag()
    tag.setDbId(found['episodeid'])
    tag.setMediaType('episode')
    xbmcgui.Dialog().info(item)


def _home():
    import xbmcgui
    return xbmcgui.Window(10000)


# genre rows: media type -> (library method, result key, Window(Home) property prefix); music
# counts albums
GENRE_KINDS = {'movie': ('VideoLibrary.GetMovies', 'movies', 'nc.genre'),
               'tvshow': ('VideoLibrary.GetTVShows', 'tvshows', 'nc.tvgenre'),
               'musicvideo': ('VideoLibrary.GetMusicVideos', 'musicvideos', 'nc.mvgenre'),
               'album': ('AudioLibrary.GetAlbums', 'albums', 'nc.musicgenre')}


def _genres(kind='movie'):
    method, key, _ = GENRE_KINDS[kind]
    if kind == 'album':
        genres = _rpc('AudioLibrary.GetGenres').get('genres', [])
    else:
        genres = _rpc('VideoLibrary.GetGenres', type=kind).get('genres', [])
    items = _rpc(method, properties=['genre']).get(key, [])
    return genre_counts(items, genres)


def _set_genre(home, genreid, label, kind='movie'):
    prop = GENRE_KINDS[kind][2]
    home.setProperty(prop + '.id', str(genreid))
    home.setProperty(prop + '.label', label)


def genres():
    """Fill the genre tabs of movies (nc.genre.1-3.id/label), shows (nc.tvgenre...), music videos
    (nc.mvgenre...) and albums (nc.musicgenre...) with the biggest genres and pick the first one
    unless a genre is already chosen. A library that fails (no music) leaves its tabs empty."""
    home = _home()
    for kind, (_, _, prop) in GENRE_KINDS.items():
        try:
            top = top_genres(_genres(kind))
        except RuntimeError:
            top = []
        for n in range(1, 4):
            genreid, label = top[n - 1] if n <= len(top) else ('', '')
            home.setProperty('{}.{}.id'.format(prop, n), str(genreid))
            home.setProperty('{}.{}.label'.format(prop, n), label)
        if top and not home.getProperty(prop + '.id'):
            _set_genre(home, *top[0], kind=kind)


def genre_pick(kind='movie'):
    """Offer every genre of movies, shows, music videos or albums; the chosen one fills the genre row."""
    import xbmc
    home = _home()
    ranked = sorted(_genres(kind).items(), key=lambda kv: kv[0].lower())
    current = home.getProperty(GENRE_KINDS[kind][2] + '.id')
    preselect = index_of([{'id': str(genreid)} for _, (genreid, _) in ranked], 'id', current)
    labels = ['{}  ({})'.format(label, n) for label, (_, n) in ranked]
    chosen = _select(xbmc.getInfoLabel('$LOCALIZE[31105]'), labels, preselect)
    if chosen >= 0:
        label, (genreid, _) = ranked[chosen]
        _set_genre(home, genreid, label, kind)


# The artists row of the Music videos page (MusicVideoArtistRow): Kodi's artist list of music
# videos (videodb://musicvideos/artists/) has a picture only for an artist the music library
# knows by name (VideoThumbLoader FillLibraryArt); the video library itself stores none for them.
# So the service fills the row: per artist, in Kodi's order, the first 16:9 picture of its
# fanart, a fanart.jpg next to its newest video, the newest video's fanart, its thumb, and last
# the artist's own thumb. Window(Home) properties nc.mva.<i>.id/.label/.art, i from 1 to
# MV_ARTISTS, and nc.mva.count.
MV_ARTISTS = 40


def artist_cards(artists, videos, local_fanart, n=MV_ARTISTS):
    """[(artist id, name, picture)] of the first n of ARTISTS (Files.GetDirectory items: id,
    label, art), VIDEOS (music videos: artist, art, dateadded, file), LOCAL_FANART(folder) the
    fanart.jpg of a folder or ''."""
    newest = {}
    for video in sorted(videos, key=lambda v: v.get('dateadded') or '', reverse=True):
        for name in video.get('artist') or []:
            newest.setdefault(name.lower(), video)
    cards = []
    for artist in artists[:n]:
        art = artist.get('art') or {}
        video = newest.get((artist.get('label') or '').lower(), {})
        video_art = video.get('art') or {}
        path = (video.get('file') or '').replace('\\', '/')
        folder = path.rsplit('/', 1)[0] + '/' if '/' in path else ''
        candidates = [art.get('fanart'), lambda: local_fanart(folder) if folder else '',
                      video_art.get('fanart'), video_art.get('thumb'), art.get('thumb')]
        picture = ''
        for candidate in candidates:
            picture = candidate() if callable(candidate) else candidate or ''
            if picture:
                break
        cards.append((artist.get('id'), artist.get('label', ''), picture))
    return cards


def _local_fanart(folder):
    """FOLDER's fanart.jpg, only for a folder of the file system or a share: an add-on's path or a
    web address has no files to look at."""
    import xbmcvfs
    if folder.startswith(('plugin://', 'http://', 'https://')):
        return ''
    path = folder + 'fanart.jpg'
    return path if xbmcvfs.exists(path) else ''


def mv_artists():
    """Fill the artists row of the Music videos page (artist_cards)."""
    home = _home()
    try:
        artists = _rpc('Files.GetDirectory', directory='videodb://musicvideos/artists/', media='video',
                       properties=['art']).get('files') or []
        videos = _rpc('VideoLibrary.GetMusicVideos', properties=['artist', 'art', 'dateadded', 'file']).get('musicvideos') or []
    except RuntimeError:
        artists, videos = [], []
    cards = artist_cards(artists, videos, _local_fanart)
    for i in range(1, MV_ARTISTS + 1):
        artistid, label, picture = cards[i - 1] if i <= len(cards) else ('', '', '')
        home.setProperty('nc.mva.{}.id'.format(i), str(artistid))
        home.setProperty('nc.mva.{}.label'.format(i), label)
        home.setProperty('nc.mva.{}.art'.format(i), picture)
    home.setProperty('nc.mva.count', str(len(cards)))


def section_pick(page, n):
    """Section dialog of slot n in the skin settings (SkinSettings.xml): empty, the catalogue
    (a genre row shown on another slot says so and swaps) and move, which grabs the slot."""
    import xbmc
    import xbmcgui
    n = int(n)
    raw = [(xbmc.getInfoLabel('Skin.String(nc.{}.slot{})'.format(page, i)),
            xbmc.getInfoLabel('Skin.String(nc.{}.slot{}.opt)'.format(page, i))) for i in range(1, SLOTS + 1)]
    slots = slot_values(page, raw)
    rows = section_rows(page, slots, n)

    def text(string_id):
        return xbmc.getInfoLabel('$LOCALIZE[{}]'.format(string_id))
    names = dict({key: ids[0] for key, ids in SECTIONS.items()}, none=504, move=116)
    # the help line under the list (DialogSelect.xml) describes the focused choice
    descriptions = dict({key: ids[1] for key, ids in SECTIONS.items()}, none=31707, move=31708)
    items = []
    for key, used in rows:
        item = xbmcgui.ListItem(text(names[key]))
        item.setProperty('nc.desc', text(descriptions[key]))
        if used:
            item.setLabel2('{} {}, {}'.format(text(31229), used, text(31263)))
        items.append(item)
    fields = {i: {field: xbmc.getInfoLabel('Skin.String(nc.{}.slot{}.{})'.format(page, i, field))
                  for field in CUSTOM_FIELDS} for i in range(1, SLOTS + 1)}
    if slots[n - 1][0] == 'custom':
        # the custom entry names the folder this slot shows
        items[[key for key, _ in rows].index('custom')].setLabel2(fields[n]['label'])
    current = [key for key, _ in rows].index(slots[n - 1][0])
    chosen = _select('{} {}'.format(text(31231), n), items, current, details=True)
    if chosen < 0:
        return
    value = rows[chosen][0]
    if value == 'move':
        # the skin settings, back on top once the dialog closed
        xbmcgui.Window(xbmcgui.getCurrentWindowId()).setProperty('nc.hp.grab', '{}.{}'.format(page, n))
        return
    if value == 'custom' and slots[n - 1][0] == 'custom':
        # a custom slot again: its settings, the folder among them
        changed = custom_options(fields[n], _options_select, lambda: folder_pick(_folder_files, _select, _ask_name, text),
                                 _ask_name, _ask_number, text)
        if changed:
            _set_slot(page, n, 'custom', '', changed)
        return
    if value == 'custom':
        picked = folder_pick(_folder_files, _select, _ask_name, text)
        if picked:
            # a new folder starts with the folder's own order, all its titles and posters; its
            # settings follow at once, on Sort by, so they are part of setting it up
            new = dict(dict.fromkeys(CUSTOM_FIELDS, ''), **dict(zip(('path', 'label'), picked)))
            _set_slot(page, n, 'custom', '', new)
            changed = custom_options(new, _options_select, lambda: folder_pick(_folder_files, _select, _ask_name, text),
                                     _ask_name, _ask_number, text, at='sort')
            if changed:
                _set_slot(page, n, 'custom', '', changed)
        return
    writes = apply_pick(slots, n, value)
    for slot, (key, opt) in writes.items():
        # a custom slot that swaps places takes its folder along
        source = n if slot != n and key == 'custom' else None
        _set_slot(page, slot, key, opt, fields[source] if source else None)


def custom_option_rows(fields, text):
    """Entries of the settings of a custom row with FIELDS: (key, label, value, help line). Reverse
    order only for a sort that has an order, Keep loaded only for a folder of an add-on."""
    sorts, styles = dict(CUSTOM_SORTS), dict(CUSTOM_STYLES)
    rows = [('folder', text(31703), fields.get('label') or fields.get('path', ''), text(31717)),
            ('label', text(31706), fields.get('label', ''), text(31718)),
            ('sort', text(31711), text(sorts.get(fields.get('sort', ''), 571)), text(31719))]
    if fields.get('sort') in sorts and fields.get('sort') not in ('', 'random'):
        rows.append(('order', text(31712), text(16041 if fields.get('order') == 'descending' else 16039), text(31720)))
    rows += [('limit', text(31713), fields.get('limit') or CUSTOM_LIMIT, text(31721)),
             ('style', text(31714), text(styles.get(fields.get('style', ''), 31715)), text(31722))]
    if fields.get('path', '').startswith('plugin://'):
        # only an add-on's row loads late and again: a library folder is there at once
        keeps = dict(CUSTOM_KEEPS)
        rows.append(('keep', text(31790), text(keeps.get(fields.get('keep', ''), 31795)), text(31791)))
    return rows


def custom_options(fields, select, pick_folder, ask_name, ask_number, text, at=None):
    """The settings of a custom row with FIELDS until Back: SELECT(heading, rows, preselect) the
    index picked or -1, PICK_FOLDER() (path, name) or None, ASK_NAME(default) and
    ASK_NUMBER(default) what was typed. AT: the entry the focus starts on. Returns the changed
    fields or None."""
    fields = dict(dict.fromkeys(CUSTOM_FIELDS, ''), **fields)
    start = dict(fields)
    # a row from before the default gets it stored with its next settings
    fields['limit'] = fields['limit'] or CUSTOM_LIMIT
    keys = [row[0] for row in custom_option_rows(fields, text)]
    chosen = keys.index(at) if at in keys else 0
    while True:
        rows = custom_option_rows(fields, text)
        chosen = select(fields.get('label') or text(31703), rows, min(chosen, len(rows) - 1))
        if chosen < 0:
            return fields if fields != start else None
        key = rows[chosen][0]
        if key == 'folder':
            picked = pick_folder()
            if picked:
                fields['path'], fields['label'] = picked
        elif key == 'label':
            fields['label'] = clean_name(ask_name(fields['label'])) or fields['label']
        elif key == 'sort':
            values = [value for value, _ in CUSTOM_SORTS]
            current = values.index(fields['sort']) if fields['sort'] in values else 0
            picked = select(text(31711), [(value, text(string_id), '', '') for value, string_id in CUSTOM_SORTS], current)
            if picked >= 0:
                fields['sort'] = values[picked]
        elif key == 'order':
            fields['order'] = '' if fields['order'] == 'descending' else 'descending'
        elif key == 'limit':
            typed = (ask_number(fields['limit']) or '').strip()
            fields['limit'] = typed if typed.isdigit() and int(typed) > 0 else CUSTOM_LIMIT
        elif key == 'keep':
            values = [value for value, _ in CUSTOM_KEEPS]
            current = values.index(fields['keep']) if fields['keep'] in values else values.index('')
            picked = select(text(31790), [(value, text(string_id), '', '') for value, string_id in CUSTOM_KEEPS], current)
            if picked >= 0:
                fields['keep'] = values[picked]
        elif key == 'style':
            fields['style'] = '' if fields['style'] == 'wide' else 'wide'


def _options_select(heading, rows, preselect):
    """The settings dialog of a custom row: label and value of each entry, the help line under the
    list (DialogSelect.xml nc.desc). Like the filter dialogs (nc.select.ok): OK instead of Cancel,
    since Back keeps the changes, Left goes back up, Right opens the entry."""
    import xbmcgui
    items = []
    for _, label, value, desc in rows:
        item = xbmcgui.ListItem(label, value)
        item.setProperty('nc.desc', desc)
        items.append(item)
    home = _home()
    home.setProperty('nc.select.ok', 'options')
    try:
        return xbmcgui.Dialog().select(heading, items, preselect=preselect, useDetails=True)
    finally:
        home.clearProperty('nc.select.ok')


def _ask_number(default):
    import xbmc
    import xbmcgui
    return xbmcgui.Dialog().numeric(0, xbmc.getInfoLabel('$LOCALIZE[31713]'), default or '')


def _builtin_arg(value):
    """VALUE as one quoted parameter of a builtin: commas and quotes stay in it."""
    return '"{}"'.format(value.replace('\\', '\\\\').replace('"', '\\"'))


def custom_limits(slot):
    """(page, n) of the custom rows without a limit, SLOT(page, n, field) their stored strings:
    rows made before CUSTOM_LIMIT, which show every title of their folder."""
    return [(page, n) for page, sections in CATALOGUE.items() if any(key == 'custom' for key, _ in sections)
            for n in range(1, SLOTS + 1)
            if slot(page, n, '') == 'custom' and slot(page, n, '.path') and not slot(page, n, '.limit')]


def custom_limit_defaults():
    """Give the custom rows without a limit CUSTOM_LIMIT (startup)."""
    import xbmc
    for page, n in custom_limits(lambda page, n, field: xbmc.getInfoLabel(
            'Skin.String(nc.{}.slot{}{})'.format(page, n, field))):
        xbmc.executebuiltin('Skin.SetString(nc.{}.slot{}.limit,{})'.format(page, n, CUSTOM_LIMIT))


def slot_option(page, n):
    """Right on slot n of a page in the skin settings: choose the option of its section from a
    list (a section without options has none to choose)."""
    import xbmc
    raw = [(xbmc.getInfoLabel('Skin.String(nc.{}.slot{})'.format(page, i)),
            xbmc.getInfoLabel('Skin.String(nc.{}.slot{}.opt)'.format(page, i))) for i in range(1, SLOTS + 1)]
    key, opt = slot_values(page, raw)[int(n) - 1]
    opts = dict(CATALOGUE[page]).get(key, ())
    if len(opts) < 2:
        return
    items = [(value, xbmc.getLocalizedString(label)) for value, label in opts]
    # the first option is stored as empty, and anything unknown counts as it
    pick = _choose(xbmc.getLocalizedString(SECTIONS[key][0]), items, opt)
    if pick is None:
        return
    name = 'nc.{}.slot{}.opt'.format(page, n)
    xbmc.executebuiltin('Skin.Reset({})'.format(name) if pick == opts[0][0] else 'Skin.SetString({},{})'.format(name, pick))


def _set_slot(page, n, key, opt, fields=None):
    import xbmc
    xbmc.executebuiltin('Skin.SetString(nc.{}.slot{},{})'.format(page, n, key))
    xbmc.executebuiltin('Skin.SetString(nc.{}.slot{}.opt,{})'.format(page, n, opt))
    for field, value in (fields or {}).items():
        name = 'nc.{}.slot{}.{}'.format(page, n, field)
        # Skin.SetString without a value would open the keyboard
        xbmc.executebuiltin('Skin.SetString({},{})'.format(name, _builtin_arg(value)) if value else 'Skin.Reset({})'.format(name))


# --- custom rows: the folder picker -----------------------------------------------------------
# where the picker starts (string id, path): video add-ons, Kodi's library nodes, playlists
FOLDER_ROOTS = ((1037, 'addons://sources/video/'), (14022, 'library://video/'), (136, 'special://videoplaylists/'))


def folder_entries(files):
    """(label, path) of what a custom row can show among the FILES of a directory (JSON-RPC
    Files.GetDirectory): its folders and playlists, without Kodi's Get more... entry."""
    out = []
    for item in files:
        path = item.get('file', '')
        # the settings' swap copies the path inside a quoted builtin parameter after Kodi expanded
        # it: a quote or a trailing backslash would cut it (CUtil::SplitParams)
        if path.startswith('addons://more/') or '"' in path or path.endswith('\\'):
            continue
        if item.get('filetype') == 'directory' or path.lower().endswith(('.xsp', '.m3u')):
            out.append((item.get('label') or path, path))
    return out


CANCELLED = -2  # what SELECT returns for the dialog's Cancel button


def folder_pick(files, select, ask_name, text):
    """Walk from FOLDER_ROOTS down the folders: the first entry of a folder uses it, Back goes up
    a level and at the top ends without a pick, Cancel ends at once. Returns (path, row name) or
    None. FILES(path) lists a directory, SELECT(heading, labels) returns the index picked, -1 for
    Back or CANCELLED, ASK_NAME(default) the name of the row, TEXT(id) a string."""
    opened = []  # (label, path) of the folders from the top down
    while True:
        if not opened:
            roots = [(text(string_id), path) for string_id, path in FOLDER_ROOTS]
            chosen = select(text(31703), [label for label, _ in roots])
            if chosen < 0:
                return None
            opened.append(roots[chosen])
            continue
        label, path = opened[-1]
        entries = folder_entries(files(path))
        chosen = select(' / '.join(name for name, _ in opened),
                        ['{}: {}'.format(text(31705), label)] + [name for name, _ in entries])
        if chosen == CANCELLED:
            return None
        if chosen < 0:
            opened.pop()
        elif chosen == 0:
            return path, clean_name(ask_name(label)) or clean_name(label)
        else:
            opened.append(entries[chosen - 1])


def clean_name(name):
    """NAME without quotes and backslashes, which the settings' swap cannot carry."""
    return (name or '').replace('"', '').replace('\\', '').strip()


def _folder_files(path):
    try:
        return _rpc('Files.GetDirectory', directory=path, media='video').get('files') or []
    except RuntimeError:
        return []


def _select(heading, labels, preselect=-1, details=False):
    """A folder dialog: Left one level up, Right one down, Cancel below the list (DialogSelect.xml,
    nc.select.ok = folder). The skin's other picks (section, genre, colours) use it too: there Left
    closes, the level above."""
    import xbmcgui
    home = _home()
    home.setProperty('nc.select.ok', 'folder')
    try:
        chosen = xbmcgui.Dialog().select(heading, labels, preselect=preselect, useDetails=details)
    finally:
        home.clearProperty('nc.select.ok')
    if home.getProperty('nc.select.cancelled'):
        home.clearProperty('nc.select.cancelled')
        return CANCELLED
    return chosen


def _choose(heading, items, current):
    """A named value from a select dialog of ITEMS [(value, label)], CURRENT focused (an unknown
    one counts as the first): the value chosen, None after Back or Cancel or for the same value
    (DESIGN.md Values)."""
    values = [value for value, _ in items]
    at = values.index(current) if current in values else 0
    chosen = _select(heading, [label for _, label in items], at)
    if not 0 <= chosen < len(values) or chosen == at:
        return None
    return values[chosen]


def _ask_name(default):
    import xbmc
    import xbmcgui
    return xbmcgui.Dialog().input(xbmc.getInfoLabel('$LOCALIZE[31706]'), defaultt=default)


# set when Kodi announces its quit (System.OnQuit, heard by the service): Kodi sends no abort to a
# script started by its path, and on quit waits 5 s for each of its threads before it kills it
QUIT = threading.Event()


def _monitor(base=None):
    """An xbmc.Monitor (or subclass BASE) whose waits also end on QUIT."""
    import xbmc

    class Monitor(base or xbmc.Monitor):
        def waitForAbort(self, *timeout):
            return super().waitForAbort(*timeout) or QUIT.is_set()

        def abortRequested(self):
            return super().abortRequested() or QUIT.is_set()

    return Monitor()


def _wait(condition, timeout=5.0):
    import xbmc
    monitor = _monitor()
    end = timeout
    while end > 0:
        if xbmc.getCondVisibility(condition):
            return True
        if monitor.waitForAbort(0.1):
            return False
        end -= 0.1
    return False




def _labels(container, info):
    import xbmc
    count = int(xbmc.getInfoLabel('Container({}).NumItems'.format(container)) or 0)
    return [xbmc.getInfoLabel('Container({}).ListItemAbsolute({}).{}'.format(container, i, info))
            for i in range(count)]


def info_select():
    """On the info page of an episode, select its season tab and the episode itself, then
    give focus back to the play button. nc.info.ready (Home) is set once that is done. An
    episode of an add-on folder has no library id: its library copy's page stands in, or
    without one the page shows the add-on's episode alone (_foreign_episode)."""
    import xbmc
    home = _home()
    home.clearProperty('nc.info.ready')
    if _foreign_episode(home):
        return
    try:
        _info_show()
        _select_episode()
    finally:
        home.setProperty('nc.info.ready', '1')


# the info page of an episode an add-on listed (a custom row of a Jellyfin folder): no library id,
# no TMDb id, not a page of a chain. Its season and episode lists have no show to list.
FOREIGN_EPISODE = ('Window.IsActive(movieinformation) + String.IsEqual(ListItem.DBType,episode) + '
                   'String.IsEmpty(ListItem.DBID) + String.IsEmpty(ListItem.Property(tmdb_id)) + '
                   'String.IsEmpty(Window(Home).Property(TMDbHelper.Instance))')


def _foreign_episode(home):
    """On the page of an add-on's episode: open the page of its library copy instead (same show
    title, season and episode), or mark the page as one of the episode alone (nc.info.own, the
    page then shows the item itself, InfoForeignEpisode in Includes_Info.xml). Kodi keeps the
    lists of the page before, which the page showed as this episode. False on any other page."""
    import xbmc
    if not xbmc.getCondVisibility(FOREIGN_EPISODE):
        return False
    title = xbmc.getInfoLabel('ListItem.Title')
    copy = _library_copy_of_page()
    if not xbmc.getCondVisibility(FOREIGN_EPISODE) or xbmc.getInfoLabel('ListItem.Title') != title:
        return True  # closed or replaced meanwhile
    if not copy:
        home.setProperty('nc.info.own', '1')
        return True
    _log('info: the library copy {} stands in for the add-on episode {!r}'.format(copy, title))
    _claim_info()
    xbmc.executebuiltin('Dialog.Close(movieinformation,true)', True)
    _episode_info(int(copy))
    return True


def _info_show():
    """The show of the episode on the info page, for its season tabs, when Kodi left it out:
    TMDb Helper reopens a library episode of a chain without it, and the tabs listed every show
    (nc.info.show, InfoShowDBID in Variables.xml)."""
    import xbmc
    dbid = xbmc.getInfoLabel('ListItem.DBID')
    if xbmc.getInfoLabel('ListItem.TvShowDBID') or not dbid.isdigit():
        return
    details = _rpc('VideoLibrary.GetEpisodeDetails', episodeid=int(dbid), properties=['tvshowid'])
    _home().setProperty('nc.info.show', str(details['episodedetails']['tvshowid']))


# The lists wait for the show of the page. The page keeps the lists of the page before while its
# own load (Kodi only swaps them once the new ones are there): an item count or a season number
# can come from another show. In the tabs of a show without this season info_select found nothing
# to select, and the page stayed on the first tab and the first card of the new lists.
SEASONS_OF = 'String.IsEqual(Container(5200).ListItemAbsolute(0).TvShowDBID,{})'
# the episode row (5100) lists the episodes of the season (format: its number). Its first path
# lacks the season, before the season tabs (5200) chose one: it then lists the season folder,
# whose Season matches and whose Episode is the count of its episodes. Right after Kodi started the
# lists load slowly enough to catch it there, and the episode stayed unselected.
EPISODES_IN = ('String.IsEqual(Container(5100).ListItemAbsolute(0).TvShowDBID,{}) + '
               'String.IsEqual(Container(5100).ListItemAbsolute(0).DBType,episode) + '
               'String.IsEqual(Container(5100).ListItemAbsolute(0).Season,{})')
PAGE_OF = 'Window.IsActive(movieinformation) + String.IsEqual(ListItem.DBID,{})'
# s the lists of an episode's page may take: its first read of a big library, with all of Kodi's
# job threads on the rows of Home, takes longer than a moment
LISTS_LOAD = 60.0


def _wait_on_page(condition, dbid):
    """_wait for CONDITION as long as the page of episode DBID is open; a page opened after it
    has a thread of its own."""
    import xbmc
    page = PAGE_OF.format(dbid)
    _wait('[{}] | ![{}]'.format(condition, page), timeout=LISTS_LOAD)
    return xbmc.getCondVisibility('[{}] + {}'.format(condition, page))


def _select_episode():
    import xbmc
    season = xbmc.getInfoLabel('ListItem.Season')
    episode = xbmc.getInfoLabel('ListItem.Episode')
    dbid = xbmc.getInfoLabel('ListItem.DBID')
    show = xbmc.getInfoLabel('ListItem.TvShowDBID') or _home().getProperty('nc.info.show')
    if not show or not dbid or not _wait_on_page(SEASONS_OF.format(show), dbid):
        xbmc.log('nightcity: info_select: no season tabs for show {!r}, episode {!r}'.format(show, dbid), xbmc.LOGWARNING)
        return
    index = find_index(_labels(5200, 'Season'), season)
    if index is not None:
        _focus('SetFocus(5200,{},absolute)'.format(index))
    if _wait_on_page(EPISODES_IN.format(show, season), dbid):
        index = find_index(_labels(5100, 'Episode'), episode)
        if index is not None:
            _focus('SetFocus(5100,{},absolute)'.format(index))
    if not _wait('String.IsEqual(Container(5100).ListItem.Season,{}) + '
                 'String.IsEqual(Container(5100).ListItem.Episode,{})'.format(season, episode), timeout=2.0):
        xbmc.log('nightcity: info_select: S{}E{} of show {} not selected, the row is on S{}E{}'.format(
            season, episode, show, xbmc.getInfoLabel('Container(5100).ListItem.Season'),
            xbmc.getInfoLabel('Container(5100).ListItem.Episode')), xbmc.LOGWARNING)
    # on the way back in a chain the focus waits out of sight for the list (info_back)
    if xbmc.getCondVisibility('!String.IsEmpty(Window(Home).Property(nc.info.back))'):
        _focus('SetFocus({})'.format(INFO_STAND_IN))
    else:
        _focus('SetFocus(9001)')


# --- the way back into a page of a TMDb chain ------------------------------------------------
# A chain page that TMDb Helper reopens on the way back is a new page: the focus would start on
# its buttons. A click into the chain keeps where it left (info_leave, Home property nc.ret.<chain
# position>); the reopened page goes back there (info_back): the tab and the item. An episode
# page reopens on the episode whose cast was clicked (ChainOriginDBID in Variables.xml).

RETURN_FIELDS = ('list', 'index', 'tab', 'tmdb_id', 'dbid')
INFO_STAND_IN = '9098'  # DialogVideoInfo.xml: the focus out of sight
# the TMDb lists of a page have stopped loading: a tab may change what one of them shows (two
# plugin lists at once crash Kodi; TmdbBusy in Includes_Tmdb.xml)
INFO_LISTS_REST = {'5500': '!Container(5500).IsUpdating',
                   '5510': '!Container(5510).IsUpdating'}


def return_key(position):
    """Home property of the way back into the chain page at POSITION; the page a chain starts
    from has none yet, it becomes the first."""
    return 'nc.ret.' + (position or '1')


def return_point(list_id, item, tab, tmdb_id, dbid):
    """The way back as text: the list, its item (CurrentItem counts from 1), the tab, the page
    (TMDb id or library id). None without an item."""
    if not list_id or not item.isdigit() or int(item) < 1:
        return None
    return '|'.join([list_id, str(int(item) - 1), tab, tmdb_id, dbid])


def parse_return(text):
    parts = text.split('|') if text else []
    if len(parts) != len(RETURN_FIELDS) or not parts[1].isdigit():
        return None
    point = dict(zip(RETURN_FIELDS, parts))
    point['index'] = int(point['index'])
    return point


def return_matches(point, tmdb_id, dbid):
    """The way back belongs to the page: same TMDb id, or same library id."""
    return bool((point['tmdb_id'] and point['tmdb_id'] == tmdb_id) or (point['dbid'] and point['dbid'] == dbid))


def _forget_ways_back(home, page):
    """Drop the ways back past chain position PAGE: they are from a chain that ended without
    coming back to them, and the next chain through such a page would take the focus there."""
    later = page + 1
    while home.getProperty(return_key(str(later))):
        home.clearProperty(return_key(str(later)))
        later += 1


FORMATTING = re.compile(r'\[/?(?:COLOR[^\]]*|I|B|UPPERCASE|LOWERCASE|CAPITALIZE)\]')


def chain_title(title, label):
    """The name of a chain page for the way back of the page after it (ChainBackLabel): its
    title, without the colour and italics of an unreleased TMDb title."""
    return FORMATTING.sub('', title or label).strip()


def info_leave(list_id, item, tab, position, tmdb_id, dbid):
    import xbmc
    home = _home()
    page = return_key(position)[len('nc.ret.'):]
    # the page after this one names it on its way back (info_back, nc.chain.before)
    home.setProperty('nc.chain.title.' + page, chain_title(xbmc.getInfoLabel('ListItem.Title'),
                                                           xbmc.getInfoLabel('ListItem.Label')))
    if page.isdigit():
        _forget_ways_back(home, int(page))
    point = return_point(list_id, item, tab, tmdb_id, dbid)
    if point:
        home.setProperty(return_key(position), point)
        # the page parks its focus at once when it opens again (DialogVideoInfo.xml onload)
        home.setProperty('nc.ret.top', page)


def info_forget():
    """A chain starts from the OSD cast row (Custom_1141_OSDCast.xml): no info page is left
    before its first one, every way back is from a chain before."""
    home = _home()
    _forget_ways_back(home, 0)
    home.clearProperty('nc.ret.top')


def _imdb_numbers(item):
    """The IMDb numbers a library item carries; a show's imdbnumber is often its TVDb id."""
    found = {item.get('imdbnumber') or '', (item.get('uniqueid') or {}).get('imdb') or ''}
    return {n for n in found if n.startswith('tt')}


def library_copy(candidates, key, imdb):
    """The library id (KEY) of the one item of CANDIDATES (same title and year) that is the
    title with the IMDb number IMDB; without a number to tell, the only one. None else."""
    if imdb:
        for item in candidates:
            if imdb in _imdb_numbers(item):
                return str(item[key])
        candidates = [item for item in candidates if not _imdb_numbers(item)]
    return str(candidates[0][key]) if len(candidates) == 1 else None


def _title_rules(title, year):
    rules = [{'field': 'title', 'operator': 'is', 'value': title}]
    if year:
        rules.append({'field': 'year', 'operator': 'is', 'value': year})
    return {'and': rules}


def _library_copy_of_page():
    import xbmc
    kind = xbmc.getInfoLabel('ListItem.DBType')
    title, year = xbmc.getInfoLabel('ListItem.Title'), xbmc.getInfoLabel('ListItem.Year')
    imdb = xbmc.getInfoLabel('ListItem.IMDBNumber')
    if kind == 'movie' and title:
        found = _rpc('VideoLibrary.GetMovies', filter=_title_rules(title, year),
                     properties=['imdbnumber', 'uniqueid']).get('movies') or []
        return library_copy(found, 'movieid', imdb)
    if kind == 'tvshow' and title:
        found = _rpc('VideoLibrary.GetTVShows', filter=_title_rules(title, year),
                     properties=['imdbnumber', 'uniqueid']).get('tvshows') or []
        return library_copy(found, 'tvshowid', imdb)
    show, season, episode = (xbmc.getInfoLabel('ListItem.' + label) for label in ('TVShowTitle', 'Season', 'Episode'))
    if kind == 'episode' and show and season.isdigit() and episode.isdigit():
        shows = _rpc('VideoLibrary.GetTVShows', filter=_title_rules(show, ''),
                     properties=['imdbnumber', 'uniqueid']).get('tvshows') or []
        tvshowid = library_copy(shows, 'tvshowid', '')
        if not tvshowid:
            return None
        found = _rpc('VideoLibrary.GetEpisodes', tvshowid=int(tvshowid), season=int(season),
                     filter={'field': 'episode', 'operator': 'is', 'value': episode}).get('episodes') or []
        return library_copy(found, 'episodeid', '')
    return None


def info_origin():
    """An info page of a plugin item (a movie of a Jellyfin playlist) has neither a library id
    nor a TMDb id: a chain started from it had no page before its first (TMDb Helper's origin),
    and Back from the first page ended the chain. Its library copy, by title and year, stands in
    (nc.chain.origin.dbid, DialogVideoInfo.xml onload)."""
    import xbmc
    title = xbmc.getInfoLabel('ListItem.Title')
    dbid = _library_copy_of_page()
    if dbid and xbmc.getCondVisibility('Window.IsActive(movieinformation) + String.IsEmpty(ListItem.DBID)') \
            and xbmc.getInfoLabel('ListItem.Title') == title:
        _home().setProperty('nc.chain.origin.dbid', dbid)


# the player's chapter panel (VideoOSDBookmarks.xml) or cast row (Custom_1141_OSDCast.xml) has the
# keys, no info page over them
OSD_ROWS = '!Window.IsActive(movieinformation) + [Window.IsActive(videobookmarks) | Window.IsActive(1141)]'


def back_to_start():
    """Back held on an info page (BACK_KEYMAP): back to where the browsing started, however deep
    the TMDb chain is. A chain from a library title's page has that page first (TMDb Helper's
    origin). The manager only steps back one page at a time, so the chain ends and the skin opens
    that page again itself, as before the chain (reopen_first_page), its focus on the item the
    chain went on from (nc.ret.1, info_back). A first page of a TMDb title it cannot open by
    itself: the chain just ends, back where it started. A chain from the OSD cast row (nc.osd.ret)
    has no page before its first: it ends, and the player's controls come back on their first button. In the player's chapter
    panel and cast row (OSD_ROWS) it goes there too: they close, the controls take the focus on
    their first button. Outside a chain, and on the page it started from, it is a Back."""
    import xbmc
    home = _home()
    position = xbmc.getInfoLabel('Window(Home).Property(TMDbHelper.Position)')
    if xbmc.getCondVisibility(OSD_ROWS):
        # closed at once: the SetFocus goes to the topmost dialog, the OSD only once they are gone;
        # the cast row does not reopen the chapter panel it came from (Custom_1141_OSDCast.xml)
        home.clearProperty('nc.osd.chapters')
        xbmc.executebuiltin('Dialog.Close(1141,true)')
        xbmc.executebuiltin('Dialog.Close(videobookmarks,true)')
        xbmc.executebuiltin('SetFocus(602)')
    elif not chain_running(home):
        xbmc.executebuiltin('Action(Back)')
    elif home.getProperty('nc.osd.ret'):
        info_forget()
        # the quick way back: the player's controls on their own first button (play or resume,
        # VideoFullScreen.xml), not on the cast row's person a plain Back walks back to
        home.clearProperty('nc.osd.ret')
        home.clearProperty('nc.osd.ret.tab')
        home.setProperty('nc.chain.return', 'controls')
        home.setProperty('TMDbHelper.Command', 'exit')
    elif not position.isdigit() or int(position) < 2:
        xbmc.executebuiltin('Action(Back)')
    else:
        import time
        if info_claimed(home.getProperty('nc.info.opening'), time.time()):
            return  # a page is on its way already: a second one would crash Kodi
        first = chain_first_page(home.getProperty('TMDbHelper.Path.1'))
        if not first:
            info_forget()
            home.setProperty('TMDbHelper.Command', 'exit')
            return
        reopen_first_page(home, *first)


# the info pages of library items TMDb Helper's manager opens through script.skinvariables, by
# their route names (SV_ROUTES); the skin opens these again itself (library_info)
CHAIN_FIRST_TYPES = ('movie', 'tvshow', 'episode')


def chain_first_page(path):
    """(mediatype, dbid) of the chain's first page from its path (TMDbHelper.Path.1) when it is a
    library title the skin opens by itself, else None."""
    base, _, query = (path or '').partition('?')
    params = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
    kind = re.fullmatch(r'get_dbitem_(\w+)_details', params.get('info', ''))
    if base != 'plugin://script.skinvariables/' or not kind or kind.group(1) not in CHAIN_FIRST_TYPES \
            or not params.get('dbid', '').isdigit():
        return None
    return kind.group(1), params['dbid']


def reopen_first_page(home, mediatype, dbid):
    """End the chain and open its first page again as a plain info page, as it was before the
    chain began. Meanwhile Home shows only the page's backdrop (nc.returning, Home.xml), not
    itself; the page clears it on load. The pages after the first close with their ways back,
    the first keeps its own (nc.ret.1): nc.chain.reopen tells the page to take it. The info
    claim holds from the start, so a second Back held opens no second page; cover and reopen
    mark go again once the page closed, or when it never showed."""
    _claim_info()
    _forget_ways_back(home, 1)
    home.clearProperty('nc.ret.top')
    details = _library_details(mediatype, dbid)
    if not details:
        info_forget()
        home.setProperty('TMDbHelper.Command', 'exit')
        return
    art = details.get('art') or {}
    home.setProperty('nc.returning.fanart', art.get('tvshow.fanart') or art.get('fanart') or '')
    home.setProperty('nc.returning', '1')
    if not _chain_exit(home):
        home.clearProperty('nc.returning')
        return
    home.setProperty('nc.chain.reopen', '1')
    try:
        library_info(mediatype, details)
    finally:
        home.clearProperty('nc.returning')
        home.clearProperty('nc.chain.reopen')


def _library_details(mediatype, dbid):
    method = {'movie': 'VideoLibrary.GetMovieDetails', 'tvshow': 'VideoLibrary.GetTVShowDetails',
              'episode': 'VideoLibrary.GetEpisodeDetails'}[mediatype]
    key = mediatype + 'id'
    try:
        return _rpc(method, **{key: int(dbid), 'properties': ['file', 'title', 'art']})[mediatype + 'details']
    except (KeyError, TypeError, RuntimeError):
        return None


def library_info(mediatype, details):
    """Open the info page of a library movie, show or episode (DETAILS: its file, title and id); a
    show's file is its folder."""
    import xbmcgui
    _claim_info()
    item = xbmcgui.ListItem(details['title'], path=details['file'])
    if mediatype == 'tvshow':
        item.setIsFolder(True)
    tag = item.getVideoInfoTag()
    tag.setDbId(details[mediatype + 'id'])
    tag.setMediaType(mediatype)
    xbmcgui.Dialog().info(item)


def info_back():
    """On a page reopened in a chain: back to the tab and item it was left from. The list may
    still load: nc_info_enter (Timers.xml) enters it once it is in, then the item. Meanwhile the
    focus waits out of sight (stand-in 9098), not on the buttons; nc.info.back tells
    info_select. Without the list it ends on the buttons."""
    import xbmc
    home = _home()
    position = return_key(xbmc.getInfoLabel('Window(Home).Property(TMDbHelper.Position)'))[len('nc.ret.'):]
    key = return_key(position)
    point = parse_return(home.getProperty(key))
    # the page before parks at once next, if it has a way back
    before = str(int(position) - 1) if position.isdigit() else ''
    home.setProperty('nc.chain.before', home.getProperty('nc.chain.title.' + before) if before else '')
    if before and home.getProperty(return_key(before)):
        home.setProperty('nc.ret.top', before)
    else:
        home.clearProperty('nc.ret.top')
    if not point or not return_matches(point, xbmc.getInfoLabel('ListItem.Property(tmdb_id)'),
                                       xbmc.getInfoLabel('ListItem.DBID')):
        # parked by the onload for a way back that belongs to another page
        if xbmc.getCondVisibility('Control.HasFocus({})'.format(INFO_STAND_IN)):
            _focus('SetFocus(9000)')
        return
    home.clearProperty(key)
    home.setProperty('nc.info.back', '1')
    # the way back says where the list goes: without this nc_first_5500 (Timers.xml) sent it to the
    # start when the person left was also the first one of the cast shown before
    home.clearProperty('nc.first.id')
    try:
        _focus('SetFocus({})'.format(INFO_STAND_IN))
        _info_back(home, point)
    finally:
        home.clearProperty('nc.info.back')
        if xbmc.getCondVisibility('Control.HasFocus({})'.format(INFO_STAND_IN)):
            _focus('SetFocus(9000)')


def _info_back(home, point):
    import xbmc
    if xbmc.getCondVisibility('String.IsEqual(ListItem.DBType,episode)'):
        # info_select picks the episode first
        if not _wait('!String.IsEmpty(Window(Home).Property(nc.info.ready))', 10.0):
            return
    if point['tab']:
        if not _wait(INFO_LISTS_REST.get(point['list'], 'true'), 30.0):
            return
        home.setProperty('nc.info.tab', point['tab'])
    if not xbmc.getCondVisibility('Window.IsActive(movieinformation)'):
        return
    home.setProperty('nc.info.enter.from', INFO_STAND_IN)
    home.setProperty('nc.info.enter', point['list'])
    if _wait('Control.HasFocus({})'.format(point['list']), 20.0):
        _focus('SetFocus({},{},absolute)'.format(point['list'], point['index']))


def osd_back(item, tab):
    """The OSD cast row reopened after a chain: the person it was left from (ITEM counts from 1).
    Only while the focus is still on the row: an Up while it reloaded went on to the tabs.

    The focus moves in the skin (nc_osd_back, Timers.xml), which looks at it in the same go: a
    SetFocus from here runs a moment after the look, and an Up in between went to the tabs and
    was pulled back to the row."""
    import xbmc
    if not item.isdigit() or int(item) < 1:
        return
    index = int(item) - 1
    if _wait('Window.IsActive(1141) + !Container(6501).IsUpdating + Integer.IsGreater(Container(6501).NumItems,{})'
             ' + String.IsEqual(Container(6501).ListItem(0).Property(param.info),{})'.format(index, tab or 'cast'), 20.0):
        if xbmc.getCondVisibility('Window.IsActive(1141) + Control.HasFocus(6501)'):
            _home().clearProperty('nc.first.id')  # as in info_back
            _home().setProperty('nc.osd.back', str(index))


# A row of Home that waits for its loader shows a loading card in its place while that loads
# (RowLoadingCard in Includes_Home.xml): a move onto the row lands there, not on the next row.
# Once the row's cards are in, the focus goes on to them; a move off the card ends the wait (a
# row that came out empty says so on its card until then, and hides). A modal dialog over Home
# answers the conditions for itself (its own focus): the wait goes on until it is gone.
ROW_READY = 'Control.IsVisible({row}) + Integer.IsGreater(Container({row}).NumItems,0)'
NO_DIALOG = '!System.HasActiveModalDialog'
ROW_WAIT = 3600.0  # s: an add-on row can take long; the wait ends with the card's focus anyway


def row_wait(card, row):
    import xbmc
    focused = 'Control.HasFocus({})'.format(card)
    ready = ROW_READY.format(row=row)
    while _wait('{} + [!{} | [{}]]'.format(NO_DIALOG, focused, ready), timeout=ROW_WAIT):
        if xbmc.getCondVisibility('{} + !{}'.format(NO_DIALOG, focused)):
            return
        if xbmc.getCondVisibility('Window.IsActive(home) + {} + {} + {}'.format(NO_DIALOG, focused, ready)):
            xbmc.executebuiltin('SetFocus({})'.format(row))
            return


def _focus(command):
    """Run a SetFocus only while the info page is still open: the waits above take up to
    seconds, and the same ids on the window below would take the focus off-screen."""
    import xbmc
    if xbmc.getCondVisibility('Window.IsActive(movieinformation)'):
        xbmc.executebuiltin(command)


LOAD_TIMEOUT = 600.0  # s an info page waits for the video it started


def video_start(fullscreen, info_open, seconds):
    """'up' once the video is in front, 'wait' while the info page is open (Kodi can take a
    minute before the player even has media: a busy box, a slow server, a 2160p file over
    HTTPS and the jump to the resume point), 'failed' once the user closed the info page or
    after LOAD_TIMEOUT."""
    if fullscreen:
        return 'up'
    if not info_open or seconds >= LOAD_TIMEOUT:
        return 'failed'
    return 'wait'


def _wait_for_video():
    """Wait for the video started from an info page (video_start); True once it is up."""
    import xbmc
    monitor, seconds, step = _monitor(), 0.0, 0.1
    while True:
        state = video_start(xbmc.getCondVisibility('Window.IsActive(fullscreenvideo)'),
                            xbmc.getCondVisibility('Window.IsActive(movieinformation)'), seconds)
        if state != 'wait':
            return state == 'up'
        if monitor.waitForAbort(step):
            return False
        seconds += step


def play(mediatype, dbid, mode='resume', back=''):
    """Play a library item from its info page. PlayMedia(path,resume) cannot resume a plugin
    path, Player.Open with the database id uses the library's resume point. The info page stays
    until the video is up (closing it first shows Home while the box starts playback) and closes
    then, as Kodi would draw it over the video. For an episode it comes back after playback,
    unless BACK is 'home': started from the buttons of a still spotlight, Home stays."""
    import xbmc
    params = player_open_params(mediatype, dbid, mode)
    if params is None:
        return
    home = _home()
    if chain_running(home):
        # the manager would take the closing info dialog for Back and reopen the page below
        _chain_exit(home)
    _rpc('Player.Open', **params)
    started = _wait_for_video()
    if started:
        xbmc.executebuiltin('Dialog.Close(movieinformation,true)')
    if mediatype == 'episode':
        _queue_following(int(dbid))
    if not started:
        _log('play: {} {} did not start, or the info page was closed'.format(mediatype, dbid))
        return
    if mediatype == 'episode' and back != 'home':
        _return_to_episode(int(dbid))


# The remote's Play key (DESIGN.md: OK shows, Play starts). Kodi starts the focused title only
# in some lists, and not as the info page's Play button does: a row with two contents is a
# CMultiProvider, which has no OnPlay, so on most rows of Home it did nothing; the buttons of an
# info page have no item; a show or a season it played from its first episode; with a resume
# point it asked; and an info page stayed over the video, as Kodi's busy dialog was the topmost
# dialog when the player switched to full screen (CGUIWindowManager::SwitchToFullScreen closes the
# info page only when it is topmost). PLAY_KEY_WINDOWS take the keys (BACK_KEYMAP, play_key).
PLAY_KEY_WINDOWS = ('home', 'movieinformation', 'window1110')
PLAY_KEYS = {'keyboard': (('p', 'play'), ('play_pause', 'playpause')),
             'remote': (('play', 'playpause'),)}
KODI_PLAY_ACTIONS = {'play': 'Play', 'playpause': 'PlayPause'}


def play_key_choice(dbtype, dbid, path, is_folder):
    """What the Play key starts for the focused item: ('play', mediatype, dbid) for a library
    movie or episode, ('next', kind, dbid) for a library show or season (its next episode),
    ('file', path) for any other file, None for anything else (Kodi's own action then)."""
    if dbid and str(dbid).isdigit() and int(dbid) > 0:
        if dbtype in ('movie', 'episode'):
            return 'play', dbtype, int(dbid)
        if dbtype in ('tvshow', 'season'):
            return 'next', dbtype, int(dbid)
    if path and not is_folder:
        return 'file', path
    return None


def _focused_item():
    """(dbtype, dbid, path, is_folder) of what has the focus: the item of a focused list, or on
    an info page's buttons what its Play button plays (the episode the episode row is on, a TMDb
    title's library copy)."""
    import xbmc

    def label(name):
        return xbmc.getInfoLabel(name)

    focus = label('System.CurrentControlId')
    if focus.isdigit() and xbmc.getCondVisibility('Integer.IsGreater(Container({}).NumItems,0)'.format(focus)):
        prefix = 'Container({}).ListItem.'.format(focus)
    elif xbmc.getCondVisibility('Window.IsActive(movieinformation)'):
        dbtype = label('ListItem.DBType')
        if dbtype == 'episode' and xbmc.getCondVisibility('!String.IsEmpty(Window(Home).Property(nc.info.ready))'):
            return dbtype, label('Container(5100).ListItem.DBID'), label('Container(5100).ListItem.FileNameAndPath'), False
        if not label('ListItem.DBID') and label('ListItem.Property(tmdb_type)'):
            return dbtype, label('Container(5901).ListItem.DBID'), '', True
        prefix = 'ListItem.'
    else:
        return None
    return (label(prefix + 'DBType'), label(prefix + 'DBID'), label(prefix + 'FileNameAndPath'),
            xbmc.getCondVisibility(prefix + 'IsFolder'))


def _next_of(kind, dbid):
    """The episode the Play key starts on a show or a season: its next one (pick_next_episode)."""
    properties = ['season', 'episode', 'playcount', 'resume']
    if kind == 'season':
        season = _rpc('VideoLibrary.GetSeasonDetails', seasonid=dbid, properties=['tvshowid', 'season'])['seasondetails']
        episodes = _rpc('VideoLibrary.GetEpisodes', tvshowid=season['tvshowid'], season=season['season'],
                        properties=properties).get('episodes', [])
    else:
        episodes = _rpc('VideoLibrary.GetEpisodes', tvshowid=dbid, properties=properties).get('episodes', [])
    found = pick_next_episode(episodes)
    return found['episodeid'] if found else None


def play_key(key='playpause'):
    """The Play key on a card or an info page: start the focused title as the info page's Play
    button does (resume without asking, the following episodes behind an episode), in full
    screen; a show or a season its next episode. An info page closes once the video is up, and
    an episode started from it brings it back after the stop, as from its Play button. While
    something plays, and where the focus is on no title, the key keeps Kodi's own action."""
    import xbmc
    kodi = 'Action({})'.format(KODI_PLAY_ACTIONS.get(key, 'PlayPause'))
    if xbmc.getCondVisibility('Player.HasMedia'):
        xbmc.executebuiltin(kodi)
        return
    from_info = xbmc.getCondVisibility('Window.IsActive(movieinformation)')
    focused = _focused_item()
    choice = play_key_choice(*focused) if focused else None
    _log('play key: {} on {} -> {}'.format(key, focused, choice))
    if choice is None:
        xbmc.executebuiltin(kodi)
        return
    if choice[0] == 'file':
        xbmc.executebuiltin('PlayMedia({})'.format(_quoted(choice[1])))
        if from_info and _wait_for_video():
            xbmc.executebuiltin('Dialog.Close(movieinformation,true)')
        return
    mediatype, dbid = choice[1], choice[2]
    if choice[0] == 'next':
        mediatype, dbid = 'episode', _next_of(choice[1], dbid)
        if dbid is None:
            return
    play(mediatype, dbid, 'resume', '' if from_info else 'home')


def _quoted(path):
    """PATH as one argument of a built-in: in quotes, its quotes and backslashes escaped."""
    return '"{}"'.format(path.replace('\\', '\\\\').replace('"', '\\"'))


def _queue_following(episodeid):
    """Put the show's following episodes behind the one Player.Open started: Kodi put that one
    alone into the video playlist and plays the next item when a file ends, if its "Play next
    video automatically" holds for episodes. Resume stays with the first one. Kodi empties the
    playlist when that one starts, after Player.Open returned: added before, they are gone."""
    import xbmc
    monitor, seconds = _monitor(), 0.0
    while not (xbmc.getCondVisibility('Player.HasVideo')
               and xbmc.getInfoLabel('VideoPlayer.DBID') == str(episodeid)):
        if seconds >= LOAD_TIMEOUT or monitor.waitForAbort(0.2):
            return
        seconds += 0.2
    try:
        setting = _rpc('Settings.GetSettingValue', setting='videoplayer.autoplaynextitem')['value']
        if not autoplay_episodes(setting):
            return
        details = _rpc('VideoLibrary.GetEpisodeDetails', episodeid=episodeid, properties=['tvshowid'])
        episodes = _rpc('VideoLibrary.GetEpisodes', tvshowid=details['episodedetails']['tvshowid'],
                        properties=['season', 'episode']).get('episodes', [])
        ids = following_episodes(episodeid, episodes)
        if ids:
            _rpc('Playlist.Add', playlistid=1, item=[{'episodeid': i} for i in ids])
        _log('play: queued {} episodes after {}'.format(len(ids), episodeid))
    except Exception as error:  # the episode plays anyway
        _log('play: queueing after {} failed: {}'.format(episodeid, error))


STOP_GRACE = 0.1  # s without media after a stop before the playback counts as over
END_GRACE = 15.0  # s after a file ended for the next one to start (NAS, plugin, refresh rate)
OTHER_GRACE = 10.0  # s of non-episode video after an episode before following gives up


def playback_over(idle, stopped):
    """Whether `idle` seconds without media end the playback: soon after a stop, only after
    END_GRACE when a file ended and the next may still be starting."""
    return idle >= (STOP_GRACE if stopped else END_GRACE)


class EpisodeFollower:
    """Follows a playback started from an episode's info page, one tick per poll. tick returns
    'follow', 'done' (playback over, `last` is the episode that played last) or 'abort' (other
    video took over). Intros or a plugin's placeholder before the episode do not end it, and
    while media is loaded (a stopped placeholder, the next file loading) it keeps following."""

    def __init__(self, dbid):
        self.last = int(dbid)
        self.idle = 0.0
        self.other = 0.0
        self.seen_episode = False

    def tick(self, has_media, has_video, is_episode, playing_dbid, stopped, seconds):
        if has_media:
            self.idle = 0.0
        else:
            self.idle += seconds
            return 'done' if playback_over(self.idle, stopped) else 'follow'
        if has_video and is_episode:
            self.other = 0.0
            self.seen_episode = True
            if str(playing_dbid).isdigit():
                self.last = int(playing_dbid)
        elif has_video and self.seen_episode:
            self.other += seconds
            if self.other >= OTHER_GRACE:
                return 'abort'
        return 'follow'


def _log(message):
    import xbmc
    xbmc.log('nightcity: ' + message, xbmc.LOGINFO)


def _return_to_episode(dbid):
    """Follow the playback started from an episode's info page (EpisodeFollower) and, once it
    is over, open the info page again on the episode that played last. Waits for dialogs that
    come up after the stop (delete, up next) to close; gives up when other video took over or
    something else than Home or the library is in front. While it follows, Home shows only the
    backdrop once no video plays (nc.returning; set before the stop, as the stop callback comes
    after Kodi left the player; the info page clears it on load). Every decision goes to kodi.log."""
    import xbmc
    home = _home()

    # the flag lives outside the class: Kodi 22's bindings (SWIG 4.5) make the attributes of an
    # xbmc.Player subclass read-only, and setting one raised in every callback
    state = {'stopped': False}

    class Player(xbmc.Player):
        @property
        def stopped(self):
            return state['stopped']

        def onPlayBackStopped(self):
            state['stopped'] = True

        def onAVStarted(self):
            state['stopped'] = False

    import time
    # only the newest follower acts: an older one (another episode started meanwhile) stops
    token = '{}:{}'.format(dbid, time.time())
    home.setProperty('nc.follow', token)
    monitor, player = _monitor(), Player()
    try:
        if _follow(dbid, monitor, player, home, token=token) is False:
            home.clearProperty('nc.returning')
    except Exception:
        home.clearProperty('nc.returning')
        raise


# the windows below the info page an episode plays from, in front again after the stop: Home,
# the video window and the library window of All shows (LIB_WINDOW, a custom window)
RETURN_WINDOWS = 'Window.IsActive(home) | Window.IsActive(videos) | Window.IsActive(1110)'


def _follow(dbid, monitor, player, home, token=None):
    """The body of _return_to_episode; True once the info page is being opened, None when a
    newer playback took over (its follower owns nc.returning then), False otherwise."""
    import xbmc
    if not _wait('Player.HasMedia', timeout=30):
        _log('return: playback of episode {} did not start'.format(dbid))
        return False
    home.setProperty('nc.returning', '1')
    # polls fast once stopped: Jellyfin add-ons keep every script waiting for seconds a moment
    # after the stop, the info page has to be on its way before that
    follower, result, step = EpisodeFollower(dbid), 'follow', 0.5
    while result == 'follow':
        if monitor.waitForAbort(step):
            return False
        if token and home.getProperty('nc.follow') != token:
            _log('return: a newer playback follows, episode {} steps aside'.format(dbid))
            return None
        has_media = xbmc.getCondVisibility('Player.HasMedia')
        result = follower.tick(has_media, xbmc.getCondVisibility('Player.HasVideo'),
                               xbmc.getCondVisibility('VideoPlayer.Content(episodes)'),
                               xbmc.getInfoLabel('VideoPlayer.DBID'), player.stopped, step)
        step = 0.1 if player.stopped or not has_media else 0.5
        fanart = xbmc.getInfoLabel('Player.Art(tvshow.fanart)') or xbmc.getInfoLabel('Player.Art(fanart)')
        if fanart:
            home.setProperty('nc.returning.fanart', fanart)
    _log('return: playback {} (stopped {}), last episode {}'.format(result, player.stopped, follower.last))
    if result != 'done':
        return False
    # a dialog after the stop (delete, up next, a plugin's question): wait until it closed; an
    # info page is one the user opened meanwhile, keep it
    if not _wait('[!System.HasActiveModalDialog | Window.IsActive(movieinformation)] + !Window.IsActive(fullscreenvideo)',
                 timeout=30):
        _log('return: a dialog or the player stayed in front, not opening the info page')
        return False
    if xbmc.getCondVisibility('Window.IsActive(movieinformation)'):
        _log('return: an info page is open already')
        return False
    if token and home.getProperty('nc.follow') != token:
        _log('return: a newer playback follows, episode {} steps aside'.format(dbid))
        return None
    import time
    if info_claimed(home.getProperty('nc.info.opening'), time.time()):
        _log('return: another script is opening an info page')
        return False
    if chain_running(home):
        _log('return: TMDb Helper runs a chain of info pages')
        return False
    if xbmc.getCondVisibility('Player.HasMedia'):
        _log('return: something plays again, not opening the info page')
        return False
    if not xbmc.getCondVisibility(RETURN_WINDOWS):
        _log('return: window {} is in front, not opening the info page'.format(xbmc.getInfoLabel('System.CurrentWindow')))
        return False
    _log('return: opening the info page of episode {}'.format(follower.last))
    _claim_info()
    _episode_info(follower.last)
    return True


def _episode_info(episodeid):
    import xbmcgui
    episode = _rpc('VideoLibrary.GetEpisodeDetails', episodeid=episodeid,
                   properties=['file', 'title'])['episodedetails']
    item = xbmcgui.ListItem(episode['title'], path=episode['file'])
    tag = item.getVideoInfoTag()
    tag.setDbId(episode['episodeid'])
    tag.setMediaType('episode')
    xbmcgui.Dialog().info(item)


def info(mediatype, dbid):
    """Replace the open info page with the one of a library movie. Action(Info) on the info page
    closes it instead of opening the focused item. In a running chain the movie goes onto the
    manager's stack."""
    import xbmc
    import xbmcgui
    if mediatype != 'movie' or not dbid:
        return
    home = _home()
    if chain_running(home):
        _chain_push(home, chain_path('movie', dbid))
        return
    _claim_info()
    movie = _rpc('VideoLibrary.GetMovieDetails', movieid=int(dbid), properties=['file', 'title'])['moviedetails']
    item = xbmcgui.ListItem(movie['title'], path=movie['file'])
    tag = item.getVideoInfoTag()
    tag.setDbId(movie['movieid'])
    tag.setMediaType('movie')
    xbmc.executebuiltin('Dialog.Close(movieinformation,true)', True)
    xbmcgui.Dialog().info(item)


CHAIN_FREE = ('String.IsEmpty(Window(Home).Property(TMDbHelper.Instance)) + '
              'String.IsEmpty(Window(Home).Property(nc.chain.claim))')


def plot(item='ListItem'):
    """The whole plot of the info page in Kodi's text viewer (button 9063, DialogVideoInfo.xml), under
    the title, a person's name. ITEM is the info prefix: Container(5100).ListItem on an episode's
    page, whose head follows its episode list."""
    import xbmc
    import xbmcgui
    heading = xbmc.getInfoLabel(item + '.Title') or xbmc.getInfoLabel(item + '.Label')
    xbmcgui.Dialog().textviewer(heading, xbmc.getInfoLabel(item + '.Plot'))


# --- trailer: plays over its info page --------------------------------------------------------

TRAILER_START = 30.0  # s a trailer has to start: a plugin (YouTube) resolves it first
TRAILER_OURS = 'Player.HasVideo + String.IsEmpty(VideoPlayer.DBID)'  # a library title has an id
YOUTUBE = 'plugin.video.youtube'


def trailer_addon_builtin(path, installed, enabled):
    """The builtin that offers the add-on a trailer needs, None when it can play: YouTube links
    (Jellyfin for Kodi and TMDb Helper store trailers so) need the YouTube add-on. Kodi asks
    before it installs or enables one."""
    if not path.startswith('plugin://{}/'.format(YOUTUBE)) or (installed and enabled):
        return None
    return '{}({})'.format('EnableAddon' if installed else 'InstallAddon', YOUTUBE)


def trailer_state(wanted, has_video, info_open, started, seconds):
    """What the trailer over its info page does next: 'wait' for it to start, 'play', or 'over'
    once it ended, Back cleared nc.trailer (`wanted`), the page closed, or it did not start
    within TRAILER_START."""
    if not wanted or not info_open:
        return 'over'
    if has_video:
        return 'play'
    if started or seconds >= TRAILER_START:
        return 'over'
    return 'wait'


def play_windowed(path, windowed=True):
    """PlayMedia without the switch to the player (,1), from the start. windowed=False plays it
    in the player window."""
    return 'PlayMedia("{}"{},noresume)'.format(path.replace('\\', '\\\\').replace('"', '\\"'),
                                               ',1' if windowed else '')


def trailer_full_screen(adjust_refresh_rate):
    """Whether the trailer plays in the player window: Kodi gives the display the video's refresh
    rate only there (CRenderManager::UpdateResolution), over the page a 24p trailer judders at the
    menu's 60 Hz. So when the refresh rate follows the video (videoplayer.adjustrefreshrate not
    off) it plays as a movie does, else over its page."""
    return adjust_refresh_rate not in (None, 0)


def trailer_page(dbid, tmdb_id):
    """The page to open again after a trailer in full screen, which closed it: ('movie', DBID) of
    a library movie, ('tmdb', id) of a TMDb title, None without either."""
    if dbid.isdigit() and int(dbid) > 0:
        return 'movie', dbid
    if tmdb_id.isdigit():
        return 'tmdb', tmdb_id
    return None


def trailer():
    """The trailer of the movie on the info page (button 9008), in full screen over the page: it
    plays without the player window, the page shows it (9095 in DialogVideoInfo.xml) and keeps
    the keys (9099), so the page and a TMDb chain under it stay. The button has set nc.trailer
    and moved the focus to 9099 already. Once the trailer is over the focus goes back to the
    button. Never over a video that plays: it would end it. Without the add-on the trailer
    needs it offers that instead (trailer_addon_builtin). With the refresh rate following the
    video it plays in the player window instead (trailer_full_screen)."""
    import xbmc
    home = _home()
    path = xbmc.getInfoLabel('ListItem.Trailer')
    offer = trailer_addon_builtin(path, xbmc.getCondVisibility('System.HasAddon({})'.format(YOUTUBE)),
                                  xbmc.getCondVisibility('System.AddonIsEnabled({})'.format(YOUTUBE)))
    played = bool(path) and not offer and not xbmc.getCondVisibility('Player.HasVideo')
    if played and trailer_full_screen(_setting('videoplayer.adjustrefreshrate')):
        home.clearProperty('nc.trailer')
        _focus('SetFocus(9008)')
        _trailer_full_screen(path)
        return
    started, seconds = False, 0.0
    try:
        if offer:
            xbmc.executebuiltin(offer)
        if played:
            home.setProperty('nc.trailer', '1')
            xbmc.executebuiltin(play_windowed(path))
            started, seconds = _trailer_follow(home)
    finally:
        home.clearProperty('nc.trailer')
        if xbmc.getCondVisibility('Control.HasFocus(9099)'):
            _focus('SetFocus(9008)')
    if not played:
        return
    # the page closed under it, or Back came while the plugin still resolved it: a trailer
    # that plays (or starts late) without its page stops
    if _wait(TRAILER_OURS, 0.1 if started else max(TRAILER_START - seconds, 0.1)):
        xbmc.executebuiltin('PlayerControl(Stop)')


def _setting(name):
    """A Kodi setting's value, None when Kodi does not know it."""
    try:
        return _rpc('Settings.GetSettingValue', setting=name)['value']
    except RuntimeError:
        return None


def _trailer_full_screen(path):
    """The trailer in the player window (trailer_full_screen), which the info page has to leave:
    the page closes once the trailer plays and opens again once it is over, a library movie's
    own, a TMDb title's in a new chain."""
    import xbmc
    page = trailer_page(xbmc.getInfoLabel('ListItem.DBID'),
                        xbmc.getInfoLabel('ListItem.UniqueID(tmdb)') or xbmc.getInfoLabel('ListItem.Property(tmdb_id)'))
    xbmc.executebuiltin(play_windowed(path, windowed=False))
    if not _wait('Player.HasVideo', TRAILER_START):
        return
    # Kodi closes the page itself only when it is the topmost dialog, which it often is not
    xbmc.executebuiltin('Dialog.Close(movieinformation,true)', True)
    xbmc.executebuiltin('ActivateWindow(fullscreenvideo)')
    monitor = _monitor()
    # Back over the trailer stops it (BACK_KEYMAP, fullscreenvideo): it ends here, as at its end
    while xbmc.getCondVisibility('Player.HasMedia'):
        if monitor.waitForAbort(0.5):
            return
    if not page or not _wait('!Window.IsActive(fullscreenvideo) + !Window.IsActive(movieinformation)', 5.0):
        return
    kind, ident = page
    if kind == 'tmdb' and not xbmc.getCondVisibility(CHAIN_FREE):
        return
    # the page opens on the trailer button (its onload), as after a trailer over the page; set
    # here, as opening a library page holds this script until the page closes again
    _home().setProperty('nc.trailer.back', '1')
    if kind == 'movie':
        info('movie', ident)
    else:
        xbmc.executebuiltin('RunScript(plugin.video.themoviedb.helper,add_tmdb={},tmdb_type=movie,call_auto=1190)'.format(ident))
        xbmc.executebuiltin('SetProperty(nc.chain.claim,1,home)')


def _trailer_follow(home):
    """Follow the trailer until it is over (trailer_state); (started, seconds)."""
    import xbmc
    monitor, seconds, started, step = _monitor(), 0.0, False, 0.2
    while True:
        state = trailer_state(bool(home.getProperty('nc.trailer')), xbmc.getCondVisibility('Player.HasVideo'),
                              xbmc.getCondVisibility('Window.IsActive(movieinformation)'), started, seconds)
        if state == 'over' or monitor.waitForAbort(step):
            return started, seconds
        started = started or state == 'play'
        seconds += step


def _language_name(code):
    import xbmc
    return xbmc.convertLanguage(code, xbmc.ENGLISH_NAME) if code else ''


def _player_streams():
    return _rpc('Player.GetProperties', playerid=1, properties=[
        'audiostreams', 'currentaudiostream', 'subtitles', 'currentsubtitle', 'subtitleenabled'])


def _panel(kind):
    import xbmc
    words = {'off': xbmc.getInfoLabel('$LOCALIZE[31138]'), 'more': xbmc.getInfoLabel('$LOCALIZE[31139]')}
    return panel(kind, _player_streams(), _language_name, words)


def _set_rows(home, kind, rows):
    old = int(home.getProperty('nc.{}.count'.format(kind)) or 0)
    for n, row in enumerate(rows, 1):
        for key in ('label', 'tag', 'current'):
            home.setProperty('nc.{}.{}.{}'.format(kind, n, key), row[key])
    for n in range(len(rows) + 1, old + 1):
        for key in ('label', 'tag', 'current'):
            home.clearProperty('nc.{}.{}.{}'.format(kind, n, key))
    home.setProperty('nc.{}.count'.format(kind), str(len(rows)))
    home.setProperty('nc.{}.rows'.format(kind), str(min(len(rows), PANEL_ROWS)))
    home.setProperty('nc.{}.pos'.format(kind), str(current_position(rows)))


def streams():
    """Fill the track panels of the OSD: nc.audio.* and nc.sub.* (Home), one entry per row."""
    home = _home()
    for kind in ('audio', 'sub'):
        _set_rows(home, kind, _panel(kind))


CHAPTER_THUMBS = 64  # chapters the skin maps to nc.chapter.N (ChapterServerThumb, Variables.xml)
JELLYFIN_STREAM = re.compile(r'^(https?://.+?)/Videos/([0-9a-fA-F-]{32,36})/')


def chapter_source(path):
    """(server address, item id) of a stream from a Jellyfin server, else None."""
    match = JELLYFIN_STREAM.match(path or '')
    return match.groups() if match else None


def chapter_thumbs(source, count):
    """The server's chapter images of chapters 1..count; the server counts from 0."""
    return ['{}/Items/{}/Images/Chapter/{}'.format(source[0], source[1], n) for n in range(count)]


def set_chapter_thumbs(home, path, count, probe):
    """Kodi cuts no chapter thumbnails from http streams. For a Jellyfin stream the server's
    images go into nc.chapter.N, if it has any (probe: one image request); nc.chapters.remote
    marks a stream, whose chapters without images show as compact cards."""
    thumbs = []
    if path.startswith(('http://', 'https://')):
        home.setProperty('nc.chapters.remote', '1')
        source = chapter_source(path)
        if source and count:
            thumbs = chapter_thumbs(source, min(count, CHAPTER_THUMBS))
            if not probe(thumbs[0]):
                thumbs = []
    else:
        home.clearProperty('nc.chapters.remote')
    for n in range(1, CHAPTER_THUMBS + 1):
        if n <= len(thumbs):
            home.setProperty('nc.chapter.{}'.format(n), thumbs[n - 1])
        else:
            home.clearProperty('nc.chapter.{}'.format(n))


def _image_exists(url):
    """Whether the server has the image: chapter images are only there when the library
    extracts them. Image requests need no login."""
    import urllib.request
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=2) as response:
            return response.status == 200
    except Exception:
        return False


def chapter_images(home):
    """Server chapter images of the playing stream (set_chapter_thumbs), once per stream: the
    path of a Jellyfin stream carries its playback session."""
    import xbmc
    try:
        # what Kodi plays and cuts thumbnails from: the stream a plugin path resolved to
        path = xbmc.Player().getPlayingFile()
    except RuntimeError:
        return
    if not path or home.getProperty('nc.chapters.file') == path:
        return
    count = int(xbmc.getInfoLabel('Player.ChapterCount') or 0)
    set_chapter_thumbs(home, path, count, _image_exists)
    home.setProperty('nc.chapters.file', path)


def streams_watch():
    """Fill the track panels and keep them current while the OSD is open, so a track switched
    by a remote key moves the marker. One run per OSD: a newer run ends an older one."""
    import time
    import xbmc
    home, monitor = _home(), _monitor()
    token = str(time.time())
    home.setProperty('nc.osd.watch', token)
    shown = {}
    # the chapter panel (VideoOSDBookmarks.xml) opens from the OSD: its server images load beside
    # the panels, in this interpreter, not in one of their own
    import threading
    chapters = threading.Thread(target=chapter_images, args=(home,))
    chapters.start()
    while home.getProperty('nc.osd.watch') == token and not monitor.abortRequested():
        if not xbmc.getCondVisibility('Window.IsActive(videoosd) + Player.HasVideo'):
            break
        for kind in ('audio', 'sub'):
            rows = _panel(kind)
            if rows != shown.get(kind):
                _set_rows(home, kind, rows)
                shown[kind] = rows
        if monitor.waitForAbort(0.5):
            break
    chapters.join()


def row(kind, n):
    """Run row n (1 = first) of the track panel `kind`, then refresh the panels."""
    import xbmc
    rows = _panel(kind)
    if not 1 <= int(n) <= len(rows):
        return
    what, value = rows[int(n) - 1]['action']
    if what == 'audio':
        _rpc('Player.SetAudioStream', playerid=1, stream=value)
    elif what == 'subtitle' and value == 'off':
        _rpc('Player.SetSubtitle', playerid=1, subtitle='off')
    elif what == 'subtitle':
        _rpc('Player.SetSubtitle', playerid=1, subtitle=value, enable=True)
    else:
        xbmc.executebuiltin('ActivateWindow({})'.format(value))
        return
    # the player applies a switch a moment later; refresh once the clicked row is current
    monitor = _monitor()
    for _ in range(20):
        if row_is_current(_panel(kind), int(n)) or monitor.waitForAbort(0.1):
            break
    streams()


def skin_id():
    """The id of the active skin: Nightcity and Confuse share this script."""
    import xbmc
    return xbmc.getSkinDir()


def _search_file():
    import xbmcvfs
    folder = xbmcvfs.translatePath('special://profile/addon_data/{}/'.format(skin_id()))
    xbmcvfs.mkdirs(folder)
    return folder + 'search.json'


def _search_history():
    try:
        with open(_search_file(), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _show_search(home, term, history, stagger=False):
    """Fill the search page. With stagger (a new search on the open page) the TMDb tv search
    follows TMDB_STAGGER later; entering the page, its timer staggers them."""
    import xbmc
    first, second = search_batches(term) if stagger else (search_paths(term), {})
    home.setProperty('nc.search', term)
    for kind, path in first.items():
        home.setProperty('nc.search.{}'.format(kind), path)
    for n in range(1, RECENT + 1):
        home.setProperty('nc.search.recent.{}'.format(n), history[n - 1] if n <= len(history) else '')
    if second and not _monitor().waitForAbort(TMDB_STAGGER):
        for kind, path in second.items():
            home.setProperty('nc.search.{}'.format(kind), path)


def search(term=None):
    """Search the library and TMDb for `term`, or for what the keyboard returns without one, and
    remember the term. Fills nc.search (the term), nc.search.<row> (content paths) and
    nc.search.recent.1-5 on Home."""
    import xbmc
    home = _home()
    if term is None:
        import xbmcgui
        term = xbmcgui.Dialog().input(xbmc.getInfoLabel('$LOCALIZE[31032]'), home.getProperty('nc.search'))
    term = (term or '').strip()
    if not term:
        return
    if xbmc.getCondVisibility('Skin.HasSetting(nc.search.forget)'):
        history = []
    else:
        history = remember(_search_history(), term)
        with open(_search_file(), 'w', encoding='utf-8') as f:
            json.dump(history, f)
    _show_search(home, term, history, stagger=True)


def search_clear(where=''):
    """Forget the remembered terms (skin settings, main menu; WHERE home: the Clear after the terms
    on the search page, whose row hides, so the focus goes to the search field)."""
    import os
    try:
        os.remove(_search_file())
    except OSError:
        pass
    home = _home()
    for n in range(1, RECENT + 1):
        home.setProperty('nc.search.recent.{}'.format(n), '')
    if where == 'home':
        import xbmc
        xbmc.executebuiltin('SetFocus(9750)')


def search_forget():
    """After the remember switch: switched off, the remembered terms go too."""
    import xbmc
    if xbmc.getCondVisibility('Skin.HasSetting(nc.search.forget)'):
        search_clear()


OSD_HIDE_MIN, OSD_HIDE_MAX, OSD_HIDE_DEFAULT = 3, 30, 8
OSD_HIDE_NIB = 8  # width of the slider's nib in percent of its bar


def osd_hide_values(current, step):
    """(seconds, wait, nib from, nib to) after moving the delay slider of the player controls
    by STEP from CURRENT (default 8 s), within 3 to 30 s. The timer nc_osd_hide counts from a
    second after the last key, so it waits a second less. The slider is a progress bar whose
    fill from..to (percent) is the nib."""
    try:
        secs = int(current)
    except ValueError:
        secs = OSD_HIDE_DEFAULT
    secs = max(OSD_HIDE_MIN, min(OSD_HIDE_MAX, secs + int(step)))
    start = int((secs - OSD_HIDE_MIN) * (100 - OSD_HIDE_NIB) / (OSD_HIDE_MAX - OSD_HIDE_MIN) + 0.5)
    return secs, secs - 1, start, start + OSD_HIDE_NIB


SEEK_UNDO_MIN, SEEK_UNDO_MAX, SEEK_UNDO_DEFAULT = 0, 15, 3  # 0: off


def seek_undo_values(current, step):
    """(seconds, nib from, nib to) after moving the undo slider of the skin settings (Player) by
    STEP from CURRENT (default 3 s), off (0) or 1 to 15 s; the nib as osd_hide_values'."""
    try:
        secs = int(current)
    except ValueError:
        secs = SEEK_UNDO_DEFAULT
    secs = max(SEEK_UNDO_MIN, min(SEEK_UNDO_MAX, secs + int(step)))
    start = int((secs - SEEK_UNDO_MIN) * (100 - OSD_HIDE_NIB) / (SEEK_UNDO_MAX - SEEK_UNDO_MIN) + 0.5)
    return secs, start, start + OSD_HIDE_NIB


def undo_secs(current, step):
    """The undo slider in the skin settings (Player): move it by STEP seconds."""
    import xbmc
    for name, value in zip(('secs', 'from', 'to'), seek_undo_values(current, step)):
        xbmc.executebuiltin('Skin.SetString(nc.undo.{},{})'.format(name, value))


def osd_hide(current, step):
    """The delay slider in the skin settings (Player): move it by STEP seconds."""
    import xbmc
    for name, value in zip(('secs', 'wait', 'from', 'to'), osd_hide_values(current, step)):
        xbmc.executebuiltin('Skin.SetString(nc.osd.hide.{},{})'.format(name, value))


# The spotlight of Home, Movies, Shows and TV (skin settings, rows S+11 and S+12 of make_sections.py):
# its source, chosen from a list ('' is stored as an empty string), and its change interval, a
# slider; "off" is still. An empty interval of movies or shows follows home's (Includes_Home.xml).
SPOTLIGHT_SOURCES = {'home': ('SpotlightSource', (('', 31003), ('unwatched', 31004), ('off', 351))),
                     'movies': ('nc.movies.spotlight', (('all', 31003), ('unwatched', 31004), ('off', 351))),
                     'shows': ('nc.shows.spotlight', (('', 31227), ('unwatched', 31228), ('off', 351))),
                     # and the channel groups (spot_source)
                     'tv': ('nc.tv.spotlight', (('', 568), ('all', 19287), ('off', 351)))}
TV_ORDERS = (('', 590), ('lastplayed', 568), ('number', 549))
SPOTLIGHT_INTERVALS = {'home': 'SpotlightInterval', 'movies': 'nc.movies.interval', 'shows': 'nc.shows.interval',
                       'tv': 'nc.tv.interval'}
SPOTLIGHT_STEPS = ('10', '15', '30', '60', 'off')
SPOTLIGHT_STEP_DEFAULT = '15'


def spot_source(page):
    """The spotlight's source of a page from a list (skin settings)."""
    import xbmc
    name, values = SPOTLIGHT_SOURCES[page]
    items = [(value, xbmc.getLocalizedString(label)) for value, label in values]
    current = xbmc.getInfoLabel('Skin.String({})'.format(name))
    groups = {}
    if page == 'tv':
        groups = {'group:' + place: (place, title) for place, title in channel_groups()}
        items[-1:-1] = [(value, title) for value, (_, title) in groups.items()]
        if current == 'group':
            current = 'group:' + xbmc.getInfoLabel('Skin.String(nc.tv.group)')
    pick = _choose(xbmc.getLocalizedString(31002), items, current)
    if pick in groups:
        for key, value in zip(('nc.tv.group', 'nc.tv.group.name', name), groups[pick] + ('group',)):
            xbmc.executebuiltin('Skin.SetString({},{})'.format(key, _builtin_arg(value)))
    elif pick is not None:
        xbmc.executebuiltin('Skin.SetString({},{})'.format(name, pick) if pick else 'Skin.Reset({})'.format(name))


def channel_groups():
    """[(place, name)] of the TV channel groups, the user's and the PVR client's: the place is the
    folder in pvr://channels/tv/, the encoded name and the client's number. Not Kodi's own group
    of all channels (client -1)."""
    import urllib.parse
    import xbmcvfs
    places = [folder.rstrip('/') for folder in xbmcvfs.listdir('pvr://channels/tv/')[0]]
    return [(place, urllib.parse.unquote(place.rpartition('@')[0])) for place in places if not place.endswith('@-1')]


def spot_order():
    """The order of the TV page's channels in its spotlight from a list (skin settings)."""
    import xbmc
    items = [(value, xbmc.getLocalizedString(label)) for value, label in TV_ORDERS]
    pick = _choose(xbmc.getLocalizedString(31836), items, xbmc.getInfoLabel('Skin.String(nc.tv.order)'))
    if pick is not None:
        xbmc.executebuiltin('Skin.SetString(nc.tv.order,{})'.format(pick) if pick else 'Skin.Reset(nc.tv.order)')


def tv_timer():
    """OK on a timer of the TV page (Home, list 8824): the timers page with the cursor on it, which
    opens on "Add timer..." otherwise. A timer that is not in the list, as it belongs to a rule
    there, leaves the cursor alone."""
    import time
    import xbmc
    path = xbmc.getInfoLabel('Container(8824).ListItem.FileNameAndPath')
    xbmc.executebuiltin('ActivateWindow(TVTimers)')
    end = time.monotonic() + 3
    while path and time.monotonic() < end:
        xbmc.sleep(50)
        if not xbmc.getCondVisibility('Window.IsActive(tvtimers)'):
            continue
        for at in range(int(xbmc.getInfoLabel('Container(50).NumItems') or 0)):
            if xbmc.getInfoLabel('Container(50).ListItemAbsolute({}).FileNameAndPath'.format(at)) == path:
                xbmc.executebuiltin('SetFocus(50,{},absolute)'.format(at))
                return


def spot_interval_values(current, step):
    """(interval, nib from, nib to) after moving the slider of the spotlight's change interval by
    STEP positions in SPOTLIGHT_STEPS from CURRENT (not a step: 15 s); the nib as
    osd_hide_values'."""
    pos = SPOTLIGHT_STEPS.index(current if current in SPOTLIGHT_STEPS else SPOTLIGHT_STEP_DEFAULT)
    pos = max(0, min(len(SPOTLIGHT_STEPS) - 1, pos + int(step)))
    start = round(pos * (100 - OSD_HIDE_NIB) / (len(SPOTLIGHT_STEPS) - 1))
    return SPOTLIGHT_STEPS[pos], start, start + OSD_HIDE_NIB


def spot_interval(page, step):
    """The slider of the spotlight's change interval of a page (skin settings): move it by STEP.
    The interval is written only when it changed, so step 0 (the page opens) only places the nib
    and an empty interval goes on following home's."""
    import xbmc
    name = SPOTLIGHT_INTERVALS[page]
    current = xbmc.getInfoLabel('Skin.String({})'.format(name))
    value, start, end = spot_interval_values(current, step)
    if value != (current if current in SPOTLIGHT_STEPS else SPOTLIGHT_STEP_DEFAULT):
        xbmc.executebuiltin('Skin.SetString({},{})'.format(name, value))
    # the page sends step 0 each time it opens: a nib in place stays untouched
    for end_name, at in (('from', start), ('to', end)):
        nib = 'nc.{}.interval.{}'.format(page, end_name)
        if xbmc.getInfoLabel('Skin.String({})'.format(nib)) != str(at):
            xbmc.executebuiltin('Skin.SetString({},{})'.format(nib, at))


# A media add-on (Jellyfin for Kodi, JellyCon, PlexKodiConnect) puts the media segments of the
# playing item in Home window properties (segments.<kind>.start/.end, seconds; docs/segments.md);
# Custom_1155_SkipSegment.xml shows a skip button in them, the next episode prompt
# (Custom_1151_NextEpisode.xml) comes up at the outro.
SEGMENT_KINDS = ('intro', 'recap', 'outro', 'preview', 'commercial')
# a skip that ends this close to the end of the file seeks SEGMENT_END_SEEK before the end
SEGMENT_END_MARGIN = 5.0
SEGMENT_END_SEEK = 3.0
# the add-on shows no skip dialog of its own while the skin named here is active
SEGMENTS_SKIN = 'segments.skin'


def segment_skip_target(end, total):
    """Where OK on a skip button seeks for a segment ending at END (seconds, a window property) in
    a file TOTAL seconds long: its end, or for a segment up to the end of the file SEGMENT_END_SEEK
    before the end, so the file ends by itself: Kodi counts it watched and plays the next item, as
    after a stop or a next it would keep a resume point. A seek into the last second would end
    the file while the seek still runs. None without an END."""
    try:
        end = float(end)
    except ValueError:
        return None
    if total > 0 and end >= total - SEGMENT_END_MARGIN:
        return max(total - SEGMENT_END_SEEK, 0.0)
    return end


def segment_skip(kind):
    """OK on the skip button of segment KIND."""
    import xbmc
    if kind not in SEGMENT_KINDS:
        return
    player = xbmc.Player()
    seconds = segment_skip_target(_home().getProperty('nc.seg.{}.end'.format(kind)), player.getTotalTime())
    if seconds is not None:
        player.seekTime(seconds)


# Kodi counts a file watched that stops past this share of its length (playcountminimumpercent)
PLAYED_SHARE = 0.9
PLAY_NEXT_WAIT = 2.0
# and then plays on this long: PlexKodiConnect reads the time once a second and decides at the
# stop from what it read last
PLAY_NEXT_HOLD = 1.5


def play_next_ready(time, total):
    """Whether a file TOTAL seconds long, at TIME, stops counted as watched."""
    return total > 0 and time >= total * PLAYED_SHARE


def play_next():
    """OK on the next episode prompt: count this episode watched, then play the next item.
    It seeks SEGMENT_END_SEEK before the end and goes on from there: Kodi stops the file past
    PLAYED_SHARE, counts it and drops its resume point, and the add-on reports the stop at the
    end to its server as for any file watched to the end, once. It plays on PLAY_NEXT_HOLD after
    the seek, so an add-on that reads the time only now and then has seen the new one. Setting
    the playcount by JSON-RPC instead would race the add-on's own stop report at the credits,
    which keeps a resume point."""
    import xbmc
    player = xbmc.Player()
    playlist = xbmc.PlayList(xbmc.PLAYLIST_VIDEO)
    position = playlist.getposition()
    total = player.getTotalTime()
    xbmc.log('nightcity: play next at {:.0f} of {:.0f} s, playlist position {}'.format(
        player.getTime(), total, position), xbmc.LOGINFO)
    if total > 0:
        player.seekTime(max(total - SEGMENT_END_SEEK, 0.0))
    monitor = xbmc.Monitor()

    def same_file():
        # else it ended by itself and Kodi moved on
        return not monitor.abortRequested() and player.isPlayingVideo() and playlist.getposition() == position

    def wait(seconds, done=lambda: False):
        waited = 0.0
        while waited < seconds and same_file() and not done():
            monitor.waitForAbort(0.05)
            waited += 0.05

    wait(PLAY_NEXT_WAIT, lambda: play_next_ready(player.getTime(), total))
    wait(PLAY_NEXT_HOLD)
    if same_file():
        xbmc.log('nightcity: play next goes on at {:.0f} s'.format(player.getTime()), xbmc.LOGINFO)
        player.playnext()


# The skin reads the segments of the playing item from the service's copy, nc.seg.<kind>.start and
# .end: taken when the add-on named in segments.provider says it has set them
# (NotifyAll(<its id>,segments)), dropped when the next file starts (Player.OnPlay) or playback stops. Until the add-on has set the
# next item's, the item before's outro start cannot bring up its prompt. OK or Back on a button
# sets nc.seg.hide.<kind> (nc.seg.done for the credits and the next episode prompt): they hold
# until the next file has started (Player.OnAVStart), as Kodi moves on in the playlist while the
# file before plays on, with its time and length.
SEGMENTS = 'segments'
SEGMENT_COPY = 'nc.seg'
SEGMENT_DONE = 'nc.seg.done'


def _segment_keys(prefix):
    return ['{}.{}.{}'.format(prefix, kind, end) for kind in SEGMENT_KINDS for end in ('start', 'end')]


def _rewind_notice(method):
    """Stash or put back the subtitle state of a file (rewind_stop, rewind_restart); a failure is
    logged and goes no further."""
    try:
        ctl = RewindKodi()
        stash = _rewind_stash_load()
        if method == 'Player.OnAVStart':
            if not stash:
                return
            new = rewind_restart(ctl, stash, ctl.path())
        else:
            new = rewind_stop(ctl, stash)
        if new != stash:
            _rewind_stash_save(new)
    except Exception as e:
        import xbmc
        xbmc.log('nightcity: rewind stash failed: {!r}'.format(e), xbmc.LOGERROR)


def player_notice(home, method):
    """A Player.* notification of Kodi: a file starts (OnPlay), has started (OnAVStart) or stops."""
    if method in ('Player.OnPlay', 'Player.OnStop'):
        for key in _segment_keys(SEGMENT_COPY):
            home.clearProperty(key)
        CHAPTER.clear()
        seek_forget(home)
        home.clearProperty('nc.rewind.pick')
        home.clearProperty('nc.rewind.over.pick')
        rewind_forget()
        _rewind_notice(method)
    if method == 'Player.OnAVStart':
        _rewind_notice(method)
    if method in ('Player.OnAVStart', 'Player.OnStop'):
        home.clearProperty(SEGMENT_DONE)
        for kind in SEGMENT_KINDS:
            home.clearProperty('nc.seg.hide.' + kind)


# Undo of a jump in the video: a chapter, a big step or a seek arms it at once (nc.undo.time, the
# point before the jump in seconds; Back then goes back, Custom_1158_PlayerBack.xml). The
# seconds to decide (the skin setting nc.undo.secs, SEEK_UNDO_DEFAULT; 0 is off) start once the
# video plays again (seek_tick): a slow server may take
# seconds to send it. Meanwhile nc.undo.wait is set (the hint's bar stands full,
# DialogSeekBar.xml); nc.undo.n changes when the countdown starts (the bar runs out anew). A jump
# while undo is armed is part of the same run: Back goes back to where its first started.
# the play time first seen after the last jump, not caching (Kodi's OnSeek names the time asked
# for, the video goes on from the key frame before it); when its countdown ends; when the undo's
# own seek was asked for (Kodi tells of it as of any)
SEEK_UNDO = {'seen': None, 'until': 0.0, 'undoing': 0.0, 'secs': 3}
# the video plays again once its time moved this far from there
SEEK_UNDO_MOVED = 0.3


def _now():
    import time
    return time.time()


def _time_ms(t):
    """Milliseconds of a JSON-RPC time object (all its parts negative for a seek backwards)."""
    return ((t.get('hours', 0) * 60 + t.get('minutes', 0)) * 60 + t.get('seconds', 0)) * 1000 + t.get('milliseconds', 0)


def seek_forget(home):
    """End undo: only its trigger goes. The hint fades out on it, and its bar must keep its look
    meanwhile: clearing nc.undo.n or nc.undo.wait would swap the bar for one at full length. The
    next jump sets them anew."""
    home.clearProperty('nc.undo.time')
    SEEK_UNDO['until'] = 0.0


def seek_undo_secs():
    """The skin setting: seconds to undo a jump in, 0 for off."""
    import xbmc
    return seek_undo_values(xbmc.getInfoLabel('Skin.String(nc.undo.secs)'), 0)[0]


def seek_notice(home, data, now, secs=3):
    """Kodi's Player.OnSeek (DATA: its JSON) at NOW: the point before the jump, for Back within
    SECS (0: off); the countdown waits until the video plays again (seek_tick)."""
    player = (data or {}).get('player') or {}
    try:
        time_ms, offset_ms = _time_ms(player['time']), _time_ms(player['seekoffset'])
    except (KeyError, TypeError, AttributeError):
        return
    if SEEK_UNDO['undoing'] and now - SEEK_UNDO['undoing'] < 2:
        SEEK_UNDO['undoing'] = 0.0
        return
    if not offset_ms or not secs:
        return
    SEEK_UNDO['secs'] = secs
    if not home.getProperty('nc.undo.time'):
        origin = max(0, time_ms - offset_ms) / 1000.0
        home.setProperty('nc.undo.time', '{:.3f}'.format(origin))
    SEEK_UNDO['seen'], SEEK_UNDO['until'] = None, 0.0
    home.setProperty('nc.undo.wait', '1')


def seek_tick(home, now, caching, paused, playtime):
    """Every few frames while undo is armed: start the countdown once the video plays again (no
    longer caching and its time moving, or paused), end undo once it ran out."""
    if not home.getProperty('nc.undo.time'):
        return
    if home.getProperty('nc.undo.wait'):
        if caching or playtime is None:
            SEEK_UNDO['seen'] = None
            return
        if SEEK_UNDO['seen'] is None:
            SEEK_UNDO['seen'] = playtime
        if paused or abs(playtime - SEEK_UNDO['seen']) >= SEEK_UNDO_MOVED:
            home.clearProperty('nc.undo.wait')
            home.setProperty('nc.undo.n', str(int(home.getProperty('nc.undo.n') or 0) + 1))
            SEEK_UNDO['until'] = now + SEEK_UNDO['secs']
    elif now >= SEEK_UNDO['until']:
        seek_forget(home)


def on_seek(home, seek):
    """A jump in the video (DATA: Player.OnSeek's JSON, or chapter_seek's): subtitles after a jump
    back, once it landed (rewind_wait), then undo (seek_notice)."""
    now = _now()
    undoing = bool(SEEK_UNDO['undoing']) and now - SEEK_UNDO['undoing'] < 2
    rewind_wait(seek, now, undoing)
    if seek is not None:
        seek_notice(home, seek, now, seek_undo_secs())


# A chapter jump (chapter keys, the OSD's chapter buttons and panel, Next and Previous over a video
# with chapters) is no Player.OnSeek: Kodi only calls Python's onPlayBackSeekChapter. Kodi's own
# player has the play time at the chapter by then; CoreELEC's moves it only once the streams are in
# sync there, on a slow stream seconds later. So a jump told of is on its way until the play time
# jumps (ChapterJump), and the point before it comes from the play times seek_watch keeps
# (CHAPTER_SAMPLE apart, the last CHAPTER_KEEP of them).
CHAPTER_SAMPLE = 0.25
CHAPTER_KEEP = 12
# the play time jumped when it is this far (s) from where playing or standing still takes it
CHAPTER_GAP = 1.5
# play times from this long (s) before Kodi told of the jump count: the jump may lie before its word
CHAPTER_BEFORE = 1.0
# nothing jumped when the video played on this long (s), or after CHAPTER_WAIT in any case
CHAPTER_PLAYED = 5.0
CHAPTER_WAIT = 30.0


class ChapterJump:
    """A chapter jump on its way, from the play times [(wall time, play time)] around it. The
    notification and command threads clear it while seek_watch's asks: the lock guards."""

    def __init__(self):
        self.lock = threading.Lock()
        self.clear()

    def clear(self):
        """No jump on its way and no times: another file, or an undo."""
        with self.lock:
            self.times, self.since = [], None

    def sample(self, now, playtime):
        with self.lock:
            self.times = self.times[1 - CHAPTER_KEEP:] + [(now, playtime)]

    def told(self, now):
        """Kodi tells of a chapter jump. One more while the first is on its way joins it."""
        with self.lock:
            if self.since is None:
                self.times = [t for t in self.times if t[0] >= now - CHAPTER_BEFORE] or self.times[-1:]
            self.since = now

    def landed(self, now, playtime):
        """The play time before the jump once PLAYTIME at NOW is past it, else None."""
        with self.lock:
            if self.since is None:  # cleared meanwhile
                return None
            self.times.append((now, playtime))
            played = 0.0
            for (wall, before), (then, after) in zip(self.times, self.times[1:]):
                if after < before - CHAPTER_GAP or after > before + (then - wall) + CHAPTER_GAP:
                    self.times, self.since = [(now, playtime)], None
                    return before
                if wall >= self.since:
                    played += max(0.0, after - before)
            if played >= CHAPTER_PLAYED or now - self.since >= CHAPTER_WAIT:
                self.since = None
            return None


# seek_watch's; an undo and a change of file clear it from their threads
CHAPTER = ChapterJump()


def _ms_time(ms):
    """A JSON-RPC time object of MS milliseconds (all parts negative for a negative MS)."""
    sign, ms = (-1 if ms < 0 else 1), int(round(abs(ms)))
    return {'hours': sign * (ms // 3600000), 'minutes': sign * (ms // 60000 % 60),
            'seconds': sign * (ms // 1000 % 60), 'milliseconds': sign * (ms % 1000)}


def chapter_seek(origin, playtime):
    """The Player.OnSeek data of a chapter jump from ORIGIN to PLAYTIME (seconds)."""
    return {'player': {'time': _ms_time(playtime * 1000), 'seekoffset': _ms_time((playtime - origin) * 1000)}}


def seek_watch(monitor, stop):
    """The service's thread for seek_tick, and for chapter jumps: it keeps play times while a
    video plays and turns onPlayBackSeekChapter into a seek (on_seek) once the jump landed."""
    import xbmc
    home = _home()
    ctl = RewindKodi()
    # Kodi 22's bindings make an xbmc.Player subclass' attributes read-only: the jump lives here
    jumped = []

    class Player(xbmc.Player):
        # called on this thread, in its waits
        def onPlayBackSeekChapter(self, chapter):
            jumped.append(chapter)

        def onAVStarted(self):
            CHAPTER.clear()
            # the cast row over the video starts with its first person (Custom_1141_OSDCast.xml)
            home.clearProperty('nc.osd.first')

    player = Player()
    CHAPTER.clear()
    last = 0.0
    while not stop.is_set() and not monitor.waitForAbort(0.05):
        now = _now()
        if jumped:
            del jumped[:]
            CHAPTER.told(now)
            if home.getProperty('nc.undo.time'):  # one more of the run: undo stays until it landed
                SEEK_UNDO['seen'], SEEK_UNDO['until'] = None, 0.0
                home.setProperty('nc.undo.wait', '1')
        if CHAPTER.since is not None or now - last >= CHAPTER_SAMPLE:
            last = now
            try:
                if not xbmc.getCondVisibility('Player.HasVideo'):
                    CHAPTER.clear()
                elif CHAPTER.since is None:
                    CHAPTER.sample(now, player.getTime())
                else:
                    told, playtime = CHAPTER.since, player.getTime()
                    origin = CHAPTER.landed(now, playtime)
                    if origin is not None:
                        xbmc.log('nightcity: chapter jump {:.1f} s -> {:.1f} s, {:.2f} s after Kodi told'.format(
                            origin, playtime, now - told), xbmc.LOGINFO)
                        on_seek(home, chapter_seek(origin, playtime))
                    elif CHAPTER.since is None:
                        xbmc.log('nightcity: chapter jump not seen, play time {:.1f} s'.format(playtime), xbmc.LOGINFO)
            except RuntimeError:  # nothing plays
                CHAPTER.clear()
        undo, run = bool(home.getProperty('nc.undo.time')), rewind_active() or rewind_waits()
        if not undo and not run:
            continue
        try:
            playtime = player.getTime()
        except RuntimeError:  # nothing plays
            playtime = None
        if undo:
            seek_tick(home, _now(), xbmc.getCondVisibility('Player.Caching'),
                      xbmc.getCondVisibility('Player.Paused'), playtime)
        if run:
            try:
                rewind_watch(_now(), playtime, ctl)
            except Exception as e:  # the run must not stop the undo's watch
                xbmc.log('nightcity: rewind tick failed: {!r}'.format(e), xbmc.LOGERROR)


def seek_undo():
    """Back while undo is armed (Custom_1158_PlayerBack.xml): back to where the jump started."""
    import xbmc
    home = _home()
    origin = home.getProperty('nc.undo.time')
    seek_forget(home)
    if not origin:
        return
    rewind_forget()
    if rewind_active():
        try:
            rewind_end(RewindKodi(), True, True)  # the undo's seek hides the switch
        except Exception as e:  # the undo's own seek goes on
            xbmc.log('nightcity: rewind restore failed: {!r}'.format(e), xbmc.LOGERROR)
    CHAPTER.clear()
    SEEK_UNDO['undoing'] = _now()
    xbmc.log('nightcity: seek undo to {}'.format(origin), xbmc.LOGINFO)
    xbmc.Player().seekTime(float(origin))


# Subtitles after a jump back (docs/rewind-subtitles-design.md, "Which stream"): which stream to show.
# Forced streams (flag or name) and commentary never fit dialogue. A plain stream goes before SDH
# ("[Stripped]" makes one plain), then the default flag, then file order. The language is compared by
# its English name, since the codes differ in form (ger, deu, de). A language with no stream at all
# falls back to Kodi's preferred one; with only forced streams nothing is done.
REWIND_FORCED = re.compile(r'forced|signs|songs|erzwungen|foreign', re.I)
REWIND_COMMENTARY = re.compile(r'commentary|kommentar', re.I)
REWIND_SDH = re.compile(r'\bsdh\b|\bcc\b|hearing', re.I)
REWIND_STRIPPED = re.compile(r'stripped', re.I)


def rewind_full(sub):
    """SUB (a Kodi subtitle stream) is a full one: not forced, not commentary."""
    name = sub.get('name') or ''
    return not (sub.get('isforced') or REWIND_FORCED.search(name) or REWIND_COMMENTARY.search(name))


def rewind_wanted(mode, audio_code, kodi_setting, ui_language, names):
    """(wanted, fallback) language names, '' for none. MODE is audio (like the audio) or kodi."""
    if kodi_setting == 'default':
        kodi = ui_language
    elif kodi_setting in ('original', 'forced_only', 'none'):
        kodi = ''
    else:
        kodi = names(kodi_setting)
    audio = names(audio_code) if audio_code else ''
    if mode == 'audio':
        return audio, kodi
    return kodi or audio, ''


def _rewind_rank(sub):
    """How well SUB fits among full streams of one language, lower first: plain before SDH, then
    the default flag."""
    name = sub.get('name') or ''
    sdh = (sub.get('isimpaired') or REWIND_SDH.search(name)) and not REWIND_STRIPPED.search(name)
    return (bool(sdh), not sub.get('isdefault'))


def _rewind_speaks(stream, name, names):
    """STREAM is in the language NAME (an English name; '' never matches). Kodi 22 names
    'German' as 'german' but 'de' as 'German'."""
    return bool(name) and (names(stream.get('language') or '') or '').lower() == name.lower()


def rewind_choice(props, wanted, fallback, names):
    """(stream index to show or None, reason for the log). PROPS: Player.GetProperties subtitles,
    currentsubtitle and subtitleenabled."""
    subs = props.get('subtitles') or []
    current = props.get('currentsubtitle') or {}

    def speaks(stream, name):
        return _rewind_speaks(stream, name, names)
    if wanted and props.get('subtitleenabled') and current and rewind_full(current) and speaks(current, wanted):
        return None, 'shown'
    prefix = ''
    own = [s for s in subs if speaks(s, wanted)]
    if not own:
        own = [s for s in subs if speaks(s, fallback)]
        if not own:
            return None, 'no stream'
        prefix = 'fallback '
    full = [s for s in own if rewind_full(s)]
    if not full:
        if any(s.get('isforced') or REWIND_FORCED.search(s.get('name') or '') for s in own):
            return None, 'only forced'
        return None, 'no fitting stream'

    rank = _rewind_rank
    best = min(full, key=lambda s: (rank(s), s.get('index', 0)))
    ties = sum(1 for s in full if rank(s) == rank(best)) > 1
    reason = prefix + ('sdh' if rank(best)[0] else 'plain') + (', tie, file order' if ties else '')
    return best['index'], reason


# The run: a jump back of at most the skin's maximum shows the chosen stream until the video
# passes the point the jump started from, plus REWIND_BUFFER s; then the state from before comes
# back. Jumps back during a run extend it; a jump forward past its end ends it early. Once Kodi
# shows our switch, any other state seen is the user's: the run lets go without restoring. Kodi
# reports seeks on the notification thread and the play time on seek_watch's: REWIND_LOCK guards.
REWIND_BUFFER = 5.0  # s past the point the jump started from
REWIND_CHECK = 0.25  # s between checks of the subtitle state
REWIND_APPLY = 2.0   # s Kodi gets to show our switch
REWIND_JUMP = 1.0    # s more play time than wall time between two checks: a jump (or a fast forward)
REWIND_MAX_STEPS = tuple(range(10, 601, 10))
REWIND_MAX_DEFAULT = 200
REWIND = {'end': None, 'before': None, 'shown': None, 'expected': None, 'set_at': 0.0, 'matched': False,
          'checked': 0.0, 'path': '', 'seen': None, 'seen_at': 0.0}
REWIND_LOCK = threading.Lock()
# Player.SetSubtitle(index) makes Kodi close and open the subtitle stream again, even the current
# one; CoreELEC's Kodi then seeks to the play time to read the stream's packets again, and the
# picture goes black and the sound drops for a moment. Turning the subtitles on or off costs
# nothing (the remote's toggle). So the run switches the stream only where it must: to show
# another stream, and back to a stream that was on before. A stream from before whose subtitles
# were off waits here, with the stream the run left, for the next seek in that file (a seek
# blanks the picture anyway), across a stop through the stash. Until then the subtitle toggle
# shows the run's full stream; once the user turns it on, the stream from before is dropped. A
# run that ends at a seek puts all back at once, right after it.
REWIND_LATER = {'path': '', 'index': None, 'left': None}


def rewind_max_values(current, step):
    """(seconds, nib from, nib to) after moving the slider of the longest jump back (skin settings,
    Player) by STEP positions in REWIND_MAX_STEPS from CURRENT (no number: the default; between
    steps, as the uneven steps before 0.4.121 left it: the nearest); the nib as seek_undo_values'."""
    try:
        secs = min(max(int(current), REWIND_MAX_STEPS[0]), REWIND_MAX_STEPS[-1])
        pos = (secs - REWIND_MAX_STEPS[0] + 5) // 10
    except ValueError:
        pos = REWIND_MAX_STEPS.index(REWIND_MAX_DEFAULT)
    pos = max(0, min(len(REWIND_MAX_STEPS) - 1, pos + int(step)))
    start = round(pos * (100 - OSD_HIDE_NIB) / (len(REWIND_MAX_STEPS) - 1))
    return REWIND_MAX_STEPS[pos], start, start + OSD_HIDE_NIB


def rewind_max(current, step):
    """The slider of the longest jump back in the skin settings (Player): move it by STEP."""
    import xbmc
    for name, value in zip(('secs', 'from', 'to'), rewind_max_values(current, step)):
        xbmc.executebuiltin('Skin.SetString(nc.rewind.max.{},{})'.format(name, value))


def rewind_over(pick, setting):
    """Whether a run may go over another subtitle shown: the panel's PICK for this playback (on,
    off, '' for the skin SETTING, nc.rewind.over)."""
    return {'on': True, 'off': False}.get(pick, setting)


def rewind_over_choices(words, setting):
    """[(pick, label)] of the chooser for Allow switching subtitles (subtitle settings, rewind_rows):
    like the skin SETTING (named with its value), on, off."""
    return [('', '{} ({})'.format(words['like'], words['on'] if setting else words['off'])),
            ('on', words['on']), ('off', words['off'])]


def rewind_candidates(props, wanted, fallback, names):
    """The streams a pick for a jump back offers: the full ones (rewind_full), those in the wanted
    language first, then the fallback's, then the rest; in each the order rewind_choice ranks by."""
    def group(s):
        return 0 if _rewind_speaks(s, wanted, names) else 1 if _rewind_speaks(s, fallback, names) else 2
    full = [s for s in props.get('subtitles') or [] if rewind_full(s)]
    return sorted(full, key=lambda s: (group(s), _rewind_rank(s), s.get('index', 0)))


def rewind_rows(props, names, words, pick, over, over_setting, wanted, fallback):
    """(value of the row After a jump back, value of the row Allow switching subtitles) in
    the subtitle settings (DialogSettings.xml). PICK is this playback's (auto, off, a stream
    index); Auto names the stream it would take now, OVER and OVER_SETTING as rewind_over."""
    labels = _rewind_labels(props, names)
    if pick == 'off':
        shown = words['off']
    elif pick.isdigit() and int(pick) in labels:
        shown = labels[int(pick)]
    else:
        index, reason = rewind_choice(props, wanted, fallback, names)
        if reason == 'shown':
            index = (props.get('currentsubtitle') or {}).get('index')
        shown = '{} ({})'.format(words['auto'], labels[index]) if index in labels else words['auto']
    over_shown = {'on': words['on'], 'off': words['off']}.get(over) or '{} ({})'.format(
        words['like'], words['on'] if over_setting else words['off'])
    return shown, over_shown


def rewind_choices(props, names, words, pick, wanted, fallback):
    """([(pick, label)], preselect) of the chooser for After a jump back: Auto (with the stream it
    would take), off, then rewind_candidates; a picked stream outside them stays in the list."""
    labels = _rewind_labels(props, names)
    auto = rewind_rows(props, names, words, 'auto', '', False, wanted, fallback)[0]
    items = [('auto', auto), ('off', words['off'])]
    streams = [s['index'] for s in rewind_candidates(props, wanted, fallback, names)]
    if pick.isdigit() and int(pick) in labels and int(pick) not in streams:
        streams.append(int(pick))
    items += [(str(i), labels[i]) for i in streams]
    picks = [value for value, _ in items]
    return items, picks.index(pick) if pick in picks else 0


def rewind_label(sub, names):
    """SUB's name in the picks for a jump back: as the OSD's subtitle panel names it (subtitle_rows),
    without a part that repeats the language or a part before it ("English · SDH", not
    "English · SDH · SDH")."""
    language = _language(sub, names)[0]
    parts = [language or '#{}'.format(sub['index'] + 1), sub.get('name') or '']
    parts += ['forced'] if sub.get('isforced') else []
    parts += ['SDH'] if sub.get('isimpaired') else []
    kept = []
    for part in parts:
        if part and part.lower() not in {k.lower() for k in kept}:
            kept.append(part)
    return ' · '.join(kept)


def _rewind_labels(props, names):
    """{stream index: label} of the streams (rewind_label)."""
    return {s['index']: rewind_label(s, names) for s in props.get('subtitles') or []}


# Kodi reports a seek as it is asked for, not as it lands, and until then its clock has the time from
# before. CoreELEC's Kodi (p3i T5a) seeks to that clock on a stream switch: one sent with the report
# took the video back to where the jump started. So a seek waits here until the play time moved over,
# plus REWIND_SETTLE: with a second read ahead T5a changes the subtitles without a break in playback.
REWIND_SETTLE = 1.0    # s after the landing
REWIND_LAND_MAX = 60.0  # s a seek may take, then it changes nothing
# ms: clock is Kodi's until the landing, origin and target are the jump's
REWIND_WAIT = {'told': None, 'landed': None, 'clock': None, 'origin': None, 'target': None, 'undoing': False}


def rewind_wait(data, now, undoing):
    """Keep a seek (rewind_seek's DATA and UNDOING) until it landed. Several before that are one jump,
    from the furthest point one started at to where the last goes."""
    try:
        target, offset = _time_ms(data['player']['time']), _time_ms(data['player']['seekoffset'])
        origin = target - offset
    except (KeyError, TypeError, AttributeError):
        origin = target = None
    with REWIND_LOCK:
        clock = origin
        if None not in (REWIND_WAIT['told'], REWIND_WAIT['origin'], origin):
            if REWIND_WAIT['landed'] is None:
                clock = REWIND_WAIT['clock']
            origin = max(origin, REWIND_WAIT['origin'])
        REWIND_WAIT.update(told=now, landed=None, clock=clock, origin=origin, target=target, undoing=undoing)


def rewind_waits():
    return REWIND_WAIT['told'] is not None


def rewind_forget():
    """Drop the waiting seek: undone, or the file is over."""
    with REWIND_LOCK:
        REWIND_WAIT.update(told=None, landed=None, clock=None, origin=None, target=None, undoing=False)


def rewind_watch(now, playtime, ctl):
    """Often while a run is on or a seek waits (seek_watch): the seek once it landed, else the run."""
    with REWIND_LOCK:
        wait = dict(REWIND_WAIT)
        if wait['told'] is not None:
            if playtime is None:
                return
            if wait['landed'] is None:
                clock, target = wait['clock'], wait['target']
                # it may land some seconds off the target, on a key frame
                if clock is None or abs(playtime * 1000 - target) <= abs(playtime * 1000 - clock):
                    REWIND_WAIT['landed'] = now
                    return
                if now - wait['told'] < REWIND_LAND_MAX:
                    return
                ctl.log('nightcity: rewind drops a seek that did not land')
            elif now - wait['landed'] < REWIND_SETTLE:
                return
            REWIND_WAIT.update(told=None, landed=None, clock=None, origin=None, target=None, undoing=False)
    if wait['told'] is None:
        rewind_tick(now, playtime, ctl)
    elif wait['landed'] is not None:
        data = None
        if wait['origin'] is not None:
            data = {'player': {'time': _ms_time(wait['target']), 'seekoffset': _ms_time(wait['target'] - wait['origin'])}}
        rewind_seek(data, now, wait['undoing'], ctl)


def rewind_active():
    return REWIND['end'] is not None


def _rewind_shows(props):
    """(index or None, enabled) Kodi shows, from Player.GetProperties."""
    current = props.get('currentsubtitle') or {}
    return current.get('index'), bool(props.get('subtitleenabled'))


def _rewind_move(ctl, shows, index, enabled):
    """Take Kodi from SHOWS ((index, enabled)) to stream INDEX (None: keep it) and ENABLED with
    the fewest calls: no stream switch to the stream shown, no on or off to the state shown. Off
    goes before a switch, on after it: the stream left or coming is never seen shown."""
    if not enabled and shows[1]:
        ctl.show(False)
    if index is not None and index != shows[0]:
        ctl.stream(index)
    if enabled and not shows[1]:
        ctl.show(True)


def _rewind_back(ctl, shows, path, index, enabled):
    """Put back the state from before (INDEX, ENABLED) of the file PATH where Kodi shows SHOWS.
    Off before only turns the subtitles off; the stream from before goes to REWIND_LATER."""
    if enabled:
        _rewind_move(ctl, shows, index, True)
        return
    _rewind_move(ctl, shows, None, False)
    if index is not None and index != shows[0]:
        REWIND_LATER.update(path=path, index=index, left=shows[0])
        ctl.log('nightcity: rewind puts stream {} back at the next seek'.format(index))


def _rewind_later(ctl):
    """Take the stream waiting in REWIND_LATER: its index while Kodi still shows what the run
    left in the same file, else None (the user has chosen since)."""
    index, left, path = REWIND_LATER['index'], REWIND_LATER['left'], REWIND_LATER['path']
    REWIND_LATER.update(path='', index=None, left=None)
    if index is None:
        return None
    shows = _rewind_shows(ctl.props())
    if path != ctl.path() or shows != (left, False):
        ctl.log('nightcity: rewind drops stream {}: Kodi shows {}'.format(index, shows))
        return None
    return index


def _rewind_pick(ctl, props):
    """(stream index or None, reason) for a jump back."""
    override = ctl.override()
    if override == 'off':
        return None, 'override off'
    if override == 'auto':
        wanted, fallback = ctl.wanted(props)
        index, reason = rewind_choice(props, wanted, fallback, _language_name)
    else:
        try:
            index, reason = int(override), 'override'
        except ValueError:
            return None, 'override {!r} unknown'.format(override)
        if index not in [s.get('index') for s in props.get('subtitles') or []]:
            return None, 'override {} unknown'.format(index)
    shows = _rewind_shows(props)
    if index is not None and shows == (index, True):
        return None, 'shown'
    if index is not None and shows[1] and shows[0] is not None and not ctl.over():
        # the switch back at the end reopens the stream: picture and sound drop out (REWIND_LATER)
        return None, 'another subtitle shown'
    return index, reason


def rewind_seek(data, now, undoing, ctl):
    """Kodi's Player.OnSeek (DATA: its JSON), landed (rewind_watch), at NOW. UNDOING: the undo of a jump's own seek. Any
    seek puts back a stream waiting in REWIND_LATER, unless a run it starts takes it over."""
    with REWIND_LOCK:
        later = None
        if REWIND_LATER['index'] is not None:
            try:
                later = _rewind_later(ctl)
            except Exception as e:  # the jump goes on without the waiting stream
                ctl.log('nightcity: rewind drops the waiting stream: {!r}'.format(e))
        if not undoing:
            later = _rewind_jump(data, now, ctl, later)
        if later is not None:
            ctl.log('nightcity: rewind puts back stream {} at a seek'.format(later))
            ctl.stream(later)


def _rewind_jump(data, now, ctl, later):
    """rewind_seek for a seek of the user's; returns LATER, or None when a new run takes it over
    as its state from before."""
    player = (data or {}).get('player') or {}
    try:
        target_ms, offset_ms = _time_ms(player['time']), _time_ms(player['seekoffset'])
    except (KeyError, TypeError, AttributeError):
        return later
    target, origin = target_ms / 1000.0, (target_ms - offset_ms) / 1000.0
    if offset_ms > 0:
        if rewind_active() and target >= REWIND['end']:
            ctl.log('nightcity: rewind ends: jump forward to {:.1f} s past {:.1f} s'.format(target, REWIND['end']))
            _rewind_end(ctl, True, True)
        return later
    if not offset_ms:
        return later
    if not ctl.enabled():
        ctl.log('nightcity: rewind off')
        return later
    if -offset_ms / 1000.0 > ctl.max_secs():
        ctl.log('nightcity: rewind skipped: jump back of {:.1f} s over {} s'.format(
            -offset_ms / 1000.0, ctl.max_secs()))
        if rewind_active():
            _rewind_end(ctl, True, True)
        return later
    if rewind_active():
        REWIND['end'] = max(REWIND['end'], origin + REWIND_BUFFER)
        ctl.log('nightcity: rewind goes on until {:.1f} s'.format(REWIND['end']))
        return later
    props = ctl.props()
    index, reason = _rewind_pick(ctl, props)
    if index is None:
        ctl.log('nightcity: rewind does nothing: {}'.format(reason))
        return later
    name = next((s.get('name') or s.get('language') or '' for s in props.get('subtitles') or []
                 if s.get('index') == index), '')
    shows = _rewind_shows(props)
    before = shows if later is None else (later, False)
    ctl.log('nightcity: rewind shows stream {} ({}): {}, until {:.1f} s, before {}'.format(
        index, name, reason, origin + REWIND_BUFFER, before))
    REWIND.update(end=origin + REWIND_BUFFER, before=before, shown=shows, expected=(index, True), set_at=now,
                  matched=False, checked=now, path=ctl.path())
    _rewind_move(ctl, shows, index, True)
    return None


def rewind_tick(now, playtime, ctl):
    """Often while a run is on (seek_watch): end it once the video passes its end; let go when the
    user changes the subtitles or Kodi does not show our switch."""
    with REWIND_LOCK:
        if not rewind_active():
            return
        if REWIND['path'] and ctl.path() != REWIND['path']:  # another file or none: player_notice ends it
            return
        seen, seen_at = REWIND['seen'], REWIND['seen_at']
        REWIND.update(seen=playtime, seen_at=now)
        if playtime is not None and playtime >= REWIND['end']:
            ctl.log('nightcity: rewind ends at {:.1f} s'.format(playtime))
            # moved further than the time since the last check: a jump forward (or a fast forward),
            # seen here before Kodi reports its seek
            jump = seen is not None and (playtime - seen) - (now - seen_at) > REWIND_JUMP
            _rewind_end(ctl, True, jump)
            return
        if now - REWIND['checked'] < REWIND_CHECK:
            return
        REWIND['checked'] = now
        shows = _rewind_shows(ctl.props())
        if shows == REWIND['expected']:
            REWIND['matched'] = True
        elif REWIND['matched']:
            ctl.log('nightcity: rewind lets go: the user chose {}'.format(shows))
            _rewind_end(ctl, False)
        elif now - REWIND['set_at'] >= REWIND_APPLY:
            if shows == tuple(REWIND['shown']):
                # Kodi may still apply our queued switch: the restore queues after it and wins
                ctl.log('nightcity: rewind restores: Kodi still shows {}, not {}'.format(shows, REWIND['expected']))
                _rewind_end(ctl, True)
            else:
                ctl.log('nightcity: rewind lets go: Kodi shows {}, not {}'.format(shows, REWIND['expected']))
                _rewind_end(ctl, False)


def rewind_end(ctl, restore, at_seek=False):
    """End the run; RESTORE puts back the subtitle state from before it (AT_SEEK: _rewind_end)."""
    with REWIND_LOCK:
        _rewind_end(ctl, restore, at_seek)


def _rewind_end(ctl, restore, at_seek=False):
    """Kodi is taken to show what the run asked for (expected): a switch Kodi shows late comes
    before the restore and loses to it. So a restore where Kodi never showed the switch sends
    the stream from before again, a reopen at no gain, but the only order that wins; with off
    before, it waits in REWIND_LATER and is dropped at the next seek if the switch never came.
    AT_SEEK: the run ends at a seek, where a switch is no surprise: all goes back at once."""
    if not rewind_active():
        return
    index, enabled = REWIND['before']
    try:
        if restore:
            ctl.log('nightcity: rewind restores {}'.format(REWIND['before']))
            if at_seek:
                _rewind_move(ctl, REWIND['expected'], index, enabled)
            else:
                _rewind_back(ctl, REWIND['expected'], REWIND['path'], index, enabled)
    finally:
        _rewind_clear()


def _rewind_clear():
    REWIND.update(end=None, before=None, shown=None, expected=None, set_at=0.0, matched=False, checked=0.0,
                  path='', seen=None, seen_at=0.0)


# A stop or the next item during a run: Kodi keeps the subtitle state per file when playback stops,
# and would keep ours. The state from before goes to a file, keyed by the file's path, and is put
# back at the next start of that file (Player.OnAVStart).
def rewind_stop(ctl, stash):
    """The player stops or moves on: a run on puts its state from before into STASH (returned)
    and ends without a call; so does a stream waiting in REWIND_LATER, as off."""
    with REWIND_LOCK:
        if not rewind_active():
            index, path = REWIND_LATER['index'], REWIND_LATER['path']
            REWIND_LATER.update(path='', index=None, left=None)
            if index is None or not path:
                return stash
            ctl.log('nightcity: rewind stops with the file: keeps stream {} of {}'.format(index, path))
            return dict(stash, **{path: [index, False]})
        stash = dict(stash)
        if REWIND['path']:
            stash[REWIND['path']] = list(REWIND['before'])
            ctl.log('nightcity: rewind stops with the file: keeps {} of {}'.format(REWIND['before'], REWIND['path']))
        _rewind_clear()
    return stash


def rewind_restart(ctl, stash, path):
    """A file starts: put back the state STASH holds for PATH, as at a run's end; returns STASH
    without it."""
    if path not in stash:
        return stash
    stash = dict(stash)
    index, enabled = stash.pop(path)
    ctl.log('nightcity: rewind puts back {} for {}'.format((index, enabled), path))
    with REWIND_LOCK:
        _rewind_back(ctl, _rewind_shows(ctl.props()), path, index, bool(enabled))
    return stash


def _rewind_stash_file():
    import xbmcvfs
    folder = xbmcvfs.translatePath('special://profile/addon_data/{}/'.format(skin_id()))
    xbmcvfs.mkdirs(folder)
    return folder + 'rewind.json'


def _rewind_stash_load():
    try:
        with open(_rewind_stash_file(), encoding='utf-8') as f:
            stash = json.load(f)
    except (OSError, ValueError):
        return {}
    return stash if isinstance(stash, dict) else {}


def _rewind_stash_save(stash):
    with open(_rewind_stash_file(), 'w', encoding='utf-8') as f:
        json.dump(stash, f)


# The two picks for a jump back live in Kodi's subtitle settings (DialogSettings.xml, a block under
# Kodi's list): the dialog shows nc.rewind.row.pick and nc.rewind.row.over, these set them.
def _rewind_words():
    import xbmc
    return {key: xbmc.getInfoLabel('$LOCALIZE[{}]'.format(sid)) for key, sid in (
        ('off', 351), ('auto', 31824), ('like', 31827), ('on', 16041))}  # Off and On: Kodi's


def rewind_dialog():
    """Fill the values of the block's two rows."""
    import xbmc
    ctl, home = RewindKodi(), _home()
    props = ctl.props()
    wanted, fallback = ctl.wanted(props)
    shown, over = rewind_rows(props, _language_name, _rewind_words(), ctl.override(),
                              home.getProperty('nc.rewind.over.pick'),
                              xbmc.getCondVisibility('Skin.HasSetting(nc.rewind.over)'), wanted, fallback)
    home.setProperty('nc.rewind.row.pick', shown)
    home.setProperty('nc.rewind.row.over', over)


def rewind_pick():
    """After a jump back: choose Auto, off or a stream for this playback; Back keeps the pick."""
    import xbmc
    ctl = RewindKodi()
    props = ctl.props()
    wanted, fallback = ctl.wanted(props)
    items, preselect = rewind_choices(props, _language_name, _rewind_words(), ctl.override(), wanted, fallback)
    chosen = _select(xbmc.getInfoLabel('$LOCALIZE[31823]'), [label for _, label in items], preselect)
    if 0 <= chosen < len(items):
        _home().setProperty('nc.rewind.pick', items[chosen][0])
        xbmc.log('nightcity: rewind override set to {} in the subtitle settings'.format(items[chosen][0]),
                 xbmc.LOGINFO)
    rewind_dialog()


def rewind_over_pick():
    """Allow switching subtitles: choose the pick for this playback (rewind_over_choices); Back
    keeps it."""
    import xbmc
    home = _home()
    items = rewind_over_choices(_rewind_words(), xbmc.getCondVisibility('Skin.HasSetting(nc.rewind.over)'))
    pick = _choose(xbmc.getInfoLabel('$LOCALIZE[31825]'), items, home.getProperty('nc.rewind.over.pick'))
    if pick is not None:
        home.setProperty('nc.rewind.over.pick', pick)
        xbmc.log('nightcity: rewind over other subtitles set to {!r} in the subtitle settings'.format(pick),
                 xbmc.LOGINFO)
    rewind_dialog()


def rewind_language():
    """Subtitle language after a jump back (skin settings, Player): like the audio or like Kodi."""
    import xbmc
    current = 'kodi' if xbmc.getCondVisibility('Skin.HasSetting(nc.rewind.kodi)') else 'audio'
    items = [('audio', xbmc.getLocalizedString(31819)), ('kodi', xbmc.getLocalizedString(31820))]
    pick = _choose(xbmc.getLocalizedString(31817), items, current)
    if pick is not None:
        xbmc.executebuiltin('Skin.SetBool(nc.rewind.kodi)' if pick == 'kodi' else 'Skin.Reset(nc.rewind.kodi)')


class RewindKodi:
    """The run's view of Kodi (tests use a fake with the same methods)."""

    def enabled(self):
        import xbmc
        return not xbmc.getCondVisibility('Skin.HasSetting(nc.rewind.off)')

    def max_secs(self):
        import xbmc
        return rewind_max_values(xbmc.getInfoLabel('Skin.String(nc.rewind.max.secs)'), 0)[0]

    def props(self):
        return _rpc('Player.GetProperties', playerid=1, properties=[
            'subtitles', 'currentsubtitle', 'subtitleenabled', 'currentaudiostream'])

    def wanted(self, props):
        import xbmc
        mode = 'kodi' if xbmc.getCondVisibility('Skin.HasSetting(nc.rewind.kodi)') else 'audio'
        audio = (props.get('currentaudiostream') or {}).get('language') or ''
        setting = _rpc('Settings.GetSettingValue', setting='locale.subtitlelanguage').get('value') or ''
        return rewind_wanted(mode, audio, setting, xbmc.getLanguage(xbmc.ENGLISH_NAME), _language_name)

    def override(self):
        return _home().getProperty('nc.rewind.pick') or 'auto'

    def over(self):
        import xbmc
        return rewind_over(_home().getProperty('nc.rewind.over.pick'),
                           xbmc.getCondVisibility('Skin.HasSetting(nc.rewind.over)'))

    def stream(self, index):
        """Switch to stream INDEX; Kodi keeps the visibility. The log line is the e2e's count."""
        self.log('nightcity: rewind Player.SetSubtitle {}'.format(index))
        _rpc('Player.SetSubtitle', playerid=1, subtitle=index)

    def show(self, enabled):
        value = 'on' if enabled else 'off'
        self.log('nightcity: rewind Player.SetSubtitle {}'.format(value))
        _rpc('Player.SetSubtitle', playerid=1, subtitle=value)

    def path(self):
        import xbmc
        try:
            return xbmc.Player().getPlayingFile()
        except RuntimeError:
            return ''

    def log(self, text):
        import xbmc
        xbmc.log(text, xbmc.LOGINFO)


def segments_accept(home, sender=None):
    """SENDER, an add-on, has set the segments of the playing item: copy them for the skin, if it is
    the one named in segments.provider (None: whichever). Logs them, so a user's log tells why no
    skip button or prompt came up."""
    import xbmc
    provider = home.getProperty(SEGMENTS + '.provider')
    if sender is not None and sender != provider:
        xbmc.log('nightcity: segments from {} ignored, they are {}\'s'.format(sender, provider or 'nobody'),
                 xbmc.LOGINFO)
        return None
    kinds = []
    for kind in SEGMENT_KINDS:
        start = home.getProperty('{}.{}.start'.format(SEGMENTS, kind))
        end = home.getProperty('{}.{}.end'.format(SEGMENTS, kind))
        if start and end:
            home.setProperty('{}.{}.start'.format(SEGMENT_COPY, kind), start)
            home.setProperty('{}.{}.end'.format(SEGMENT_COPY, kind), end)
            kinds.append('{} {}-{}'.format(kind, start, end))
        else:
            home.clearProperty('{}.{}.start'.format(SEGMENT_COPY, kind))
            home.clearProperty('{}.{}.end'.format(SEGMENT_COPY, kind))
    xbmc.log('nightcity: segments of {} item {}: {}'.format(
        provider or '-', home.getProperty(SEGMENTS + '.item') or '-', ', '.join(kinds) or 'none'), xbmc.LOGINFO)
    return kinds


def segments_skin(home, skin):
    """Tell the media add-ons that SKIN shows the skip buttons of media segments itself."""
    home.setProperty(SEGMENTS_SKIN, skin)


# names a scheme shows under, where its file name is not it (Variables.xml ColourSchemeLabel)
COLOUR_NAMES = {'tokyonight': 'Tokyo Night', 'greenphosphor': 'Green Phosphor', 'amberphosphor': 'Amber Phosphor'}


def colour_choices(files, current, default_name='Default'):
    """(values, labels, index of current) of the colour schemes in the skin's colors folder, as
    Kodi's lookandfeel.skincolors names them: SKINDEFAULT for defaults.xml, else the file name.
    The labels are the names the settings show (Variables.xml ColourSchemeLabel): defaults.xml
    under the skin's own name for it (DefaultColourName, Netrunner in Nightcity)."""
    names = sorted(f[:-4] for f in files if f.endswith('.xml') and f != 'defaults.xml')
    values = ['SKINDEFAULT'] + names
    labels = [default_name] + [COLOUR_NAMES.get(n, n.capitalize()) for n in names]
    return values, labels, values.index(current) if current in values else 0


def colours():
    """Pick the colour scheme from the skin settings: Kodi keeps the choice under Interface."""
    import os
    import xbmc
    import xbmcvfs
    files = os.listdir(xbmcvfs.translatePath('special://skin/colors'))
    current = _rpc('Settings.GetSettingValue', setting='lookandfeel.skincolors')['value']
    default_name = xbmc.getInfoLabel('$VAR[DefaultColourName]') or 'Default'
    values, labels, index = colour_choices(files, current, default_name)
    chosen = _select(xbmc.getLocalizedString(14078), labels, index)
    if chosen >= 0 and values[chosen] != current:
        _rpc('Settings.SetSettingValue', setting='lookandfeel.skincolors', value=values[chosen])


TINT_ART = ['', 'soft', 'full']  # Skin.String(nc.look.tintart): off, soft, full (Variables.xml ArtTint)


def tint_art():
    """Pick how much the phosphor schemes tint the artwork (skin settings): off, soft or full."""
    import xbmc
    current = xbmc.getInfoLabel('Skin.String(nc.look.tintart)')
    labels = [xbmc.getLocalizedString(n) for n in (16039, 31789, 31788)]
    chosen = _select(xbmc.getLocalizedString(31787), labels, TINT_ART.index(current) if current in TINT_ART else 0)
    if chosen < 0:
        return
    if TINT_ART[chosen] == current:
        return
    if TINT_ART[chosen]:
        xbmc.executebuiltin('Skin.SetString(nc.look.tintart,{})'.format(TINT_ART[chosen]))
    else:
        xbmc.executebuiltin('Skin.Reset(nc.look.tintart)')
    # the cards of lists keep the colour of their layout until the skin loads anew
    xbmc.executebuiltin('ReloadSkin()')


FONT_ADDON = 'resource.font.nightcity.{}'
# the forms of the Han characters: their fontset in Font.xml, whose fonts the form's add-on brings, and name
HAN_FORMS = [('jp', 'Default', 31780), ('sc', 'Nightcity all languages SC', 31781),
             ('tc', 'Nightcity all languages TC', 31782)]


def han_form_of(font):
    """The form of the Han characters of a fontset, None for Arial, Kodi's own font. A name Font.xml
    lacks is Japanese: Kodi shows its first fontset, Default (Nightcity all languages JP was a
    fontset of its own before Default took its fonts)."""
    if font == 'Arial':
        return None
    return next((form for form, fontset, _ in HAN_FORMS if font == fontset), 'jp')


def han_form():
    """Pick the form of the Han characters (skin settings). The fontset is the whole state, Kodi
    keeps it under Interface."""
    import xbmc
    current = han_form_of(_rpc('Settings.GetSettingValue', setting='lookandfeel.font')['value'])
    forms = [form for form, _, _ in HAN_FORMS]
    heading = xbmc.getLocalizedString(31810)
    chosen = _select(heading, [xbmc.getLocalizedString(name) for _, _, name in HAN_FORMS],
                     forms.index(current) if current else 0)
    if chosen < 0 or forms[chosen] == current:
        return
    _set_han_form(forms[chosen], heading)


def _set_han_form(form, heading):
    """The fontset of a form. Its fonts come from the form's font add-on, the only one asked for:
    missing, Kodi offers to install it (InstallAddon asks and installs before it returns);
    installed but disabled, it is enabled. Without it the fontset stays as it was."""
    import xbmc
    import xbmcgui
    if not _font_addon_ready(FONT_ADDON.format(form)):
        xbmcgui.Dialog().notification(heading, xbmc.getLocalizedString(31777), xbmcgui.NOTIFICATION_WARNING)
        return
    _rpc('Settings.SetSettingValue', setting='lookandfeel.font', value=next(fontset for f, fontset, _ in HAN_FORMS if f == form))


def _font_addon_ready(addon):
    import xbmc
    try:
        details = _rpc('Addons.GetAddonDetails', addonid=addon, properties=['enabled'])
    except RuntimeError:  # not installed
        xbmc.log('nightcity: offering {} for install'.format(addon), xbmc.LOGINFO)
        xbmc.executebuiltin('InstallAddon({})'.format(addon), True)
        return xbmc.getCondVisibility('System.HasAddon({})'.format(addon))
    if not details['addon']['enabled']:
        _rpc('Addons.SetAddonEnabled', addonid=addon, enabled=True)
    return True


def search_recent(n):
    """Search again for remembered term n (1 = latest)."""
    history = _search_history()
    if 1 <= int(n) <= len(history):
        search(history[int(n) - 1])


def search_init():
    """Show the remembered terms on the search page (Home onload); keeps a running search."""
    home = _home()
    _show_search(home, home.getProperty('nc.search'), _search_history())



def home():
    """Everything Home needs when it loads, in one script run: genre tabs, the artists of the
    music videos and search history."""
    genres()
    mv_artists()
    search_init()


# Kodi restarts itself only on Windows and Linux (CoreELEC, LibreELEC, Android count as Linux)
# Kodi settings the skin sets once (skin bool that marks it done, setting, value): select opens
# the info page; chapters get thumbnails for the OSD's chapter panel
ONE_OFF = (('nc.selectaction.done', 'myvideos.selectaction', 3),
           ('nc.chapterthumbs.done', 'myvideos.extractchapterthumbs', True))


# The Home key opens Custom_1160_HomeKey (closes every dialog, then the home page). Kodi's own
# Home keys: homepage on keyboards, IR and Bluetooth remotes, rootmenu on CEC and MCE remotes.
# Global only, window sections keep theirs (the player's rootmenu opens the OSD). Kodi loads
# userdata keymaps in name order and later ones win, so the user's own come after this one.
# Home held opens Kodi's power menu, which the skin turns into its quick menu (DialogButtonMenu.xml,
# Custom_1170_QuickMenu.xml). Kodi knows long presses only in the keyboard section; with one
# mapped, a short press acts when the key is released.
HOME_KEYMAP_NAME = '0_skin.nightcity.xml'
HOME_KEYMAP = """<?xml version="1.0" encoding="UTF-8"?>
<!-- Written by the Nightcity skin (skin settings: Home key). -->
<keymap>
  <global>
    <keyboard>
      <homepage>ActivateWindow(1160)</homepage>
      <homepage mod="longpress">ActivateWindow(shutdownmenu)</homepage>
      <browser_home>ActivateWindow(1160)</browser_home>
      <browser_home mod="longpress">ActivateWindow(shutdownmenu)</browser_home>
      <!-- home alone stays FirstPage in lists (Kodi's keyboard.xml); some IR remotes send it -->
      <home mod="longpress">ActivateWindow(shutdownmenu)</home>
    </keyboard>
    <remote>
      <rootmenu>ActivateWindow(1160)</rootmenu>
    </remote>
  </global>
</keymap>
"""


# Esc on keyboards, a gamepad's back button and a right click send PreviousMenu, not Back, and
# <onback> sees only Back. On info pages these keys are Back too: for Kodi both close the page. On the library grid likewise: Back on its position bar returns to the card
# it came from. Back held on an info page goes back to
# where the browsing started (back_to_start), in the player's chapter panel and cast row to the
# player's controls: without sections of their own Kodi took the global long press there, one
# step back like a single Back. In the player's controls the keys of PreviousMenu are Back too,
# for Back in a panel goes back onto its button; held it closes the controls as it always did.
# Kodi knows long presses only in the keyboard section (CEC and MCE remotes send theirs in the
# remote section). Over the bare video (Kodi's FullscreenVideo section: no OSD, row or info page in front, those keep their sections) Back
# stops it: leaving the video stops it, Kodi left it running behind the menus. Tab (Fullscreen)
# still does; chains over the video, the chapter panel, the cast row and the fullscreen trailer
# (Back ends it, its page opens again) are dialogs or go by the player's stop. Written whatever
# the Home key setting.
BACK_KEYMAP_NAME = '0_skin.nightcity.back.xml'
BACK_KEYMAP = """<?xml version="1.0" encoding="UTF-8"?>
<!-- Written by the Nightcity skin: on info pages and the library grid the keys of PreviousMenu are Back, Back held on an info page goes back to where the browsing started, in the player's chapter panel and cast row to the player's controls; Back over the bare video stops it; on Home, info pages and the library grid the Play key starts the focused title. -->
<keymap>
  <movieinformation>
    <keyboard>
      <escape>Back</escape>
      <!-- held: back to where the browsing started (back_to_start) -->
      <backspace mod="longpress">NotifyAll(nightcity,back_to_start)</backspace>
      <browser_back mod="longpress">NotifyAll(nightcity,back_to_start)</browser_back>
      <escape mod="longpress">NotifyAll(nightcity,back_to_start)</escape>
@@PLAY_KEYBOARD@@    </keyboard>
@@PLAY_REMOTE@@    <gamepad>
      <back>Back</back>
    </gamepad>
    <mouse>
      <rightclick>Back</rightclick>
    </mouse>
  </movieinformation>
  <!-- the player's chapter panel and cast row: Back held goes to the player's controls (back_to_start).
       Esc in the chapter panel is Back: on its stand-in for the chapters button Back closes the
       OSD, as on the other buttons (VideoOSDBookmarks.xml 90) -->
  <videobookmarks>
    <keyboard>
      <escape>Back</escape>
      <backspace mod="longpress">NotifyAll(nightcity,back_to_start)</backspace>
      <browser_back mod="longpress">NotifyAll(nightcity,back_to_start)</browser_back>
      <escape mod="longpress">NotifyAll(nightcity,back_to_start)</escape>
    </keyboard>
  </videobookmarks>
  <!-- the player's controls: Back in a panel goes back onto its button (VideoOSD.xml), Esc, a
       gamepad's back and a right click too; held it closes the controls from anywhere in them,
       as before the panels had a Back -->
  <videoosd>
    <keyboard>
      <escape>Back</escape>
      <backspace mod="longpress">Dialog.Close(videoosd)</backspace>
      <browser_back mod="longpress">Dialog.Close(videoosd)</browser_back>
      <escape mod="longpress">Dialog.Close(videoosd)</escape>
    </keyboard>
    <gamepad>
      <back>Back</back>
    </gamepad>
    <mouse>
      <rightclick>Back</rightclick>
    </mouse>
  </videoosd>
  <window1141>
    <keyboard>
      <backspace mod="longpress">NotifyAll(nightcity,back_to_start)</backspace>
      <browser_back mod="longpress">NotifyAll(nightcity,back_to_start)</browser_back>
      <escape mod="longpress">NotifyAll(nightcity,back_to_start)</escape>
    </keyboard>
  </window1141>
  <window1110>
    <keyboard>
      <escape>Back</escape>
@@PLAY_KEYBOARD@@    </keyboard>
@@PLAY_REMOTE@@    <gamepad>
      <back>Back</back>
    </gamepad>
    <mouse>
      <rightclick>Back</rightclick>
    </mouse>
  </window1110>
  <home>
    <keyboard>
      <!-- held on Home's settings page: back to where the settings were opened (settings_return) -->
      <backspace mod="longpress">NotifyAll(nightcity,settings_return:backspace)</backspace>
      <browser_back mod="longpress">NotifyAll(nightcity,settings_return:browser_back)</browser_back>
      <escape mod="longpress">NotifyAll(nightcity,settings_return:escape)</escape>
@@PLAY_KEYBOARD@@    </keyboard>
@@PLAY_REMOTE@@  </home>
  <music>
    <keyboard>
      <escape>NotifyAll(nightcity,music_bar:escape)</escape>
    </keyboard>
    <gamepad>
      <back>NotifyAll(nightcity,music_bar:escape)</back>
    </gamepad>
    <mouse>
      <rightclick>NotifyAll(nightcity,music_bar:escape)</rightclick>
    </mouse>
  </music>
  <videos>
    <keyboard>
      <escape>NotifyAll(nightcity,video_bar:escape)</escape>
    </keyboard>
    <gamepad>
      <back>NotifyAll(nightcity,video_bar:escape)</back>
    </gamepad>
    <mouse>
      <rightclick>NotifyAll(nightcity,video_bar:escape)</rightclick>
    </mouse>
  </videos>
  <!-- over the bare video Back stops it (Kodi: Fullscreen, the video ran on behind the menus),
       through the skin (Custom_1158_PlayerBack.xml): less than 3 s after a jump it goes back to
       where the jump started instead (seek_undo);
       held it stops as in Kodi, escape too (Kodi: Back held, out of the video). With the player
       keys switched on (PLAYER_KEYS) also Up, Down and OK -->
  <fullscreenvideo>
    <keyboard>
      <backspace>ActivateWindow(1158)</backspace>
      <browser_back>ActivateWindow(1158)</browser_back>
      <escape>ActivateWindow(1158)</escape>
      <escape mod="longpress">Stop</escape>
@@KEYBOARD@@    </keyboard>
    <remote>
      <back>ActivateWindow(1158)</back>
@@REMOTE@@    </remote>
  </fullscreenvideo>
  <!-- live TV has a section of its own in Kodi's keymaps, before the video's: Up and
       Down do nothing there. Down as over a video, Up the channels. OK opens the OSD on a
       keyboard; a remote's OK is not in it and would be the video's (pause) -->
  <fullscreenlivetv>
    <keyboard>
      <up>ActivateWindow(pvrosdchannels)</up>
      <down>OSD</down>
    </keyboard>
    <remote>
      <up>ActivateWindow(pvrosdchannels)</up>
      <down>OSD</down>
      <select>OSD</select>
    </remote>
  </fullscreenlivetv>
@@SETTINGS@@</keymap>
"""


# Kodi's settings windows: Back held goes back to where the quick menu's settings link was chosen
# (settings_return), however deep in them
SETTINGS_WINDOWS = ('settings', 'systemsettings', 'servicesettings', 'playersettings', 'mediasettings',
                    'interfacesettings', 'pvrsettings', 'gamesettings', 'profiles', 'skinsettings', 'systeminfo',
                    'addonbrowser', 'addonsettings', 'addoninformation', 'eventlog')
# the Play key on cards and info pages (play_key, PLAY_KEYS): Kodi's keyboard.xml and remote.xml
# map them in their global sections, so these window sections win
BACK_KEYMAP = BACK_KEYMAP.replace('@@PLAY_KEYBOARD@@', ''.join(
    '      <{0}>NotifyAll(nightcity,play_key:{1})</{0}>\n'.format(button, key) for button, key in PLAY_KEYS['keyboard']))
BACK_KEYMAP = BACK_KEYMAP.replace('@@PLAY_REMOTE@@', '    <remote>\n' + ''.join(
    '      <{0}>NotifyAll(nightcity,play_key:{1})</{0}>\n'.format(button, key) for button, key in PLAY_KEYS['remote'])
    + '    </remote>\n')
BACK_KEYMAP = BACK_KEYMAP.replace('@@SETTINGS@@', ''.join(
    '  <{0}>\n    <keyboard>\n'
    '      <backspace mod="longpress">NotifyAll(nightcity,settings_return:backspace)</backspace>\n'
    '      <browser_back mod="longpress">NotifyAll(nightcity,settings_return:browser_back)</browser_back>\n'
    '      <escape mod="longpress">NotifyAll(nightcity,settings_return:escape)</escape>\n'
    '    </keyboard>\n  </{0}>\n'.format(window) for window in SETTINGS_WINDOWS))

# The player keys, always on: over the bare video Down opens the
# OSD, OK pauses (which shows the OSD once) and Up does nothing; Up on the OSD's play controls
# closes it again (VideoOSD.xml 600). Kodi skips a chapter with Up and Down, easily pressed by
# mistake; the other chapter keys stay: Page up/down (a remote's channel keys), next and previous.
# Held, Up and Down keep Kodi's audio and subtitle switch and OK its play/pause.
PLAYER_KEYS = ('<up>noop</up>', '<down>OSD</down>', '<return>Pause</return>', '<enter>Pause</enter>')
PLAYER_KEYS_REMOTE = ('<up>noop</up>', '<down>OSD</down>', '<select>Pause</select>')


def back_keymap(player_keys=False):
    """BACK_KEYMAP, with the player keys when PLAYER_KEYS is on."""
    def lines(keys):
        return ''.join('      {}\n'.format(key) for key in keys) if player_keys else ''
    return BACK_KEYMAP_TEMPLATE.replace('@@KEYBOARD@@', lines(PLAYER_KEYS)).replace('@@REMOTE@@', lines(PLAYER_KEYS_REMOTE))


BACK_KEYMAP_TEMPLATE = BACK_KEYMAP
BACK_KEYMAP = back_keymap()

# what Kodi's own keymap does with Back held (keyboard.xml), where the skin has no way back
KODI_BACK_HELD = {'escape': 'Action(Back)', 'browser_back': 'ActivateWindow(Home)'}
SETTINGS_PAGE = 'Window.IsActive(home)'
SETTINGS_PAGE_SHOWN = 'String.IsEqual(Window(Home).Property(nc.page),system)'


def settings_return(key):
    """Back held in Kodi's settings, or Back on Home's settings page: back to where the quick menu's
    settings link was chosen (nc.settings.from, the link sets it from SettingsFrom in
    Variables.xml): a page of Home and its focus, the library window, a folder of the video or
    music window, or the video playing, with the album, artist, movie or episode page that was
    open over it (nc.settings.info). Kodi forgets its windows on the way there
    (Custom_1160_HomeKey.xml), so the skin keeps the way. Without one, and on Home's other pages,
    what Kodi does with KEY held."""
    import xbmc
    home = _home()
    origin = home.getProperty('nc.settings.from')
    on_home = xbmc.getCondVisibility(SETTINGS_PAGE)
    if not origin or (on_home and not xbmc.getCondVisibility(SETTINGS_PAGE_SHOWN)):
        if on_home and key == 'backspace':
            xbmc.executebuiltin('ActivateWindow(ShutdownMenu)')
        elif key in KODI_BACK_HELD:
            xbmc.executebuiltin(KODI_BACK_HELD[key])
        return
    item = home.getProperty('nc.settings.info')
    home.clearProperty('nc.settings.from')
    home.clearProperty('nc.settings.info')
    kind, _, rest = origin.partition('|')
    xbmc.executebuiltin('Dialog.Close(all,true)')
    if kind == 'home':
        page, _, focus = rest.partition('|')
        xbmc.executebuiltin('ActivateWindow(home)')
        if page:
            xbmc.executebuiltin('SetProperty(nc.page,{},home)'.format(page))
        if focus:
            xbmc.executebuiltin('SetFocus({})'.format(focus))
        ready = 'Window.IsActive(home)'
    elif kind == 'library':
        xbmc.executebuiltin('SetProperty(nc.library,{},home)'.format(rest or 'movies'))
        xbmc.executebuiltin('ActivateWindow(1110)')
        ready = 'Window.IsActive(1110)'
    elif kind in ('videos', 'music'):
        xbmc.executebuiltin('ActivateWindow({},"{}",return)'.format(kind.capitalize(), rest))
        ready = 'Window.IsActive({})'.format(kind)
    elif kind == 'player' and xbmc.getCondVisibility('Player.HasVideo'):
        xbmc.executebuiltin('ActivateWindow(fullscreenvideo)')
        return
    else:
        xbmc.executebuiltin('ActivateWindow(home)')
        return
    settings_return_info(item, ready)


# info pages the settings can go back to (nc.settings.info: "dbtype|dbid", DialogMusicInfo.xml and
# DialogVideoInfo.xml note theirs as they open); a TMDb title or a chain has no way back to it
SETTINGS_INFO = {'album': 'music', 'artist': 'music', 'movie': 'video', 'episode': 'video'}


def settings_return_info(item, ready):
    """The info page the settings were opened over, opened again once the window under it is
    back (READY)."""
    kind, _, dbid = item.partition('|')
    if SETTINGS_INFO.get(kind) is None or not dbid.isdigit():
        return
    _wait(ready + ' + !Window.IsActive(1160) + !System.HasActiveModalDialog', 5.0)
    if SETTINGS_INFO[kind] == 'music':
        music_info(kind, dbid)
    elif kind == 'movie':
        info('movie', dbid)
    else:
        _episode_info(int(dbid))


def settings_open():
    """The quick menu's settings link (QuickMenuBody), which noted the info page under the menu
    (nc.settings.info): note the way back while the window under the menu still answers
    (SettingsFrom in Variables.xml), then the settings page of Home. The menu as a dialog over
    Home (under an info page) takes Home's focus from the window itself: nc.quick.from is where
    Home's own quick menu panel was entered from, not the focus of a page under a dialog, and
    the settings page moves the focus away."""
    import xbmc
    import xbmcgui
    home = _home()
    origin = xbmc.getInfoLabel('$VAR[SettingsFrom]')
    if origin.startswith('home|') and xbmc.getCondVisibility('Window.IsActive(1170)'):
        page = origin.split('|')[1]
        try:
            focus = xbmcgui.Window(10000).getFocusId()
        except Exception:  # no control of Home has the focus
            focus = 0
        origin = 'home|{}|{}'.format(page, focus or '')
    home.setProperty('nc.settings.from', origin)
    xbmc.executebuiltin('Dialog.Close(1170,true)')
    xbmc.executebuiltin('SetProperty(nc.go,system,home)')
    xbmc.executebuiltin('ActivateWindow(1160)')


# The keymaps of skin.retrowave, the skin's name before 0.4.45
OLD_KEYMAP_NAMES = ('0_skin.retrowave.xml', '0_skin.retrowave.back.xml')


def write_keymap(path, text):
    """Write `text` to the keymap file `path`, or remove it when `text` is None; True when the
    file changed."""
    import os
    current = None
    if os.path.exists(path):
        with open(path) as f:
            current = f.read()
    if text is None:
        if current is None:
            return False
        os.remove(path)
        return True
    if current == text:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)
    return True


def write_home_keymap(path, off):
    """Write the Home key keymap to `path`, or remove it when `off`; True when the file changed."""
    return write_keymap(path, None if off else HOME_KEYMAP)


def home_keymap():
    """Write the skin's keymaps, the Home key's and the back keymap with the player keys, and
    remove the keymaps of skin.retrowave; Kodi reloads its keymaps on a change. Always on: the
    settings that switched them off (nc.homekey.off, nc.osd.keys.off) are gone, as a mix of
    Kodi's keys and the skin's own navigation was worse than either."""
    import os
    import xbmc
    import xbmcvfs
    folder = xbmcvfs.translatePath('special://profile/keymaps/')
    changed = write_home_keymap(os.path.join(folder, HOME_KEYMAP_NAME), False)
    changed = write_keymap(os.path.join(folder, BACK_KEYMAP_NAME), back_keymap(True)) or changed
    for name in OLD_KEYMAP_NAMES:
        changed = write_keymap(os.path.join(folder, name), None) or changed
    if changed:
        xbmc.executebuiltin('Action(reloadkeymaps)')


def remove_keymaps():
    """Remove the skin's keymaps, for a skin without this script: its Home key would open a window
    that skin lacks (1160), and Back over the video would stop it."""
    import os
    import xbmc
    import xbmcvfs
    folder = xbmcvfs.translatePath('special://profile/keymaps/')
    changed = False
    for name in (HOME_KEYMAP_NAME, BACK_KEYMAP_NAME):
        changed = write_keymap(os.path.join(folder, name), None) or changed
    if changed:
        xbmc.executebuiltin('Action(reloadkeymaps)')


# The skin was skin.retrowave before 0.4.45: Kodi keeps skin settings per add-on id
OLD_SETTINGS = 'special://profile/addon_data/skin.retrowave/settings.xml'


def old_settings_builtins(text):
    """Builtins that set the skin.retrowave settings in TEXT (its settings.xml) on this skin:
    rw.* become nc.*, unset ones stay at their default."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    builtins = []
    for setting in root.iter('setting'):
        name, value = setting.get('id', ''), setting.text or ''
        if name.startswith('rw.'):
            name = 'nc.' + name[3:]
        if setting.get('type') == 'bool' and value == 'true':
            builtins.append('Skin.SetBool({})'.format(name))
        elif setting.get('type') == 'string' and value:
            builtins.append('Skin.SetString({},"{}")'.format(
                name, value.replace('\\', '\\\\').replace('"', '\\"')))
    return builtins


def take_old_settings():
    """Once: the settings of skin.retrowave, if it ran in this profile."""
    import xbmc
    import xbmcvfs
    if xbmc.getCondVisibility('Skin.HasSetting(nc.migrated)'):
        return
    try:
        with open(xbmcvfs.translatePath(OLD_SETTINGS), encoding='utf-8') as f:
            text = f.read()
    except OSError:
        text = ''
    for builtin in old_settings_builtins(text):
        xbmc.executebuiltin(builtin)
    xbmc.executebuiltin('Skin.SetBool(nc.migrated)')


def drop_unwatched():
    """Once: the slots of the dropped section Unwatched (unwatched_writes)."""
    import xbmc
    if xbmc.getCondVisibility('Skin.HasSetting(nc.migrated.unwatched)'):
        return
    for page in CATALOGUE:
        raw = [(xbmc.getInfoLabel('Skin.String(nc.{}.slot{})'.format(page, n)),
                xbmc.getInfoLabel('Skin.String(nc.{}.slot{}.opt)'.format(page, n))) for n in range(1, SLOTS + 1)]
        for n, (key, opt) in sorted(unwatched_writes(page, raw).items()):
            xbmc.executebuiltin('Skin.SetString(nc.{}.slot{},{})'.format(page, n, key))
            xbmc.executebuiltin('Skin.SetString(nc.{}.slot{}.opt,{})'.format(page, n, opt))
    xbmc.executebuiltin('Skin.SetBool(nc.migrated.unwatched)')


# --- what's new -------------------------------------------------------------------------------
# The first Kodi start after an update shows the news of the versions since the one last seen
# (Custom_1180_News.xml), a second after the Startup screen handed over to Home (Timers.xml
# nc_news). An update from the add-on manager reloads the skin without the Startup screen, so
# its news wait for the next start. The skin settings show all news (news:all).

NEWS_ENTRY = re.compile(r'^(\d+(?:\.\d+)+) - ')
NEWS_WINDOW = 1180


def version_key(version):
    """(0, 4, 106) of 0.4.106, also of a beta such as 0.4.106~beta17."""
    base = re.split(r'[~+-]', (version or '').strip(), maxsplit=1)[0]
    try:
        return tuple(int(part) for part in base.split('.'))
    except ValueError:
        return ()


def news_entries(news):
    """[(version, [paragraph, ...])] of an add-on's news: a version starts a line ("0.4.105 -
    ..."), the lines after it without one are further paragraphs of it."""
    entries = []
    for line in news.replace('\r', '').replace('\n', '[CR]').split('[CR]'):
        line = line.strip()
        match = NEWS_ENTRY.match(line)
        if match:
            entries.append((match.group(1), [line[match.end():].strip()]))
        elif line and entries:
            entries[-1][1].append(line)
    return entries


def news_since(entries, seen, current):
    """The entries after the version SEEN up to CURRENT, newest first: whoever skipped versions
    gets them all. Without SEEN only the newest."""
    now = version_key(current)
    entries = sorted((e for e in entries if version_key(e[0]) <= now), key=lambda e: version_key(e[0]), reverse=True)
    if not seen:
        return entries[:1]
    last = version_key(seen)
    return [e for e in entries if version_key(e[0]) > last]


def news_text(entries):
    """The text of the news dialog: each version in pink, its paragraphs under it."""
    return '[CR][CR]'.join('[COLOR accent]{}[/COLOR][CR]{}'.format(version, '[CR]'.join('• ' + p for p in paragraphs))
                           for version, paragraphs in entries)


def _skin_news():
    """(name, version, news) of the active skin's addon.xml."""
    import xbmcvfs
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(xbmcvfs.translatePath('special://skin/addon.xml')).getroot()
    except (OSError, ET.ParseError):
        return '', '', ''
    news = root.find('.//news')
    return root.get('name', ''), root.get('version', ''), (news.text or '') if news is not None else ''


def _news_show(name, version, entries, mode):
    home = _home()
    home.setProperty('nc.news.kicker', '{} {}'.format(name, version).strip())
    home.setProperty('nc.news.text', news_text(entries))
    home.setProperty('nc.news.mode', mode)


def news_at_start(known):
    """At Kodi's start: remember the version, and line up the news since the one seen before
    (nc.news.pending, Timers.xml nc_news opens the dialog). KNOWN: the skin ran before, so a
    first start without a version seen is an update from a version without news, not a new
    install, and shows the newest news."""
    import xbmc
    name, version, news = _skin_news()
    if not version:
        return
    seen = xbmc.getInfoLabel('Skin.String(nc.news.seen)')
    if seen != version:
        xbmc.executebuiltin('Skin.SetString(nc.news.seen,{})'.format(version))
    if xbmc.getCondVisibility('Skin.HasSetting(nc.news.off)') or (not seen and not known):
        return
    entries = news_since(news_entries(news), seen, version)
    if entries:
        _news_show(name, version, entries, 'start')
        _home().setProperty('nc.news.pending', '1')


def news(mode='all'):
    """All news, from the skin settings."""
    import xbmc
    name, version, text = _skin_news()
    _news_show(name, version, news_entries(text), mode)
    xbmc.executebuiltin('ActivateWindow({})'.format(NEWS_WINDOW))


# --- the tour (Custom_1120_Onboarding.xml) ------------------------------------------------------
# Skin.String(nc.onboard): empty (never seen), pending (lined up, or opened and never answered),
# later (Remind me later, or closed without a choice), done (Done or Skip tour).

ONBOARD_WINDOW = 1120
# The tour can be switched off here. Off, the state is left alone, so a tour switched on again
# still shows to everyone who never saw one.
ONBOARD_ON = True


def onboard_at_start(state):
    """(state, show) at the start of the service: the tour shows until it is done. An empty state
    is a new install, a new profile, or an update from a version without the tour: all get it."""
    if state == 'done':
        return 'done', False
    return 'pending', True


def onboard_start():
    """Line up the tour (nc.onboard.pending, Timers.xml nc_onboard opens it a second after Home).
    In the service, not in startup(): a new install from the add-on manager switches the skin
    while Kodi runs and runs no startup(). The state is stored at once, so a tour put off stays
    put off whatever startup() sets afterwards."""
    import xbmc
    if not ONBOARD_ON:
        return
    state = xbmc.getInfoLabel('Skin.String(nc.onboard)')
    after, show = onboard_at_start(state)
    if after != state:
        xbmc.executebuiltin('Skin.SetString(nc.onboard,{})'.format(after))
    if show:
        _home().setProperty('nc.onboard.pending', '1')


def onboard():
    """The tour from the skin settings: Close in place of Remind me later and Skip tour, the
    state stays as it is."""
    import xbmc
    if not ONBOARD_ON:
        return
    _home().setProperty('nc.onboard.mode', 'settings')
    xbmc.executebuiltin('ActivateWindow({})'.format(ONBOARD_WINDOW))


def onboard_skipped():
    """Skip tour: say where the tour is from now on."""
    import xbmc
    import xbmcgui
    # the way there from the labels of the skin settings, as they read
    where = xbmc.getInfoLabel('$LOCALIZE[31751] $LOCALIZE[31726] › $LOCALIZE[31740].')
    xbmcgui.Dialog().notification(xbmc.getInfoLabel('$LOCALIZE[31750]'), where,
                                  xbmcgui.NOTIFICATION_INFO, 8000)


def startup():
    """One-off settings, then nc.startup.ready: the Startup screen hands over to Home once it is
    set (nc_startup timer). The service runs this first, then listens for the skin."""
    import xbmc
    try:
        # before the one-offs: a skin that ran before has set them
        known = xbmc.getCondVisibility('Skin.HasSetting(nc.migrated.unwatched)')
        try:
            news_at_start(known)
        except Exception as e:  # the news must not hold up the start
            xbmc.log('nightcity: news failed: {!r}'.format(e), xbmc.LOGERROR)
        take_old_settings()
        drop_unwatched()
        custom_limit_defaults()
        for done, setting, value in ONE_OFF:
            if xbmc.getCondVisibility('Skin.HasSetting({})'.format(done)):
                continue
            _rpc('Settings.SetSettingValue', setting=setting, value=value)
            xbmc.executebuiltin('Skin.SetBool({})'.format(done))
        home_keymap()
    finally:
        _home().setProperty('nc.startup.ready', '1')


# --- music ------------------------------------------------------------------------------------

MUSIC_ITEMS = {'album': 'albumid', 'artist': 'artistid', 'song': 'songid'}
MUSIC_INFO_PATHS = {'album': 'musicdb://albums/{}/', 'artist': 'musicdb://artists/{}/'}


def _music_id(dbid):
    try:
        number = int(dbid)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def music_queue_item(kind, dbid):
    """The Playlist.Add item of a library album, artist (all its songs) or song, else None."""
    number = _music_id(dbid)
    return {MUSIC_ITEMS[kind]: number} if kind in MUSIC_ITEMS and number else None


def music_start_position(position):
    """Playlist position (from 0) of the list position the skin sends (Container.CurrentItem,
    from 1); the first track when it is missing."""
    try:
        return max(int(position) - 1, 0)
    except ValueError:
        return 0


def music_info_path(kind, dbid):
    """The musicdb path Kodi's music info dialog takes the album or artist from, else None."""
    number = _music_id(dbid)
    return MUSIC_INFO_PATHS[kind].format(number) if kind in MUSIC_INFO_PATHS and number else None


def music_play(kind, dbid, position='1'):
    """Play an album (an artist: all its songs) from the track at POSITION of the info page's
    list and show the player screen. Kodi's play button (8) only plays from the first track.
    Started on an album or artist page, Back on the player screen opens that page again
    (music_back); started elsewhere (the Music page) it lands where Kodi was."""
    import xbmc
    item = music_queue_item(kind, dbid)
    if item is None:
        return
    home = _home()
    if xbmc.getCondVisibility('Window.IsActive(musicinformation)'):
        home.setProperty(MUSIC_BACK, '{}:{}'.format(kind, dbid))
    else:
        home.clearProperty(MUSIC_BACK)
    xbmc.executebuiltin('Dialog.Close(musicinformation,true)')
    _rpc('Playlist.Clear', playlistid=0)
    _rpc('Playlist.Add', playlistid=0, item=item)
    _rpc('Player.Open', item={'playlistid': 0, 'position': music_start_position(position)})
    xbmc.executebuiltin('ActivateWindow(visualisation)')


MUSIC_BACK = 'nc.music.back'  # the album or artist page music was started on: kind:dbid
MUSIC_START = 3.0  # s from a cleared music queue to the playback that counts as started anew


class MusicStart:
    """Tells a new music playback from the next track of the queue: Kodi fills the music queue
    anew before it plays something new (the library, Kodi's own play buttons, music_play): it
    clears it (no notice when it was empty) and adds from position 0. Not before the next
    track."""

    def __init__(self):
        self.cleared = None

    def notice(self, method, data, now):
        """True when METHOD (a Kodi notification with DATA, a dict) starts music anew."""
        if data.get('playlistid') == 0 and (method == 'Playlist.OnClear' or (
                method == 'Playlist.OnAdd' and data.get('position') == 0)):
            self.cleared = now
            return False
        if method == 'Player.OnPlay' and (data.get('player') or {}).get('playerid') == 0:
            started = self.cleared is not None and now - self.cleared <= MUSIC_START
            self.cleared = None
            return started
        return False


def now_playing():
    """Show the player screen for music that just started (the library, Kodi's play button on a
    song page). Started from the library, Back on it goes back there (Kodi's window before)."""
    import xbmc
    # Kodi tells of the playback before the player has it
    if not _wait('Player.HasAudio', 5.0) or xbmc.getCondVisibility(
            'Window.IsActive(visualisation) | Player.HasVideo'):
        return
    if xbmc.getCondVisibility('Window.IsActive(musicinformation)'):
        xbmc.executebuiltin('Dialog.Close(musicinformation,true)')
    _home().clearProperty(MUSIC_BACK)
    # Kodi ignores the window while its busy dialog is up (a stream starting)
    _wait('!Window.IsActive(busydialog) + !Window.IsActive(busydialognocancel)', 10.0)
    xbmc.executebuiltin('ActivateWindow(visualisation)')


class Debounce:
    """Runs ACTION once a burst of changes is over (DELAY s without a new one): Kodi tells of
    every item it adds to a queue on its own."""

    def __init__(self, action, delay=0.5):
        self.action, self.delay, self.count = action, delay, 0

    def changed(self):
        import threading
        self.count += 1
        timer = threading.Timer(self.delay, self._fire, args=(self.count,))
        timer.daemon = True
        timer.start()

    def _fire(self, count):
        if count == self.count:
            self.action()


class MenuRight:
    """Right in a dialog that Right opened from the context menu (nc.menu.held, DialogContextMenu.xml).
    The key may still be held, so the skin does not act on it and tells here. A held key repeats: one
    press with none after it for QUIET s is a new one, and Right is sent again without the lock. A
    press sooner after the dialog opened than anyone reacts (REACT s) is the last one of a held key."""
    QUIET, REACT = 0.25, 0.2

    def __init__(self):
        self.since, self.presses = 0, 0
        self.settle = Debounce(self._settled, self.QUIET)

    def opened(self):
        import time
        self.since, self.presses = time.monotonic(), 0

    def pressed(self):
        import time
        self.presses += 1 if self.presses or time.monotonic() - self.since >= self.REACT else 2
        self.settle.changed()

    def _settled(self):
        import xbmc
        presses, self.presses = self.presses, 0
        if presses == 1 and xbmc.getCondVisibility('Window.IsActive(selectdialog) | Window.IsActive(contextmenu)'):
            _home().clearProperty('nc.menu.held')
            xbmc.executebuiltin('Action(Right)')


MUSIC_QUEUE_ALBUM = 'nc.music.queue.album'  # set while the music queue holds one album
MUSIC_QUEUE_LISTS = ('700', '701')  # the music OSD's queue: cards, lines
_music_queue_lock = threading.Lock()  # music_queue runs in several threads


def queue_one_album(items):
    """True when the queue ITEMS (Playlist.GetItems with albumid) all come from one album."""
    albums = {item.get('albumid') for item in items}
    return len(albums) == 1 and bool(albums.pop())


def music_queue():
    """Note whether the music queue holds one album (MUSIC_QUEUE_ALBUM): the OSD shows its
    tracks as lines then, else cards with covers. On every change of the queue (the service)."""
    # one at a time: a thread that read the queue before a change must not write after one that
    # read it since
    with _music_queue_lock:
        try:
            items = _rpc('Playlist.GetItems', playlistid=0, properties=['albumid']).get('items') or []
        except RuntimeError:
            items = []
        home = _home()
        if queue_one_album(items):
            home.setProperty(MUSIC_QUEUE_ALBUM, '1')
        else:
            home.clearProperty(MUSIC_QUEUE_ALBUM)


def queue_move(playing, current):
    """The Control.Move step that takes a list from item CURRENT (from 1) to the PLAYING
    position (from 0), or 0."""
    try:
        return int(playing) + 1 - int(current)
    except (TypeError, ValueError):
        return 0


def music_queue_select():
    """The music OSD opened (MusicOSD.xml onload): put the queue's cursor on the playing track,
    without the focus (the buttons keep it), once the shown list is in."""
    import xbmc
    music_queue()
    if not _wait('Integer.IsGreater(Container(700).NumItems,0) | Integer.IsGreater(Container(701).NumItems,0)', 3.0):
        return
    try:
        playing = _rpc('Player.GetProperties', playerid=0, properties=['position'])['position']
    except (RuntimeError, KeyError):
        return
    for list_id in MUSIC_QUEUE_LISTS:
        current = xbmc.getInfoLabel('Container({}).CurrentItem'.format(list_id))
        step = queue_move(playing, current) if current else 0
        if step:
            xbmc.executebuiltin('Control.Move({},{})'.format(list_id, step))


def music_back():
    """The player screen closed (MusicVisualisation.xml onunload): when its music was started on
    an album or artist page, open that page again over the window below."""
    home = _home()
    point = home.getProperty(MUSIC_BACK)
    home.clearProperty(MUSIC_BACK)
    kind, _, dbid = point.partition(':')
    if music_info_path(kind, dbid) is None:
        return
    if not _wait('!Window.IsActive(visualisation) + [Window.IsActive(home) | Window.IsActive(music)]'
                 ' + !System.HasActiveModalDialog', 3.0):
        _log('music_back: no way back to the {} page {}'.format(kind, dbid))
        return
    music_info(kind, dbid)


def music_goto(position):
    """Jump to the track at POSITION (from 1) of the playing queue (the OSD's up next row)."""
    _rpc('Player.GoTo', playerid=0, to=music_start_position(position))


MUSIC_DETAILS = {'album': ('AudioLibrary.GetAlbumDetails', 'albumid'),
                 'artist': ('AudioLibrary.GetArtistDetails', 'artistid')}


def music_info(kind, dbid):
    """Replace the open music info page with the one of a library album or artist: Action(Info)
    on the info page closes it instead. Kodi takes the item from the musicdb path."""
    import xbmc
    import xbmcgui
    path = music_info_path(kind, dbid)
    if path is None:
        return
    item = xbmcgui.ListItem(path=path)
    item.setIsFolder(True)
    item.getMusicInfoTag()
    # Kodi loads the tags from the path but not the art (the backdrop: the artist's fanart)
    method, key = MUSIC_DETAILS[kind]
    try:
        item.setArt(_rpc(method, properties=['art'], **{key: int(dbid)})[kind + 'details'].get('art', {}))
    except (RuntimeError, KeyError):
        pass
    xbmc.executebuiltin('Dialog.Close(musicinformation,true)')
    _wait('!Window.IsActive(musicinformation)', 2.0)
    xbmcgui.Dialog().info(item)


# --- ratings kept per title -------------------------------------------------------------------
# TMDb Helper fetches ratings for the item of TMDbHelper.WidgetContainer and lets go of it when
# that goes. On Home the service points it at the hero's spotlight (9000 home, 9003 movies, 9001 shows),
# wherever the cursor is, unless "Ratings only on title pages" (nc.ratings.titleonly) keeps it off
# spotlight and rows; an
# episode's info page points it at its episode list itself (DialogVideoInfo.xml, 5100). The
# service keeps what TMDb Helper fetched per title for the session and shows the kept ratings of
# the item on screen in nc.kept.<container>.* (any other info page: nc.kept.info.*), which the ratings line reads: they stay once
# fetched, also when the spotlight or the list comes back to a title. While the hero follows a
# row title (FollowHero, group 9302) the kept ratings of the focused card go to nc.kept.follow.*:
# with an empty WidgetContainer TMDb Helper does not look at Home's items at all, so it is pointed
# at the row once the cursor stood still on the card for FOLLOW_SETTLE s and let go of it when
# the ratings are kept or the cursor moves on, so a move along the row costs no request. While a video plays it
# keeps TMDb Helper's player ratings (TMDbHelper.Player.*) the same way in nc.kept.player.*.

HERO_SOURCES = ('IMDb_Rating', 'Top250', 'TMDb_Rating', 'RottenTomatoes_Rating', 'RottenTomatoes_UserMeter',
                'MetaCritic_Rating', 'Trakt_Rating', 'Letterboxd_Rating', 'MDBList_Rating')
# kept with the ratings: a movie page's budget and box office (DialogVideoInfo.xml)
DETAIL_SOURCES = ('Budget', 'Revenue')
# for an episode TMDb Helper gives these for the episode itself, the others are the show's
EPISODE_SOURCES = ('IMDb_Rating', 'Trakt_Rating')
HERO_STABLE = 0.8  # s TMDb Helper's ratings stay before they count: they lag behind its title
HERO_POLL = 0.25  # s between two looks
HERO_PROPS = 'nc.kept.{}.{}'
# container of the spotlight, the group on screen with its hero (Includes_Home.xml MovieHeroBody, ShowHero)
HEROES = (('9000', '9304'), ('9003', '9305'), ('9001', '9306'))
# the group of the hero while it follows a row title, where its ratings go
FOLLOW_GROUP = '9302'
# a still spotlight shows the title of a row (Includes_Sections.xml PeekHeroes): the group of
# slot n is base + n, its row list is the page's row id; the same ratings as a card
PEEK_GROUPS = tuple((str(base + n), '{}0{}'.format(row, n)) for base, row in ((93600, 92), (93700, 94), (93800, 95))
                    for n in range(1, SLOTS + 1))
PEEK_SHOWN = ' | '.join('Control.IsVisible({})'.format(group) for group, _ in PEEK_GROUPS)
FOLLOW_KEPT = 'follow'
FOLLOW_SETTLE = 1.5  # s the cursor stands on a card before TMDb Helper looks it up
FOLLOW_EMPTY = 5.0  # s it stays pointed at a card without ratings: its poller may be in another lookup
FOLLOW_ROW = 'System.CurrentControlId'
# what names a title: (property name, ListItem info); the last one guards the line
HERO_KEY = (('dbtype', 'DBType'), ('dbid', 'DBID'))
EPISODE_KEY = (('label', 'Label'), ('season', 'Season'), ('episode', 'Episode'))
# a card without a library id (TMDb Helper's own lists, Trending)
CARD_KEY = (('dbtype', 'DBType'), ('year', 'Year'), ('label', 'Label'))
HERO_ON_HOME = 'Window.IsActive(home)'
HERO_DIALOG = 'System.HasActiveModalDialog'
HERO_SHOWN = 'Control.IsVisible({})'
HERO_TITLE_ONLY = 'Skin.HasSetting(nc.ratings.titleonly)'
INFO_EPISODES = ('Window.IsActive(movieinformation) + '
                 'String.IsEqual(Window(movieinformation).Property(TMDbHelper.WidgetContainer),5100)')
# any other title's page: its own item, kept under INFO_KEPT; a dialog over the page has another ListItem
INFO_PAGE = 'Window.IsModalDialogTopmost(movieinformation)'
INFO_KEPT = 'info'
# the player: TMDb Helper sets TMDbHelper.Player.* for a movie or an episode once it has started;
# kept for what plays (title and file, the file guards the line) in nc.kept.player.*
PLAYER_VIDEO = 'Player.HasVideo'
PLAYER_KEY = (('title', 'VideoPlayer.Title'), ('file', 'Player.FilenameAndPath'))
PLAYER_INFO = ('DBType', 'Title', 'TVShowTitle', 'Season', 'Episode', 'imdb_id')
PLAYING_INFO = ('Title', 'TVShowTitle', 'Season', 'Episode', 'IMDBNumber')


def episode_ratings(props):
    """The ratings of an episode from TMDb Helper's properties PROPS ({name: value}): IMDb and
    Trakt as they are, TMDb from the episode's own vote (Rating, one decimal); the others are
    the show's and stay out."""
    ratings = {s: props.get(s, '') if s in EPISODE_SOURCES else '' for s in HERO_SOURCES}
    try:
        ratings['TMDb_Rating'] = '{:.1f}'.format(float(props.get('Rating') or ''))
    except ValueError:
        pass
    return ratings


class HeroRatings:
    """The ratings TMDb Helper fetched, kept per title: a key of (name, value) pairs."""

    def __init__(self):
        self.cache = {}
        self.pending = None  # (key, ratings, since)
        self.shown = {}  # container -> (key, what nc.kept.<container>.* hold now)
        self.card = None  # the card the hero follows: (row, dbtype, dbid, label)
        self.card_since = 0.0
        self.card_asked = None  # when TMDb Helper was pointed at it during this stand
        self.reloads = 0

    def seen(self, key, ratings, now):
        """TMDb Helper is done with title KEY and has RATINGS ({source: value}); None: busy or on
        another title. True when they are kept: they stayed HERO_STABLE s, and the title had none
        kept yet (or only empty ones), so the line does not swap its content."""
        if key is None:
            self.pending = None
            return False
        if self.pending is None or self.pending[:2] != (key, ratings):
            self.pending = (key, ratings, now)
            return False
        if now - self.pending[2] < HERO_STABLE:
            return False
        old = self.cache.get(key)
        if old is not None and (any(old.values()) or not any(ratings.values())):
            return False
        self.cache[key] = dict(ratings)
        return True

    def changes(self, container, key):
        """[(property, value)] that make nc.kept.<CONTAINER>.* hold the kept ratings of title KEY
        (None: no title), '' clears. The key's last field goes first and comes back last: the
        line only shows while it names the item on screen."""
        want = dict(self.cache[key], **dict(key)) if key in self.cache else {}
        old_key, now = self.shown.get(container, (None, {}))
        out = []
        guard = old_key[-1][0] if old_key else None
        if guard and now.get(guard) and old_key != key:
            out.append((guard, ''))
            now = dict(now, **{guard: ''})
        names = [n for n, _ in key or ()]
        names = [n for n, _ in old_key or () if n not in names] + names
        for name in HERO_SOURCES + DETAIL_SOURCES + tuple(names):
            if want.get(name, '') != now.get(name, ''):
                out.append((name, want.get(name, '')))
        self.shown[container] = (key if want else None, {k: v for k, v in want.items() if v})
        return [(HERO_PROPS.format(container, name), value) for name, value in out]


def _hero_same_title(home, dbid, label):
    """TMDb Helper's item is the one on screen: by dbid (extras/tmdbhelper/baseitem.json), by
    label for items without one and a TMDb Helper that started before the skin brought that file."""
    base = home.getProperty('TMDbHelper.ListItem.base_dbid')
    return base == dbid if base and dbid else home.getProperty('TMDbHelper.ListItem.base_label') == label


def _keep(kept, home, container, fields, watched, now, item=None):
    """Keep TMDb Helper's ratings of the item of CONTAINER (named by FIELDS; ITEM: the info prefix
    of another item, kept under the name CONTAINER) when it WATCHED that item and is done with it;
    show the kept ratings of that item."""
    import xbmc
    item = item or 'Container({}).ListItem.'.format(container)
    values = tuple((name, xbmc.getInfoLabel(item + info)) for name, info in fields)
    key = values if all(v for _, v in values) else None
    dbtype = xbmc.getInfoLabel(item + 'DBType')
    if watched and key and not home.getProperty('TMDbHelper.IsUpdating') and \
            not home.getProperty('TMDbHelper.IsUpdatingRatings') and \
            home.getProperty('TMDbHelper.ListItem.base_dbtype') == dbtype and \
            _hero_same_title(home, xbmc.getInfoLabel(item + 'DBID'), xbmc.getInfoLabel(item + 'Label')):
        props = {s: home.getProperty('TMDbHelper.ListItem.' + s) for s in HERO_SOURCES + DETAIL_SOURCES + ('Rating',)}
        kept.seen(key, episode_ratings(props) if dbtype == 'episode' else
                  {s: props[s] for s in HERO_SOURCES + DETAIL_SOURCES}, now)
    else:
        kept.seen(None, None, now)
    _publish(home, kept.changes(container, key))


def _publish(home, changes):
    for name, value in changes:
        if value:
            home.setProperty(name, value)
        else:
            home.clearProperty(name)


def _helper_busy(home):
    return bool(home.getProperty('TMDbHelper.IsUpdating') or home.getProperty('TMDbHelper.IsUpdatingRatings'))


def _drop_helper_ratings(home):
    """TMDb Helper changes base_* with the title, its ratings only when the new ones arrive, and
    never when the cursor left before that: what stands there then is the title before's."""
    for source in HERO_SOURCES + DETAIL_SOURCES:
        home.clearProperty('TMDbHelper.ListItem.' + source)


def _point_helper(kept, home, container):
    """Point TMDb Helper at CONTAINER and have it look up what it finds there anew. It checks
    whether a result still belongs to its item through the container it was last pointed at, also
    after WidgetContainer went: a lookup still running writes its ratings on whatever comes next,
    the spotlight's on a card. Service.Reload is part of the name of its item: that lookup no longer
    belongs, and a title it held from a lookup left in the middle is not taken for done."""
    _drop_helper_ratings(home)
    kept.reloads += 1
    home.setProperty('TMDbHelper.Service.Reload', 'nc{}'.format(kept.reloads))
    home.setProperty('TMDbHelper.WidgetContainer', container)


def follow_tick(kept, home, now, row=None):
    """The hero follows the focused card: point TMDb Helper at its row once the cursor stood
    still and the card has nothing kept, let go when the ratings are kept or at the next move;
    keep only what it found while it was pointed, and show that. ROW: the hero shows the
    current title of that row instead (a still spotlight), as if it were the focused card."""
    import xbmc
    item = 'Container({}).ListItem.'.format(row) if row else 'ListItem.'
    row = row or xbmc.getInfoLabel(FOLLOW_ROW)
    dbtype, dbid, label = (xbmc.getInfoLabel(item + info) for info in ('DBType', 'DBID', 'Label'))
    fields = HERO_KEY if dbid else CARD_KEY
    key = tuple((name, xbmc.getInfoLabel(item + info)) for name, info in fields)
    card = (row, dbtype, dbid, label)
    pointed = home.getProperty('TMDbHelper.WidgetContainer')
    ratings = kept.cache.get(key, {})
    if card != kept.card:
        if _helper_busy(home):
            _drop_helper_ratings(home)
        kept.card, kept.card_since, kept.card_asked = card, now, None
        if pointed:
            home.clearProperty('TMDbHelper.WidgetContainer')
    elif pointed:
        # pointed, TMDb Helper would look up the next card by itself
        if any(ratings.values()) or (key in kept.cache and now - (kept.card_asked or now) >= FOLLOW_EMPTY):
            home.clearProperty('TMDbHelper.WidgetContainer')
    elif now - kept.card_since >= FOLLOW_SETTLE and row and kept.card_asked is None and not any(ratings.values()):
        _point_helper(kept, home, row)
        kept.card_asked = now
    _keep(kept, home, FOLLOW_KEPT, fields, kept.card_asked is not None, now, item=item)


def player_same_title(props, playing):
    """TMDb Helper's player properties PROPS ({name: value}) belong to what plays (PLAYING,
    VideoPlayer.* without the prefix): for a new item it sets them only once that has started,
    before that they are the last item's. An episode by season and episode and its title or
    show; a movie by IMDb number, by title without one."""
    if props.get('DBType') == 'episode':
        return (props.get('Season'), props.get('Episode')) == (playing.get('Season'), playing.get('Episode')) and (
            props.get('Title') == playing.get('Title') or props.get('TVShowTitle') == playing.get('TVShowTitle'))
    if props.get('DBType') == 'movie':
        if props.get('imdb_id') and playing.get('IMDBNumber'):
            return props['imdb_id'] == playing['IMDBNumber']
        return bool(props.get('Title')) and props.get('Title') == playing.get('Title')
    return False


def player_tick(kept, now):
    """One look while a video plays: keep TMDb Helper's ratings of what plays, show the kept ones."""
    import xbmc
    home = _home()
    key = None
    if xbmc.getCondVisibility(PLAYER_VIDEO):
        values = tuple((name, xbmc.getInfoLabel(info)) for name, info in PLAYER_KEY)
        key = values if all(v for _, v in values) else None
    if key and any(kept.cache.get(key, {}).values()):
        pass  # kept for good: no need to look at TMDb Helper's again while it plays
    elif key:
        props = {n: home.getProperty('TMDbHelper.Player.' + n) for n in PLAYER_INFO + HERO_SOURCES + ('Rating',)}
        playing = {n: xbmc.getInfoLabel('VideoPlayer.' + n) for n in PLAYING_INFO}
        if player_same_title(props, playing):
            kept.seen(key, episode_ratings(props) if props['DBType'] == 'episode' else
                      {s: props[s] for s in HERO_SOURCES}, now)
        else:
            kept.seen(None, None, now)
    else:
        kept.seen(None, None, now)
    _publish(home, kept.changes('player', key))


def hero_tick(kept, now):
    """One look: on an episode's info page keep the ratings of the focused episode, on any other
    info page those of its title; on Home point TMDb Helper at the hero, keep its ratings, show the
    kept ones."""
    import xbmc
    home = _home()
    if xbmc.getCondVisibility(INFO_EPISODES):
        _keep(kept, home, '5100', EPISODE_KEY, True, now)
        return
    if xbmc.getCondVisibility(INFO_PAGE):
        _keep(kept, home, INFO_KEPT, HERO_KEY if xbmc.getInfoLabel('ListItem.DBID') else CARD_KEY, True, now,
              item='ListItem.')
    if not xbmc.getCondVisibility(HERO_ON_HOME):
        if home.getProperty('TMDbHelper.WidgetContainer'):
            home.clearProperty('TMDbHelper.WidgetContainer')
        return
    # the info page of a movie over Home watches its own item
    if xbmc.getCondVisibility(HERO_DIALOG):
        return
    # no lookups for spotlight and rows, what stands there goes; what is kept stays for the session
    if xbmc.getCondVisibility(HERO_TITLE_ONLY):
        if home.getProperty('TMDbHelper.WidgetContainer'):
            home.clearProperty('TMDbHelper.WidgetContainer')
        kept.card = None
        for container in (FOLLOW_KEPT,) + tuple(c for c, _ in HEROES):
            _publish(home, kept.changes(container, None))
        return
    if xbmc.getCondVisibility(HERO_SHOWN.format(FOLLOW_GROUP)):
        follow_tick(kept, home, now)
        return
    # one look at all of them, then which one (most pages have a spotlight)
    peek = xbmc.getCondVisibility(PEEK_SHOWN) and next(
        (row for group, row in PEEK_GROUPS if xbmc.getCondVisibility(HERO_SHOWN.format(group))), '')
    if peek:
        follow_tick(kept, home, now, row=peek)
        return
    if kept.card:
        if _helper_busy(home):
            _drop_helper_ratings(home)
        kept.card = None
    container = next((c for c, group in HEROES if xbmc.getCondVisibility(HERO_SHOWN.format(group))), '')
    if home.getProperty('TMDbHelper.WidgetContainer') != container:
        if container:
            _point_helper(kept, home, container)
        else:
            home.clearProperty('TMDbHelper.WidgetContainer')
    if container:
        _keep(kept, home, container, HERO_KEY, True, now)


# --- the spotlight of the TV page (Includes_Tv.xml, list 8800) ------------------------------------
TV_SPOT = 'Window.IsVisible(home) + String.IsEqual(Window(Home).Property(nc.page),tv) + Integer.IsGreater(Container(8800).NumItems,1)'
TV_ITEM = 'Container(8800).ListItemAbsolute({}).{}'


def tv_step(titles, at, before):
    """How far to move from the channel AT, which has no programme, to the next that has one: on,
    or back when the move from BEFORE was a step back. 0 when none has."""
    count = len(titles)
    way = -1 if before is not None and (before - at) % count == 1 and count > 2 else 1
    return next((way * n for n in range(1, count) if titles[(at + way * n) % count]), 0)


def tv_tick(seen):
    """One look at the TV page's spotlight: past a channel without a programme when others have one
    (nc.tv.guide, the hero hides meanwhile), and in the order of the last watched back to the first
    when another channel became that. Kodi keeps a list on its item when it loads anew. SEEN is kept
    between the looks."""
    import xbmc
    if not xbmc.getCondVisibility(TV_SPOT):
        return
    first = xbmc.getInfoLabel(TV_ITEM.format(0, 'ChannelName'))
    before, seen['first'] = seen.get('first'), first
    at = int(xbmc.getInfoLabel('Container(8800).CurrentItem') or 1) - 1
    if before and first and first != before and at \
            and xbmc.getInfoLabel('Skin.String(nc.tv.order)') == 'lastplayed':
        xbmc.executebuiltin('Control.Move(8800,{})'.format(-at))
        seen['at'] = 0
        return
    was, seen['at'] = seen.get('at'), at
    if xbmc.getInfoLabel(TV_ITEM.format(at, 'Title')):
        return
    count = int(xbmc.getInfoLabel('Container(8800).NumItems') or 0)
    titles = [xbmc.getInfoLabel(TV_ITEM.format(n, 'Title')) for n in range(count)]
    step = tv_step(titles, at, was) if at < count else 0
    if step:
        _home().setProperty('nc.tv.guide', '1')
        xbmc.executebuiltin('Control.Move(8800,{})'.format(step))
    else:
        _home().clearProperty('nc.tv.guide')


def hero_watch(monitor, stop):
    """player_tick, hero_tick and tv_tick every HERO_POLL s until STOP, Kodi ends or the service goes."""
    import time
    import xbmc
    kept, playing, channels = HeroRatings(), HeroRatings(), {}
    while not stop.wait(HERO_POLL) and not QUIT.is_set() and not monitor.abortRequested():
        try:
            player_tick(playing, time.monotonic())
            hero_tick(kept, time.monotonic())
            tv_tick(channels)
        except Exception as e:  # a failing look must not end the watch
            xbmc.log('nightcity: hero ratings failed: {!r}'.format(e), xbmc.LOGERROR)
            stop.wait(5)


# --- the position bar of the library grid (Custom_1110_Library.xml) ------------------------------
# Right from the grid's menu: a cursor on a rail at the far right that names where the grid stands,
# one press a group: a letter, a year, a month or a whole rating, whichever the grid is sorted by.

LIB_WINDOW = 1110
LIB_WINDOW_PYTHON = 11110  # Kodi files a skin's custom windows 10000 up
LIB_GRID = 5000
LIB_MENU_BUTTON = 'SetFocus(5100)'
MUSIC_WINDOW = 10502  # MyMusicNav.xml, one of Kodi's own: no offset
MUSIC_LIST, MUSIC_WALL = 50, 51
MUSIC_MENU_BUTTON = 'SetFocus(9060)'
MUSIC_MENU_BUTTONS = (2, 3, 4, 9061)  # MyMusicNav.xml 9060: Kodi's view, sort and direction, the filter
VIDEO_WINDOW = 10025  # MyVideoNav.xml, one of Kodi's own: no offset
VIDEO_LIST, VIDEO_WALL = 50, 51
# MyVideoNav.xml: the pills of the library's list (9070), else Kodi's view, sort and direction (9060),
# each with the filter of a plugin that filters itself
VIDEO_MENU_BUTTONS = (9071, 9072, 9073, 9074, 9075, 2, 3, 4, 9061)
BAR_BUTTON_ID = 5200
BAR_TOP = 98  # px, the rail
BAR_HEIGHT = 900
BAR_RIGHT = 1912  # px, right edge of the cursor, padded for its glow like every pill
BAR_BUTTON = 74  # px, height of a pill
BAR_MIN_GROUPS = 3  # fewer and a jump is no use: Right stays on the menu
BAR_FOLLOW = 0.15  # s after the last press the grid follows
BAR_MENU_BUTTONS = (5101, 5102, 5103, 5104, 5105)  # the library grid's menu: wide, narrow only while the bar has the focus
BAR_MENU_WIDE, BAR_MENU_NARROW = 459, 380
BAR_GLIDE_FRAME = 0.016  # s between the steps of the cursor on its way to the next group
BAR_NONE = 'none'
BAR_MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def bar_letter(letter):
    """A to Z, an accented letter under its base letter, all else under #."""
    import unicodedata
    base = unicodedata.normalize('NFKD', letter)[:1].upper()
    return base if 'A' <= base <= 'Z' else '#'


def bar_year(value):
    return value if value and value != '0' else BAR_NONE


def bar_month(value):
    """Month of a database date (2026-11-04 21:50:00): Nov 26."""
    match = re.match(r'(\d{2})(\d{2})-(\d{2})-', value or '')
    if not match or not 1 <= int(match.group(3)) <= 12:
        return BAR_NONE
    return '{} {}'.format(BAR_MONTHS[int(match.group(3)) - 1], match.group(2))


def bar_local_month(value, order):
    """Month of a date in the language's short format; ORDER is its fields as in 'dmy' (bar_date_order)."""
    numbers = re.findall(r'\d+', value or '')
    if len(numbers) != 3 or sorted(order) != ['d', 'm', 'y']:
        return BAR_NONE
    parts = dict(zip(order, numbers))
    return bar_month('20{:0>2}-{:0>2}-'.format(parts['y'][-2:], parts['m']))


def bar_date_order(region):
    """The order of day, month and year in Kodi's short date format (%d/%m/%Y): dmy."""
    return ''.join(dict.fromkeys(re.findall('[dmy]', region.lower())))


def bar_date(value):
    import xbmc
    return bar_local_month(value, bar_date_order(xbmc.getRegion('dateshort')))


def bar_pages(count, size):
    """The page of every line, for a list its sort has no groups for: 3/12."""
    pages = (count + size - 1) // size
    return ['{}/{}'.format(index // size + 1, pages) for index in range(count)]


def bar_runtime(minutes):
    """Half hours of a runtime in minutes, as a clock: 95 is 1:30."""
    try:
        half = int(minutes) // 30
    except ValueError:
        return BAR_NONE
    return '{}:{:02d}'.format(half // 2, half % 2 * 30) if int(minutes) > 0 else BAR_NONE


def bar_rating(value):
    """Whole points; Kodi writes the decimal sign of the language. No rating is 0.0."""
    try:
        rating = float((value or '').replace(',', '.'))
    except ValueError:
        return BAR_NONE
    return str(int(rating)) if rating > 0 else BAR_NONE


# Container.SortMethod(id): (the item's info label, what makes its group of it). The letter follows
# the sort: Kodi labels the items by it. Any other sort (track, duration...) has no groups to name.
# A plugin's video list (Kodi's SortBy): none is the plugin's own order, which has no sort label;
# 40 and 41 are the dates added and last played. Any other sort goes by pages (_video_page)
VIDEO_BAR_SORTS = {0: ('Label', bar_letter), 1: ('SortLetter', bar_letter), 7: ('SortLetter', bar_letter),
                   29: ('SortLetter', bar_letter), 16: ('Year', bar_year), 17: ('Rating', bar_rating),
                   9: ('Duration(mins)', bar_runtime), 40: ('DateAdded', bar_date), 41: ('LastPlayed', bar_date)}
MUSIC_BAR_SORTS = {7: ('SortLetter', bar_letter), 10: ('SortLetter', bar_letter), 11: ('SortLetter', bar_letter),
                   12: ('SortLetter', bar_letter), 14: ('SortLetter', bar_letter), 16: ('Year', bar_year)}

# sort method: (the item's info label, what makes its group of it); added dates come from JSON-RPC,
# ListItem.DateAdded is written in the language's format
BAR_INFO = {'': ('SortLetter', bar_letter), 'sorttitle': ('SortLetter', bar_letter), 'year': ('Year', bar_year),
            'rating': ('Rating', bar_rating), 'time': ('Duration(mins)', bar_runtime)}


def bar_groups(keys):
    """[(key, index of its first title)] in list order. A key is one group wherever it comes back:
    where Kodi sorts an umlaut is not ours to say."""
    first = {}
    for index, key in enumerate(keys):
        if key is not None:  # the parent folder and the like: no group's
            first.setdefault(key, index)
    return list(first.items())


def bar_step(index, delta, count):
    return max(0, min(count - 1, index + delta))


def bar_y(index, count):
    """Top of the cursor: the groups evenly over the rail, whatever their sizes."""
    offset = BAR_HEIGHT * index // (count - 1) if count > 1 else 0
    return BAR_TOP + offset - BAR_BUTTON // 2


def bar_width(label):
    return max(60, 34 + 15 * len(label))


def bar_glide_step(y, goal):
    """The cursor's next place on its way: quick at first, slowing down, never past the goal. By
    position alone: a new position and an animation from the old one are two calls, and Kodi can
    draw between them, so that the cursor flashes at its goal before it sets off."""
    distance = goal - y
    if abs(distance) <= 4:
        return goal
    return y + int(distance * 0.45)


class LibBar:
    """What the bar knows of the grid. Each press is a thread of its own, hence the lock.
    GRID and KEYS are functions: the music library has two views, whichever shows. PAGE, a function
    too, is the number of lines on a page: with it a list of too few groups goes by pages."""

    def __init__(self, window, window_python, menu, grid, keys, menu_buttons=(), page=None):
        self.window, self.window_python, self.menu, self.grid, self.keys_now = window, window_python, menu, grid, keys
        self.menu_buttons, self.page = menu_buttons, page
        self.lock = threading.Lock()
        self.glide_lock = threading.Lock()
        self.gliding = False
        self.x, self.y, self.goal = 0, 0, 0
        self.keys, self.groups = [], []
        self.index = 0
        self.origin = 0
        self.follow = Debounce(self._select, BAR_FOLLOW)

    def _window(self):
        import xbmcgui
        return xbmcgui.Window(self.window_python)

    def is_open(self):
        import xbmc
        return xbmc.getCondVisibility('Window.IsActive({})'.format(self.window))

    def _to_top_row(self, position):
        """Kodi puts an item of a later page on the page's last row and one of an earlier page on
        its first, so by way of the end of the list. There the last page cannot scroll further."""
        window = self._window()  # held: a window takes its controls with it when it goes
        grid = window.getControl(self.grid())
        grid.selectItem(len(self.keys) - 1)
        grid.selectItem(position)

    def _select(self):
        with self.lock:
            if self.groups and self.is_open():
                self._to_top_row(self.groups[self.index][1])

    def _show(self, glide=False):
        label = self.groups[self.index][0]
        _home().setProperty('nc.lib.label', label)
        window = self._window()  # held: a window takes its controls with it when it goes
        button = window.getControl(BAR_BUTTON_ID)
        width = bar_width(label)
        button.setWidth(width)
        self.x = BAR_RIGHT - width
        self.goal = bar_y(self.index, len(self.groups))
        if not glide:
            self.y = self.goal
        button.setPosition(self.x, self.y)
        if glide:
            with self.glide_lock:
                if self.gliding:
                    return  # on its way: it takes the new goal along
                self.gliding = True
            threading.Thread(target=self._glide, daemon=True).start()

    def _glide(self):
        """One at a time, whatever the number of presses: each step goes for the latest goal."""
        window = self._window()  # held: a window takes its controls with it when it goes
        button = window.getControl(BAR_BUTTON_ID)
        monitor = _monitor()
        while True:
            with self.glide_lock:
                if self.y == self.goal or not self.is_open():
                    self.y = self.goal
                    self.gliding = False
                    return
                self.y = bar_glide_step(self.y, self.goal)
            button.setPosition(self.x, self.y)
            if monitor.waitForAbort(BAR_GLIDE_FRAME):
                self.gliding = False
                return

    def _menu_width(self, width):
        window = self._window()  # held: a window takes its controls with it when it goes
        for cid in self.menu_buttons:
            window.getControl(cid).setWidth(width)

    def leave(self):
        self._menu_width(BAR_MENU_WIDE)

    def prepare(self):
        """The table of the grid as it stands: titles change while their number stays, and reading
        them takes 39 ms for 5000 titles (kodi-dev), and each new line stays in Kodi's table of info
        strings until it ends."""
        self.keys = self.keys_now()
        self.groups = bar_groups(self.keys)
        if len(self.groups) < BAR_MIN_GROUPS:
            self.groups = []
            if self.page:
                keys = bar_pages(len(self.keys), self.page())
                pages = bar_groups(keys)
                if len(pages) > 1:
                    self.keys, self.groups = keys, pages
        if self.groups:
            _home().setProperty('nc.lib.bar', '1')
        else:
            _home().clearProperty('nc.lib.bar')

    def enter(self):
        import xbmc
        self.prepare()
        if not self.groups:
            xbmc.executebuiltin(self.menu() if callable(self.menu) else self.menu)
            return
        self._menu_width(BAR_MENU_NARROW)
        grid = 'Container({})'.format(self.grid())
        # CurrentItem does not count a parent folder, ListItemAbsolute and SetFocus do
        parent = 1 if xbmc.getCondVisibility(grid + '.ListItemAbsolute(0).IsParentFolder') else 0
        self.origin = int(xbmc.getInfoLabel(grid + '.CurrentItem') or 1) - 1 + parent
        key = self.keys[self.origin] if 0 <= self.origin < len(self.keys) else None
        self.index = next((i for i, group in enumerate(self.groups) if group[0] == key), 0)
        self._show()

    def step(self, delta):
        if self.groups:
            self.index = bar_step(self.index, delta, len(self.groups))
            self._show(glide=True)
            self.follow.changed()

    def go(self, position):
        import xbmc
        self.follow.count += 1  # a press still on its way does not move the grid any more
        xbmc.executebuiltin('SetFocus({},{},absolute)'.format(self.grid(), position))

    def ok(self):
        if self.groups:
            position = self.groups[self.index][1]
            self._to_top_row(position)
            self.go(position)

    def cancel(self):
        self.go(self.origin)


def _library_added():
    """Date added of every title of the grid's kind, by its database id."""
    if _home().getProperty('nc.library') == 'tvshows':
        method, result, key = 'VideoLibrary.GetTVShows', 'tvshows', 'tvshowid'
    else:
        method, result, key = 'VideoLibrary.GetMovies', 'movies', 'movieid'
    return {str(item[key]): item.get('dateadded', '') for item in _rpc(method, properties=['dateadded']).get(result, [])}


def _library_keys():
    """The group of every title of the grid, in the grid's order."""
    import xbmc
    grid = 'Container({})'.format(LIB_GRID)
    count = int(xbmc.getInfoLabel(grid + '.NumItems') or 0)
    item = grid + '.ListItemAbsolute({}).'
    sort = xbmc.getInfoLabel('Skin.String(nc.sort)')
    if sort == 'dateadded':
        added = _library_added()
        return [bar_month(added.get(xbmc.getInfoLabel(item.format(i) + 'DBID'), '')) for i in range(count)]
    label, group = BAR_INFO.get(sort, BAR_INFO[''])
    return [group(xbmc.getInfoLabel(item.format(i) + label)) for i in range(count)]


def _music_grid():
    import xbmc
    return MUSIC_WALL if xbmc.getCondVisibility('Control.IsVisible({})'.format(MUSIC_WALL)) else MUSIC_LIST


def _music_keys():
    """The group of every line of the view; None for what is no title (the parent folder, "all
    albums"), and for all of them in a sort without groups and in a list of songs: every line read
    is one more string in Kodi's table of info strings for good, and nobody jumps through songs."""
    import xbmc
    grid = 'Container({})'.format(_music_grid())
    count = int(xbmc.getInfoLabel(grid + '.NumAllItems') or 0)  # NumItems leaves out the parent folder
    if xbmc.getCondVisibility('Container.Content(songs)'):
        return [None] * count
    method = next((m for m in MUSIC_BAR_SORTS if xbmc.getCondVisibility('Container.SortMethod({})'.format(m))), None)
    if method is None:
        return [None] * count
    label, group = MUSIC_BAR_SORTS[method]
    item = grid + '.ListItemAbsolute({}).'
    return [group(xbmc.getInfoLabel(item.format(i) + label)) if xbmc.getInfoLabel(item.format(i) + 'DBType') else None
            for i in range(count)]


def _video_grid():
    import xbmc
    return VIDEO_WALL if xbmc.getCondVisibility('Control.IsVisible({})'.format(VIDEO_WALL)) else VIDEO_LIST


# lines on a page of MyVideoNav.xml's views, as Kodi counts them (whole rows): the list's row of
# films and shows is higher than the plain one, the wall's cards of music videos are wider
VIDEO_PAGES = {(VIDEO_LIST, True): 15, (VIDEO_LIST, False): 16, (VIDEO_WALL, True): 9, (VIDEO_WALL, False): 12}


def _video_page():
    import xbmc
    grid = _video_grid()
    special = ('Container.Content(movies) | Container.Content(tvshows)' if grid == VIDEO_LIST
               else 'Container.Content(musicvideos)')
    return VIDEO_PAGES[grid, bool(xbmc.getCondVisibility(special))]


def _video_menu():
    import xbmc
    return 'SetFocus(9070)' if xbmc.getCondVisibility('Control.IsVisible(9070)') else 'SetFocus(9060)'


def _video_keys():
    """As _music_keys, for a plugin's list; Kodi's own (episodes, files) go by pages."""
    import xbmc
    grid = 'Container({})'.format(_video_grid())
    count = int(xbmc.getInfoLabel(grid + '.NumAllItems') or 0)
    if not xbmc.getInfoLabel('Container.FolderPath').startswith('plugin://'):
        return [None] * count
    method = next((m for m in VIDEO_BAR_SORTS if xbmc.getCondVisibility('Container.SortMethod({})'.format(m))), None)
    if method is None:
        return [None] * count
    label, group = VIDEO_BAR_SORTS[method]
    item = grid + '.ListItemAbsolute({}).'
    return [None if xbmc.getCondVisibility(item.format(i) + 'IsParentFolder') else group(xbmc.getInfoLabel(item.format(i) + label))
            for i in range(count)]


_lib_bar = LibBar(LIB_WINDOW, LIB_WINDOW_PYTHON, LIB_MENU_BUTTON, lambda: LIB_GRID, _library_keys, BAR_MENU_BUTTONS)
_music_bar = LibBar(MUSIC_WINDOW, MUSIC_WINDOW, MUSIC_MENU_BUTTON, _music_grid, _music_keys, MUSIC_MENU_BUTTONS)
_video_bar = LibBar(VIDEO_WINDOW, VIDEO_WINDOW, _video_menu, _video_grid, _video_keys, VIDEO_MENU_BUTTONS,
                    _video_page)


# --- the filter of the library grid ---------------------------------------------------------------
# OK on the filter button of window 1110 opens a list of groups, each a multi-select. Kodi does the
# filtering: a smart playlist in the grid's path (videodb://movies/titles/?xsp=...), its rules as in
# SmartPlayList.cpp. The values of a group or, the groups and. The choice holds for the session, per
# library, in Home's nc.libfilter.<library> (the choice), .path (what the grid shows) and .label
# (the header). Shows have no stream details in Kodi, only genre and studio. The watched state
# comes first, for movies and shows: the question asked most before any other.

LIB_FILTER_HDR = ['hdr10', 'hdr10plus', 'dolbyvision', 'hlg']  # Kodi 21 names three; hdr10plus from an NFO
LIB_FILTER_OPTIONS = {
    # group: (key, label, the values Kodi files it under)
    'res': [('2160', '4K', ['2160']), ('1080', '1080p', ['1080']), ('720', '720p', ['720']), ('480', 'SD', ['480'])],
    'hdr': [('sdr', 'SDR', []), ('hdr', 'HDR', LIB_FILTER_HDR), ('hdr10', 'HDR10', ['hdr10']),
            ('hdr10plus', 'HDR10+', ['hdr10plus']), ('dolbyvision', 'Dolby Vision', ['dolbyvision']),
            ('hlg', 'HLG', ['hlg'])],
    # Kodi 22 files a codec under its profile (truehd_atmos, dtshd_ma_x, dts_es, aac_lc, ...): an
    # option takes those too, Kodi 21's library never has them
    'audio': [('truehd', 'TrueHD', ['truehd', 'truehd_atmos']),
              ('dtshd', 'DTS-HD', ['dtshd_ma', 'dtshd_hra', 'dtshd_ma_x', 'dtshd_ma_x_imax']),
              ('dts', 'DTS', ['dca', 'dts', 'dts_es', 'dts_96_24', 'dts_express']),
              ('eac3', 'DD+', ['eac3', 'eac3_ddp_atmos']), ('ac3', 'DD', ['ac3']),
              ('aac', 'AAC', ['aac', 'aac_lc', 'he_aac', 'he_aac_v2', 'aac_ssr', 'aac_ltp']),
              ('flac', 'FLAC', ['flac']), ('opus', 'Opus', ['opus']), ('mp3', 'MP3', ['mp3']),
              ('pcm', 'PCM', ['pcm', 'pcm_s16le', 'pcm_s24le', 'pcm_s32le', 'pcm_bluray', 'pcm_dvd'])],
    'channels': [('8', '7.1', ['8']), ('6', '5.1', ['6']), ('2', '2.0', ['2'])],
    # labels by string id (unwatched and in progress the skin's, watched Kodi's); the rules are
    # LIB_FILTER_WATCHED's
    'watched': [('unwatched', 31104, []), ('inprogress', 31103, []), ('watched', 16102, [])],
}
# Kodi's smart playlist rules of the watched state (SmartPlayList.cpp). Unwatched is Kodi's own
# unwatched, a play count of 0 (NULL too), so a started title is unwatched and in progress; in
# progress a resume point, of a show a started episode. A show's play count is 1 only once every
# episode is watched, so a show is watched when all of it is, unwatched while any of it is not.
LIB_FILTER_WATCHED = {
    'unwatched': {'field': 'playcount', 'operator': 'is', 'value': ['0']},
    'inprogress': {'field': 'inprogress', 'operator': 'true'},
    'watched': {'field': 'playcount', 'operator': 'greaterthan', 'value': ['0']},
}
LIB_FILTER_FIELDS = {'genre': 'genre', 'res': 'videoresolution', 'hdr': 'hdrtype', 'audio': 'audiocodec',
                     'channels': 'audiochannels', 'studio': 'studio'}
LIB_FILTER_NAMES = {'watched': 31509, 'genre': 31601, 'res': 31504, 'hdr': 31505, 'audio': 31506, 'channels': 31507, 'studio': 31128}
LIB_FILTER_GROUPS = {'movies': ['watched', 'genre', 'res', 'hdr', 'audio', 'channels', 'studio'],
                     'tvshows': ['watched', 'genre', 'studio']}
LIB_FILTER_FREE = ('genre', 'studio')  # their values are the library's own, the names Kodi files them under


def lib_filter_groups(library):
    return list(LIB_FILTER_GROUPS.get(library, LIB_FILTER_GROUPS['movies']))


def _lib_filter_chosen(library, choice):
    return _filter_chosen(lib_filter_groups(library), choice)


def _filter_chosen(groups, choice):
    """(group, [(key, label, values)]) of the choice, in the order of GROUPS."""
    chosen = []
    for group in groups:
        keys = choice.get(group) or []
        if group in LIB_FILTER_FREE:
            options = [(k, k, [k]) for k in keys]
        else:
            options = [o for o in LIB_FILTER_OPTIONS[group] if o[0] in keys]
        if group == 'watched' and {'unwatched', 'watched'} <= {key for key, _, _ in options}:
            options = []  # every title is one of the two: nothing filtered
        if options:
            chosen.append((group, options))
    return chosen


def _lib_filter_text(label):
    """An option's label: its own, or the string of an id (the watched state's)."""
    if not isinstance(label, int):
        return label
    import xbmc
    return _capital(xbmc.getLocalizedString(label))


def _lib_filter_rule(group, options):
    if group == 'watched':
        rules = [LIB_FILTER_WATCHED[key] for key, _, _ in options]
        return rules[0] if len(rules) == 1 else {'or': rules}
    field = LIB_FILTER_FIELDS[group]
    values = []
    for _, _, vals in options:
        values += [v for v in vals if v not in values]
    if group != 'hdr' or not any(key == 'sdr' for key, _, _ in options):
        return {'field': field, 'operator': 'is', 'value': values}
    # Kodi drops an empty value: SDR is none of the HDR types
    sdr = {'field': field, 'operator': 'isnot', 'value': list(LIB_FILTER_HDR)}
    return {'or': [sdr, {'field': field, 'operator': 'is', 'value': values}]} if values else sdr


def lib_filter_path(library, choice):
    """The grid's path for CHOICE ({group: [key]}), '' for none."""
    rules = [_lib_filter_rule(group, options) for group, options in _lib_filter_chosen(library, choice)]
    if not rules:
        return ''
    xsp = json.dumps({'rules': {'and': rules}, 'type': library}, separators=(',', ':'))
    return 'videodb://{}/titles/?xsp={}'.format(library, urllib.parse.quote(xsp, safe=''))


def lib_filter_label(library, choice):
    return '  ·  '.join(', '.join(_lib_filter_text(label) for _, label, _ in options)
                        for _, options in _lib_filter_chosen(library, choice))


def lib_filter_dump(choice):
    return json.dumps({g: list(keys) for g, keys in choice.items() if keys}, separators=(',', ':'))


def lib_filter_load(text):
    try:
        choice = json.loads(text) if text else {}
    except ValueError:
        return {}
    if not isinstance(choice, dict):
        return {}
    return {g: [k for k in keys if isinstance(k, str)] for g, keys in choice.items() if isinstance(keys, list)}


def _lib_studios(library):
    """The studios of the library's titles, from Kodi's own studio node."""
    found = _rpc('Files.GetDirectory', directory='videodb://{}/studios/'.format(library), media='video')
    return sorted({f['label'] for f in found.get('files') or [] if f.get('label')}, key=str.lower)


def _lib_genres(library):
    """The genres of the library's titles."""
    found = _rpc('VideoLibrary.GetGenres', type='tvshow' if library == 'tvshows' else 'movie')
    return sorted({g['label'] for g in found.get('genres') or [] if g.get('label')}, key=str.lower)


def _capital(label):
    return label[:1].upper() + label[1:]


def _lib_filter_apply(library, choice):
    home = _home()
    prop = 'nc.libfilter.' + library
    home.setProperty(prop, lib_filter_dump(choice))
    home.setProperty(prop + '.path', lib_filter_path(library, choice))
    home.setProperty(prop + '.label', lib_filter_label(library, choice))
    run_command('lib_bar', ['changed'])  # the grid reloads: the bar's groups anew


# --- the filter of a plugin's list -----------------------------------------------------------------
# A plugin folder that can filter itself says so in container properties (docs/plugin-filter.md):
# filter.groups its groups, filter.genre and filter.studio the values of the unfiltered folder,
# filter.base its URL, filter.active the query of the current filter. The skin opens the library's
# dialog for it and asks the plugin for base?query: the keys and values are the library filter's
# (LIB_FILTER_OPTIONS). No add-on is named, the properties are the only signal. Home's
# nc.pluginfilter.path is the URL last chosen, .label names its choice in the header while it shows.

PLUGIN_FILTER_ORDER = LIB_FILTER_GROUPS['movies']  # every group, in the dialog's order


def plugin_filter_groups(text):
    offered = {g.strip() for g in (text or '').split(',')}
    return [g for g in PLUGIN_FILTER_ORDER if g in offered]


def plugin_filter_values(text):
    return [v for v in (text or '').split('|') if v]


def plugin_filter_load(active, groups):
    """The choice of a query: groups the folder offers, values the group knows (any of a free one)."""
    choice = {}
    for key, value in urllib.parse.parse_qsl(active or ''):
        if key not in groups:
            continue
        if key not in LIB_FILTER_FREE and value not in [o[0] for o in LIB_FILTER_OPTIONS[key]]:
            continue
        if value not in choice.setdefault(key, []):
            choice[key].append(value)
    return choice


def plugin_filter_query(groups, choice):
    return urllib.parse.urlencode([(group, key) for group, options in _filter_chosen(groups, choice)
                                   for key, _, _ in options])


# A plugin's filtered folder opens as a step of its own. With replace Kodi builds the history
# anew from the URL's path, whose parents need not be folders of the plugin (Jellybear's
# browse/<cid>/<id>): Back then failed and left the window, no way up with the parent item
# hidden. Without it Back steps through the filters tried, then up the way the user came.
PLUGIN_FILTER_UPDATE = 'Container.Update({})'


def plugin_filter_url(base, query):
    if not query:
        return base
    return base + ('&' if '?' in base else '?') + query


def plugin_filter_label(groups, choice):
    return '  ·  '.join(', '.join(_lib_filter_text(label) for _, label, _ in options)
                        for _, options in _filter_chosen(groups, choice))


def _container_filter():
    """(groups, base, choice, values) of the shown folder."""
    import xbmc
    prop = lambda name: xbmc.getInfoLabel('Container.Property(filter.{})'.format(name))  # noqa: E731
    groups = plugin_filter_groups(prop('groups'))
    values = {g: plugin_filter_values(prop(g)) for g in LIB_FILTER_FREE}
    return groups, prop('base'), plugin_filter_load(prop('active'), groups), values


def _plugin_filter_apply(groups, base, choice, bar):
    import xbmc
    url = plugin_filter_url(base, plugin_filter_query(groups, choice))
    _home().setProperty('nc.pluginfilter.path', url)
    _home().setProperty('nc.pluginfilter.label', plugin_filter_label(groups, choice))
    xbmc.executebuiltin(PLUGIN_FILTER_UPDATE.format(url))
    run_command(bar, ['changed'])


def plugin_filter():
    """The library's filter dialog for a plugin's list (MyVideoNav.xml). The plugin's folder is
    asked for once, when the dialog closes: each update is a step of Kodi's history (never
    replace, docs/plugin-filter.md), so one Back undoes one visit of the dialog."""
    import xbmc
    groups, base, choice, values = _container_filter()
    if not groups or not base:
        return
    text = lambda string_id: _capital(xbmc.getLocalizedString(string_id))  # noqa: E731
    _home().setProperty('nc.select.ok', '1')
    _home().setProperty('nc.select.groups', '1')
    lists = {g: (lambda g=g: values[g]) for g in LIB_FILTER_FREE}
    try:
        chosen, before = [], plugin_filter_query(groups, choice)
        _filter_dialogs(groups, choice, text, lists, chosen.append)
    finally:
        for prop in ('nc.select.ok', 'nc.select.groups', 'nc.select.clear', 'nc.select.cleared'):
            _home().clearProperty(prop)
    if chosen and plugin_filter_query(groups, chosen[-1]) != before:
        _plugin_filter_apply(groups, base, chosen[-1], 'video_bar')


LIB_LAYOUT_WAIT = 0.1  # s: the window draws once without a layout that holds


def lib_layout():
    """The library window is up: its layouts may hold (LibraryLayoutReady). A panel keeps its items
    over closing the window, each with the layout it drew it with, and picks its layout on the way
    back without telling them; only a condition that changes on screen makes Kodi let them go
    (GUIBaseContainer::UpdateVisibility). So the rows drew as posters after a change of the view
    while the window was closed: another library, or a skin string set from outside."""
    if not _monitor().waitForAbort(LIB_LAYOUT_WAIT):
        _home().setProperty('nc.lib.layout', '1')
        _lib_details_name()


def lib_filter():
    """The filter dialog of the library grid: a list of the groups with what is chosen in each,
    OK on one its multi-select; every change applies at once, the grid follows behind the
    dialog. Its Clear button clears the filter, Back closes it."""
    import xbmc
    library = _lib_library()
    choice = lib_filter_load(_home().getProperty('nc.libfilter.' + library))
    groups = lib_filter_groups(library)
    text = lambda string_id: _capital(xbmc.getLocalizedString(string_id))  # noqa: E731
    # its dialogs have one OK and Left goes one level up (DialogSelect.xml); a group's key hint
    # names the list of groups above it (nc.select.groups, Variables.xml HintSelectBack)
    _home().setProperty('nc.select.ok', '1')
    _home().setProperty('nc.select.groups', '1')
    values = {'genre': lambda: _lib_genres(library), 'studio': lambda: _lib_studios(library)}
    try:
        _filter_dialogs(groups, choice, text, values, lambda c: _lib_filter_apply(library, c))
    finally:
        for prop in ('nc.select.ok', 'nc.select.groups', 'nc.select.clear', 'nc.select.cleared'):
            _home().clearProperty(prop)


def _filter_dialogs(groups, choice, text, values, apply):
    """The list of groups and their multi-selects, until the list closes. VALUES: group: what
    lists the values of a free group; APPLY gets every new choice. Returns the last choice."""
    import xbmcgui
    free = {}  # group: the library's values, asked once a dialog
    current = 0
    while True:
        items = []
        for group in groups:
            item = xbmcgui.ListItem(text(LIB_FILTER_NAMES[group]))
            chosen = dict(_filter_chosen([group], {group: choice.get(group)}))
            item.setLabel2(', '.join(_lib_filter_text(label) for _, label, _ in chosen.get(group, [])) or text(31503))
            items.append(item)
        # the Clear button while a filter is set (DialogSelect.xml): it marks the click and closes
        home = _home()
        if _filter_chosen(groups, choice):
            home.setProperty('nc.select.clear', '1')
        else:
            home.clearProperty('nc.select.clear')
        home.clearProperty('nc.select.cleared')
        picked = xbmcgui.Dialog().select(text(31502), items, preselect=current, useDetails=True)
        if home.getProperty('nc.select.cleared'):
            choice, current = {}, 0
            apply(choice)
            continue
        if picked < 0:
            return choice
        current = picked
        group = groups[picked]
        if group in LIB_FILTER_FREE:
            if group not in free:
                free[group] = values[group]()
            options = [(v, v) for v in free[group]]
        else:
            options = [(key, _lib_filter_text(label)) for key, label, _ in LIB_FILTER_OPTIONS[group]]
        if not options:
            continue
        keys = choice.get(group) or []
        preselect = [i for i, (key, _) in enumerate(options) if key in keys]
        selected = xbmcgui.Dialog().multiselect(text(LIB_FILTER_NAMES[group]), [label for _, label in options],
                                                preselect=preselect)
        if selected is None:  # cancelled: the choice stays
            continue
        choice = dict(choice)
        choice[group] = [options[i][0] for i in selected]
        apply(choice)


# --- the details of a row of the list -------------------------------------------------------------
# The details button of window 1110 (and of a plugin's list in MyVideoNav.xml) opens a multi-select of what a row of the list shows, per library
# in the skin string nc.libdetails.<library>: the keys in the row's order with dots between them (a
# comma would end the value of Skin.SetString), 'none' for none, empty for the default. The skin reads it with String.Contains (Includes_Base.xml LibraryDetail...), so
# no key is part of another. Home's nc.libdetails.label.<library> names the choice on the button.

LIB_DETAILS = {
    'movies': [('year', 31119), ('runtime', 31600), ('rating', 31121), ('res', 31504), ('hdr', 31505),
               ('audio', 31506), ('channels', 31507)],
    'tvshows': [('year', 31119), ('rating', 31121), ('seasons', 31603), ('episodes', 31606), ('studio', 31128)],
}
LIB_DETAILS_DEFAULT = {'movies': ['runtime', 'res', 'channels'], 'tvshows': ['year', 'episodes']}
LIB_DETAILS_NONE = 'none'


def lib_details_load(library, text):
    """The keys a row of LIBRARY shows, in the row's order, from its skin string."""
    if not text:
        return list(LIB_DETAILS_DEFAULT[library])
    chosen = text.split('.')
    return [key for key, _ in LIB_DETAILS[library] if key in chosen]


def lib_details_dump(library, keys):
    text = '.'.join(key for key, _ in LIB_DETAILS[library] if key in keys)
    return text or LIB_DETAILS_NONE


def lib_details_label(library, keys, text):
    names = dict(LIB_DETAILS[library])
    return ', '.join(text(names[key]) for key in keys) or text(31607)


def _lib_library():
    """The library window's library; in the video window (a plugin's list) the shows for a list of
    shows, the movies for any other (Includes_Base.xml LibraryShows)."""
    import xbmc
    if xbmc.getCondVisibility('Window.IsActive(1110)'):
        return 'tvshows' if _home().getProperty('nc.library') == 'tvshows' else 'movies'
    return 'tvshows' if xbmc.getCondVisibility('Container.Content(tvshows)') else 'movies'


def _lib_details_name():
    """The choice of each library on the details button, in the language of the moment: a plugin's
    list loads after its window opened, the button picks by its content (Variables.xml
    LibraryDetailsLabel)."""
    import xbmc
    for library in LIB_DETAILS:
        keys = lib_details_load(library, xbmc.getInfoLabel('Skin.String(nc.libdetails.{})'.format(library)))
        _home().setProperty('nc.libdetails.label.' + library, lib_details_label(library, keys, xbmc.getLocalizedString))


def lib_details():
    """The details dialog: a multi-select of what a row of the list shows, marked like the filter's
    (one OK, Left confirms); Back keeps the choice as it was."""
    import xbmc
    import xbmcgui
    library = _lib_library()
    keys = lib_details_load(library, xbmc.getInfoLabel('Skin.String(nc.libdetails.{})'.format(library)))
    details = LIB_DETAILS[library]
    _home().setProperty('nc.select.ok', '1')
    try:
        selected = xbmcgui.Dialog().multiselect(
            _capital(xbmc.getLocalizedString(31602)), [_capital(xbmc.getLocalizedString(name)) for _, name in details],
            preselect=[i for i, (key, _) in enumerate(details) if key in keys])
    finally:
        _home().clearProperty('nc.select.ok')
    if selected is None:
        return
    value = lib_details_dump(library, [details[i][0] for i in selected])
    xbmc.executebuiltin('Skin.SetString(nc.libdetails.{},{})'.format(library, value))
    _home().setProperty('nc.libdetails.label.' + library, lib_details_label(library, lib_details_load(library, value),
                                                                           xbmc.getLocalizedString))
    # the rows drawn before keep their details until their layout lets go (lib_layout): once off and
    # on, so every row shows the new ones at once, not only after the cursor moved
    _home().clearProperty('nc.lib.layout')
    if not _monitor().waitForAbort(LIB_LAYOUT_WAIT):
        _home().setProperty('nc.lib.layout', '1')


# --- the genre filter of the music library ---------------------------------------------------------
# The filter button of the music window (MyMusicNav.xml) on the list of all albums, artists or
# songs: a multi-select of the library's genres, the choice a smart playlist rule in the path Kodi
# shows (musicdb://albums/?xsp=...), so the window's history keeps it and Back leaves it. Other
# rules of a path stay (the skin's own smart playlists). Home's nc.musicfilter.path and .label name
# the choice in the header while that path is shown.

MUSIC_FILTER_NODES = ('albums', 'artists', 'songs')
MUSIC_FILTER_PATH = re.compile(r'musicdb://(albums|artists|songs)/(?:\?xsp=(.*))?$')


def music_filter_parse(path):
    """(node, other rules, genres) of a path the filter works on, else None."""
    match = MUSIC_FILTER_PATH.match(path or '')
    if not match:
        return None
    node, query = match.groups()
    if query is None:
        return node, [], []
    try:
        xsp = json.loads(urllib.parse.unquote(query))
    except ValueError:
        return None
    rules = (xsp.get('rules') or {}).get('and') if isinstance(xsp, dict) else None
    if not isinstance(rules, list) or set(xsp['rules']) != {'and'}:
        return None
    genres = [r for r in rules if isinstance(r, dict) and r.get('field') == 'genre' and r.get('operator') == 'is']
    others = [r for r in rules if r not in genres]
    return node, others, [v for r in genres for v in r.get('value') or []]


def music_filter_path(node, rules, genres):
    rules = list(rules) + ([{'field': 'genre', 'operator': 'is', 'value': list(genres)}] if genres else [])
    if not rules:
        return 'musicdb://{}/'.format(node)
    xsp = json.dumps({'rules': {'and': rules}, 'type': node}, separators=(',', ':'))
    return 'musicdb://{}/?xsp={}'.format(node, urllib.parse.quote(xsp, safe=''))


def music_filter():
    """The genre filter of the music window: the genres ticked show, none ticked is all."""
    import xbmc
    import xbmcgui
    parsed = music_filter_parse(xbmc.getInfoLabel('Container.FolderPath'))
    if parsed is None:
        _music_plugin_filter()
        return
    node, rules, chosen = parsed
    found = _rpc('AudioLibrary.GetGenres')
    genres = sorted({g['label'] for g in found.get('genres') or [] if g.get('label')}, key=str.lower)
    if not genres:
        return
    _home().setProperty('nc.select.ok', '1')
    try:
        selected = xbmcgui.Dialog().multiselect(_capital(xbmc.getLocalizedString(31601)), genres,
                                                preselect=[i for i, g in enumerate(genres) if g in chosen])
    finally:
        _home().clearProperty('nc.select.ok')
    if selected is None:
        return
    picked = [genres[i] for i in selected]
    path = music_filter_path(node, rules, picked)
    _home().setProperty('nc.musicfilter.path', path if picked else '')
    _home().setProperty('nc.musicfilter.label', ', '.join(picked))
    xbmc.executebuiltin('Container.Update({},replace)'.format(path))
    run_command('music_bar', ['changed'])


def _music_plugin_filter():
    """A plugin's music folder that filters itself by genre (plugin_filter): the same multi-select,
    of the genres the plugin names; the other groups of its filter stay."""
    import xbmc
    import xbmcgui
    groups, base, choice, values = _container_filter()
    genres = values['genre']
    if 'genre' not in groups or not base or not genres:
        return
    _home().setProperty('nc.select.ok', '1')
    try:
        selected = xbmcgui.Dialog().multiselect(_capital(xbmc.getLocalizedString(31601)), genres,
                                                preselect=[i for i, g in enumerate(genres) if g in choice.get('genre', [])])
    finally:
        _home().clearProperty('nc.select.ok')
    if selected is None:
        return
    choice = dict(choice, genre=[genres[i] for i in selected])
    url = plugin_filter_url(base, plugin_filter_query(groups, choice))
    _home().setProperty('nc.musicfilter.path', url if url != base else '')
    _home().setProperty('nc.musicfilter.label', plugin_filter_label(groups, choice))
    xbmc.executebuiltin(PLUGIN_FILTER_UPDATE.format(url))
    run_command('music_bar', ['changed'])


def _bar_command(bar, action, args):
    """The bar's keys: changed (the window opened or the sort changed, the grid reloads), prepare
    (the menu has the focus: at once, Right may come right after), enter, step:N, ok, cancel, leave."""
    import xbmc
    if action == 'changed':
        _home().clearProperty('nc.lib.bar')
        monitor = _monitor()
        if monitor.waitForAbort(0.4):  # the grid starts to reload
            return
        while xbmc.getCondVisibility('Container({}).IsUpdating'.format(bar.grid())):
            if monitor.waitForAbort(0.1):
                return
    with bar.lock:
        if not bar.is_open():
            return
        if action == 'step':
            bar.step(int(args[0]))
        else:
            {'changed': bar.prepare, 'prepare': bar.prepare, 'enter': bar.enter, 'ok': bar.ok,
             'cancel': bar.cancel, 'leave': bar.leave}[action]()


def lib_bar(action, *args):
    _bar_command(_lib_bar, action, args)


# the sorts of the library grid (Skin.String(nc.sort), Custom_1110_Library.xml), named as Kodi's
# own sort dialog names them; Kodi keeps no runtime (time) of a show
LIB_SORTS = (('sorttitle', 556), ('year', 562), ('dateadded', 570), ('rating', 563), ('time', 2050))


def lib_sort():
    """The library's sort from a list (its menu); a sort by runtime chosen for the movies is the
    title for the shows."""
    import xbmc
    shows = xbmc.getInfoLabel('Window(Home).Property(nc.library)') == 'tvshows'
    items = [(value, xbmc.getLocalizedString(label)) for value, label in LIB_SORTS if not (shows and value == 'time')]
    pick = _choose(xbmc.getLocalizedString(39010), items, xbmc.getInfoLabel('Skin.String(nc.sort)'))
    if pick is not None:
        xbmc.executebuiltin('Skin.SetString(nc.sort,{})'.format(pick))
        lib_bar('changed')


def video_sort():
    """The sort of a plugin's list (MyVideoNav.xml 9071): Kodi's sort button (3) opens Kodi's
    chooser of the sorts the plugin offers; the bar's groups follow once it closed."""
    import xbmc
    xbmc.executebuiltin('SendClick(3)', True)
    video_bar('changed')


def _escaping_bar(bar, action, args):
    """escape: the keys of PreviousMenu (BACK_KEYMAP). On the bar they cancel it, off it they are
    Back, as on info pages and the library grid: PreviousMenu left the window from any folder,
    so with a remote whose back key sends escape there was no way up a plugin's folders, and its
    favourite opened the same folder again (Kodi keeps it with ",return")."""
    import xbmc
    if action != 'escape':
        _bar_command(bar, action, args)
    elif xbmc.getCondVisibility('Control.HasFocus({})'.format(BAR_BUTTON_ID)):
        _bar_command(bar, 'cancel', ())
    else:
        xbmc.executebuiltin('Action(Back)')


def music_bar(action, *args):
    _escaping_bar(_music_bar, action, args)


def video_bar(action, *args):
    _escaping_bar(_video_bar, action, args)


COMMANDS = {'news': news, 'onboard': onboard, 'onboard_skipped': onboard_skipped, 'lib_bar': lib_bar, 'music_bar': music_bar, 'video_bar': video_bar, 'next_episode': next_episode, 'startup': startup, 'genres': genres, 'genre_pick': genre_pick, 'mv_artists': mv_artists,
            'info_select': info_select, 'info_leave': info_leave, 'info_back': info_back, 'info_forget': info_forget, 'info_origin': info_origin,
            'back_to_start': back_to_start, 'settings_return': settings_return, 'trailer': trailer,
            'osd_back': osd_back, 'play': play, 'info': info, 'plot': plot,
            'streams': streams, 'row': row, 'search': search, 'search_recent': search_recent,
            'search_init': search_init, 'search_clear': search_clear, 'search_forget': search_forget, 'colours': colours, 'han_form': han_form, 'tint_art': tint_art,
            'streams_watch': streams_watch, 'seek_undo': seek_undo, 'undo_secs': undo_secs, 'rewind_max': rewind_max, 'section_pick': section_pick, 'home_library': home_library,
            'home': home, 'home_keymap': home_keymap, 'osd_hide': osd_hide,
            'music_play': music_play, 'music_goto': music_goto, 'music_info': music_info, 'settings_open': settings_open,
            'music_back': music_back, 'now_playing': now_playing, 'music_queue': music_queue,
            'music_queue_select': music_queue_select, 'lib_filter': lib_filter,
            'lib_layout': lib_layout, 'lib_details': lib_details, 'music_filter': music_filter, 'plugin_filter': plugin_filter, 'combo': combo,
            'segment_skip': segment_skip, 'play_next': play_next, 'play_key': play_key,
            'rewind_dialog': rewind_dialog, 'rewind_pick': rewind_pick, 'rewind_over_pick': rewind_over_pick,
            'rewind_language': rewind_language, 'spot_source': spot_source, 'spot_interval': spot_interval,
            'spot_order': spot_order, 'tv_timer': tv_timer,
            'slot_option': slot_option, 'row_wait': row_wait, 'lib_sort': lib_sort, 'video_sort': video_sort}


# --- the skin service -------------------------------------------------------------------------
# Every Python script Kodi starts gets its own interpreter, and two interpreters starting at once
# can crash Kodi. So the skin starts this script once (the Startup screen, or Home when it finds
# no nc.service) and sends it its commands with NotifyAll(nightcity,command:arg:...): they run in
# threads of this one interpreter.

SENDER = 'nightcity'
_threads = []
# what changes the started episodes and shows (Player.OnStop comes before the resume point is saved)
LIBRARY_CHANGES = ('VideoLibrary.OnUpdate', 'VideoLibrary.OnRemove', 'VideoLibrary.OnScanFinished',
                   'VideoLibrary.OnCleanFinished')
# what fills or empties the music library (Jellybear's music sync ends in an empty scan); not
# AudioLibrary.OnUpdate, which every play count sends
MUSIC_CHANGES = ('AudioLibrary.OnScanFinished', 'AudioLibrary.OnCleanFinished')


def parse_message(sender, method):
    """(command, args) of a NotifyAll(nightcity,command:arg:...) from the skin, else None."""
    if sender != SENDER or not method.startswith('Other.'):
        return None
    parts = method[len('Other.'):].split(':')
    if parts[0] not in COMMANDS or parts[0] == 'service':
        return None
    return parts[0], parts[1:]


def _run(command, args):
    import xbmc
    try:
        COMMANDS[command](*args)
    except Exception as e:  # one command failing must not end the service
        xbmc.log('nightcity: {} {} failed: {!r}'.format(command, args, e), xbmc.LOGERROR)


def run_command(command, args):
    import threading
    thread = threading.Thread(target=_run, args=(command, args), daemon=True)
    _threads.append(thread)
    thread.start()


def wait_for_commands():
    while _threads:
        _threads.pop().join()


def _skin_script_exists():
    import os
    import xbmcvfs
    return os.path.exists(xbmcvfs.translatePath('special://skin/scripts/nightcity.py'))


def _start_next(monitor, home):
    """After a skin switch: wait a second so that Home of the new skin has had its chance (two
    interpreters starting at once can crash Kodi), then start the service if nobody did and the
    new skin has the script. A skin without it gets Kodi's keys back."""
    import xbmc
    if monitor.waitForAbort(1) or home.getProperty('nc.service'):
        return
    if not _skin_script_exists():
        remove_keymaps()
        return
    xbmc.executebuiltin('RunScript(special://skin/scripts/nightcity.py,service,home)')


def update_seen(home, running, installed):
    """The skin's files changed while this script runs (an update from Kodi's add-on manager, a
    zip installed by hand, a downgrade): RUNNING is the version this script came with, INSTALLED
    the skin's version now. Once per version: nc.update.pending (Timers.xml nc_update opens the
    restart prompt, Custom_1181_Update.xml), nc.update.asked."""
    if not running or not installed or installed == running or installed == home.getProperty('nc.update.asked'):
        return False
    home.setProperty('nc.update.asked', installed)
    home.setProperty('nc.update.pending', installed)
    return True


def service_version():
    """The version of the skin this script belongs to, from its addon.xml; '' when unreadable."""
    try:
        return _skin_news()[1] or ''
    except Exception:
        return ''


JELLYCON_SKIP_INFO_LOAD = 'JellyCon.SkipInfoLoad'


def jellycon_info_load(home, skin, tmdb_helper):
    """JellyCon loads cast and crew when an information page opens and then opens the page again.
    The pages show them from TMDb Helper, so SKIN switches that off for itself while TMDb Helper
    is enabled; JellyCon compares the property with the active skin."""
    if tmdb_helper:
        home.setProperty(JELLYCON_SKIP_INFO_LOAD, skin)
    else:
        home.clearProperty(JELLYCON_SKIP_INFO_LOAD)


def service(*first):
    """Listen for the skin's commands until Kodi ends or another skin takes over; FIRST is a
    command to run before (startup)."""
    import xbmc

    music_start = MusicStart()
    queue_watch = Debounce(lambda: run_command('music_queue', []))
    library_watch = Debounce(lambda: (run_command('combo', []), run_command('mv_artists', [])), COMBO_DELAY)
    # one for both libraries: a sync of videos and music opens Home again once
    home_watch = Debounce(lambda: run_command('home_library', []), COMBO_DELAY)
    menu_right = MenuRight()
    stop = threading.Event()

    class Listener(xbmc.Monitor):
        def onNotification(self, sender, method, data):
            if sender == 'xbmc' and method == 'System.OnQuit':
                QUIT.set()
            if sender == 'xbmc' and method in ('Playlist.OnClear', 'Playlist.OnAdd', 'Playlist.OnRemove',
                                               'Player.OnPlay'):
                import time
                try:
                    details = json.loads(data) or {}
                except ValueError:
                    details = {}
                if isinstance(details, dict) and music_start.notice(method, details, time.time()):
                    run_command('now_playing', [])
                if isinstance(details, dict) and (method == 'Player.OnPlay' or details.get('playlistid') == 0):
                    queue_watch.changed()
            if sender == 'xbmc' and method in ('Player.OnPlay', 'Player.OnStop', 'Player.OnAVStart'):
                player_notice(home, method)
            if sender == 'xbmc' and method == 'Player.OnSeek':
                try:
                    seek = json.loads(data)
                except ValueError:
                    seek = None
                on_seek(home, seek)
            if method == 'Other.segments':
                segments_accept(home, sender)
            if sender == 'xbmc' and method in LIBRARY_CHANGES and not stop.is_set():
                library_watch.changed()
            if sender == 'xbmc' and method in LIBRARY_CHANGES + MUSIC_CHANGES and not stop.is_set():
                home_watch.changed()
            # in order and at once, not as commands: how fast they follow each other counts
            if sender == SENDER and method == 'Other.menu_opened':
                menu_right.opened()
            if sender == SENDER and method == 'Other.menu_right' and not stop.is_set():
                menu_right.pressed()
            message = parse_message(sender, method)
            if message and not stop.is_set():
                run_command(*message)

    home = _home()
    if home.getProperty('nc.service'):
        # another service listens already: run the command, and leave the listening to it
        if first:
            _run(first[0], list(first[1:]))
        return
    started = skin_id()
    monitor = _monitor(Listener)
    # the version this script came with, before nc.service: an update while Kodi runs leaves this
    # script running and the skin compares (Timers.xml nc_update)
    home.setProperty('nc.service.version', service_version())
    home.setProperty('nc.service', '1')
    jellycon_info_load(home, started, xbmc.getCondVisibility('System.AddonIsEnabled(plugin.video.themoviedb.helper)'))
    segments_skin(home, started)
    try:
        if xbmc.getCondVisibility('Player.HasVideo'):  # started while a video plays (skin reload)
            segments_accept(home)
    except Exception as e:  # the skip buttons must not hold up the start
        xbmc.log('nightcity: segments at start failed: {!r}'.format(e), xbmc.LOGERROR)
    try:
        onboard_start()
    except Exception as e:  # the tour must not hold up the start
        xbmc.log('nightcity: tour failed: {!r}'.format(e), xbmc.LOGERROR)
    if first:
        _run(first[0], list(first[1:]))
    # after a skin switch nothing runs startup, and each skin has its own Home key setting
    _run('home_keymap', [])
    run_command('combo', [])
    threading.Thread(target=hero_watch, args=(monitor, stop), daemon=True).start()
    threading.Thread(target=seek_watch, args=(monitor, stop), daemon=True).start()
    version = home.getProperty('nc.service.version')
    while not monitor.waitForAbort(1):
        update_seen(home, version, xbmc.getInfoLabel('System.AddonVersion({})'.format(started)))
        if skin_id() != started:
            # another skin is active: leave, and start the service of the new skin (Home of the new
            # skin looked at nc.service too early to start it)
            stop.set()
            home.clearProperty('nc.service')
            home.clearProperty('nc.service.version')
            _start_next(monitor, home)
            return
    stop.set()
    # Kodi ends: it holds the GUI while it waits for this script, so no window calls here


COMMANDS['service'] = service


def main(argv):
    if argv and argv[0] in COMMANDS:
        COMMANDS[argv[0]](*argv[1:])


if __name__ == '__main__':
    main(sys.argv[1:])
