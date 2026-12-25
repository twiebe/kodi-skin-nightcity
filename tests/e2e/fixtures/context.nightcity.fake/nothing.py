"""An entry that acts at once and opens no dialog."""
import xbmcgui

HOME = xbmcgui.Window(10000)
HOME.setProperty('nc.test.ctx', HOME.getProperty('nc.test.ctx') + 'nothing ')
