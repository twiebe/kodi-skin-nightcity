import pytest

from conftest import ROOT, parse, px
from focus import Page, State
from navigation import evaluate

REQUIRED = [
    # Tasks 1, 4, 6-8
    'Font.xml', 'Includes.xml', 'Home.xml', 'SkinSettings.xml', 'Timers.xml', 'DialogKeyboard.xml',
    # Task 9
    'MyVideoNav.xml', 'DialogVideoInfo.xml', 'DialogVideoManager.xml',
    # Task 10
    'VideoFullScreen.xml', 'VideoOSD.xml', 'DialogSeekBar.xml', 'DialogFullScreenInfo.xml',
    'DialogPlayerProcessInfo.xml', 'VideoOSDBookmarks.xml', 'DialogSubtitles.xml', 'DialogSlider.xml',
    # Task 11
    'Startup.xml', 'Pointer.xml', 'DialogBusy.xml', 'DialogConfirm.xml', 'DialogSelect.xml',
    'DialogContextMenu.xml', 'DialogNumeric.xml', 'DialogNotification.xml',
    'DialogExtendedProgressBar.xml', 'DialogTextViewer.xml', 'DialogButtonMenu.xml',
    'DialogVolumeBar.xml', 'DialogSettings.xml', 'DialogAddonSettings.xml', 'DialogAddonInfo.xml',
    'AddonBrowser.xml', 'Settings.xml', 'SettingsCategory.xml', 'SettingsSystemInfo.xml',
    'SettingsProfile.xml', 'FileBrowser.xml', 'DialogMediaSource.xml', 'FileManager.xml',
    'SmartPlaylistEditor.xml', 'SmartPlaylistRule.xml',
    # settings console
    'EventLog.xml',
    # Settings > System > Display > Video calibration: without it the entry does nothing
    'SettingsScreenCalibration.xml',
]


def test_required_windows_exist():
    missing = [name for name in REQUIRED if not (ROOT / '1080i' / name).exists()]
    assert not missing


def test_no_unsupported_windows():
    """Music has its library (MyMusicNav.xml, docs/music-design.md), live TV its windows
    (test_pvr.py); no pictures, games or music playlist windows, and of PVR no guide
    controls or radio text."""
    pvr = {'MyPVRChannels.xml', 'MyPVRGuide.xml', 'MyPVRRecordings.xml', 'MyPVRTimers.xml', 'MyPVRSearch.xml',
           'DialogPVRInfo.xml', 'DialogPVRChannelsOSD.xml', 'DialogPVRChannelGuide.xml', 'DialogPVRGuideSearch.xml',
           'DialogPVRChannelManager.xml', 'DialogPVRGroupManager.xml'}
    names = [p.name for p in (ROOT / '1080i').glob('*.xml')]
    bad = [n for n in names if n.startswith(('MyMusic', 'MyPVR', 'DialogPVR')) and n not in pvr | {'MyMusicNav.xml'}
           or n in ('MyPics.xml', 'MyGames.xml')]
    assert not bad


def test_text_viewer_scrolls_with_remote():
    """DialogTextViewer text is cut off unless a scrollbar pages it."""
    window = parse(ROOT / '1080i' / 'DialogTextViewer.xml')
    textbox = next(c for c in window.iter('control') if c.get('id') == '5')
    page = textbox.findtext('pagecontrol')
    scrollbar = next((c for c in window.iter('control') if c.get('id') == page), None)
    assert scrollbar is not None and scrollbar.get('type') == 'scrollbar'


FIRST_PAGE = {'Container(5).HasPrevious': False}
LATER_PAGE = {'Container(5).HasPrevious': True}


@pytest.mark.parametrize('extra', [FIRST_PAGE, LATER_PAGE], ids=['first page', 'later page'])
def test_text_viewer_keys(extra):
    """The viewer is a leaf: OK, Left and Right close it, Up closes it on the first page (Up at
    the top goes back) and pages up on a later one, Down pages down and never closes.

    A scrollbar handles no OK, so the focus is on an invisible button that pages the scrollbar
    with PageUp/PageDown (GUIScrollBarControl::OnMessage); Down at the end does nothing there."""
    page = Page('DialogTextViewer.xml')
    state = State(extra=extra)
    start = page.start(state)
    assert page.controls[start].get('type') == 'button'
    assert page.clicks(start, state) == ['Action(Back)']
    assert page.move(start, 'onup', state) == (None, ['PageUp(60)' if extra is LATER_PAGE else 'Action(Back)'])
    assert page.move(start, 'ondown', state) == (None, ['PageDown(60)'])
    assert page.move(start, 'onleft', state) == (None, ['Action(Back)'])
    assert page.move(start, 'onright', state) == (None, ['Action(Back)'])


