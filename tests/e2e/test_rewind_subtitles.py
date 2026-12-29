"""Subtitles after a jump back: a short jump back shows the full stream of the wanted language until
the video passes the point the jump started from (plus 5 s), then the state from before comes back.
Uses a clip of its own (fixture clip): six subtitle streams, each with a line every 2 s."""
import json
import re
import subprocess
import time

import pytest

from conftest import ROOT, _data, action, builtin, builtins, choose, info, rpc, select_dialog, wait_for
from test_level_hints import key
from test_seek_undo import ARMED, _seek_to

pytestmark = pytest.mark.e2e

CLIP = ROOT / '_build' / 'e2e' / 'rewind.mkv'
# both pools mount this checkout as skin.nightcity, also the Confuse pool
CLIP_URL = 'special://home/addons/skin.nightcity/_build/e2e/rewind.mkv'
# 0 eng "Signs & Songs", 1 eng "Forced" (forced), 2 eng "SDH" (hearing impaired), 3 eng "English",
# 4 ger "Deutsch", 5 eng "Commentary"; audio 0 eng, 1 ger
SUBS = (('eng', 'Signs & Songs'), ('eng', 'Forced'), ('eng', 'SDH'), ('eng', 'English'),
        ('ger', 'Deutsch'), ('eng', 'Commentary'))
SETTINGS = ('nc.rewind.off', 'nc.rewind.kodi', 'nc.rewind.over', 'nc.rewind.max.secs')
MAX_DEFAULT = 200


def _srt(path, secs=400, every=2):
    lines = []
    for n, start in enumerate(range(0, secs, every), 1):
        lines.append('{}\n00:{:02}:{:02},000 --> 00:{:02}:{:02},000\nLine {}\n'.format(
            n, start // 60, start % 60, (start + every) // 60, (start + every) % 60, n))
    path.write_text('\n'.join(lines), encoding='utf-8')


@pytest.fixture(scope='module')
def clip():
    """The clip on the host, made with ffmpeg when missing (_build/ is mounted in every Kodi)."""
    if not CLIP.is_file():
        CLIP.parent.mkdir(parents=True, exist_ok=True)
        srt = CLIP.with_name('sub.srt')
        _srt(srt)
        part = CLIP.with_name('rewind-part.mkv')  # a run that dies here leaves no half clip
        command = ['ffmpeg', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=10',
                   '-f', 'lavfi', '-i', 'sine=frequency=440', '-f', 'lavfi', '-i', 'sine=frequency=550']
        command += ['-i', str(srt)] * len(SUBS)
        command += ['-t', '400', '-map', '0:v', '-map', '1:a', '-map', '2:a']
        command += sum((['-map', str(3 + n)] for n in range(len(SUBS))), [])
        # a key frame every second: a seek lands where it was sent, not up to 25 s before
        command += ['-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '40', '-g', '10', '-c:a', 'aac', '-b:a', '16k',
                    '-c:s', 'srt', '-metadata:s:a:0', 'language=eng', '-metadata:s:a:1', 'language=ger']
        for n, (language, title) in enumerate(SUBS):
            command += ['-metadata:s:s:{}'.format(n), 'language=' + language,
                        '-metadata:s:s:{}'.format(n), 'title=' + title]
        command += ['-disposition:s:1', 'forced', '-disposition:s:2', 'hearing_impaired',
                    '-disposition:s:0', '0', '-disposition:a:0', 'default', '-f', 'matroska', str(part)]
        subprocess.run(command, check=True)
        part.replace(CLIP)
    return CLIP_URL


def _stash():
    """The skin's stash of subtitle states (a stop during a run) on this Kodi."""
    return _data() / 'kodi' / 'userdata' / 'addon_data' / 'skin.nightcity' / 'rewind.json'


def _drop_stash():
    """Take the clip out of the stash: a test that stopped during a run must not set the start of
    the next one."""
    path = _stash()
    try:
        stash = json.loads(path.read_text())
    except (OSError, ValueError):
        return
    kept = {k: v for k, v in stash.items() if not k.endswith('/rewind.mkv')}
    if kept != stash:
        path.write_text(json.dumps(kept))


def _log():
    return _data() / 'kodi' / 'temp' / 'kodi.log'


def log_mark():
    return _log().stat().st_size


def calls(mark):
    """The run's Player.SetSubtitle calls since MARK, in order: a stream index (Kodi opens the
    stream again, CoreELEC's Kodi seeks for it) or on/off (free)."""
    with open(_log(), 'rb') as f:
        f.seek(mark)
        text = f.read().decode(errors='replace')
    return re.findall(r'nightcity: rewind Player\.SetSubtitle (\w+)', text)


def _open(url):
    rpc('Player.Open', {'item': {'file': url}, 'options': {'resume': False}})
    wait_for('Player.HasVideo', timeout=20)
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),2)', timeout=15)


