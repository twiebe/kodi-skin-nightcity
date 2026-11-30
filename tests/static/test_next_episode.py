"""The next episode prompt (Custom_1151_NextEpisode.xml): from the start of the credits the add-on
knows as a media segment, while another episode follows in the playlist, a button comes up over
the video with the focus, without the OSD. OK plays the next episode, Back hides it; both until
the next file has started."""
from conftest import ROOT, parse

SKIN = ROOT / '1080i'
WINDOW = 'Custom_1151_NextEpisode.xml'
SHOWN = 'nc.seg.done'


def _root():
    return parse(SKIN / WINDOW)


def _button():
    """The PillButton include of the prompt: its params, and the include for its nested actions."""
    inc = next(i for i in _root().iter('include') if i.get('content') == 'PillButton'
               and any(p.get('value') == '1152' for p in i.findall('param')))
    return {p.get('name'): p.get('value') for p in inc.findall('param')}, inc


def _actions(control, tag):
    return [(o.get('condition') or '', o.text) for o in control.findall(tag)]


def test_prompt_is_a_modal_dialog_kodi_opens_by_its_condition():
    """Kodi opens a custom dialog with a visible condition by itself; only a modal one gets the
    keys (CGUIWindowManager::HandleAction), a modeless one leaves them to the video."""
    root = _root()
    assert (root.get('type'), root.get('id'), root.get('modality')) == ('dialog', '1151', 'modal')
    assert root.findtext('defaultcontrol') == '1152'


def test_prompt_shows_only_at_the_credits_the_add_on_knows():
    """Only with an outro segment (the skin service's copy, nc.seg.outro.start): no chapter name or
    last 30 s guess, which was never accurate and would overlap an add-on's own skip dialog."""
    visible = _root().findtext('visible')
    outro = 'Window(Home).Property(nc.seg.outro.start)'
    assert visible == ' + '.join((
        'Window.IsActive(fullscreenvideo)', '!Window.IsActive(videoosd)', 'VideoPlayer.Content(episodes)',
        'Integer.IsLess(VideoPlayer.PlaylistPosition,VideoPlayer.PlaylistLength)',
        '!String.IsEmpty({})'.format(outro), 'Integer.IsGreaterOrEqual(Player.Time(secs),{})'.format(outro),
        # while Kodi switches files the length is 0: no negative countdown
        'Player.HasDuration', 'Integer.IsGreater(Player.TimeRemaining(secs),0)',
        'String.IsEmpty(Window(Home).Property({}))'.format(SHOWN)))
    assert 'ChapterName' not in visible and 'NextEpisodeTime' not in visible
    expressions = {e.get('name') for e in parse(SKIN / 'Includes_Player.xml').iter('expression')}
    assert not expressions & {'NextEpisodeTime', 'OutroKnown'}


def test_prompt_keys():
    """OK counts this episode watched and plays the next playlist item (play_next), Back
    hides the prompt for this file, Left and Right seek as over the video."""
    params, button = _button()
    assert button.text == 'PillButton' or button.get('content') == 'PillButton'
    # hidden first: Kodi moves on in the playlist at once, this file plays until the next one opened
    assert params['onclick'] == 'SetProperty({},1,home)'.format(SHOWN)
    assert params['onclick2'] == 'NotifyAll(nightcity,play_next)' and button.find('onclick') is None
    assert _actions(button, 'onback') == [('', 'SetProperty({},1,home)'.format(SHOWN))]
    assert _actions(button, 'onleft') == [('', 'Seek(-10)')]
    assert _actions(button, 'onright') == [('', 'Seek(10)')]
    assert _actions(button, 'onup') == [('', 'noop')] and _actions(button, 'ondown') == [('', 'noop')]
    assert '$LOCALIZE[31137]' in params['label']
    assert 'Player.TimeRemaining(secs)' in params['label']


def test_osd_has_no_next_episode_pill_any_more():
    """The prompt replaces it; the OSD's ⏭ plays on to the next chapter or item."""
    osd = (SKIN / 'VideoOSD.xml').read_text(encoding='utf-8')
    assert '31137' not in osd

