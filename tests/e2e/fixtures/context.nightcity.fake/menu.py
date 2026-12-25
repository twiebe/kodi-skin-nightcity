"""A submenu as add-ons build it: a select dialog, its second choice opens another one. What each
returned goes to Window(Home).Property(nc.test.ctx)."""
import xbmc
import xbmcgui

HOME = xbmcgui.Window(10000)


def ask(heading, choices):
    pick = xbmcgui.Dialog().select(heading, choices)
    HOME.setProperty('nc.test.ctx', '{}{}={} '.format(HOME.getProperty('nc.test.ctx'), heading, pick))
    return pick


if __name__ == '__main__':
    xbmc.sleep(int(HOME.getProperty('nc.test.ctx.delay') or 0))
    if ask('first', ['Favourite', 'Playlist', 'Refresh']) == 1:
        ask('second', ['One', 'Two'])