@pytest.fixture
def clip_playing(home, clip):
    _drop_stash()
    _open(clip)
    yield clip
    if rpc('Player.GetActivePlayers'):
        # Kodi saves the streams per file at stop: the next test starts from stream 1 on, eng
        # audio. A run still on sees this as the user's change and lets go.
        rpc('Player.SetAudioStream', {'playerid': 1, 'stream': 0})
        rpc('Player.SetSubtitle', {'playerid': 1, 'subtitle': 1, 'enable': True})
        time.sleep(0.6)
        rpc('Player.Stop', {'playerid': 1})
        wait_for('!Player.HasMedia', timeout=15)
    # each reset behind a set of its own: builtins() drops the reset of a setting that
    # Settings.GetSkinSettings does not list as held, and Kodi lists none first set after the skin
    # loaded (on a fresh pool every nc.rewind.* one), so a plain reset left the feature off
    builtins('Skin.SetBool(nc.rewind.off,false)', 'Skin.SetBool(nc.rewind.kodi,false)',
             'Skin.SetBool(nc.rewind.over,false)',
             'Skin.SetString(nc.rewind.max.secs,{})'.format(MAX_DEFAULT),
             *['Skin.Reset({})'.format(name) for name in SETTINGS], 'ClearProperty(nc.rewind.pick,home)',
             'ClearProperty(nc.rewind.over.pick,home)')
    _drop_stash()


def sub_state():
    props = rpc('Player.GetProperties', {'playerid': 1, 'properties': ['currentsubtitle', 'subtitleenabled']})
    return (props['currentsubtitle'] or {}).get('index'), props['subtitleenabled']


def wait_state(expected, timeout=5):
    end = time.time() + timeout
    while True:
        state = sub_state()
        if state == expected:
            return
        if time.time() > end:
            raise AssertionError('subtitles {}, expected {}'.format(state, expected))
        time.sleep(0.1)


def holds(expected, secs=2):
    """The state is EXPECTED now and stays so for SECS."""
    end = time.time() + secs
    while time.time() < end:
        assert sub_state() == expected
        time.sleep(0.2)


def over_on():
    """The option over other subtitles (off by default): the tests that start from forced on."""
    builtin('Skin.SetBool(nc.rewind.over)')


def start_state(index, enabled):
    rpc('Player.SetSubtitle', {'playerid': 1, 'subtitle': index, 'enable': enabled})
    if not enabled:
        rpc('Player.SetSubtitle', {'playerid': 1, 'subtitle': 'off'})
    wait_state((index, enabled))


def _secs():
    return int(info('Player.Time(secs)')['Player.Time(secs)'] or 0)


def at(seconds):
    """Jump to SECONDS and wait until the video plays there."""
    _seek_to(seconds)
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),{})'.format(seconds), timeout=10)
    time.sleep(1)


def past(seconds, timeout=60):
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),{})'.format(seconds), timeout=timeout)


def jump_back(start, to):
    """From START back to TO; returns the play time the jump started from."""
    at(start)
    origin = _secs()
    _seek_to(to)
    return origin


def test_a_short_jump_back_shows_the_full_stream(clip_playing):
    over_on()
    start_state(1, True)
    at(120)
    mark = log_mark()
    _seek_to(114)
    wait_state((3, True))
    past(126, timeout=50)
    wait_state((1, True), timeout=3)  # forced on, as before
    assert calls(mark) == ['3', '1']  # on before: one switch each way, no on or off


