import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location('nightcity', ROOT / 'scripts' / 'nightcity.py')
nightcity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nightcity)

_NAMES = {'eng': 'English', 'en': 'English', 'ger': 'German', 'deu': 'German', 'de': 'German',
          'English': 'English', 'German': 'German'}


def names(code):
    return _NAMES.get(code, '')


def sub(index, language, name='', forced=False, sdh=False, default=False):
    return {'index': index, 'language': language, 'name': name, 'isforced': forced,
            'isimpaired': sdh, 'isdefault': default}


def clip():
    return [sub(0, 'eng', 'Signs & Songs'), sub(1, 'eng', 'Forced', forced=True),
            sub(2, 'eng', 'SDH', sdh=True), sub(3, 'eng', 'English'),
            sub(4, 'ger', 'Deutsch'), sub(5, 'eng', 'Commentary')]


def props(subs, current=None, enabled=False):
    return {'subtitles': subs, 'currentsubtitle': current or {}, 'subtitleenabled': enabled}


def choice(subs, wanted='English', fallback='', current=None, enabled=False):
    return nightcity.rewind_choice(props(subs, current, enabled), wanted, fallback, names)


def test_picks_the_plain_stream_of_the_audio_language():
    assert choice(clip()) == (3, 'plain')
    assert choice(clip(), 'German') == (4, 'plain')


def test_sdh_when_no_plain_stream():
    assert choice([sub(1, 'eng', 'Forced', forced=True), sub(2, 'eng', 'SDH', sdh=True)]) == (2, 'sdh')


def test_stripped_counts_as_plain():
    subs = [sub(0, 'eng', 'English SDH', sdh=True), sub(1, 'eng', 'English [SDH] [Stripped]', sdh=True)]
    assert choice(subs) == (1, 'plain')


def test_default_flag_then_file_order():
    assert choice([sub(0, 'eng', 'PGS'), sub(1, 'eng', 'SRT', default=True)]) == (1, 'plain')
    assert choice([sub(0, 'eng', 'PGS'), sub(1, 'eng', 'SRT')]) == (0, 'plain, tie, file order')


def test_only_forced_does_nothing():
    subs = [sub(0, 'eng', forced=True), sub(1, 'eng', 'Signs')]
    assert choice(subs) == (None, 'only forced')
    assert choice(subs + [sub(2, 'ger', 'Deutsch')], 'English', 'German') == (None, 'only forced')


def test_no_stream_uses_the_fallback():
    assert choice(clip(), 'French', 'English') == (3, 'fallback plain')
    assert choice(clip(), 'French', '') == (None, 'no stream')


def test_shown_full_stream_does_nothing():
    subs = clip()
    assert choice(subs, current=subs[3], enabled=True) == (None, 'shown')
    assert choice(subs, current=subs[2], enabled=True) == (None, 'shown')
    assert choice(subs, current=subs[1], enabled=True) == (3, 'plain')
    assert choice(subs, current=subs[3], enabled=False) == (3, 'plain')


def test_codes_compare_by_name():
    assert choice([sub(0, 'eng', 'English'), sub(1, 'deu', 'Deutsch')], 'German') == (1, 'plain')


def test_names_compare_without_case():
    # Kodi 22's convertLanguage turns the setting's 'German' into 'german', the code 'de' into 'German'
    assert choice(clip(), 'german') == (4, 'plain')
    assert choice(clip(), 'French', 'german') == (4, 'fallback plain')
    assert choice(clip(), 'english', current=clip()[3], enabled=True) == (None, 'shown')


def test_commentary_only_is_no_fitting_stream():
    assert choice([sub(0, 'eng', 'Commentary')]) == (None, 'no fitting stream')
    assert choice([sub(0, 'eng', forced=True), sub(1, 'eng', 'Commentary')]) == (None, 'only forced')


def test_rewind_wanted():
    w = nightcity.rewind_wanted
    assert w('audio', 'eng', 'original', 'German', names) == ('English', '')
    assert w('audio', 'eng', 'German', 'English', names) == ('English', 'German')
    assert w('audio', 'eng', 'default', 'German', names) == ('English', 'German')
    assert w('kodi', 'eng', 'German', '', names) == ('German', '')
    assert w('kodi', 'eng', 'forced_only', 'German', names) == ('English', '')
    assert w('kodi', 'eng', 'none', '', names) == ('English', '')


def test_unknown_audio_language_uses_the_fallback():
    assert nightcity.rewind_wanted('audio', '', 'German', '', names) == ('', 'German')
    assert choice(clip(), '', 'German') == (4, 'fallback plain')


