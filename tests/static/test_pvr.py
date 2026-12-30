"""Live TV and radio (Kodi's PVR): the windows Kodi opens by file name, with the ids it drives.

Kodi has no fallback for a window file a skin lacks: an empty page opens. The windows are the same for TV
and radio (Kodi loads the file twice, e.g. as tvchannels and radiochannels)."""
import importlib.util
import re
import xml.etree.ElementTree as ET

import pytest
from PIL import ImageFont

from conftest import ROOT, parse
from navigation import evaluate, load

WINDOWS = ('MyPVRChannels.xml', 'MyPVRGuide.xml', 'MyPVRRecordings.xml', 'MyPVRTimers.xml',
           'MyPVRSearch.xml')
DIALOGS = ('DialogPVRInfo.xml', 'DialogPVRChannelsOSD.xml', 'DialogPVRChannelGuide.xml', 'DialogPVRGuideSearch.xml',
           'DialogPVRChannelManager.xml', 'DialogPVRGroupManager.xml')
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


@pytest.mark.parametrize('name', DIALOGS[1:3])
def test_lists_over_the_video(name):
    assert controls(name)['11'].get('type') == 'list'


def test_guide_search_has_every_control_kodi_reads():
    """Without the dialog "Edit search..." did nothing; Kodi fills and reads its rows by id."""
    c = controls('DialogPVRGuideSearch.xml')
    kinds = {'edit': (9, 14, 15, 16, 17), 'spincontrolex': (12, 13, 18, 21, 23), 'button': (25, 26, 28, 29),
             'radiobutton': (10, 11, 19, 20, 22, 24, 27, 30, 31)}
    assert {i: c[str(i)].get('type') for ids in kinds.values() for i in ids} \
        == {i: kind for kind, ids in kinds.items() for i in ids}


def test_managers_have_the_controls_kodi_reads():
    """Without their files "Manage..." of a channel and the two entries of Kodi's settings did nothing."""
    kinds = {'DialogPVRChannelManager.xml': {'list': (20,), 'radiobutton': (7, 12, 14), 'edit': (8,), 'button': (4, 5, 6, 9, 30, 31, 34, 35)},
             'DialogPVRGroupManager.xml': {'list': (11, 12, 13), 'label': (21, 22), 'radiobutton': (25,), 'button': (26, 27, 28, 29, 34)}}
    for name, wanted in kinds.items():
        c = controls(name)
        assert {i: c[str(i)].get('type') for ids in wanted.values() for i in ids} \
            == {i: kind for kind, ids in wanted.items() for i in ids}, name


@pytest.mark.parametrize('filled', [('11', '12'), ('11',), ('12',), ()])
def test_group_manager_steps_past_an_empty_list(filled):
    """A list without items takes no focus: Left and Right go to the next column that does."""
    c = controls('DialogPVRGroupManager.xml')

    def holds(cond):
        for i in ('11', '12'):
            cond = (cond or 'true').replace('Integer.IsGreater(Container({}).NumItems,0)'.format(i), str(i in filled).lower())
        return evaluate(cond, {})
    columns = ['13', *filled, '9000']
    for tag, order in (('onright', columns), ('onleft', columns[::-1])):
        for here, there in zip(order, order[1:]):
            assert [a for cond, a in actions(c[here], tag) if holds(cond)] == [there], (tag, here)


def test_live_buttons_of_the_osd():
    """Live TV has no chapters: their button gives way to channels and guide."""
    c = controls('VideoOSD.xml')
    assert c['608'].findtext('visible') == '!' + LIVE
    for button in ('615', '616'):
        assert c[button].findtext('visible') == LIVE
    assert c['617'].findtext('visible') == LIVE + ' + PVR.CanRecordPlayingChannel'
    assert actions(c['615'])[-1][1] == 'ActivateWindow(pvrosdchannels)'
    assert actions(c['616'])[-1][1] == 'ActivateWindow(TVGuide)'
    assert ('', 'PVR.ToggleRecordPlayingChannel') in actions(c['617'])


