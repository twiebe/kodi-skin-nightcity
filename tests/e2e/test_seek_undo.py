"""Undo of a jump: less than 3 s after one, Back (through the skin's keymap) goes back to where it
started; later Back stops, as it always did over the bare video."""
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