def test_off_before_is_off_after(clip_playing):
    start_state(1, False)
    at(60)
    origin = _secs()
    mark = log_mark()
    action('stepback')  # the remote's step back is the jump
    wait_state((3, True))
    past(origin + 6, timeout=30)
    # off without a stream switch while the video plays; the stream from before waits for a seek
    wait_state((3, False), timeout=3)
    holds((3, False), 1)
    assert calls(mark) == ['3', 'on', 'off']
    _seek_to(origin + 30)
    wait_state((1, False), timeout=5)
    assert calls(mark) == ['3', 'on', 'off', '1']


def test_a_jump_forward_past_the_end_puts_all_back_at_once(clip_playing):
    start_state(1, False)
    origin = jump_back(60, 50)
    wait_state((3, True))
    mark = log_mark()
    _seek_to(origin + 20)
    wait_state((1, False), timeout=5)
    assert calls(mark) == ['off', '1']  # the seek hides the switch


def test_other_subtitles_shown_are_left_alone_by_default(clip_playing):
    start_state(1, True)  # forced on
    mark = log_mark()
    jump_back(60, 50)
    past(50, timeout=5)
    holds((1, True), 2)
    assert calls(mark) == []


def test_the_full_stream_shown_is_left_alone(clip_playing):
    over_on()
    start_state(3, True)
    mark = log_mark()
    jump_back(60, 50)
    past(50, timeout=5)
    holds((3, True), 2)
    assert calls(mark) == []


def test_over_other_subtitles_per_playback(clip_playing):
    start_state(1, True)
    builtin('SetProperty(nc.rewind.over.pick,on,home)')
    mark = log_mark()
    jump_back(60, 50)
    wait_state((3, True))
    assert calls(mark) == ['3']
    builtins('Skin.SetBool(nc.rewind.over)', 'SetProperty(nc.rewind.over.pick,off,home)')
    rpc('Player.SetSubtitle', {'playerid': 1, 'subtitle': 1, 'enable': True})  # lets the run go
    wait_state((1, True))
    time.sleep(0.5)
    at(120)  # past the run's end: its restore, if it still holds on, comes here
    mark = log_mark()
    _seek_to(110)
    past(110, timeout=5)
    holds((1, True), 2)
    assert calls(mark) == []


def test_the_stream_shown_off_is_only_turned_on(clip_playing):
    start_state(3, False)
    at(60)
    origin = _secs()
    mark = log_mark()
    _seek_to(56)
    wait_state((3, True))
    past(origin + 6, timeout=30)
    wait_state((3, False), timeout=3)
    assert calls(mark) == ['on', 'off']


def test_turning_subtitles_on_keeps_the_runs_stream(clip_playing):
    start_state(1, False)
    origin = jump_back(60, 56)
    wait_state((3, True))
    past(origin + 6, timeout=30)
    wait_state((3, False), timeout=3)
    mark = log_mark()
    rpc('Player.SetSubtitle', {'playerid': 1, 'subtitle': 'on'})  # the remote's toggle
    wait_state((3, True))
    _seek_to(origin + 30)
    past(origin + 30, timeout=10)
    holds((3, True), 1)
    assert calls(mark) == []


def test_the_audio_decides_the_language(clip_playing):
    over_on()
    rpc('Player.SetAudioStream', {'playerid': 1, 'stream': 1})
    start_state(1, True)
    jump_back(60, 50)
    wait_state((4, True))


def test_like_kodi(clip_playing):
    over_on()
    start_state(1, True)
    builtin('Skin.SetBool(nc.rewind.kodi)')
    was = rpc('Settings.GetSettingValue', {'setting': 'locale.subtitlelanguage'})['value']
    rpc('Settings.SetSettingValue', {'setting': 'locale.subtitlelanguage', 'value': 'German'})
    try:
        jump_back(60, 50)
        wait_state((4, True))
    finally:
        rpc('Settings.SetSettingValue', {'setting': 'locale.subtitlelanguage', 'value': was})


def test_a_longer_jump_back_changes_nothing(clip_playing):
    over_on()
    start_state(1, True)
    builtin('Skin.SetString(nc.rewind.max.secs,30)')
    jump_back(120, 60)
    past(60, timeout=5)
    holds((1, True), 2)