def test_a_running_recording_shows():
    """In the colour of the record button, focused or not, and under the clock."""
    c, recording = controls('VideoOSD.xml'), 'PVR.IsRecordingPlayingChannel'
    row = [b.get('id') for b in c['600'].findall('control')]
    assert row[row.index('617') - 1:row.index('617') + 2] == ['602', '617', '604']
    assert c['617'].findtext('textcolor') == '$VAR[RecordTextColor]' and c['617'].findtext('usealttexture') == 'PVR.IsRecordingPlayingChannel'
    assert c['617'].find('alttexturefocus').text == 'ui/look/defaults/record_in.apng'
    # a togglebutton does its altclick while the alt texture shows
    assert c['617'].findtext('altclick') == 'PVR.ToggleRecordPlayingChannel'
    assert variable('RecordTextColor')[0] == (recording, 'accent2')
    assert c['654'].findtext('textcolor') == 'accent2'
    assert c['654'].findtext('visible') == LIVE + ' + ' + recording


@pytest.mark.parametrize('osd, live, focus', [('VideoOSD.xml', LIVE, '615'), ('MusicOSD.xml', 'PVR.IsPlayingRadio', '603')])
def test_pause_only_with_timeshift(osd, live, focus):
    """Kodi ignores the pause of a channel without timeshift: no button, and the focus elsewhere."""
    assert controls(osd)['602'].findtext('visible') == '!{} | Player.PauseEnabled'.format(live)
    assert [e.text for e in load(osd).iter('onload') if e.get('condition') == live + ' + !Player.PauseEnabled'] \
        == ['SetFocus({})'.format(focus)]


@pytest.mark.parametrize('osd, live, skips', [('VideoOSD.xml', LIVE, ('601', '611')), ('MusicOSD.xml', 'PVR.IsPlayingRadio', ('601', '604'))])
def test_skipping_only_with_timeshift(osd, live, skips):
    """Kodi skips to the programme before or after where it can seek in what it kept; without that the
    buttons did nothing."""
    for button in skips:
        assert controls(osd)[button].findtext('visible') == '!{} | Player.SeekEnabled'.format(live)


SEEK, PAUSE, CAN_RECORD, STATS = 'Player.SeekEnabled', 'Player.PauseEnabled', 'PVR.CanRecordPlayingChannel', 'Skin.HasSetting(nc.osd.stats)'


@pytest.mark.parametrize('has', [(), (PAUSE,), (SEEK, PAUSE), (CAN_RECORD,), (STATS,), (SEEK, PAUSE, CAN_RECORD, STATS)])
def test_live_rows_of_the_osd_are_one_ring(has):
    """Every step between the two rows, and out of the panels of subtitles and video, is on a button that shows."""
    skin = {LIVE: True, **{name: name in has for name in (SEEK, PAUSE, CAN_RECORD)}, 'nc.osd.stats': '1' if STATS in has else ''}
    c = controls('VideoOSD.xml')
    left, right = ([b.get('id') for b in c[row].findall('control') if evaluate(b.findtext('visible') or '', skin)] for row in ('600', '620'))
    at = lambda row, tag: next(a for cond, a in actions(c[row], tag) if evaluate(cond, skin))
    var = lambda name: next(text for cond, text in variable(name) if evaluate(cond or '', skin))
    assert right[:3] == ['615', '616', '605']
    assert at('600', 'onright') == right[0] and at('600', 'onleft') == right[-1]
    assert at('620', 'onright') == left[0]
    # the row on the left opens on its last button (defaultcontrol)
    assert {'600': c['600'].findtext('defaultcontrol')}.get(at('620', 'onleft'), at('620', 'onleft')) == left[-1]
    assert var('OsdBeforeSubtitles') == '616'
    assert var('OsdAfterVideo') == (right + left[:1])[right.index('607') + 1]


