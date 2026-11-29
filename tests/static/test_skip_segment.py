"""The skip button (Custom_1155_SkipSegment.xml): for the first 10 s of an intro, recap, preview or
commercial Jellyfin knows (Jellyfin for Kodi's jellyfin.segment.<kind>.start/.end), and of the
credits where no next episode follows, a button over the video with the focus, without the OSD.
OK skips the segment (scripts/nightcity.py segment_skip), Back hides it for this segment."""
from conftest import ROOT, parse

SKIN = ROOT / '1080i'
WINDOW = 'Custom_1155_SkipSegment.xml'
KINDS = ('intro', 'recap', 'preview', 'commercial', 'outro')
# the segments are the playing file's (the service matched them, nc.seg.ok) and it has started (nc.av):
# Kodi moves on in the playlist while the file before plays on
FILE = '!String.IsEmpty(Window(Home).Property(nc.seg.ok)) + String.IsEqual(Window(Home).Property(nc.av),Player.FilenameAndPath)'
STRINGS = {'intro': 31798, 'recap': 31799, 'outro': 31800, 'preview': 31801, 'commercial': 31802}


def _root():
    return parse(SKIN / WINDOW)


def _button():
    return next(i for i in _root().iter('include') if any(p.get('value') == '1156' for p in i.findall('param')))


def _expressions():
    return {e.get('name'): e.text for e in parse(SKIN / 'Includes_Player.xml').iter('expression')}


def _inside(kind):
    prop = 'Window(Home).Property(jellyfin.segment.{}.{{}})'.format(kind)
    return (FILE + ' + !String.IsEmpty({1}) + Integer.IsGreaterOrEqual(Player.Time(secs),{0}) + '
            'Integer.IsLess(Player.Time(secs),{1})').format(prop.format('start'), prop.format('end'))


def test_button_is_a_modal_dialog_kodi_opens_by_its_condition():
    root = _root()
    assert (root.get('type'), root.get('id'), root.get('modality')) == ('dialog', '1155', 'modal')
    assert root.findtext('defaultcontrol') == '1156'
    visible = root.findtext('visible')
    for condition in ('Window.IsActive(fullscreenvideo)', '!Window.IsActive(videoosd)', '$EXP[SegmentSkip]'):
        assert condition in visible, condition


def test_button_shows_for_the_first_10_s_of_each_segment():
    expressions = _expressions()
    assert expressions['SegmentSkip'] == ' | '.join('$EXP[SegmentSkip{}]'.format(k.capitalize()) for k in KINDS)
    for kind in KINDS:
        name = kind.capitalize()
        assert expressions['SegmentIn' + name] == _inside(kind)
        skip = expressions['SegmentSkip' + name]
        assert skip.startswith('$EXP[SegmentIn{}] + Integer.IsLess(Skin.TimerElapsedSecs(nc_seg_{}),10) + '
                               '!String.IsEqual(Window(Home).Property(nc.seg.hide.{}),Player.FilenameAndPath)'.format(name, kind, kind))


def test_credits_get_the_button_only_without_a_next_episode():
    """With one, the next episode prompt stands there (Custom_1151_NextEpisode.xml)."""
    expressions = _expressions()
    assert expressions['SegmentSkipOutro'].endswith(
        ' + ![VideoPlayer.Content(episodes) + Integer.IsLess(VideoPlayer.PlaylistPosition,VideoPlayer.PlaylistLength)]'
        # OK on the prompt moved the playlist on while this file still plays
        ' + !String.IsEqual(Window(Home).Property(nc.next.hide),Player.FilenameAndPath)')
    for kind in KINDS[:-1]:
        assert 'PlaylistPosition' not in expressions['SegmentSkip' + kind.capitalize()]


def test_timers_run_inside_their_segment():
    timers = {t.findtext('name'): t for t in parse(SKIN / 'Timers.xml').iter('timer')}
    for kind in KINDS:
        timer = timers['nc_seg_' + kind]
        assert timer.find('start').get('reset') == 'true'
        assert timer.findtext('start') == _inside(kind)
        assert timer.findtext('stop') == '![{}]'.format(_inside(kind))


def test_button_keys():
    """OK skips the first segment that shows, Back hides it for this file, Left and Right seek."""
    button = _button()
    clicks = [(o.get('condition'), o.text) for o in button.findall('onclick')]
    # first the skip (a condition after a SetProperty would see the button hidden), then the
    # button hides at once, not only once the seek or stop has gone through
    hides = clicks[len(KINDS):]
    clicks = clicks[:len(KINDS)]
    assert hides == [('$EXP[SegmentSkip{}]'.format(k.capitalize()),
                      'SetProperty(nc.seg.hide.{},$ESCINFO[Player.FilenameAndPath],home)'.format(k)) for k in KINDS]
    assert [text for _, text in clicks] == ['NotifyAll(nightcity,segment_skip:{})'.format(k) for k in KINDS]
    for n, (condition, _) in enumerate(clicks):
        assert condition.startswith('$EXP[SegmentSkip{}]'.format(KINDS[n].capitalize()))
        for earlier in KINDS[:n]:
            assert '!$EXP[SegmentSkip{}]'.format(earlier.capitalize()) in condition
    backs = [(o.get('condition'), o.text) for o in button.findall('onback')]
    assert backs == [('$EXP[SegmentSkip{}]'.format(k.capitalize()),
                      'SetProperty(nc.seg.hide.{},$ESCINFO[Player.FilenameAndPath],home)'.format(k)) for k in KINDS]
    assert [o.text for o in button.findall('onleft')] == ['Seek(-10)']
    assert [o.text for o in button.findall('onright')] == ['Seek(10)']
    assert [o.text for o in button.findall('onup')] == ['noop'] and [o.text for o in button.findall('ondown')] == ['noop']


def test_button_looks_like_the_next_episode_prompt():
    params = {p.get('name'): p.get('value') for p in _button().findall('param')}
    assert params['color'] == params['textcolor'] == 'accent'
    assert params['label'] == '$VAR[SegmentSkipLabel]'
    prompt = parse(SKIN / 'Custom_1151_NextEpisode.xml').find('.//control[@type="grouplist"]')
    mine = _root().find('.//control[@type="grouplist"]')
    for tag in ('left', 'top', 'width', 'height', 'itemgap', 'orientation', 'align'):
        assert mine.findtext(tag) == prompt.findtext(tag), tag


def test_label_names_the_segment():
    variable = next(v for v in parse(SKIN / 'Includes_Player.xml').iter('variable') if v.get('name') == 'SegmentSkipLabel')
    assert [(v.get('condition'), v.text) for v in variable.findall('value')] == [
        ('$EXP[SegmentSkip{}]'.format(k.capitalize()), '⏭ $LOCALIZE[{}]'.format(STRINGS[k])) for k in KINDS]
