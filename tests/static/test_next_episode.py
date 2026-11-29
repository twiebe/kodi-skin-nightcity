"""The next episode prompt (Custom_1151_NextEpisode.xml): in an episode's last seconds, while
another follows in the playlist, a button comes up over the video with the focus, without the
OSD. OK plays the next episode, Back hides it for this episode."""
from conftest import ROOT, parse

SKIN = ROOT / '1080i'
WINDOW = 'Custom_1151_NextEpisode.xml'
SHOWN = 'nc.next.hide'


def _root():
    return parse(SKIN / WINDOW)


def _button():
    """The PillButton include of the prompt: its params, and the include for its nested actions."""
    inc = next(i for i in _root().iter('include') if any(p.get('value') == '1152' for p in i.findall('param')))
    return {p.get('name'): p.get('value') for p in inc.findall('param')}, inc


def _actions(control, tag):
    return [(o.get('condition') or '', o.text) for o in control.findall(tag)]


def test_prompt_is_a_modal_dialog_kodi_opens_by_its_condition():
    """Kodi opens a custom dialog with a visible condition by itself; only a modal one gets the
    keys (CGUIWindowManager::HandleAction), a modeless one leaves them to the video."""
    root = _root()
    assert (root.get('type'), root.get('id'), root.get('modality')) == ('dialog', '1151', 'modal')
    assert root.findtext('defaultcontrol') == '1152'


def test_prompt_shows_at_the_credits_before_a_next_episode():
    visible = _root().findtext('visible')
    for condition in ('Window.IsActive(fullscreenvideo)', '!Window.IsActive(videoosd)',
                      'VideoPlayer.Content(episodes)',
                      'Integer.IsLess(VideoPlayer.PlaylistPosition,VideoPlayer.PlaylistLength)',
                      '$EXP[NextEpisodeTime]',
                      # while Kodi switches files the length is 0: no negative countdown
                      'Integer.IsGreater(Player.TimeRemaining(secs),0)',
                      # nor in a file's first 2 s: Kodi's time, length and chapters are the file before's
                      'String.IsEqual(Window(Home).Property(nc.av),Player.FilenameAndPath)',
                      'Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_av),2)',
                      '!String.IsEqual(Window(Home).Property({}),Player.FilenameAndPath)'.format(SHOWN)):
        assert condition in visible, condition


def test_credits_start_from_jellyfin_else_a_chapter_else_the_last_30_s():
    """Jellyfin's outro segment (jellyfin.segment.outro.start, set by Jellyfin for Kodi), else a
    chapter named Credits, End Credits or Outro, else the last 30 s."""
    expressions = {e.get('name'): e.text for e in parse(SKIN / 'Includes_Player.xml').iter('expression')}
    outro = 'Window(Home).Property(jellyfin.segment.outro.start)'
    chapter = 'String.Contains(Player.ChapterName,credits) | String.Contains(Player.ChapterName,outro)'
    # only the playing file's outro: the one of the file before stays a moment after the switch
    assert expressions['OutroKnown'] == (
        '!String.IsEmpty(Window(Home).Property(nc.seg.ok)) + String.IsEqual(Window(Home).Property(nc.av),Player.FilenameAndPath)'
        ' + !String.IsEmpty({})').format(outro)
    assert expressions['NextEpisodeTime'] == (
        '[$EXP[OutroKnown] + Integer.IsGreaterOrEqual(Player.Time(secs),{0})]'
        ' | [![$EXP[OutroKnown]] + [{1}]]'
        ' | [![$EXP[OutroKnown]] + ![{1}] + Integer.IsLess(Player.TimeRemaining(secs),31)]').format(outro, chapter)


def test_prompt_keys():
    """OK plays the next playlist item (PlayerControl(Next) would only move on a chapter), Back
    hides the prompt for this file, Left and Right seek as over the video."""
    params, button = _button()
    assert button.text == 'PillButton' or button.get('content') == 'PillButton'
    # hidden first: Kodi moves on in the playlist at once, this file plays until the next one opened
    assert params['onclick'] == 'SetProperty({},$ESCINFO[Player.FilenameAndPath],home)'.format(SHOWN)
    assert params['onclick2'] == 'Playlist.PlayOffset(video,1)' and button.find('onclick') is None
    assert _actions(button, 'onback') == [('', 'SetProperty({},$ESCINFO[Player.FilenameAndPath],home)'.format(SHOWN))]
    assert _actions(button, 'onleft') == [('', 'Seek(-10)')]
    assert _actions(button, 'onright') == [('', 'Seek(10)')]
    assert _actions(button, 'onup') == [('', 'noop')] and _actions(button, 'ondown') == [('', 'noop')]
    assert '$LOCALIZE[31137]' in params['label']
    assert 'Player.TimeRemaining(secs)' in params['label']


def test_osd_has_no_next_episode_pill_any_more():
    """The prompt replaces it; the OSD's ⏭ plays on to the next chapter or item."""
    osd = (SKIN / 'VideoOSD.xml').read_text(encoding='utf-8')
    assert '31137' not in osd


def test_timer_runs_while_the_file_has_started():
    timer = next(t for t in parse(SKIN / 'Timers.xml').iter('timer') if t.findtext('name') == 'nc_av')
    assert timer.find('start').get('reset') == 'true'
    assert timer.findtext('start') == 'String.IsEqual(Window(Home).Property(nc.av),Player.FilenameAndPath)'
    assert timer.findtext('stop') == '!String.IsEqual(Window(Home).Property(nc.av),Player.FilenameAndPath)'