# Kodi's word for channels (19019) in the languages of the skin
CHANNELS = {
    'af_za': 'Kanale', 'be_by': 'Каналы', 'ca_es': 'Canals', 'cs_cz': 'Kanály', 'da_dk': 'Kanaler', 'de_de': 'Sender',
    'en_gb': 'Channels', 'es_es': 'Canales', 'es_mx': 'Canales', 'et_ee': 'Kanalid', 'fi_fi': 'Kanavat', 'fr_fr': 'Chaînes',
    'hr_hr': 'Programi', 'hu_hu': 'Csatornák', 'id_id': 'Saluran', 'is_is': 'Rásir', 'it_it': 'Canali', 'ja_jp': 'チャンネル',
    'ko_kr': '채널', 'lt_lt': 'Kanalai', 'nl_nl': 'Kanalen', 'pl_pl': 'Kanały', 'pt_br': 'Canais', 'ru_ru': 'Каналы',
    'sk_sk': 'Kanály', 'sv_se': 'Kanaler', 'tr_tr': 'Kanallar', 'uk_ua': 'Канали', 'zh_cn': '频道', 'zh_tw': '頻道'}


@pytest.mark.parametrize('language', CHANNELS)
def test_live_rows_of_the_osd_fit(language):
    """With every button on, stats and timeshift too, neither row scrolls. Chinese, Japanese and Korean are
    drawn in another font, but with a few signs per word they are far from the edge."""
    po = (ROOT / 'language' / 'resource.language.{}'.format(language) / 'strings.po').read_text(encoding='utf-8')
    words = {n: msgstr or msgid for n, msgid, msgstr in re.findall(r'msgctxt "#(\d+)"\nmsgid "(.*)"\nmsgstr "(.*)"', po)}
    font = ImageFont.truetype(str(ROOT / 'fonts' / 'RetroUIWide-SemiBold.ttf'), 26)
    c = controls('VideoOSD.xml')
    for row, labels in (('600', ('⏮', '❚❚ ' + words['31051'], '● Rec', '■ ' + words['31052'], '⏭')),
                        ('620', (CHANNELS[language], *(words[n] for n in ('31840', '31053', '31054', '31055', '31155'))))):
        gap = int(c[row].findtext('itemgap'))
        width = sum(font.getlength(label.upper()) + 2 * 34 for label in labels) + gap * (len(labels) - 1)
        assert width <= int(c[row].findtext('width')), row
    left, right = c['600'], c['620']
    assert int(left.findtext('left')) + int(left.findtext('width')) <= int(right.findtext('left'))


def test_recording_without_numbers():
    """Its season and episode are empty, which Kodi counts as less than 10: the player said S0 E0."""
    for name in ('Season', 'Episode'):
        assert all('!String.IsEmpty(VideoPlayer.{})'.format(name) in condition
                   for condition, _ in variable('Player{}Num'.format(name)))
    assert ('!String.IsEmpty(VideoPlayer.TVShowTitle)', '$INFO[VideoPlayer.TVShowTitle]$VAR[PlayerNumbers, · ]') \
        in variable('PlayerKicker')
    assert [condition for condition, _ in variable('PlayerPath')][:2] == [LIVE, 'PVR.IsPlayingRecording']


def test_recording_shows_its_wide_picture():
    """The guide's 16:9 still, cut to a poster, lost its sides. One with a poster keeps the poster."""
    wide = '$EXP[PlayerWidePicture]'
    cards = {}
    for group in parse(ROOT / '1080i' / 'Includes_Player.xml').iter('control'):
        for card in group.findall("include[@content='CutCard']"):
            params = {p.get('name'): p.get('value') for p in card.findall('param')}
            cards[params['image']] = group.findtext('visible'), params['width'], params['height']
    assert cards['$INFO[Player.Art(thumb)]'] == (wide, '240', '135')
    assert cards['$VAR[PlayerPoster]'] == ('!{} + !{}'.format(LIVE, wide), '240', '360')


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
    assert variable('HintPvrBack')[0] == ('$EXP[PvrInFolder]', '$VAR[HintPvrFolder]')
    assert variable('HintPvrFolder') == [('String.StartsWith(Container.FolderPath,pvr://recordings/)', '$LOCALIZE[31841]'),
                                         (None, '$LOCALIZE[31480]')]