def test_text_viewer_scrollbar_keys():
    """The mouse can focus the scrollbar. Its own Up and Down page; Up at the top falls through
    to onup (GUIScrollBarControl::Move fails there), so the keys match the button but OK."""
    page = Page('DialogTextViewer.xml')
    state = State()
    assert page.move('60', 'onup', state) == (None, ['Action(Back)'])
    assert page.move('60', 'onleft', state) == (None, ['Action(Back)'])
    assert page.move('60', 'onright', state) == (None, ['Action(Back)'])
    assert page.nav(page.controls['60'], 'ondown') == []


def test_tmdbhelper_service_enabled():
    """TMDb Helper's poller idles until the skin sets Skin.SetBool(TMDbHelper.Service)."""
    for name in ('Startup.xml', 'Home.xml'):
        onloads = [el.text for el in parse(ROOT / '1080i' / name).iter('onload')]
        assert any('Skin.SetBool(TMDbHelper.Service)' in (t or '') for t in onloads), name


def test_info_bar_resolution_has_p():
    text = (ROOT / '1080i' / 'DialogFullScreenInfo.xml').read_text(encoding='utf-8')
    assert 'value="$INFO[VideoPlayer.VideoResolution]"' not in text


def _osd_buttons(group_id):
    osd = parse(ROOT / '1080i' / 'VideoOSD.xml')
    row = next(c for c in osd.iter('control') if c.get('id') == group_id)
    calls = [c for c in row.findall('include') if c.get('content') == 'PillButton']
    return {next(p.get('value') for p in c.findall('param') if p.get('name') == 'id'): c for c in calls}


def _arg(call, name):
    return next((p.get('value') for p in call.findall('param') if p.get('name') == name), '')


LIVE, RECORD = 'VideoPlayer.Content(livetv)', 'PVR.CanRecordPlayingChannel'


@pytest.mark.parametrize('skin, last', [({}, '608'), ({'nc.osd.stats': '1'}, '609'), ({LIVE: '1'}, '607'),
                                        ({LIVE: '1', RECORD: '1'}, '607'), ({LIVE: '1', 'nc.osd.stats': '1'}, '609')])
def test_osd_button_rows_wrap_around(skin, last):
    """Left on the far left control goes to the far right one and back: far
    right is stats when its skin setting is on, else chapters (always shown)."""
    osd = {c.get('id'): c for c in parse(ROOT / '1080i' / 'VideoOSD.xml').iter('control')}
    lefts = [o for o in osd['600'].findall('onleft') if evaluate(o.get('condition'), skin)]
    assert lefts[0].text == last
    rights = [o for o in osd['620'].findall('onright') if evaluate(o.get('condition'), skin)]
    assert rights[0].text == ('617' if RECORD in skin else '604' if LIVE in skin else '601')  # test_pvr.py
    assert _arg(_osd_buttons('620')['608'], 'visible') == '!' + LIVE


def test_osd_rows_enter_at_the_neighbour_not_at_the_last_focus():
    """A group goes back to its last focused control unless its default is always."""
    osd = {c.get('id'): c for c in parse(ROOT / '1080i' / 'VideoOSD.xml').iter('control')}
    for row, neighbour in (('600', '611'), ('620', '605')):
        default = osd[row].find('defaultcontrol')
        assert (default.text, default.get('always')) == (neighbour, 'true'), row


