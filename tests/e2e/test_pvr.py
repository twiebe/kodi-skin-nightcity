"""Live TV with the PVR client IPTV Simple: made-up channels, guide and recordings, all offline
(kodi-dev, tools/pvr.py up --skin DIR). Only on a Kodi with a PVR client, skipped elsewhere:

    KDEV_POOL=pvr .venv/bin/python -m pytest tests/e2e/test_pvr.py -m e2e -q -p no:cacheprovider
"""
import subprocess
import time

import pytest

from conftest import KODI_DEV, action, builtin, cond, info, rpc, settle, wait_for

pytestmark = [pytest.mark.e2e, pytest.mark.pvr]

SPOT = 'Container(8800).ListItem.ChannelName'
LIVE = 'Player.HasVideo + VideoPlayer.Content(livetv)'
CHANNEL = 'VideoPlayer.ChannelName'


def on_now():
    try:
        channels = rpc('PVR.GetChannels', {'channelgroupid': 'alltv', 'properties': ['broadcastnow']})['channels']
    except (RuntimeError, KeyError):
        return False  # the PVR manager is still starting
    # not the public broadcasters (tools/pvr.py up --public), nor an old guide
    return any(c['label'] == 'Kdev One' and c.get('broadcastnow') for c in channels)


def wait_on_now(seconds):
    end = time.time() + seconds
    while time.time() < end:
        if on_now():
            return True
        time.sleep(0.5)
    return False


@pytest.fixture(scope='module')
def channels():
    if not cond('System.HasPVRAddon')['System.HasPVRAddon']:
        pytest.skip('no PVR client on this Kodi (kodi-dev tools/pvr.py up)')
    if not wait_on_now(15):
        subprocess.run([str(KODI_DEV / 'tools' / 'pvr.py'), 'guide'], check=True, capture_output=True)
        assert wait_on_now(30), 'the PVR client gives no programme'


def stop():
    for player in rpc('Player.GetActivePlayers'):
        rpc('Player.Stop', {'playerid': player['playerid']})


@pytest.fixture
def tv_page(channels, home):
    """The TV page of Home, its tab focused."""
    builtin('SetFocus(9130)')
    wait_for('Control.HasFocus(9130) + Control.IsVisible(8850) + Integer.IsGreater(Container(8822).NumItems,10)', timeout=15)
    yield
    stop()


@pytest.fixture
def tv(tv_page):
    """The channel list, opened as a user does: the TV page of Home, OK on its tab."""
    action('select')
    wait_for('Window.IsActive(tvchannels) + Control.HasFocus(50) + Integer.IsGreater(Container(50).NumItems,10)')
    builtin('SetFocus(50,0,absolute)')


def spotlight(source='', order='', group=''):
    """The settings of the TV page's spotlight; Home takes them when it opens."""
    keep = source == 'group' and not group  # chosen in the dialog before
    for name, value in (('spotlight', source), ('order', order), ('group', group)):
        if not (keep and name == 'group'):
            builtin('Skin.SetString(nc.tv.{},{})'.format(name, value) if value else 'Skin.Reset(nc.tv.{})'.format(name))
    builtin('ActivateWindow(settings)')
    wait_for('Window.IsActive(settings)')
    builtin('ActivateWindow(home)')
    wait_for('Window.IsActive(home)')
    builtin('SetFocus(9130)')
    wait_for('Control.HasFocus(9130) + Integer.IsGreater(Container(8822).NumItems,10)', timeout=15)


@pytest.fixture
def chosen(tv_page):
    yield spotlight
    stop()
    wait_for('!Player.HasMedia', timeout=15)
    spotlight()


def play():
    action('select')
    wait_for(LIVE, timeout=15)
    builtin('ActivateWindow(fullscreenvideo)')
    wait_for('Window.IsActive(fullscreenvideo) + !Window.IsActive(videoosd)')


def key(button):
    """A key of the remote, through the keymaps (action() goes past them)."""
    rpc('Input.ButtonEvent', {'button': button, 'keymap': 'KB'})
    settle()


TABS = ['tvchannels', 'tvguide', 'tvrecordings', 'tvtimers']


