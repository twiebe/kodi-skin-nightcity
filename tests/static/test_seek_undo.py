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
    # full while the video has not played on yet; the running bars: test_countdown_bars_for_each_duration
    bars = [c for c in hint.iter('control') if c.get('type') == 'image']
    still = [b for b in bars if b.find('animation') is None]
    assert [b.findtext('visible') for b in still] == ['!String.IsEmpty(Window(Home).Property(nc.undo.wait))']
    for bar in bars:
        if bar.find('animation') is not None:
            anim = bar.find('animation')
            assert anim.text == 'Visible' and anim.get('effect') == 'zoom'
            assert (anim.get('start'), anim.get('end')) == ('100,100', '0,100')
            # else Kodi plays it backwards when the next jump hides the bar: it grew again
            assert anim.get('reversible') == 'false'
            visible = bar.findtext('visible')
            assert 'String.IsEmpty(Window(Home).Property(nc.undo.wait)) + Integer.Is' in visible
    # the seek bar dialog stays while undo is armed
    window = parse(ROOT / '1080i' / 'DialogSeekBar.xml')
    assert any(v.text.endswith(' | $EXP[SeekUndo]') for v in window.findall('visible'))
    exp = {e.get('name'): e.text for e in parse(ROOT / '1080i' / 'Includes_Player.xml').iter('expression')}
    assert exp['SeekUndo'] == ARMED


def test_undo_string():
    text = (ROOT / 'language' / 'resource.language.en_gb' / 'strings.po').read_text(encoding='utf-8')
    assert 'msgctxt "#31812"\nmsgid "undo jump"' in text


def test_countdown_bars_for_each_duration():
    """A running bar pair for each duration of the setting, 1 to 15 s (Kodi's animations have a
    fixed time); 3 s when the setting was never touched."""
    seek = load('DialogSeekBar.xml')
    hint = next(c for c in seek.iter('control') if c.get('id') == '491')
    times = {}
    for bar in hint.iter('control'):
        anim = bar.find('animation')
        if bar.get('type') == 'image' and anim is not None:
            times.setdefault(anim.get('time'), []).append(' + '.join(v.text for v in bar.findall('visible')))
    assert sorted(times, key=int) == [str(s * 1000) for s in range(1, 16)]
    assert all(len(v) == 2 for v in times.values())
    assert all('String.IsEqual(Skin.String(nc.undo.secs),{})'.format(int(t) // 1000) in c
               for t, conds in times.items() for c in conds)
    assert all('String.IsEmpty(Skin.String(nc.undo.secs))' in c for c in times['3000'])


def test_undo_setting_in_the_player_settings():
    settings = load('SkinSettings.xml')
    row = next(c for c in settings.iter('control') if c.get('id') == '715')
    assert row.findtext('label') == '$LOCALIZE[31813]'
    # the nib stands where the setting is before the slider was moved
    assert any(o.text == 'NotifyAll(nightcity,undo_secs:$INFO[Skin.String(nc.undo.secs)]:0)'
               and o.get('condition') == 'String.IsEmpty(Skin.String(nc.undo.to))'
               for o in settings.findall('onload'))
    assert [a.text for a in row.findall('onleft')][0] == \
        'NotifyAll(nightcity,undo_secs:$INFO[Skin.String(nc.undo.secs)]:-1)'
    variables = (ROOT / '1080i' / 'Variables.xml').read_text(encoding='utf-8')
    assert '<value condition="Control.HasFocus(715)">$LOCALIZE[31814]</value>' in variables
    assert '<value condition="String.IsEqual(Skin.String(nc.undo.secs),0)">$LOCALIZE[351]</value>' in variables


def test_rewind_settings_in_the_player_settings():
    """Subtitles after a jump back: the switch, the language row and the length slider, chained
    after the undo row and back to the first row of the area."""
    settings = load('SkinSettings.xml')
    by_id = {c.get('id'): c for c in settings.iter('control')}
    assert by_id['716'].findtext('label') == '$LOCALIZE[31815]'
    assert by_id['717'].findtext('label') == '$LOCALIZE[31817]'
    assert by_id['718'].findtext('label') == '$LOCALIZE[31821]'
    assert any(o.text == 'NotifyAll(nightcity,rewind_max:$INFO[Skin.String(nc.rewind.max.secs)]:0)'
               and o.get('condition') == 'String.IsEmpty(Skin.String(nc.rewind.max.to))'
               for o in settings.findall('onload'))
    # a named choice: OK opens the list of both languages (script rewind_language), Right as OK
    assert by_id['717'].findtext('onclick') == 'NotifyAll(nightcity,rewind_language)'
    assert by_id['717'].findtext('onright') == 'Action(Select)'
    assert by_id['717'].findtext('onleft') == '9006'
    assert [a.text for a in by_id['718'].findall('onleft')][-1] == '9006'
    assert [a.text for a in by_id['718'].findall('onleft')][0] == \
        'NotifyAll(nightcity,rewind_max:$INFO[Skin.String(nc.rewind.max.secs)]:-1)'
    assert (by_id['715'].findtext('ondown'), by_id['717'].findtext('onup'), by_id['717'].findtext('ondown'),
            by_id['718'].findtext('onup'), by_id['718'].findtext('ondown')) == ('716', '716', '718', '717', '719')
    area = by_id['700']
    assert area.findtext('onup') == '719'
    variables = (ROOT / '1080i' / 'Variables.xml').read_text(encoding='utf-8')
    for focus, text in (('716', 31816), ('717', 31818), ('718', 31822), ('719', 31826)):
        assert '<value condition="Control.HasFocus({})">$LOCALIZE[{}]</value>'.format(focus, text) in variables


def test_rewind_over_other_subtitles_row():
    """The option over other subtitles: off by default (the skin bool stores on), the last row
    of the player settings; down from it wraps to the first through the area's own down."""
    settings = load('SkinSettings.xml')
    by_id = {c.get('id'): c for c in settings.iter('control')}
    row = by_id['719']
    assert row.findtext('label') == '$LOCALIZE[31825]'
    assert row.findtext('selected') == 'Skin.HasSetting(nc.rewind.over)'
    assert row.findtext('onclick') == 'Skin.ToggleSetting(nc.rewind.over)'
    assert by_id['700'].findtext('ondown') == '711'