def test_osd_button_rows():
    """Play controls, stop and skip forward left; subtitles, audio, video, chapters and, with
    its skin setting, stats right. No second level: the "…" toggle is gone."""
    # next episode is a prompt of its own (Custom_1151_NextEpisode.xml)
    assert list(_osd_buttons('600')) == ['601', '602', '617', '604', '611']
    right = _osd_buttons('620')
    # 615 to 617 are live TV's: channels and guide first here, record between pause and stop (test_pvr.py)
    assert list(right) == ['615', '616', '605', '606', '607', '608', '609']
    assert _arg(right['609'], 'visible') == 'Skin.HasSetting(nc.osd.stats)'
    assert _arg(right['609'], 'label') == '$LOCALIZE[31155]'
    for button in ('605', '606', '607'):
        assert _arg(right[button], 'visible') == ''
    for path in (ROOT / '1080i').glob('*.xml'):
        assert 'nc.osd.more' not in path.read_text(encoding='utf-8'), path.name


def test_stats_string():
    for lang, text in (('en_gb', ''),):
        po = (ROOT / 'language' / 'resource.language.{}'.format(lang) / 'strings.po').read_text(encoding='utf-8')
        assert 'msgctxt "#31155"\nmsgid "stats"\nmsgstr "{}"'.format(text) in po


def test_chapters_dialog_one_heading():
    """The chapter panel has a single head, chapters, as its button."""
    root = parse(ROOT / '1080i' / 'VideoOSDBookmarks.xml')
    heads = [c for c in root.iter('include') if c.get('content') in ('RowHeader', 'Kicker')]
    assert [_arg(h, 'label') for h in heads] == ['$LOCALIZE[31140]']


def test_chapters_episode_bookmark_only_when_enabled():
    """Kodi disables button 4 (episode bookmark) unless the file can take one; a disabled button
    is hidden instead of sitting empty in the row."""
    root = parse(ROOT / '1080i' / 'VideoOSDBookmarks.xml')
    button = next(c for c in root.iter('include') if c.get('content') == 'Button' and _arg(c, 'id') == '4')
    assert _arg(button, 'visible') == 'Control.IsEnabled(4)'


def test_osd_track_panels():
    """Subtitles and audio open a track panel above the row: up from the button jumps into its
    list, down goes back, the last row opens Kodi's full settings."""
    text = (ROOT / '1080i' / 'VideoOSD.xml').read_text(encoding='utf-8')
    right = _osd_buttons('620')
    for button, panel, settings in (('605', '651', 'osdsubtitlesettings'), ('606', '652', 'osdaudiosettings')):
        assert right[button].findtext('onup').startswith('SetFocus({},'.format(panel))
        assert not _arg(right[button], 'onfocus')  # one watcher per OSD, not a script per focus
        call = next(c for c in parse(ROOT / '1080i' / 'VideoOSD.xml').iter('include')
                    if c.get('content') == 'TrackPanel' and _arg(c, 'id') == panel)
        assert _arg(call, 'button') == button and _arg(call, 'settings') == settings


def test_play_icon_is_classic():
    """Play labels use the plain triangle ▶, not the pointed ►."""
    for name in ('Variables.xml', 'Includes_Home.xml'):
        assert '►' not in (ROOT / '1080i' / name).read_text(encoding='utf-8'), name


def test_track_panel_slots_match_script():
    """The script caps the panel at PANEL_SLOTS rows; the layout needs a TrackItem for each."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('nightcity', ROOT / 'scripts' / 'nightcity.py')
    nightcity = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nightcity)
    panel = next(i for i in parse(ROOT / '1080i' / 'Includes_Player.xml').iter('include')
                 if i.get('name') == 'TrackPanel')
    assert len([i for i in panel.iter('include') if i.get('content') == 'TrackItem']) == nightcity.PANEL_SLOTS


def test_chapters_dialog_focuses_chapters():
    """The chapter panel opens with the focus on its stand-in for the chapters button (90);
    Up or OK go into the chapter list, add bookmark only without entries."""
    root = parse(ROOT / '1080i' / 'VideoOSDBookmarks.xml')
    assert root.findtext('defaultcontrol') == '90'


def test_osd_watches_tracks_once():
    """The OSD starts one script that keeps the panels current while it is open, and clears the
    rows when it closes, so the next file never shows the last file's tracks."""
    root = parse(ROOT / '1080i' / 'VideoOSD.xml')
    assert 'NotifyAll(nightcity,streams_watch)' in [o.text for o in root.iter('onload')]
    unload = [o.text for o in root.iter('onunload')]
    assert 'ClearProperty(nc.audio.rows,home)' in unload and 'ClearProperty(nc.sub.rows,home)' in unload