def test_feature_off_does_nothing(clip_playing):
    over_on()
    start_state(1, True)
    builtin('Skin.SetBool(nc.rewind.off)')
    jump_back(60, 50)
    past(50, timeout=5)
    holds((1, True), 2)


def test_pause_does_not_end_the_run(clip_playing):
    over_on()
    start_state(1, True)
    origin = jump_back(60, 56)
    wait_state((3, True))
    rpc('Player.PlayPause', {'playerid': 1, 'play': False})
    wait_for('Player.Paused')
    time.sleep(8)
    assert sub_state() == (3, True)
    rpc('Player.PlayPause', {'playerid': 1, 'play': True})
    past(origin + 6, timeout=30)
    wait_state((1, True), timeout=3)


def test_a_user_change_lets_the_run_go(clip_playing):
    over_on()
    start_state(1, True)
    origin = jump_back(60, 56)
    wait_state((3, True))
    time.sleep(0.5)  # the run has seen its switch
    rpc('Player.SetSubtitle', {'playerid': 1, 'subtitle': 2, 'enable': True})
    past(origin + 7, timeout=30)
    assert sub_state() == (2, True)


def test_undo_ends_the_run(clip_playing):
    over_on()
    start_state(1, True)
    at(120)
    # the jump to 120 armed the undo too: let it run out, so Back undoes the jump back alone
    wait_for('String.IsEmpty(Window(Home).Property(nc.undo.time))', timeout=10)
    _seek_to(90)
    wait_state((3, True))
    wait_for(ARMED, timeout=5)
    key('back')
    wait_state((1, True), timeout=3)
    past(115, timeout=5)


def test_stop_during_a_run_keeps_the_file_as_it_was(clip_playing):
    start_state(1, False)
    jump_back(60, 50)
    wait_state((3, True))
    rpc('Player.Stop', {'playerid': 1})
    wait_for('!Player.HasMedia', timeout=15)
    mark = log_mark()
    _open(clip_playing)
    # within 5 s of the video (_open waited 2 s of play); off at the start, the stream at a seek
    end = time.time() + 3
    while sub_state()[1] and time.time() < end:
        time.sleep(0.1)
    # Kodi keeps the run's stream for the file, or the one before when the stop came soon after
    # the switch: either way off, and stream 1 back at a seek
    started = sub_state()
    assert started in ((3, False), (1, False)) and calls(mark) == ['off']
    at(30)
    wait_state((1, False), timeout=5)
    assert calls(mark) == (['off', '1'] if started[0] == 3 else ['off'])


def test_override_in_the_panel(clip_playing):
    over_on()
    start_state(1, True)
    builtin('SetProperty(nc.rewind.pick,off,home)')
    jump_back(60, 50)
    past(50, timeout=5)
    holds((1, True), 2)
    builtin('SetProperty(nc.rewind.pick,2,home)')
    jump_back(80, 70)
    wait_state((2, True))


def _to_block_row():
    """Down through Kodi's list until the block's first row has the focus."""
    for _ in range(20):
        if info('System.CurrentControlId')['System.CurrentControlId'] == '9101':
            return
        action('down')
    raise AssertionError('the block was not reached from Kodi\'s list')


def _choose(steps):
    """In the chooser of After a jump back: STEPS down (up if negative) from the preselected
    entry, then select."""
    action('select')
    wait_for('Window.IsActive(selectdialog) + Control.HasFocus(3)')
    start = int(info('Container(3).CurrentItem')['Container(3).CurrentItem'])
    action(*(['down'] * steps if steps > 0 else ['up'] * -steps))
    wait_for('Integer.IsEqual(Container(3).CurrentItem,{})'.format(start + steps))
    action('select')
    wait_for('!Window.IsActive(selectdialog) + Control.HasFocus(9101)')