def test_left_goes_out_of_a_folder():
    """Grouped recordings, the timers of a rule, saved searches; on their first level Left stays."""
    pvr = parse(ROOT / '1080i' / 'Includes_Pvr.xml')
    folder = next(e.text for e in pvr.iter('expression') if e.get('name') == 'PvrInFolder')
    for part in ('pvr://recordings/', 'pvr://timers/', 'pvr://search/', '!String.EndsWith(Container.FolderPath,/active/)'):
        assert part in folder
    rows = next(i for i in pvr.iter('include') if i.get('name') == 'PvrList').find(".//control[@id='50']")
    assert actions(rows, 'onleft') == [('$EXP[PvrInFolder]', 'Action(ParentDir)')]


def test_a_folder_of_recordings_shows_the_newest_one():
    newest = controls('MyPVRRecordings.xml')['9072'].find('content')
    assert (newest.get('sortby'), newest.get('sortorder'), newest.get('limit')) == ('date', 'descending', '1')
    assert newest.text == '$VAR[PvrRecordingFolder]'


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


# --- the TV page of Home (Includes_Tv.xml)

ROWS = {'8811': '8821', '8812': '8822', '8813': '8823', '8814': '8824'}


def test_home_page_of_tv():
    """The way in: a page of Home, only with a PVR client. OK on its tab opens the channels, Down
    goes to the hero's buttons, then the rows."""
    c = controls('Home.xml')
    assert ('', 'ActivateWindow(TVChannels)') in actions(c['9130'])
    assert c['8850'].findtext('onup') == '9100' and c['8850'].findtext('ondown') == '8810'
    assert [b.get('id') for b in c['8850'].findall('control')] == ['8852', '8853', '8854', '8855']  # 8855: the chevrons
    assert ('', 'ActivateWindow(TVGuide)') in actions(c['8853'])
    assert ('', 'ActivateWindow(TVRecordings)') in actions(c['8854'])
    assert [g.get('id') for g in c['8810'].findall('control')] == list(ROWS)


@pytest.mark.parametrize('box', ['8860', '8861'])
def test_long_title_of_tv_takes_two_lines(box):
    """A text box a line high tells whether the title fits, before the titles in the page's order: a
    condition on it is true in the same frame."""
    order = [c for c in load('Home.xml').iter('control') if c.get('id') == box
             or 'Container({}).HasNext'.format(box) in (c.findtext('visible') or '')]
    assert [c.findtext('visible') for c in order] == [None, '!Container({}).HasNext'.format(box), 'Container({}).HasNext'.format(box)]
    measure, short, long = order
    titles = [[(t.findtext('font'), t.findtext('wrapmultiline'), t.findtext('width')) for t in g.iter('control') if t.get('type') == 'label']
              for g in (short, long)]
    assert set(titles[0]) == {(measure.findtext('font'), 'false', measure.findtext('width'))}
    assert set(titles[1]) == {('font_title', 'true', measure.findtext('width'))}


def test_home_rows_of_tv():
    c = controls('Home.xml')
    paths = [next(e.text for e in c[row].findall('content') if e.text) for row in ROWS.values()]
    assert paths == ['pvr://channels/tv/*?view=lastplayed', 'pvr://channels/tv/*',
                     'pvr://recordings/tv/active?view=flat', 'pvr://timers/tv/timers/?view=hidedisabled']
    # Kodi plays a channel and a recording itself; a timer it would try to play too
    assert [actions(c[row]) for row in ROWS.values()] == [[], [], [], [('', 'NotifyAll(nightcity,tv_timer)')]]
    # Kodi rebuilds the list at every change of the channels: not all of hundreds on Home
    assert all(next(e for e in c[row].findall('content') if e.text).get('limit') for row in ROWS.values())