def test_player_resolution_suffix():
    """4K and 8K stay as they are, only numeric heights get a p."""
    values = {v.get('condition'): v.text for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable')
              if v.get('name') == 'PlayerResolution' for v in v.iter('value')}
    assert values['String.IsEqual(VideoPlayer.VideoResolution,8K)'] == '8K'
    assert values['Integer.IsGreater(VideoPlayer.VideoResolution,0)'] == '$INFO[VideoPlayer.VideoResolution]p'
    assert values[None] == '$INFO[VideoPlayer.VideoResolution]'


def test_windows_start_one_script_on_load():
    """Kodi (Python 3.12+) can crash when two interpreters start at the same moment: every window
    starts at most one script when it loads."""
    for path in sorted((ROOT / '1080i').glob('*.xml')):
        scripts = [o.text for o in parse(path).iter('onload') if 'RunScript' in (o.text or '')]
        assert len(scripts) <= 1, (path.name, scripts)


def test_home_covers_episode_return():
    """After a stop the script reopens the episode's info page; until it is up, Home shows only
    the backdrop (nc.returning, set by the script on the stop) instead of its content."""
    root = parse(ROOT / '1080i' / 'Home.xml')
    controls = root.find('controls')
    cover = list(controls)[-1]
    assert cover.findtext('visible') == '!String.IsEmpty(Window(Home).Property(nc.returning)) + !Player.HasVideo'
    info = parse(ROOT / '1080i' / 'DialogVideoInfo.xml')
    assert 'ClearProperty(nc.returning,home)' in [o.text for o in info.iter('onload')]
    script = (ROOT / 'scripts' / 'nightcity.py').read_text(encoding='utf-8')
    assert script.count("'nc.returning'") >= 3  # set while following, cleared when giving up