def test_the_subtitle_settings_set_the_picks(clip_playing):
    """Kodi's subtitle settings during playback: down past Kodi's list into the block, the chooser
    picks German, Back keeps it, Auto again; Allow switching subtitles from its list. The buttons close
    the round of Kodi's list and the block."""
    builtin('ActivateWindow(osdsubtitlesettings)')
    wait_for('Window.IsActive(osdsubtitlesettings) + Control.IsVisible(9099)')
    wait_for('String.StartsWith(Window(Home).Property(nc.rewind.row.pick),Auto)')
    _to_block_row()
    # Auto, off, English, SDH, German: German is four down from Auto
    _choose(4)
    wait_for('String.IsEqual(Window(Home).Property(nc.rewind.pick),4)', timeout=5)
    wait_for('String.Contains(Window(Home).Property(nc.rewind.row.pick),Deutsch)', timeout=5)
    # Back leaves the pick
    action('select')
    wait_for('Window.IsActive(selectdialog) + Integer.IsEqual(Container(3).CurrentItem,5)')
    action('back')
    wait_for('!Window.IsActive(selectdialog) + Control.HasFocus(9101)')
    assert info('Window(Home).Property(nc.rewind.pick)')['Window(Home).Property(nc.rewind.pick)'] == '4'
    # back to Auto: the first entry
    _choose(-4)
    wait_for('String.IsEqual(Window(Home).Property(nc.rewind.pick),auto)', timeout=5)
    wait_for('String.StartsWith(Window(Home).Property(nc.rewind.row.pick),Auto)', timeout=5)
    # the second row: Like settings, on
    action('down')
    wait_for('Control.HasFocus(9102)')
    action('right')  # Right as OK: the list of like settings, on, off
    choose(1, focused=0)
    wait_for('String.IsEqual(Window(Home).Property(nc.rewind.over.pick),on) + Control.HasFocus(9102)', timeout=5)
    action('select')
    select_dialog(1)
    action('back')
    wait_for('!Window.IsActive(selectdialog) + Control.HasFocus(9102)')
    assert info('Window(Home).Property(nc.rewind.over.pick)')['Window(Home).Property(nc.rewind.over.pick)'] == 'on'
    action('down')
    wait_for('Control.HasFocus(28) | Control.HasFocus(29) | Control.HasFocus(30)')
    action('up')
    wait_for('Control.HasFocus(9102)')
    action('down')
    wait_for('ControlGroup(9002).HasFocus()')
    # Down from the buttons to Kodi's first row, Up from there back to the buttons
    action('down')
    wait_for('ControlGroup(5).HasFocus()')
    first = info('System.CurrentControlId')['System.CurrentControlId']
    action('up')
    wait_for('ControlGroup(9002).HasFocus()')
    action('down')
    _wait_focused(first)
    # Up from the block's first row to Kodi's last row, Down from there to the block
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101)')
    action('up')
    wait_for('ControlGroup(5).HasFocus()')
    action('down')
    wait_for('Control.HasFocus(9101)')
    action('back')
    wait_for('!Window.IsActive(osdsubtitlesettings)')
    # the audio settings: Kodi's list and the buttons, without the block
    builtin('ActivateWindow(osdaudiosettings)')
    wait_for('Window.IsActive(osdaudiosettings)')
    assert not cond_visible('Control.IsVisible(9099)')
    wait_for('ControlGroup(5).HasFocus()')
    for _ in range(12):  # down from Kodi's list goes to the buttons
        action('down')
        if cond_visible('ControlGroup(9002).HasFocus()'):
            break
    else:
        raise AssertionError('down from Kodi\'s audio list did not reach the buttons')
    action('down')
    wait_for('ControlGroup(5).HasFocus()')
    first = info('System.CurrentControlId')['System.CurrentControlId']
    action('up')
    wait_for('ControlGroup(9002).HasFocus()')
    action('up')
    wait_for('ControlGroup(5).HasFocus()')
    last = info('System.CurrentControlId')['System.CurrentControlId']
    assert last != first
    action('down')
    wait_for('ControlGroup(9002).HasFocus()')
    action('down')
    _wait_focused(first)
    action('back')
    wait_for('!Window.IsActive(osdaudiosettings)')


def _wait_focused(cid, timeout=5):
    """Kodi's settings rows have negative ids, which Control.HasFocus does not take."""
    end = time.time() + timeout
    while info('System.CurrentControlId')['System.CurrentControlId'] != cid:
        assert time.time() < end, 'the focus is not on {}'.format(cid)
        time.sleep(0.1)


def cond_visible(condition):
    return rpc('XBMC.GetInfoBooleans', {'booleans': [condition]})[condition]