def _seek(time_ms, offset_ms):
    def obj(ms):
        sign = -1 if ms < 0 else 1
        ms = abs(ms)
        return {'hours': sign * (ms // 3600000), 'minutes': sign * (ms // 60000 % 60),
                'seconds': sign * (ms // 1000 % 60), 'milliseconds': sign * (ms % 1000)}
    return {'item': {}, 'player': {'playerid': 1, 'speed': 1, 'time': obj(time_ms), 'seekoffset': obj(offset_ms)}}


class FakeCtl:
    """Stands in for RewindKodi: Kodi's subtitle state in `state`, every select in `calls`."""

    def __init__(self, index=1, enabled=True):
        self.state = {'index': index, 'enabled': enabled}
        self.subs, self.max, self.override_value, self.on = clip(), 200, 'auto', True
        self.calls, self.logs = [], []

    def enabled(self):
        return self.on

    def max_secs(self):
        return self.max

    def props(self):
        current = next((s for s in self.subs if s['index'] == self.state['index']), {})
        return {'subtitles': self.subs, 'currentsubtitle': current,
                'subtitleenabled': self.state['enabled'], 'currentaudiostream': {'language': 'eng'}}

    def wanted(self, props):
        return 'English', ''

    def override(self):
        return self.override_value

    def select(self, index, enabled):
        self.calls.append((index, enabled))
        if index is not None:
            self.state['index'] = index
        self.state['enabled'] = enabled

    def path(self):
        return '/movies/clip.mkv'

    def log(self, text):
        self.logs.append(text)

    def shows(self):
        return self.state['index'], self.state['enabled']


BLANK = {'end': None, 'before': None, 'expected': None, 'set_at': 0.0, 'matched': False, 'checked': 0.0, 'path': ''}


@pytest.fixture(autouse=True)
def rewind_state(monkeypatch):
    monkeypatch.setattr(nightcity, '_language_name', names)
    if hasattr(nightcity, 'REWIND'):
        nightcity.REWIND.update(BLANK)
    yield
    if hasattr(nightcity, 'REWIND'):
        nightcity.REWIND.update(BLANK)


def test_a_short_jump_back_shows_the_full_stream_until_past_its_start():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.shows() == (3, True)
    assert nightcity.REWIND['end'] == 135.0 and nightcity.rewind_active()
    assert nightcity.REWIND['path'] == '/movies/clip.mkv'
    nightcity.rewind_tick(0.3, 134.9, ctl)
    assert ctl.shows() == (3, True) and nightcity.rewind_active()
    nightcity.rewind_tick(0.6, 135.0, ctl)
    assert ctl.shows() == (1, True) and not nightcity.rewind_active()


def test_subtitles_off_before_are_off_after():
    ctl = FakeCtl(1, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.shows() == (3, True)
    nightcity.rewind_tick(0.3, 135.0, ctl)
    assert ctl.shows() == (1, False) and not nightcity.rewind_active()


def test_no_stream_before_is_off_after():
    ctl = FakeCtl(None, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(0.3, 135.0, ctl)
    assert ctl.calls[-1] == (None, False) and not ctl.state['enabled']


def test_a_longer_jump_back_changes_nothing():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -201000), 0, False, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()
    nightcity.rewind_seek(_seek(100000, -200000), 0, False, ctl)
    assert ctl.calls == [(3, True)] and nightcity.rewind_active()


def test_jumps_back_in_a_row_are_one_run():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(270000, -30000), 0, False, ctl)
    nightcity.rewind_seek(_seek(250000, -30000), 1, False, ctl)
    assert ctl.calls == [(3, True)] and nightcity.REWIND['end'] == 305.0
    assert nightcity.REWIND['before'] == (1, True)


def test_a_jump_forward_past_the_end_ends_early():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_seek(_seek(120000, 10000), 1, False, ctl)
    assert ctl.shows() == (3, True) and nightcity.rewind_active()
    nightcity.rewind_seek(_seek(136000, 16000), 2, False, ctl)
    assert ctl.shows() == (1, True) and not nightcity.rewind_active()


def test_the_undo_seek_does_not_start_a_run():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -30000), 0, True, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()


def test_seek_undo_ends_the_run(monkeypatch):
    import types

    class Home:
        props = {'nc.undo.time': '130.000'}

        def getProperty(self, key):
            return self.props.get(key, '')

        def clearProperty(self, key):
            self.props.pop(key, None)

    seeks = []
    fake = types.SimpleNamespace(LOGINFO=1, log=lambda *a: None,
                                 Player=lambda: types.SimpleNamespace(seekTime=seeks.append))
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', Home)
    ctl = FakeCtl()
    monkeypatch.setattr(nightcity, 'RewindKodi', lambda: ctl)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.seek_undo()
    assert ctl.shows() == (1, True) and not nightcity.rewind_active()
    assert seeks == [130.0]


@pytest.mark.parametrize('theirs', [(4, True), (3, False)])
def test_a_user_change_lets_the_run_go(theirs):
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(0.3, 101.0, ctl)
    assert nightcity.REWIND['matched']
    ctl.state.update(index=theirs[0], enabled=theirs[1])
    nightcity.rewind_tick(0.6, 101.3, ctl)
    assert not nightcity.rewind_active()
    nightcity.rewind_tick(40.0, 140.0, ctl)
    assert ctl.shows() == theirs and ctl.calls == [(3, True)]


def test_kodi_not_showing_our_switch_restores_at_the_timeout():
    class Deaf(FakeCtl):
        def select(self, index, enabled):
            self.calls.append((index, enabled))

    ctl = Deaf()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(1.8, 102.0, ctl)
    assert nightcity.rewind_active()
    nightcity.rewind_tick(2.1, 102.2, ctl)
    assert not nightcity.rewind_active() and ctl.calls == [(3, True), (1, True)]
    assert any('nightcity: rewind' in t for t in ctl.logs)


def test_a_third_state_at_the_timeout_lets_go_without_restore():
    class Deaf(FakeCtl):
        def select(self, index, enabled):
            self.calls.append((index, enabled))

    ctl = Deaf()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    ctl.state.update(index=4, enabled=True)
    nightcity.rewind_tick(2.1, 102.2, ctl)
    assert not nightcity.rewind_active() and ctl.calls == [(3, True)]
    assert any('nightcity: rewind' in t for t in ctl.logs)


def test_a_long_jump_back_during_a_run_ends_it_with_a_restore():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(300000, -30000), 0, False, ctl)
    nightcity.rewind_seek(_seek(300000, -201000), 1, False, ctl)
    assert ctl.shows() == (1, True) and not nightcity.rewind_active()


def test_override_off_and_stream():
    ctl = FakeCtl()
    ctl.override_value = 'off'
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()
    ctl.override_value = '2'
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.shows() == (2, True)
    nightcity.rewind_end(ctl, True)
    ctl = FakeCtl(3, True)
    ctl.override_value = '3'
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()


def test_feature_off_does_nothing():
    ctl = FakeCtl()
    ctl.on = False
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()


def test_nothing_to_do_is_logged_with_its_reason():
    ctl = FakeCtl(3, True)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert len(ctl.logs) == 1 and 'shown' in ctl.logs[0], ctl.logs
    assert all(line.startswith('nightcity: rewind') for line in ctl.logs)
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    pick = [line for line in ctl.logs if 'English' in line]
    assert pick and 'shows stream 3 (' in pick[0] and 'plain' in pick[0], ctl.logs


def test_a_picked_stream_already_shown_does_nothing():
    """The fallback stream may already be shown: no switch, no run."""
    ctl = FakeCtl(4, True)
    ctl.wanted = lambda props: ('French', 'German')
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()
    assert any('shown' in line for line in ctl.logs)


def test_a_failing_switch_still_leaves_a_run_that_restores():
    class Broken(FakeCtl):
        def select(self, index, enabled):
            raise RuntimeError('rpc')

    ctl = Broken()
    with pytest.raises(RuntimeError):
        nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert nightcity.rewind_active() and nightcity.REWIND['before'] == (1, True)


def test_a_failing_restore_still_ends_the_run(monkeypatch):
    import types

    class Home:
        props = {'nc.undo.time': '130.000'}

        def getProperty(self, key):
            return self.props.get(key, '')

        def clearProperty(self, key):
            self.props.pop(key, None)

    class Broken(FakeCtl):
        def select(self, index, enabled):
            if self.calls:
                raise RuntimeError('rpc')
            super().select(index, enabled)

    seeks, logs = [], []
    fake = types.SimpleNamespace(LOGINFO=1, LOGERROR=4, log=lambda text, level=0: logs.append((text, level)),
                                 Player=lambda: types.SimpleNamespace(seekTime=seeks.append))
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', Home)
    ctl = Broken()
    monkeypatch.setattr(nightcity, 'RewindKodi', lambda: ctl)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    with pytest.raises(RuntimeError):
        nightcity.rewind_end(ctl, True)
    assert not nightcity.rewind_active()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, FakeCtl())
    nightcity.seek_undo()
    assert seeks == [130.0] and not nightcity.rewind_active()
    assert any(level == 4 for _, level in logs), logs