def _variable(name):
    var = next(v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable') if v.get('name') == name)
    return [(v.get('condition'), v.text) for v in var.iter('value')]


def test_seekbar_shows_details():
    """With the controls or the info key the player shows what plays: poster, kicker, title, short plot and badges
    for resolution, SDR/HDR and the audio format."""
    seekbar = parse(ROOT / '1080i' / 'DialogSeekBar.xml')
    assert 'PlayerDetails' in [i.get('content') or i.text for i in seekbar.iter('include')]
    details = next(i for i in parse(ROOT / '1080i' / 'Includes_Player.xml').iter('include')
                   if i.get('name') == 'PlayerDetails')
    text = ''.join(p.get('value') or '' for p in details.iter('param')) + ''.join(details.itertext())
    for part in ('$VAR[PlayerPoster]', '$VAR[PlayerKicker]', '$INFO[VideoPlayer.Title]', '$VAR[PlayerPlot]',
                 '$VAR[PlayerResolution]', '$VAR[PlayerHdr]', '$VAR[PlayerAudio]'):
        assert part in text, part


def test_seeking_over_the_bare_video_shows_the_seek_line_alone():
    """A seek, a jump or a pause over the bare video leaves the picture clear: what plays needs the
    controls or the info key, and the gradient is only as high as the seek line needs."""
    asked = next(e.text for p in ('Includes_Player.xml',) for e in parse(ROOT / '1080i' / p).iter('expression')
                 if e.get('name') == 'PlayerDetailsAsked')
    assert asked == 'Window.IsVisible(videoosd) | Window.IsVisible(fullscreeninfo) | Player.ShowInfo'
    assert '$EXP[PlayerDetailsAsked]' in [v.text for v in _player_details().findall('visible')]
    high, low = [c for c in parse(ROOT / '1080i' / 'DialogSeekBar.xml').iter('control')
                 if c.findtext('texture') == 'ui/fade_b.png']
    assert low.findtext('visible') == '![{}]'.format(high.findtext('visible'))
    assert '$EXP[PlayerDetailsAsked]' in high.findtext('visible')
    for fade in (high, low):
        assert int(fade.findtext('top')) + int(fade.findtext('height')) == 1080
    # the bubble stands 70 above the line at 1000
    assert int(high.findtext('top')) < int(low.findtext('top')) < 930


def test_player_hdr_badge():
    values = dict((c, t) for c, t in _variable('PlayerHdr'))
    assert values['String.IsEqual(VideoPlayer.HdrType,dolbyvision)'] == 'DV'
    assert values['String.IsEqual(VideoPlayer.HdrType,hdr10)'] == 'HDR10'
    assert values['String.IsEqual(VideoPlayer.HdrType,hlg)'] == 'HLG'
    assert _variable('PlayerHdr')[-1] == ('!String.IsEmpty(VideoPlayer.VideoResolution)', 'SDR')


def test_player_audio_badge():
    """Codec names as people know them, then the channel layout."""
    codecs = dict((c, t) for c, t in _variable('PlayerAudioCodec'))
    for codec, name in (('truehd', 'TrueHD'), ('eac3', 'DD+'), ('ac3', 'DD'), ('dtshd_ma', 'DTS-HD MA'),
                        ('dtshd_hra', 'DTS-HD HRA'), ('dca', 'DTS'), ('aac', 'AAC'), ('flac', 'FLAC')):
        assert codecs['String.IsEqual(VideoPlayer.AudioCodec,{})'.format(codec)] == name
    channels = dict((c, t) for c, t in _variable('PlayerAudioChannels'))
    assert channels['String.IsEqual(VideoPlayer.AudioChannels,6)'] == '5.1'
    assert channels['String.IsEqual(VideoPlayer.AudioChannels,8)'] == '7.1'
    assert channels['String.IsEqual(VideoPlayer.AudioChannels,2)'] == '2.0'
    assert _variable('PlayerAudio') == [(None, '$VAR[PlayerAudioCodec]$VAR[PlayerAudioChannels, ,]')]


def test_info_page_ends_the_claim():
    loads = [o.text for o in parse(ROOT / '1080i' / 'DialogVideoInfo.xml').iter('onload')]
    assert 'ClearProperty(nc.info.opening,home)' in loads


def test_confirm_buttons_fit_their_labels():
    """Kodi fills the yes/no/custom labels, e.g. "Save password" or "Sign in again": a fixed
    width cut them off and scrolled them as "again | Sign"."""
    root = parse(ROOT / '1080i' / 'DialogConfirm.xml')
    buttons = [c for c in root.iter('include') if c.get('content') == 'Button']
    assert [_arg(b, 'id') for b in buttons] == ['11', '10', '12']
    assert all(_arg(b, 'width') == 'auto' for b in buttons)


def test_confirm_hides_buttons_without_label():
    """A visible condition overrides Kodi hiding the custom button, so a yes/no dialog showed an
    empty third button. Each button shows only with a label."""
    root = parse(ROOT / '1080i' / 'DialogConfirm.xml')
    for b in (c for c in root.iter('include') if c.get('content') == 'Button'):
        assert _arg(b, 'visible') == '!String.IsEmpty(Control.GetLabel({}))'.format(_arg(b, 'id'))


def test_settings_level_button_cycles_the_level():
    """Kodi changes the settings level only on the SettingsLevelChange action, a plain click on
    button 20 did nothing."""
    root = parse(ROOT / '1080i' / 'SettingsCategory.xml')
    button = next(c for c in root.iter('include') if c.get('content') == 'ListButton' and _arg(c, 'id') == '20')
    assert _arg(button, 'onclick') == 'SettingsLevelChange'


def test_addon_browser_rows_match_the_settings_pages():
    """The add-on browser lists in the size of the settings rows, not in the smaller list font."""
    root = parse(ROOT / '1080i' / 'AddonBrowser.xml')
    listing = next(c for c in root.iter('include') if c.get('content') == 'DialogList')
    assert _arg(listing, 'font') == 'font_label'
    assert not [f for f in root.iter('font') if f.text == 'font_small']


def test_player_plot_shows_whole_lines():
    """140 px of font_body (38 px lines) showed the top half of a fourth line; five whole lines
    (test_text_box_heights.py), the rest is cut off (test_plot_text.py)."""
    root = parse(ROOT / '1080i' / 'Includes_Player.xml')
    details = next(i for i in root.iter('include') if i.get('name') == 'PlayerDetails')
    plot = next(t for t in details.iter('control') if t.get('type') == 'textbox')
    assert plot.findtext('height') == 'LookPlot5Height'
    assert plot.find('autoscroll') is None


def _player_details():
    root = parse(ROOT / '1080i' / 'Includes_Player.xml')
    return next(i for i in root.iter('include') if i.get('name') == 'PlayerDetails').find('definition/control')


def _seek_line_group():
    """The group of the seek line in DialogSeekBar.xml: its top and its OSD slide."""
    seekbar = parse(ROOT / '1080i' / 'DialogSeekBar.xml')
    return next(g for g in seekbar.iter('control') if g.get('type') == 'group'
                and 'PlayerBar' in [i.get('content') for i in g.findall('include')])


def test_player_details_leave_the_seek_bubble_its_lane():
    """Owner decision D10: the info block stands 50 higher (522), so the seek bubble (50 high, 70
    above the line) has a lane of its own between the plot's box and the line, with and without
    the OSD (both slide up 130)."""
    details = _player_details()
    assert details.findtext('top') == '522'
    plot = next(t for t in details.iter('control') if t.get('type') == 'textbox')
    plot_bottom = int(details.findtext('top')) + int(plot.findtext('top')) + px(plot.findtext('height'))
    line = _seek_line_group()
    bubble = next(i for i in parse(ROOT / '1080i' / 'Includes_Player.xml').iter('include')
                  if i.get('name') == 'SeekBubble').find('definition/control')
    bubble_top = int(line.findtext('top')) + int(bubble.findtext('top'))
    assert plot_bottom < bubble_top, (plot_bottom, bubble_top)
    slide = lambda group: [a.get('end') for a in group.findall('animation') if a.get('effect') == 'slide']
    assert slide(details) == slide(line) == ['0,-130']


def test_player_poster_spans_the_text():
    """The poster is 240 by 360 (2:3) from the kicker's cap top (12) to the bottom of the plot's
    fifth line, with a mask of its own; the text column stands 40 right of it (272)."""
    from PIL import Image
    details = _player_details()
    holder = next(g for g in details.findall('control')
                  if 'CutCard' in [i.get('content') for i in g.findall('include')])
    assert holder.findtext('top') == '12' and holder.findtext('left') in (None, '0')
    card = next(i for i in holder.findall('include') if i.get('content') == 'CutCard')
    params = {p.get('name'): p.get('value') for p in card.findall('param')}
    assert (params['width'], params['height'], params['mask']) == ('240', '360', 'ui/mask_240x360.png')
    assert (params['glowwidth'], params['glowheight']) == ('288', '408')
    plot = next(t for t in details.iter('control') if t.get('type') == 'textbox')
    fifth = int(plot.findtext('top')) + 4 * 38
    assert fifth < 12 + 360 <= fifth + 38
    assert Image.open(ROOT / 'media' / 'ui' / 'mask_240x360.png').size == (240, 360)
    lefts = [p.get('value') for i in details.iter('include') for p in i.findall('param')
             if p.get('name') == 'left' and i.get('content') != 'CutCard']
    lefts += [c.findtext('left') for c in details.findall('control')
              if c.get('type') in ('grouplist', 'textbox')]
    assert len(lefts) == 5 and set(lefts) == {'272'}, lefts


def test_player_details_stay_clear_of_the_osd_controls():
    """With the OSD the block slides up 130: the plot ends above the seek bubble, the seek line and
    "ends at" (650), and the text column ends left of the panels over the right buttons (1256)."""
    details = _player_details()
    plot = next(t for t in details.iter('control') if t.get('type') == 'textbox')
    bottom = int(details.findtext('top')) - 130 + int(plot.findtext('top')) + px(plot.findtext('height'))
    osd = parse(ROOT / '1080i' / 'VideoOSD.xml')
    ends_at = next(c for c in osd.iter('control') if c.get('id') == '650')
    assert bottom < 1000 - 130 - 70 < int(ends_at.findtext('top'))
    right = int(details.findtext('left')) + 272 + 900
    assert right < 1256


def test_windows_over_a_playing_video_keep_it_rendering():
    """Kodi takes the next video frame only once the last one was rendered, by the player
    screen or a videowindow control. A window that replaces the player screen while a video
    plays (Home, the TMDb chain's 1190 from the OSD cast row) left the frames waiting: every
    10 s the audio stalled and the player resynced, a black flash and a gap in the sound. The
    page background renders the video under itself, so nothing shows of it."""
    root = parse(ROOT / '1080i' / 'Includes_Base.xml')
    background = next(i for i in root.iter('include') if i.get('name') == 'Background')
    first = background[0]
    assert first.get('type') == 'videowindow'
    assert (first.findtext('left'), first.findtext('top'), first.findtext('width'),
            first.findtext('height')) == ('0', '0', '1920', '1080')
    assert first.findtext('visible') == 'Player.HasVideo + !Window.IsVisible(fullscreenvideo)'
    chain = next(i for i in root.iter('include') if i.get('name') == 'ChainBackground')
    assert chain[0].get('type') == 'videowindow'
    assert chain[0].findtext('visible') == first.findtext('visible')
    for name, include in (('Home.xml', 'Background'), ('Custom_1190_TMDbHelper.xml', 'ChainBackground')):
        controls = parse(ROOT / '1080i' / name).find('controls')
        assert controls[0].tag == 'include' and controls[0].text == include, name


def test_an_info_page_over_a_playing_video_shows_the_video_dimmed():
    """An info page over a playing video (the OSD's cast and crew row, a TMDb chain over the video)
    keeps the video in sight behind it, under a scrim, instead of its background and fanart:
    browsing does not leave the film. The videowindow stays first, as on every page over a video.
    A trailer the page plays itself draws its own layer and keeps the page's look."""
    root = parse(ROOT / '1080i' / 'Includes_Base.xml')
    over = next(e for e in root.iter('expression') if e.get('name') == 'InfoOverVideo').text
    assert over.startswith('[!String.IsEmpty(Window(Home).Property(nc.info.video)) | !String.IsEmpty(Window(Home).Property(nc.osd.dim))] + Player.HasVideo + ')
    assert 'String.IsEmpty(Window(Home).Property(nc.trailer))' in over
    background = next(i for i in root.iter('include') if i.get('name') == 'InfoBackground')
    first = background[0]
    assert first.get('type') == 'videowindow'
    assert first.findtext('visible') == 'Player.HasVideo + !Window.IsVisible(fullscreenvideo)'
    look = next(c for c in background if c.get('type') == 'group')
    assert look.findtext('visible') == '!$EXP[InfoOverVideo]'
    assert look.findtext('include') == 'LookBackground'
    scrim = next(c for c in background if c.findtext('description') == 'video scrim')
    assert scrim.find('texture').get('colordiffuse') == 'video_scrim'
    assert scrim.findtext('visible') == '$EXP[InfoOverVideo]'
    info = parse(ROOT / '1080i' / 'DialogVideoInfo.xml').find('controls')
    assert info[0].tag == 'include' and info[0].text == 'InfoBackground'
    fanart = [g for g in info.findall('control') if g.find('include[@content="FanartBackdrop"]') is not None]
    assert len(fanart) == 2
    assert all(g.findtext('visible').endswith(' + !$EXP[InfoOverVideo]') for g in fanart)


def test_a_slider_lies_on_its_side():
    """Without an orientation a slider stands upright (GUIControlFactory.cpp): left and right do not
    move it, and its nib scales to the slider's width. The subtitle offset could not be changed and
    its nib covered the screen."""
    from conftest import all_xml_files
    found = 0
    for path in all_xml_files():
        for control in parse(path).iter('control'):
            if control.get('type') == 'slider':
                found += 1
                assert control.findtext('orientation') == 'horizontal', path.name
    assert found >= 1


def test_the_player_shows_a_films_logo_or_its_title():
    """A film's logo stands in place of its title in the player's details, never both. Only a
    film's: an episode's logo is its show's, a music video's its artist's."""
    root = parse(ROOT / '1080i' / 'Includes_Player.xml')
    shown = next(e for e in root.iter('expression') if e.get('name') == 'PlayerLogo').text
    assert shown == 'VideoPlayer.Content(movies) + !String.IsEmpty(Player.Art(clearlogo))'
    details = next(i for i in root.iter('include') if i.get('name') == 'PlayerDetails')
    logo = next(c for c in details.iter('control') if c.findtext('texture') == '$INFO[Player.Art(clearlogo)]')
    assert logo.findtext('visible') == '$EXP[PlayerLogo]'
    title = next(i for i in details.iter('include') if i.get('content') == 'GlitchTitle')
    assert next(p for p in title if p.get('name') == 'visible').get('value') == '!$EXP[PlayerLogo]'
