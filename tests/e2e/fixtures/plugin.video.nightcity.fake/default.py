"""The top folder holds one folder and two titles, the folder five titles, ?folder=empty nothing;
nothing plays. Each title carries when it was listed (loaded), so a test sees a row load again."""
import sys
import time

import xbmcgui
import xbmcplugin

BASE, HANDLE, QUERY = sys.argv[0], int(sys.argv[1]), sys.argv[2]


def title(name):
    item = xbmcgui.ListItem(name)
    item.getVideoInfoTag().setTitle(name)
    item.getVideoInfoTag().setMediaType('movie')
    item.setProperty('loaded', repr(time.time()))
    xbmcplugin.addDirectoryItem(HANDLE, BASE + '?play=' + name.replace(' ', '_'), item, isFolder=False)


if QUERY == '?folder=empty':
    pass
elif QUERY == '?folder=picks':
    for n in range(1, 6):
        title('Neon pick {}'.format(n))
else:
    xbmcplugin.addDirectoryItem(HANDLE, BASE + '?folder=picks', xbmcgui.ListItem('Neon picks'), isFolder=True)
    title('Top title 1')
    title('Top title 2')
xbmcplugin.endOfDirectory(HANDLE)
