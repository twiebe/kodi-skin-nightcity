"""Undo of a jump in the video: less than 3 s after a chapter, a big step or a seek, Back goes back
to where the jump started (scripts/nightcity.py seek_notice, seek_undo); else it stops, as ever.
The seek bar dialog says so at the bottom, with a bar that runs out in the 3 s."""
from conftest import ROOT, parse
from navigation import load

ARMED = '!String.IsEmpty(Window(Home).Property(nc.undo.time)) + Player.HasPerformedSeek(30)'


def test_back_over_the_video_undoes_a_jump_or_stops():
    """A dialog that closes at once, not a skin timer: Kodi looks at those every half second only."""
    window = parse(ROOT / '1080i' / 'Custom_1158_PlayerBack.xml')
    assert window.get('id') == '1158' and window.get('type') == 'dialog'
    assert [(a.get('condition'), a.text) for a in window.findall('onload')] == [
        ('$EXP[SeekUndo]', 'NotifyAll(nightcity,seek_undo)'),
        ('!$EXP[SeekUndo]', 'PlayerControl(Stop)'),
        (None, 'Dialog.Close(1158,true)'),
    ]
    timers = (ROOT / '1080i' / 'Timers.xml').read_text(encoding='utf-8')
    assert 'nc.player.back' not in timers


def test_seek_bar_names_the_undo_and_counts_down():
    seek = load('DialogSeekBar.xml')
    controls = {c.get('id'): c for c in seek.iter('control') if c.get('id')}
    # the player keys' hint gives way to it
    assert '!$EXP[SeekUndo]' in ' + '.join(v.text for v in controls['490'].iter('visible'))
    hint = controls['491']
    visible = [v.text for v in hint.findall('visible')]
    assert visible == ['$EXP[SeekUndo] + !Window.IsVisible(videoosd) + !Window.IsVisible(playerprocessinfo)']
    label = next(c for c in hint.iter('control') if c.get('type') == 'label').findtext('label')
    assert label.endswith('[COLOR accent]$LOCALIZE[31762][/COLOR] $LOCALIZE[31812][/UPPERCASE]')
    # full while the video has not played on yet; then two bars, one for odd and one for even
    # starts: each start shows the other, whose shrink starts anew
    bars = [c for c in hint.iter('control') if c.get('type') == 'image']
    wait = "String.IsEmpty(Window(Home).Property(nc.undo.wait))"
    assert [b.findtext('visible') for b in bars] == [
        wait + ' + Integer.IsOdd(Window(Home).Property(nc.undo.n))',
        wait + ' + Integer.IsEven(Window(Home).Property(nc.undo.n))', '!' + wait]
    for bar in bars[:2]:
        anim = bar.find('animation')
        assert anim.text == 'Visible' and anim.get('effect') == 'zoom'
        assert (anim.get('start'), anim.get('end'), anim.get('time')) == ('100,100', '0,100', '3000')
    assert bars[2].find('animation') is None
    # the seek bar dialog stays while undo is armed
    window = parse(ROOT / '1080i' / 'DialogSeekBar.xml')
    assert any(v.text.endswith(' | $EXP[SeekUndo]') for v in window.findall('visible'))
    exp = {e.get('name'): e.text for e in parse(ROOT / '1080i' / 'Includes_Player.xml').iter('expression')}
    assert exp['SeekUndo'] == ARMED


def test_undo_string():
    text = (ROOT / 'language' / 'resource.language.en_gb' / 'strings.po').read_text(encoding='utf-8')
    assert 'msgctxt "#31812"\nmsgid "undo jump"' in text
