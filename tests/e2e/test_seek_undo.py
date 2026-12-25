"""Undo of a jump: less than 3 s after one, Back (through the skin's keymap) goes back to where it
started; later Back stops, as it always did over the bare video."""
import pathlib
import time

import pytest

from conftest import cond, info, rpc, wait_for
from test_level_hints import key
from test_playback import playing  # noqa: F401

pytestmark = pytest.mark.e2e

ARMED = '!String.IsEmpty(Window(Home).Property(nc.undo.time)) + Player.HasPerformedSeek(30)'


def _secs():
    return int(info('Player.Time(secs)')['Player.Time(secs)'] or 0)


def _seek_to(seconds):
    rpc('Player.Seek', {'playerid': 1, 'value': {'time': {'hours': 0, 'minutes': seconds // 60,
                                                          'seconds': seconds % 60, 'milliseconds': 0}}})


def _started():
    wait_for('Player.HasVideo + Integer.IsGreaterOrEqual(Player.Time(secs),2)', timeout=15)
    time.sleep(1.5)  # the start's own seek (resume) is over
    wait_for('!Player.HasPerformedSeek(3)', timeout=5)


def test_back_right_after_a_jump_goes_back(playing):
    _started()
    before = _secs()
    _seek_to(300)
    wait_for(ARMED, timeout=5)
    key('back')
    wait_for('Integer.IsLess(Player.Time(secs),{})'.format(before + 10), timeout=5)
    assert cond('Player.HasVideo')['Player.HasVideo']
    wait_for('String.IsEmpty(Window(Home).Property(nc.undo.time))', timeout=2)


def test_a_run_of_jumps_goes_back_to_its_start(playing):
    _started()
    before = _secs()
    _seek_to(200)
    wait_for(ARMED, timeout=5)
    time.sleep(1)
    _seek_to(400)
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),400)', timeout=5)
    key('back')
    wait_for('Integer.IsLess(Player.Time(secs),{})'.format(before + 10), timeout=5)
    assert cond('Player.HasVideo')['Player.HasVideo']


def test_back_later_stops(playing):
    _started()
    _seek_to(300)
    wait_for(ARMED, timeout=5)
    # 3 s after the video played on again
    wait_for('String.IsEmpty(Window(Home).Property(nc.undo.wait))', timeout=5)
    wait_for('String.IsEmpty(Window(Home).Property(nc.undo.time))', timeout=4)
    key('back')
    wait_for('!Player.HasMedia', timeout=5)


@pytest.fixture
def undo_secs():
    from conftest import builtin
    yield lambda secs: builtin('Skin.SetString(nc.undo.secs,{})'.format(secs))
    builtin('Skin.Reset(nc.undo.secs)')


def test_off_back_stops_at_once(playing, undo_secs):
    undo_secs(0)
    _started()
    _seek_to(300)
    time.sleep(0.5)
    assert not cond(ARMED)[ARMED]
    key('back')
    wait_for('!Player.HasMedia', timeout=5)


def test_longer_setting_keeps_undo_longer(playing, undo_secs):
    undo_secs(10)
    _started()
    before = _secs()
    _seek_to(300)
    wait_for('String.IsEmpty(Window(Home).Property(nc.undo.wait))', timeout=5)
    time.sleep(5)
    assert cond(ARMED)[ARMED]
    key('back')
    wait_for('Integer.IsLess(Player.Time(secs),{})'.format(before + 15), timeout=5)


ARMED_ANY = '!String.IsEmpty(Window(Home).Property(nc.undo.time))'


@pytest.fixture
def chapters(home):
    """The three-chapter clip of the track tests (chapters at 0, 20 and 40 s), playing at 25 s."""
    import subprocess
    import sys
    from conftest import _data, rpc as call
    clip = _data() / 'kodi' / 'media' / 'nc-tracks.mkv'
    if not clip.is_file():
        clip.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(pathlib.Path(__file__).parents[2] / 'tools' / 'make_tracks_clip.py'),
                        str(clip)], check=True)
    call('Player.Open', {'item': {'file': '/home/kodi/.kodi/media/nc-tracks.mkv'}})
    wait_for('Player.HasVideo + Window.IsActive(fullscreenvideo)', timeout=15)
    _seek_to(25)
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),26)', timeout=10)
    # the seek's own undo is over and the play times before the chapter jump are kept
    wait_for('String.IsEmpty(Window(Home).Property(nc.undo.time))', timeout=8)
    yield
    for player in call('Player.GetActivePlayers'):
        call('Player.Stop', {'playerid': player['playerid']})


@pytest.mark.parametrize('button, chapter', [('skipplus', '03'), ('skipminus', '02')])
def test_back_after_a_chapter_jump_goes_back(chapters, button, chapter):
    """Kodi says no Player.OnSeek for a chapter: undo still arms, Back goes back to before it."""
    before = _secs()
    key(button)
    wait_for('String.IsEqual(Player.Chapter,{}) + {}'.format(chapter, ARMED_ANY), timeout=5)
    origin = float(info('Window(Home).Property(nc.undo.time)')['Window(Home).Property(nc.undo.time)'])
    assert abs(origin - before) < 2
    key('back')
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),{}) + Integer.IsLess(Player.Time(secs),{})'.format(
        before - 2, before + 4), timeout=5)
    assert cond('Player.HasVideo')['Player.HasVideo']


def test_back_after_two_quick_chapter_jumps_goes_back_to_the_first(chapters):
    """Forward to the third chapter and from there back to the second: Back goes to before both,
    and its own seek is no jump to undo."""
    before = _secs()
    key('skipplus')
    wait_for('String.IsEqual(Player.Chapter,03) + {}'.format(ARMED_ANY), timeout=5)
    key('skipminus')
    wait_for('String.IsEqual(Player.Chapter,02) + Integer.IsLess(Player.Time(secs),{})'.format(before - 1), timeout=5)
    time.sleep(0.5)
    origin = float(info('Window(Home).Property(nc.undo.time)')['Window(Home).Property(nc.undo.time)'])
    assert abs(origin - before) < 2
    key('back')
    wait_for('Integer.IsGreaterOrEqual(Player.Time(secs),{})'.format(before - 1), timeout=5)
    time.sleep(1)
    assert not cond(ARMED_ANY)[ARMED_ANY]
    assert cond('Player.HasVideo')['Player.HasVideo']