def test_an_unknown_override_stream_does_nothing():
    ctl = FakeCtl()
    ctl.override_value = '9'
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()
    assert any('override 9 unknown' in line for line in ctl.logs), ctl.logs


@pytest.fixture
def stash_io(monkeypatch):
    saved = []
    monkeypatch.setattr(nightcity, '_rewind_stash_load', lambda: {})
    monkeypatch.setattr(nightcity, '_rewind_stash_save', saved.append)
    return saved


def test_stop_during_a_run_stashes_the_state_before():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    ctl.calls.clear()
    assert nightcity.rewind_stop(ctl, {}) == {'/movies/clip.mkv': [1, True]}
    assert not nightcity.rewind_active() and ctl.calls == []


def test_the_next_start_of_that_file_puts_it_back():
    ctl = FakeCtl(3, True)
    assert nightcity.rewind_restart(ctl, {'/movies/clip.mkv': [1, False]}, '/movies/clip.mkv') == {}
    assert ctl.state == {'index': 1, 'enabled': False}
    ctl = FakeCtl(3, True)
    assert nightcity.rewind_restart(ctl, {'/a.mkv': [1, False]}, '/b.mkv') == {'/a.mkv': [1, False]}
    assert ctl.calls == []


def test_no_run_stashes_nothing():
    ctl = FakeCtl()
    assert nightcity.rewind_stop(ctl, {'/a.mkv': [0, True]}) == {'/a.mkv': [0, True]}
    assert ctl.calls == []


