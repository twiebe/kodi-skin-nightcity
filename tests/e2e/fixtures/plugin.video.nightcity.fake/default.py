"""The top folder holds one folder and two titles, the folder five titles, ?folder=empty nothing;
?folder=episodes two episodes and ?folder=movies two movies without a library id, as a Jellyfin
folder lists them: the first of each has a copy in kodi-dev's library, the second none. Nothing
plays, but ?resolve=URL&wait=S: it resolves to URL after S seconds, as a slow add-on (a busy
box, a slow server) starts the next item of a playlist. Each title carries when it was listed
(loaded), so a test sees a row load again."""
import sys
import time
from urllib.parse import parse_qs

import xbmcgui
import xbmcplugin

BASE, HANDLE, QUERY = sys.argv[0], int(sys.argv[1]), sys.argv[2]


def title(name):
    item = xbmcgui.ListItem(name)
    item.getVideoInfoTag().setTitle(name)
    item.getVideoInfoTag().setMediaType('movie')
    item.setProperty('loaded', repr(time.time()))
    xbmcplugin.addDirectoryItem(HANDLE, BASE + '?play=' + name.replace(' ', '_'), item, isFolder=False)


def episode(show, season, number, name):
    item = xbmcgui.ListItem(name)
    tag = item.getVideoInfoTag()
    tag.setTitle(name)
    tag.setTvShowTitle(show)
    tag.setSeason(season)
    tag.setEpisode(number)
    tag.setMediaType('episode')
    item.setProperty('IsPlayable', 'true')
    xbmcplugin.addDirectoryItem(HANDLE, BASE + '?play=' + name.replace(' ', '_'), item, isFolder=False)


def movie(name, year):
    item = xbmcgui.ListItem(name)
    tag = item.getVideoInfoTag()
    tag.setTitle(name)
    tag.setYear(year)
    tag.setMediaType('movie')
    item.setProperty('IsPlayable', 'true')
    xbmcplugin.addDirectoryItem(HANDLE, BASE + '?play=' + name.replace(' ', '_'), item, isFolder=False)


if QUERY.startswith('?resolve='):
    args = parse_qs(QUERY[1:])
    time.sleep(float(args['wait'][0]))
    resolved = xbmcgui.ListItem('Slow start', path=args['resolve'][0])
    resolved.getVideoInfoTag().setMediaType('episode')
    xbmcplugin.setResolvedUrl(HANDLE, True, resolved)
elif QUERY == '?folder=empty':
    pass
elif QUERY == '?folder=episodes':
    xbmcplugin.setContent(HANDLE, 'episodes')
    episode('Kdev Show', 1, 2, 'Second')
    episode('Neon Nowhere', 3, 7, 'Lost signal')
elif QUERY == '?folder=movies':
    xbmcplugin.setContent(HANDLE, 'movies')
    movie('Kdev Beta', 2002)
    movie('Neon Drift', 2031)
elif QUERY == '?folder=picks':
    for n in range(1, 6):
        title('Neon pick {}'.format(n))
else:
    xbmcplugin.addDirectoryItem(HANDLE, BASE + '?folder=picks', xbmcgui.ListItem('Neon picks'), isFolder=True)
    title('Top title 1')
    title('Top title 2')
if not QUERY.startswith('?resolve='):
    xbmcplugin.endOfDirectory(HANDLE)