def test_home_lists_of_tv_load_only_with_a_client():
    """A list in a hidden group loads nothing."""
    group = next(g for g in load('Home.xml').iter('control') if g.get('type') == 'group'
                 and any(k.get('id') == '8800' for k in g.findall('control')))
    assert group.findtext('visible') == 'System.HasPVRAddon'
    assert {'8800', '8831', '8832', '8833', '8834', '8835'} <= {k.get('id') for k in group.findall('control')}


def test_home_lists_of_tv_have_a_path_each():
    """Kodi takes two lists that load the same path at once for one: the spotlight showed the
    loader's unsorted list."""
    c = controls('Home.xml')
    paths = [e.text for i in ('8831', '8832', '8833', '8834', *ROWS.values()) for e in c[i].findall('content') if e.text]
    paths += [text for name in ('TvSpotPath', 'TvSpotProbe') for _, text in variable(name)]
    assert len(paths) == 13 and len(set(paths)) == 13


def spotlights():
    """[(condition, params)] of the TV spotlight, one per order."""
    loaders = next(i for i in parse(ROOT / '1080i' / 'Includes_Tv.xml').iter('include') if i.get('name') == 'TvLoaders')
    return [(i.get('condition'), {p.get('name'): p.get('value') for p in i.findall('param')})
            for i in loaders.iter('include') if i.get('content') == 'TvSpotlight']


@pytest.mark.parametrize('source, order, params', [
    ('', '', {'sortby': 'random'}), ('group', 'unknown', {'sortby': 'random'}),
    ('', 'lastplayed', {'sortby': 'lastplayed', 'sortorder': 'descending', 'limit': '10'}),
    ('all', 'lastplayed', {'sortby': 'lastplayed', 'sortorder': 'descending'}),
    ('', 'number', {}), ('group', 'number', {}), ('off', '', None), ('off', 'number', None)])
def test_spotlight_of_tv_has_one_list_for_every_choice(source, order, params):
    skin = {'nc.tv.spotlight': source, 'nc.tv.order': order}
    assert [p for cond, p in spotlights() if evaluate(cond, skin)] == ([] if params is None else [params])


def test_spotlight_of_tv_takes_all_channels_without_the_chosen_ones():
    """None watched yet, or the group is gone."""
    assert variable('TvSpotPath')[0] == (
        'String.IsEqual(Skin.String(nc.tv.spotlight),all) | Integer.IsEqual(Container(8835).NumItems,0)',
        'pvr://channels/tv/*?list=hero')


def test_spotlight_of_tv_steps_at_the_ends_of_its_buttons():
    buttons = controls('Home.xml')['8850']
    assert [a for _, a in actions(buttons, 'onleft')] == ['Skin.TimerStart(nc_spot_hold)', 'Control.Move(8800,-1)']
    assert [a for _, a in actions(buttons, 'onright')] == ['Skin.TimerStart(nc_spot_hold)', 'Control.Move(8800,1)']


def test_settings_of_the_tv_spotlight():
    c = controls('SkinSettings.xml')
    assert c['9013'].findtext('visible') == 'System.HasPVRAddon'
    assert actions(c['1411']) == [('', 'NotifyAll(nightcity,spot_source:tv)')]
    assert actions(c['1414']) == [('', 'NotifyAll(nightcity,spot_order)')]
    # order and interval go with the spotlight
    for cid in ('1413', '1414'):
        assert c[cid].findtext('visible') == '!String.IsEqual(Skin.String(nc.tv.spotlight),off)'
    assert (c['1412'].findtext('onup'), c['1412'].findtext('ondown')) == ('1414', '1411')


def test_quick_menu_has_no_link_to_tv():
    """Home has its page."""
    for item in controls('Custom_1170_QuickMenu.xml')['1230'].findall('content/item'):
        assert 'PVR' not in (item.findtext('visible') or '')