def test_player_notice_clears_the_override(stash_io):
    class Home:
        props = {'nc.rewind.pick': '2'}

        def getProperty(self, key):
            return self.props.get(key, '')

        def clearProperty(self, key):
            self.props.pop(key, None)

    for method in ('Player.OnStop', 'Player.OnPlay'):
        home = Home()
        home.props = {'nc.rewind.pick': '2'}
        nightcity.player_notice(home, method)
        assert 'nc.rewind.pick' not in home.props
    assert stash_io == []


def test_player_notice_stashes_a_run_and_saves(monkeypatch, stash_io):
    ctl = FakeCtl()
    monkeypatch.setattr(nightcity, 'RewindKodi', lambda: ctl)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)

    class Home:
        def clearProperty(self, key):
            pass

    nightcity.player_notice(Home(), 'Player.OnStop')
    assert stash_io == [{'/movies/clip.mkv': [1, True]}] and not nightcity.rewind_active()


def test_player_notice_restarts_from_the_stash(monkeypatch):
    ctl = FakeCtl(3, True)
    monkeypatch.setattr(nightcity, 'RewindKodi', lambda: ctl)
    saved = []
    monkeypatch.setattr(nightcity, '_rewind_stash_load', lambda: {'/movies/clip.mkv': [1, False]})
    monkeypatch.setattr(nightcity, '_rewind_stash_save', saved.append)

    class Home:
        def clearProperty(self, key):
            pass

    nightcity.player_notice(Home(), 'Player.OnAVStart')
    assert ctl.state == {'index': 1, 'enabled': False} and saved == [{}]


def test_the_stash_file_reads_broken_as_empty(tmp_path, monkeypatch):
    path = tmp_path / 'rewind.json'
    monkeypatch.setattr(nightcity, '_rewind_stash_file', lambda: str(path))
    assert nightcity._rewind_stash_load() == {}
    nightcity._rewind_stash_save({'/a.mkv': [1, True]})
    assert nightcity._rewind_stash_load() == {'/a.mkv': [1, True]}
    path.write_text('{nope')
    assert nightcity._rewind_stash_load() == {}


def test_a_tick_on_another_file_leaves_the_end_to_the_stop_notice():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(0.3, 101.0, ctl)
    assert nightcity.REWIND['matched']
    ctl.path = lambda: '/movies/next.mkv'
    ctl.state.update(index=4, enabled=False)
    nightcity.rewind_tick(0.6, 500.0, ctl)
    assert nightcity.rewind_active()
    ctl.path = lambda: ''
    nightcity.rewind_tick(0.9, None, ctl)
    assert nightcity.rewind_active()
    assert nightcity.rewind_stop(ctl, {}) == {'/movies/clip.mkv': [1, True]}


@pytest.mark.parametrize('current, step, values', [
    ('', 0, (200, 57, 65)), ('200', 1, (250, 64, 72)), ('200', -1, (150, 50, 58)),
    ('600', 1, (600, 92, 100)), ('10', -1, (10, 0, 8)), ('x', 0, (200, 57, 65)),
    ('10', 0, (10, 0, 8)), ('37', 0, (200, 57, 65)),
])
def test_rewind_max_values(current, step, values):
    assert nightcity.rewind_max_values(current, step) == values


def test_rewind_max_is_a_command():
    assert nightcity.parse_message('nightcity', 'Other.rewind_max:200:1') == ('rewind_max', ['200', '1'])


def test_rewind_max_writes_the_skin_strings(monkeypatch):
    calls = []
    fake = type('X', (), {'executebuiltin': staticmethod(calls.append)})
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    nightcity.COMMANDS['rewind_max']('200', '1')
    assert calls == ['Skin.SetString(nc.rewind.max.secs,250)', 'Skin.SetString(nc.rewind.max.from,64)',
                     'Skin.SetString(nc.rewind.max.to,72)']
