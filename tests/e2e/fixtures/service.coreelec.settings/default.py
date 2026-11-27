"""Opens a window under the name of CoreELEC's own, until Back."""
import xbmcaddon
import xbmcgui

BACK = (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK)


class Window(xbmcgui.WindowXML):
    def onAction(self, action):
        if action.getId() in BACK:
            self.close()


window = Window('service-CoreELEC-Settings-mainWindow.xml', xbmcaddon.Addon().getAddonInfo('path'), 'Default', '1080i')
window.doModal()
del window
