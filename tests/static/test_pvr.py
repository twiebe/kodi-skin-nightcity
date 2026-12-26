"""Live TV and radio (Kodi's PVR): the windows Kodi opens by file name, with the ids it drives.

Kodi has no fallback for a window file a skin lacks: an empty page opens. The windows are the same for TV
and radio (Kodi loads the file twice, e.g. as tvchannels and radiochannels)."""
import importlib.util
import xml.etree.ElementTree as ET

import pytest

from conftest import ROOT, parse
from navigation import load

WINDOWS = ('MyPVRChannels.xml', 'MyPVRGuide.xml', 'MyPVRRecordings.xml', 'MyPVRTimers.xml',
           'MyPVRSearch.xml')
DIALOGS = ('DialogPVRInfo.xml', 'DialogPVRChannelsOSD.xml', 'DialogPVRChannelGuide.xml')
LIVE = 'VideoPlayer.Content(livetv)'


def nightcity():
    spec = importlib.util.spec_from_file_location('nightcity', ROOT / 'scripts' / 'nightcity.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def controls(name):
    return {c.get('id'): c for c in load(name).iter('control') if c.get('id')}


def actions(control, tag='onclick'):
    return [(a.get('condition') or '', a.text) for a in control.findall(tag)]


def variable(name):
    var = next(v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable') if v.get('name') == name)
    return [(v.get('condition'), v.text) for v in var.findall('value')]


@pytest.mark.parametrize('name', WINDOWS + DIALOGS)
def test_window_exists(name):
    assert (ROOT / '1080i' / name).exists()


@pytest.mark.parametrize('name', WINDOWS)
def test_tabs_lead_to_every_part(name):
    """One line of tabs on top of every page: channels, guide, recordings, timers, and TV or radio
    where there are both. The page opens on its content, Up goes to the tabs, Up again leaves.
    A tab opens its page on focus, with the focus still on it; Down or OK goes into it."""
    c = controls(name)
    assert 'PvrPageFocus' in [i.text for i in parse(ROOT / '1080i' / name).findall('include')]
    assert c['50'].findtext('onup') == '9060'
    assert c['9060'].findtext('ondown') == '50' and c['9060'].findtext('onup') == 'Action(Back)'
    for tab, target in (('9061', 'PvrChannelsWindow'), ('9062', 'PvrGuideWindow'),
                        ('9063', 'PvrRecordingsWindow'), ('9064', 'PvrTimersWindow')):
        # replaced, not stacked: Back leaves TV instead of walking back through the tabs
        other = '!String.IsEqual(Window.Property(xmlfile),MyPVR{}.xml)'.format(target[3:-6])
        assert actions(c[tab], 'onfocus') == [(other, 'SetProperty(nc.pvr.tabs,1,home)'),
                                              (other, 'ReplaceWindow($VAR[{}])'.format(target))]
        assert actions(c[tab]) == [('', 'SetFocus(50)')]
    assert 'PVR.HasRadioChannels' in c['9065'].findtext('visible')


@pytest.mark.parametrize('name', ('Channels', 'Guide', 'Recordings', 'Timers'))
def test_tabs_stay_with_tv_or_radio(name):
    assert variable('Pvr{}Window'.format(name)) == [('$EXP[PvrRadio]', 'Radio' + name), (None, 'TV' + name)]


@pytest.mark.parametrize('name', ('MyPVRChannels.xml', 'MyPVRGuide.xml'))
def test_group_choice(name):
    """Kodi's button 28 opens the choice of the channel group and has Kodi's own label: it stays
    hidden, a tab clicks it."""
    c = controls(name)
    assert c['28'].findtext('visible') == 'false'
    assert actions(c['9066']) == [('', 'SendClick(28)')]


def test_guide_grid():
    grid = controls('MyPVRGuide.xml')['50']
    assert grid.get('type') == 'epggrid'
    for layout in ('rulerlayout', 'channellayout', 'focusedchannellayout', 'itemlayout', 'focusedlayout'):
        assert grid.find(layout) is not None, layout
    # Kodi stretches ids 1 (text) and 2 (plate) to the length of the programme
    for layout in ('itemlayout', 'focusedlayout'):
        assert {'1', '2'} <= {c.get('id') for c in grid.find(layout).iter('control')}


def test_info_dialog_buttons():
    """One file for a programme and a recording. Of a programme Kodi hides the buttons that do not
    apply; a recording has only play and find similar, there Kodi leaves the others to the skin."""
    c = controls('DialogPVRInfo.xml')
    for button in ('4', '5', '6', '8', '9', '10', '11'):
        assert c[button].get('type') == 'button', button
    for button in ('5', '6', '9', '10', '11'):
        assert c[button].findtext('visible') == 'Window.IsActive(pvrguideinfo)', button
    for button in ('4', '8'):
        assert c[button].findtext('visible') == 'true', button


@pytest.mark.parametrize('name', DIALOGS[1:])
def test_lists_over_the_video(name):
    assert controls(name)['11'].get('type') == 'list'


def test_live_buttons_of_the_osd():
    """Live TV has no chapters: their button gives way to channels, guide and record."""
    c = controls('VideoOSD.xml')
    assert c['608'].findtext('visible') == '!' + LIVE
    for button in ('615', '616'):
        assert c[button].findtext('visible') == LIVE
    assert c['617'].findtext('visible') == LIVE + ' + PVR.CanRecordPlayingChannel'
    assert actions(c['615'])[-1][1] == 'ActivateWindow(pvrosdchannels)'
    assert actions(c['616'])[-1][1] == 'ActivateWindow(TVGuide)'
    assert ('', 'PVR.ToggleRecordPlayingChannel') in actions(c['617'])


def test_live_times_are_the_programmes():
    """The stream of a channel has no end: line, times and "ends at" follow the programme."""
    assert (LIVE, '$INFO[PVR.EpgEventFinishTime]') in variable('PlayerFinish')
    assert controls('VideoOSD.xml')['650'].findtext('label').count('$VAR[PlayerFinish]') == 1
    infos = {c.findtext('info') for c in load('DialogSeekBar.xml').iter('control') if c.get('type') == 'progress'}
    assert 'PVR.EpgEventProgress' in infos


def test_channel_without_a_programme_shows_no_times_of_one():
    """Kodi's programme times are 00:00 and negative then, never empty."""
    epg = 'VideoPlayer.HasEpg'
    values = variable('PlayerTimesLive')
    assert all(epg in (condition or '') for condition, text in values if 'EpgEvent' in text)
    assert values[-1][0] is None and 'Player.Time' in values[-1][1]
    for name, count in (('DialogSeekBar.xml', 2), ('VideoOSD.xml', 0)):
        of_it = [c for c in load(name).iter('control') if 'PVR.EpgEvent' in (c.findtext('info') or '') + (c.findtext('label') or '')]
        assert len(of_it) >= count
        assert all(epg in c.findtext('visible') for c in of_it)
    for name in ('VideoOSD.xml', 'DialogFullScreenInfo.xml'):
        label = next(c for c in load(name).iter('control') if '$VAR[PlayerFinish]' in (c.findtext('label') or ''))
        assert '![{} + !{}]'.format(LIVE, epg) in label.findtext('visible')


def test_up_from_the_tabs_names_the_folder_above():
    assert variable('HintPvrBack')[-1] == (None, '$VAR[HintWindowBack]')
    assert any('pvr://recordings/' in (condition or '') and text == '$LOCALIZE[31480]'
               for condition, text in variable('HintPvrBack'))


def test_live_keys():
    """Kodi reads its live TV keys before the video's: Down opens the controls there too."""
    keymap = nightcity().back_keymap()
    live = ET.fromstring(keymap).find('fullscreenlivetv')
    for device in ('keyboard', 'remote'):
        assert live.findtext(device + '/down') == 'OSD'
        assert live.findtext(device + '/up') == 'ActivateWindow(pvrosdchannels)'
    # not in Kodi's live section for remotes: OK would be the video's, pause
    assert live.findtext('remote/select') == 'OSD'


@pytest.mark.parametrize('name', ('MyPVRChannels.xml', 'MyPVRGuide.xml', 'VideoFullScreen.xml',
                                  'MusicVisualisation.xml', 'DialogPVRChannelsOSD.xml'))
def test_typed_channel_number_shows(name):
    assert any(c.findtext('label') == '$INFO[PVR.ChannelNumberInput]' for c in load(name).iter('control'))


def test_quick_menu_link():
    """The way in: a link of the quick menu, only with a PVR client. The last one, so the others
    keep their place (Kodi clicks a static list by position)."""
    item = controls('Custom_1170_QuickMenu.xml')['1230'].findall('content/item')[-1]
    assert item.findtext('visible') == 'System.HasPVRAddon'
    assert [a for _, a in actions(item)] == ['Dialog.Close(1170,true)', 'SetProperty(nc.go,tv,home)', 'ActivateWindow(1160)']
    loads = [(a.get('condition') or '', a.text) for a in parse(ROOT / '1080i' / 'Custom_1160_HomeKey.xml').findall('onload')]
    assert any(text == 'ActivateWindow(TVChannels)' and 'nc.go),tv' in condition for condition, text in loads)