def to_tab(window):
    """Up to the tabs, then along them: every step shows the next page, the focus stays on the tabs."""
    action('up')
    wait_for('ControlGroup(9060).HasFocus')
    at = next(i for i, w in enumerate(TABS) if cond('Window.IsActive({})'.format(w))['Window.IsActive({})'.format(w)])
    for i in range(at + 1, TABS.index(window) + 1):
        action('right')
        wait_for('Window.IsActive({}) + Control.HasFocus({})'.format(TABS[i], 9061 + i))


def tab(window):
    """... and down into it."""
    to_tab(window)
    action('down')
    wait_for('Window.IsActive({}) + Control.HasFocus(50)'.format(window))


def test_spotlight_steps_through_a_group(chosen):
    """The group is chosen in the skin settings, below last played, all channels and Main."""
    chosen()
    builtin('ActivateWindow(skinsettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('SetFocus(9013)')
    wait_for('Control.IsVisible(1411)')
    builtin('SetFocus(1411)')
    action('select')
    wait_for('Window.IsActive(selectdialog)')
    for _ in range(3):
        action('down')
    action('select')
    wait_for('!Window.IsActive(selectdialog) + String.IsEqual(Skin.String(nc.tv.spotlight),group) + '
             'String.IsEqual(Skin.String(nc.tv.group.name),News)')
    chosen('group', 'number')
    wait_for('Integer.IsEqual(Container(8800).NumItems,3) + String.IsEqual({},Kdev News)'.format(SPOT), timeout=15)
    builtin('SetFocus(8854)')
    action('right')
    wait_for('String.IsEqual({},Kdev World) + Control.HasFocus(8854)'.format(SPOT))
    builtin('SetFocus(8852)')
    action('left')
    wait_for('String.IsEqual({},Kdev News) + Control.HasFocus(8852)'.format(SPOT))


def test_spotlight_of_a_group_that_is_gone_takes_all_channels(chosen):
    chosen('group', 'number', 'Gone@2')
    wait_for('Integer.IsGreater(Container(8800).NumItems,10) + String.IsEqual({},Kdev One)'.format(SPOT), timeout=15)


def test_spotlight_passes_a_channel_without_a_programme(chosen):
    """Back from the first channel is the last one, Kdev Ohne, which has none."""
    chosen('all', 'number')
    wait_for('Integer.IsGreater(Container(8800).NumItems,10) + String.IsEqual({},Kdev One)'.format(SPOT), timeout=15)
    builtin('SetFocus(8852)')
    action('left')
    wait_for('String.IsEqual({},Kdev West)'.format(SPOT))


def test_page_without_spotlight_starts_with_its_rows(chosen):
    chosen('off')
    wait_for('!Control.IsVisible(8850)')
    action('down')
    wait_for('ControlGroup(8810).HasFocus + !Control.IsVisible(8807)')
    action('up')
    wait_for('Control.HasFocus(9130)')


def test_home_page_goes_down_and_plays_a_channel(chosen):
    chosen(order='lastplayed')
    action('down')
    wait_for('Control.HasFocus(8852)')
    action('down')
    wait_for('ControlGroup(8810).HasFocus')
    builtin('SetFocus(8822,0,absolute)')
    wait_for('Control.HasFocus(8822) + String.IsEqual(ListItem.ChannelName,Kdev One)')
    action('select')
    wait_for(LIVE + ' + String.IsEqual({},Kdev One)'.format(CHANNEL), timeout=15)
    action('stop')
    wait_for('!Player.HasMedia + Window.IsActive(home) + String.IsEqual({},Kdev One)'.format(SPOT), timeout=15)
    builtin('SetFocus(8822,1,absolute)')
    wait_for('Control.HasFocus(8822) + String.IsEqual(ListItem.ChannelName,Kdev Two) + Control.IsVisible(8807)')
    action('select')
    wait_for(LIVE + ' + String.IsEqual({},Kdev Two)'.format(CHANNEL), timeout=15)
    # it is the one watched last now: the hero's, and its button plays it again
    action('stop')
    wait_for('!Player.HasMedia + Window.IsActive(home)', timeout=15)
    wait_for('String.IsEqual({},Kdev Two)'.format(SPOT), timeout=15)
    builtin('SetFocus(8852)')
    action('select')
    wait_for(LIVE + ' + String.IsEqual({},Kdev Two)'.format(CHANNEL), timeout=15)


def test_home_page_opens_a_recording(tv_page):
    """OK does what Kodi's default select action says, its page out of the box; play has the focus."""
    builtin('SetFocus(8823)')
    wait_for('Control.HasFocus(8823)')
    action('select')
    wait_for('Window.IsActive(pvrrecordinginfo) + Control.HasFocus(8)')
    action('select')
    wait_for('Player.HasVideo + PVR.IsPlayingRecording', timeout=15)


@pytest.mark.parametrize('button, window', [('8853', 'tvguide'), ('8854', 'tvrecordings')])
def test_home_page_opens_the_pages(tv_page, button, window):
    builtin('SetFocus({})'.format(button))
    action('select')
    wait_for('Window.IsActive({})'.format(window))
    action('back')
    wait_for('Window.IsActive(home) + Control.HasFocus({})'.format(button))


def test_channel_list_shows_what_is_on(tv):
    labels = info('ListItem.ChannelName', 'ListItem.Title', 'ListItem.NextTitle', 'ListItem.EndTime')
    assert labels['ListItem.ChannelName'] == 'Kdev One'
    assert labels['ListItem.Title'] and labels['ListItem.NextTitle'] and labels['ListItem.EndTime'] and cond('ListItem.HasEpg')['ListItem.HasEpg']
    # Up on the first row leads to the tabs, Up again leaves
    action('up')
    wait_for('Control.HasFocus(9061)')
    action('up')
    wait_for('Window.IsActive(home)')


def test_tabs_replace_the_window(tv):
    """Back leaves live TV from any tab, it does not walk back through them."""
    tab('tvguide')
    tab('tvrecordings')
    tab('tvtimers')
    action('back')
    wait_for('Window.IsActive(home)')


def test_tabs_show_their_page_on_focus(tv):
    """Left and Right walk the pages without leaving the tabs; a page opened anew starts on its
    content again."""
    to_tab('tvtimers')
    action('left')
    wait_for('Window.IsActive(tvrecordings) + Control.HasFocus(9063)')
    action('up')
    wait_for('Window.IsActive(home)')
    builtin('ActivateWindow(TVRecordings)')
    wait_for('Window.IsActive(tvrecordings) + Control.HasFocus(50)')


def test_group_narrows_the_list(tv):
    everything = int(info('Container(50).NumItems')['Container(50).NumItems'])
    try:
        action('up')
        builtin('SetFocus(9066)')
        action('select')
        wait_for('Window.IsActive(selectdialog)')
        action('down', 'select')
        wait_for('!Window.IsActive(selectdialog) + Integer.IsLess(Container(50).NumItems,{})'.format(everything))
        assert 'Main' in info('Control.GetLabel(28)')['Control.GetLabel(28)']
    finally:  # Kodi keeps the group for every window
        builtin('SetFocus(9066)')
        action('select')
        wait_for('Window.IsActive(selectdialog)')
        action('firstpage', 'select')
        wait_for('Integer.IsEqual(Container(50).NumItems,{})'.format(everything))


def test_guide_moves_in_time_and_leaves_upwards(tv):
    tab('tvguide')
    first = info('ListItem.Title', 'ListItem.StartTime', 'ListItem.ChannelName')
    action('right')
    assert info('ListItem.StartTime', 'ListItem.ChannelName') != first
    row = info('ListItem.ChannelName')['ListItem.ChannelName']
    action('down')
    assert info('ListItem.ChannelName')['ListItem.ChannelName'] != row
    for _ in range(12):
        action('up')
        if cond('ControlGroup(9060).HasFocus')['ControlGroup(9060).HasFocus']:
            break
    wait_for('Control.HasFocus(9062)')


def test_programme_page_sets_a_reminder(tv):
    """Kodi hides the buttons that do not apply: no client here records, so a coming programme
    offers a reminder. It shows in the timers."""
    tab('tvguide')
    action('right', 'right', 'info')
    wait_for('Window.IsActive(pvrguideinfo) + Control.HasFocus(5)')
    shown = cond(*('Control.IsVisible({})'.format(i) for i in (4, 5, 6, 8, 9, 10, 11)))
    assert {i for i in (4, 5, 6, 8, 9, 10, 11) if shown['Control.IsVisible({})'.format(i)]} >= {4, 5, 11}
    assert not shown['Control.IsVisible(6)'] and not shown['Control.IsVisible(8)']
    title = info('ListItem.Title')['ListItem.Title']
    before = {t['timerid'] for t in rpc('PVR.GetTimers').get('timers', [])}
    try:
        builtin('SetFocus(11)')
        action('select')
        wait_for('!Window.IsActive(pvrguideinfo)')
        # Kodi may ask for the reminder's settings first
        if cond('System.HasActiveModalDialog')['System.HasActiveModalDialog']:
            pytest.fail('a dialog came up: {}'.format(info('System.CurrentWindow')))
        tab('tvtimers')
        wait_for('Integer.IsGreater(Container(50).NumItems,1)')
        action('down')
        wait_for('String.Contains(ListItem.Label,{})'.format(title.split(',')[0]))
    finally:
        for timer in rpc('PVR.GetTimers').get('timers', []):
            if timer['timerid'] not in before:
                rpc('PVR.DeleteTimer', {'timerid': timer['timerid']})


def test_recordings_open_a_folder_and_play(tv):
    tab('tvrecordings')
    builtin('SetFocus(50,0,absolute)')
    wait_for('ListItem.IsFolder')
    wait_for('String.IsEqual(ListItem.Property(totalepisodes),2)')
    # the picture of its newest recording
    wait_for('!Container(9072).IsUpdating + String.Contains(Container(9072).ListItem(0).Label,Harbour)')
    assert 'programme' in info('Container(9072).ListItem(0).Icon')['Container(9072).ListItem(0).Icon']
    action('select')
    wait_for('String.Contains(ListItem.Label,Harbour) + !ListItem.IsFolder | ListItem.IsParentFolder')
    if cond('ListItem.IsParentFolder')['ListItem.IsParentFolder']:
        action('down')
    action('info')
    # a recording has its own two buttons
    wait_for('Window.IsActive(pvrrecordinginfo) + Control.HasFocus(8)')
    shown = cond(*('Control.IsVisible({})'.format(i) for i in (4, 5, 6, 9, 10, 11)))
    assert [i for i in (4, 5, 6, 9, 10, 11) if shown['Control.IsVisible({})'.format(i)]] == [4]
    action('select')
    wait_for('Player.HasVideo + PVR.IsPlayingRecording', timeout=15)
    action('stop')
    wait_for('!Player.HasMedia + Window.IsActive(tvrecordings)', timeout=15)
    # still in the folder: Kodi opens the window in it again
    wait_for('Control.HasFocus(50) + Control.IsVisible(9058)')
    action('left')  # out of it, onto it
    wait_for('Window.IsActive(tvrecordings) + ListItem.IsFolder + !Control.IsVisible(9058)')
    folder = info('Container.FolderPath')
    action('left')
    assert info('Container.FolderPath') == folder


def test_timer_of_the_home_page_has_the_cursor_on_its_page(tv_page):
    """Two reminders: OK on the second opens the timers with the cursor on it, not on "Add timer..."."""
    before = {t['timerid'] for t in rpc('PVR.GetTimers').get('timers', [])}
    channel = next(c for c in rpc('PVR.GetChannels', {'channelgroupid': 'alltv'})['channels'] if c['label'] == 'Kdev One')
    coming = [b for b in rpc('PVR.GetBroadcasts', {'channelid': channel['channelid'], 'properties': ['isactive', 'wasactive']})['broadcasts']
              if not b['isactive'] and not b['wasactive']]
    try:
        for programme in coming[2:4]:
            rpc('PVR.AddTimer', {'broadcastid': programme['broadcastid'], 'reminder': True})
        wait_for('Integer.IsGreater(Container(8824).NumItems,1)', timeout=15)
        builtin('SetFocus(8824,1,absolute)')
        wait_for('Control.HasFocus(8824) + Integer.IsEqual(Container(8824).CurrentItem,2)')
        path = info('ListItem.FileNameAndPath')['ListItem.FileNameAndPath']
        action('select')
        wait_for('Window.IsActive(tvtimers) + Control.HasFocus(50) + String.IsEqual(ListItem.FileNameAndPath,{})'.format(path))
    finally:
        for timer in rpc('PVR.GetTimers').get('timers', []):
            if timer['timerid'] not in before:
                rpc('PVR.DeleteTimer', {'timerid': timer['timerid']})


def test_new_search_of_the_guide(tv):
    builtin('ActivateWindow(TVSearch)')
    wait_for('Window.IsActive(tvsearch) + Control.HasFocus(50)')
    builtin('SetFocus(50,0,absolute)')
    action('select')
    wait_for('Window.IsActive(pvrguidesearch) + Control.HasFocus(9)')
    action('up')
    wait_for('Control.HasFocus(26)')
    action('down')
    wait_for('Control.HasFocus(9)')
    action('up', 'select')
    wait_for('!Window.IsActive(pvrguidesearch) + Integer.IsGreater(Container(50).NumItems,10)', timeout=15)


def groups():
    return {g['label']: g['channelgroupid'] for g in rpc('PVR.GetChannelGroups', {'channeltype': 'tv'})['channelgroups']}


def test_a_group_of_ones_own(tv):
    """The group manager: a new group, a channel into it and out again."""
    builtin('ActivateWindow(pvrgroupmanager)')
    wait_for('Window.IsActive(pvrgroupmanager) + Control.HasFocus(13)')
    # all channels: nothing is left to add, and no channel can be taken out
    wait_for('Integer.IsEqual(Container(11).NumItems,0) + !Control.IsEnabled(28)')
    action('right')
    wait_for('Control.HasFocus(12)')
    action('right')
    wait_for('Control.HasFocus(26)')
    try:
        action('select')
        wait_for('Window.IsActive(virtualkeyboard)')
        rpc('Input.SendText', {'text': 'Kdev Mine', 'done': True})
        wait_for('!Window.IsActive(virtualkeyboard) + String.IsEqual(Container(13).ListItem.Label,Kdev Mine) + '
                 'Integer.IsEqual(Container(12).NumItems,0) + Control.IsEnabled(28)')
        action('left')
        wait_for('Control.HasFocus(11)')
        action('select')
        wait_for('Integer.IsEqual(Container(12).NumItems,1)')
        action('select')
        wait_for('Integer.IsEqual(Container(12).NumItems,2) + Control.HasFocus(11)')
        action('right', 'select')
        wait_for('Integer.IsEqual(Container(12).NumItems,1) + Control.HasFocus(12)')
        # the last one gone, the empty list still leads on
        action('select')
        wait_for('Integer.IsEqual(Container(12).NumItems,0)')
        action('left')
        wait_for('Control.HasFocus(11)')
        action('select')
        wait_for('Integer.IsEqual(Container(12).NumItems,1)')
        builtin('SetFocus(29)')
        action('select')
        wait_for('!Window.IsActive(pvrgroupmanager)')
        members = rpc('PVR.GetChannels', {'channelgroupid': groups()['Kdev Mine']})['channels']
        assert len(members) == 1
    finally:
        if 'Kdev Mine' in groups():
            if not cond('Window.IsActive(pvrgroupmanager)')['Window.IsActive(pvrgroupmanager)']:
                builtin('ActivateWindow(pvrgroupmanager)')
            wait_for('Window.IsActive(pvrgroupmanager)')
            builtin('SetFocus(13)')
            for _ in groups():
                if info('Container(13).ListItem.Label')['Container(13).ListItem.Label'] == 'Kdev Mine':
                    break
                action('down')
            wait_for('String.IsEqual(Container(13).ListItem.Label,Kdev Mine)')
            builtin('SetFocus(28)')
            action('select')
            wait_for('Window.IsActive(yesnodialog)')
            builtin('SendClick(yesnodialog,11)')
            wait_for('!Window.IsActive(yesnodialog)')
            # the group focused here is the one the channel list shows next: all channels
            builtin('SetFocus(13)')
            for _ in range(20):
                if cond('Integer.IsEqual(Container(13).CurrentItem,1)')['Integer.IsEqual(Container(13).CurrentItem,1)']:
                    break
                action('up')
            wait_for('Integer.IsEqual(Container(13).CurrentItem,1)')
            builtin('SetFocus(29)')
            action('select')
            wait_for('!Window.IsActive(pvrgroupmanager)')
    assert 'Kdev Mine' not in groups()


def test_channel_manager(tv):
    """The rows follow the focused channel; the buttons close their round; Cancel changes nothing."""
    builtin('ActivateWindow(pvrchannelmanager)')
    wait_for('Window.IsActive(pvrchannelmanager) + Control.HasFocus(20) + Control.IsEnabled(7)')
    action('down')
    wait_for('String.IsEqual(Container(20).ListItem.Property(Name),Kdev Two)')
    action('right')
    wait_for('Control.HasFocus(7)')
    action('select')
    wait_for('String.IsEqual(Container(20).ListItem.Property(ActiveChannel),false) + '
             'String.IsEqual(Container(20).ListItem.Property(Changed),true) + Control.IsEnabled(5)')
    action('up')
    wait_for('ControlGroup(9002).HasFocus')
    action('down')
    wait_for('Control.HasFocus(7)')
    builtin('SetFocus(6)')
    action('select')
    wait_for('!Window.IsActive(pvrchannelmanager)')
    assert 'Kdev Two' in {c['label'] for c in rpc('PVR.GetChannels', {'channelgroupid': 'alltv'})['channels']}


def test_find_similar_lists_the_programmes(tv):
    action('info')
    wait_for('Window.IsActive(pvrguideinfo)')
    title = info('ListItem.Title')['ListItem.Title']
    builtin('SetFocus(4)')
    action('select')
    # Kodi's two entries for the search come first
    wait_for('Window.IsActive(tvsearch) + Control.HasFocus(50) + Integer.IsGreater(Container(50).NumItems,2)', timeout=15)
    builtin('SetFocus(50,2,absolute)')
    wait_for('String.Contains(ListItem.Title,{})'.format(title.split(',')[0]))
    action('select')
    wait_for('Window.IsActive(pvrguideinfo)')
    action('back', 'back')
    wait_for('Window.IsActive(tvchannels)')


def test_channel_without_a_programme(tv):
    builtin('SetFocus(50,16,absolute)')
    wait_for('String.IsEqual(ListItem.ChannelName,Kdev Ohne)')
    play()
    key('down')
    wait_for('Window.IsActive(videoosd) + !VideoPlayer.HasEpg + !Control.IsVisible(650)')


def test_recording_pills(tv):
    tab('tvrecordings')
    grouped = int(info('Container(50).NumItems')['Container(50).NumItems'])
    action('right')
    wait_for('ControlGroup(9070).HasFocus')
    builtin('SetFocus(9071)')
    action('select')
    try:
        wait_for('Integer.IsGreater(Container(50).NumItems,{})'.format(grouped))
    finally:
        builtin('SetFocus(9071)')
        action('select')
        wait_for('Integer.IsEqual(Container(50).NumItems,{})'.format(grouped))
    action('left')
    wait_for('Control.HasFocus(50)')


def test_osd_of_live_tv(tv):
    """Down opens the controls, channels and guide first of the row on the right; the rows are a
    ring. Without timeshift there is no pause and no skip button, the focus is on the channels."""
    play()
    key('down')
    wait_for('Window.IsActive(videoosd) + Control.HasFocus(615) + !Control.IsVisible(602) + !Control.IsVisible(608)')
    wait_for('!Control.IsVisible(601) + !Control.IsVisible(611)')
    for step, button in (('left', 604), ('left', 607), ('right', 604), ('right', 615), ('right', 616), ('right', 605),
                         ('left', 616), ('left', 615)):
        action(step)
        wait_for('Control.HasFocus({})'.format(button))
    action('select')
    wait_for('Window.IsActive(pvrosdchannels) + Control.HasFocus(11)')


def test_channels_over_the_video_switch(tv):
    play()
    assert info(CHANNEL)[CHANNEL] == 'Kdev One'
    key('up')
    wait_for('Window.IsActive(pvrosdchannels) + Control.HasFocus(11)')
    action('down', 'select')
    wait_for('String.IsEqual({},Kdev Two)'.format(CHANNEL), timeout=15)


def test_guide_from_the_osd(tv):
    play()
    key('down')
    wait_for('Window.IsActive(videoosd) + Control.HasFocus(615)')
    builtin('SetFocus(616)')
    action('select')
    wait_for('Window.IsActive(tvguide) + !Window.IsActive(videoosd) + Player.HasVideo')


def test_radio(tv):
    action('up')
    builtin('SetFocus(9065)')
    action('select')
    wait_for('Window.IsActive(radiochannels) + Control.HasFocus(50)')
    action('select')
    wait_for('PVR.IsPlayingRadio', timeout=15)
    # Kodi can pause this one, a file: the button is there (PauseEnabled, else 603 has the focus)
    builtin('ActivateWindow(visualisation)')
    builtin('ActivateWindow(musicosd)')
    wait_for('Window.IsActive(musicosd) + Player.PauseEnabled + Control.HasFocus(602)')
    action('select')
    wait_for('Player.Paused')
