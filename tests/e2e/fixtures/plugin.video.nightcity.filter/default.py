"""Folders that filter themselves as docs/plugin-filter.md says: ?folder=movies (watched, genre,
res, studio), ?folder=episodes (watched), ?folder=albums (genre), ?folder=mixed and ?folder=long (no filter).
Each takes its filter as query parameters, values of a key or, keys and. Nothing plays.
lib/movies is the movies folder at a path, as Jellybear's folders are (browse/<cid>/<id>): the
parents of its path (lib/) are no folders, the add-on fails them."""
import sys
import urllib.parse

import xbmcgui
import xbmcplugin

BASE, HANDLE, QUERY = sys.argv[0], int(sys.argv[1]), sys.argv[2]

# title, year, genre, studio, height, play count
MOVIES = [('Arrival Point', 2016, 'Drama', 'Kdev Films', 2160, 0),
          ('Bright Harbour', 2004, 'Comedy', 'Neon Studio', 1080, 1),
          ('Crimson Line', 2019, 'Crime', 'Kdev Films', 1080, 0),
          ('Dust Signal', 2021, 'Drama', 'Neon Studio', 720, 2),
          ('Echo Valley', 2011, 'Crime', 'Kdev Films', 2160, 0),
          ('Fable Road', 1999, 'Comedy', 'Neon Studio', 480, 0)]
EPISODES = [('Pilot', 1, 1), ('Second', 0, 2), ('Third', 0, 3)]  # name, play count, number
ALBUMS = [('Night Drive', 'Synthwave'), ('Blue Hour', 'Jazz'), ('Static Sky', 'Synthwave'), ('Iron Garden', 'Rock')]
RES = {2160: '2160', 1080: '1080', 720: '720', 480: '480'}

ROOT = 'plugin://plugin.video.nightcity.filter/'
PATH = BASE[len(ROOT):].rstrip('/') if BASE.startswith(ROOT) else ''
folder, _, _ = QUERY.lstrip('?').partition('&')
folder = dict(urllib.parse.parse_qsl(folder)).get('folder', '')
if PATH == 'lib/movies':
    folder = 'movies'
elif PATH:
    xbmcplugin.endOfDirectory(HANDLE, False)
    sys.exit()
params = urllib.parse.parse_qsl(QUERY.lstrip('?'))
wanted = {}
for key, value in params:
    if key != 'folder':
        wanted.setdefault(key, []).append(value)
active = urllib.parse.urlencode([(k, v) for k, v in params if k != 'folder'])
base = BASE if PATH else '{}?folder={}'.format(BASE, folder)


def watched_state(count):
    return 'watched' if count else 'unwatched'


def keep(values):
    """values: {key: value of the title}; every key asked for has one of the title's."""
    return all(values.get(key) in asked for key, asked in wanted.items() if key in values)


def offer(groups, genres=(), studios=()):
    xbmcplugin.setProperty(HANDLE, 'filter.groups', ','.join(groups))
    xbmcplugin.setProperty(HANDLE, 'filter.genre', '|'.join(sorted(set(genres))))
    xbmcplugin.setProperty(HANDLE, 'filter.studio', '|'.join(sorted(set(studios))))
    xbmcplugin.setProperty(HANDLE, 'filter.base', base)
    xbmcplugin.setProperty(HANDLE, 'filter.active', active)


if folder == 'movies':
    xbmcplugin.setContent(HANDLE, 'movies')
    xbmcplugin.setPluginCategory(HANDLE, 'Filter movies')
    offer(['watched', 'genre', 'res', 'studio'], [m[2] for m in MOVIES], [m[3] for m in MOVIES])
    for name, year, genre, studio, height, count in MOVIES:
        if not keep({'watched': watched_state(count), 'genre': genre, 'studio': studio, 'res': RES[height]}):
            continue
        item = xbmcgui.ListItem(name)
        tag = item.getVideoInfoTag()
        tag.setTitle(name)
        tag.setYear(year)
        tag.setGenres([genre])
        tag.setStudios([studio])
        tag.setPlaycount(count)
        tag.setMediaType('movie')
        item.setProperty('IsPlayable', 'true')
        xbmcplugin.addDirectoryItem(HANDLE, BASE + '?play=' + name.replace(' ', '_'), item, isFolder=False)
    xbmcplugin.addSortMethod(HANDLE, xbmcplugin.SORT_METHOD_LABEL)
    xbmcplugin.addSortMethod(HANDLE, xbmcplugin.SORT_METHOD_VIDEO_YEAR)
elif folder == 'long':  # titles of one letter, 10 a month added from January 2026 on, never played
    xbmcplugin.setContent(HANDLE, 'movies')
    for number in range(40):
        name = 'Bulk {:02}'.format(number)
        item = xbmcgui.ListItem(name)
        tag = item.getVideoInfoTag()
        tag.setTitle(name)
        tag.setDateAdded('2026-{:02}-{:02} 10:00:00'.format(number // 10 + 1, number % 10 + 11))
        tag.setMediaType('movie')
        item.setProperty('IsPlayable', 'true')
        xbmcplugin.addDirectoryItem(HANDLE, BASE + '?play=' + name.replace(' ', '_'), item, isFolder=False)
    xbmcplugin.addSortMethod(HANDLE, xbmcplugin.SORT_METHOD_LABEL)
    xbmcplugin.addSortMethod(HANDLE, xbmcplugin.SORT_METHOD_DATEADDED)
elif folder == 'episodes':
    xbmcplugin.setContent(HANDLE, 'episodes')
    offer(['watched'])
    for name, count, number in EPISODES:
        if not keep({'watched': watched_state(count)}):
            continue
        item = xbmcgui.ListItem(name)
        tag = item.getVideoInfoTag()
        tag.setTitle(name)
        tag.setTvShowTitle('Kdev Show')
        tag.setSeason(1)
        tag.setEpisode(number)
        tag.setPlaycount(count)
        tag.setMediaType('episode')
        item.setProperty('IsPlayable', 'true')
        xbmcplugin.addDirectoryItem(HANDLE, BASE + '?play=' + name, item, isFolder=False)
elif folder == 'albums':
    xbmcplugin.setContent(HANDLE, 'albums')
    offer(['genre'], [a[1] for a in ALBUMS])
    for name, genre in ALBUMS:
        if not keep({'genre': genre}):
            continue
        item = xbmcgui.ListItem(name)
        tag = item.getMusicInfoTag()
        tag.setAlbum(name)
        tag.setGenres([genre])
        tag.setMediaType('album')
        xbmcplugin.addDirectoryItem(HANDLE, BASE + '?album=' + name.replace(' ', '_'), item, isFolder=True)
elif folder == 'mixed':
    for name in ('One', 'Two'):
        xbmcplugin.addDirectoryItem(HANDLE, BASE + '?play=' + name, xbmcgui.ListItem(name), isFolder=False)
else:
    for name in ('movies', 'episodes', 'albums', 'mixed'):
        xbmcplugin.addDirectoryItem(HANDLE, BASE + '?folder=' + name, xbmcgui.ListItem(name), isFolder=True)
    xbmcplugin.addDirectoryItem(HANDLE, BASE + 'lib/movies', xbmcgui.ListItem('lib movies'), isFolder=True)
xbmcplugin.endOfDirectory(HANDLE)
