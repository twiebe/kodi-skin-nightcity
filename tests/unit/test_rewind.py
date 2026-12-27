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
    """Stands in for RewindKodi: Kodi's subtitle state in `state`, every call that changes it in
    `calls`: ('stream', index) switches the stream (Kodi reopens it, CoreELEC seeks), ('show', bool)
    only turns the subtitles on or off."""

    def __init__(self, index=1, enabled=True):
        self.state = {'index': index, 'enabled': enabled}
        self.subs, self.max, self.override_value, self.on = clip(), 200, 'auto', True
        self.over_on = True  # most tests start from forced on: the option that runs over them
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

    def over(self):
        return self.over_on

    def stream(self, index):
        self.calls.append(('stream', index))
        self.state['index'] = index

    def show(self, enabled):
        self.calls.append(('show', enabled))
        self.state['enabled'] = enabled

    def path(self):
        return '/movies/clip.mkv'

    def log(self, text):
        self.logs.append(text)

    def shows(self):
        return self.state['index'], self.state['enabled']


BLANK = {'end': None, 'before': None, 'shown': None, 'expected': None, 'set_at': 0.0, 'matched': False, 'checked': 0.0, 'path': '',
         'seen': None, 'seen_at': 0.0}
LATER = {'path': '', 'index': None, 'left': None}
WAIT = {'told': None, 'landed': None, 'clock': None, 'origin': None, 'target': None, 'undoing': False}


@pytest.fixture(autouse=True)
def rewind_state(monkeypatch):
    monkeypatch.setattr(nightcity, '_language_name', names)
    nightcity.REWIND.update(BLANK)
    nightcity.REWIND_LATER.update(LATER)
    nightcity.REWIND_WAIT.update(WAIT)
    yield
    nightcity.REWIND.update(BLANK)
    nightcity.REWIND_LATER.update(LATER)
    nightcity.REWIND_WAIT.update(WAIT)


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


def test_subtitles_off_before_are_off_after_without_a_stream_switch():
    """Off before, with another stream chosen (forced, hidden): one switch at the jump, the end
    only hides the subtitles; the stream from before waits for a seek. Always, not the option's."""
    ctl = FakeCtl(1, False)
    ctl.over_on = False
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.shows() == (3, True)
    nightcity.rewind_tick(0.3, 135.0, ctl)
    assert ctl.shows() == (3, False) and not nightcity.rewind_active()
    assert ctl.calls == [('stream', 3), ('show', True), ('show', False)]
    assert nightcity.REWIND_LATER == {'path': '/movies/clip.mkv', 'index': 1, 'left': 3}


def test_no_stream_before_is_off_after():
    ctl = FakeCtl(None, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(0.3, 135.0, ctl)
    assert ctl.calls == [('stream', 3), ('show', True), ('show', False)]
    assert nightcity.REWIND_LATER['index'] is None


def test_a_longer_jump_back_changes_nothing():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -201000), 0, False, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()
    nightcity.rewind_seek(_seek(100000, -200000), 0, False, ctl)
    assert ctl.calls == [('stream', 3)] and nightcity.rewind_active()


def test_jumps_back_in_a_row_are_one_run():
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(270000, -30000), 0, False, ctl)
    nightcity.rewind_seek(_seek(250000, -30000), 1, False, ctl)
    assert ctl.calls == [('stream', 3)] and nightcity.REWIND['end'] == 305.0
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
    assert ctl.shows() == theirs and ctl.calls == [('stream', 3)]


def test_kodi_not_showing_our_switch_restores_at_the_timeout():
    class Deaf(FakeCtl):
        def stream(self, index):
            self.calls.append(('stream', index))

        def show(self, enabled):
            self.calls.append(('show', enabled))

    ctl = Deaf()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(1.8, 102.0, ctl)
    assert nightcity.rewind_active()
    nightcity.rewind_tick(2.1, 102.2, ctl)
    assert not nightcity.rewind_active() and ctl.calls == [('stream', 3), ('stream', 1)]
    assert any('nightcity: rewind' in t for t in ctl.logs)


def test_a_third_state_at_the_timeout_lets_go_without_restore():
    class Deaf(FakeCtl):
        def stream(self, index):
            self.calls.append(('stream', index))

        def show(self, enabled):
            self.calls.append(('show', enabled))

    ctl = Deaf()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    ctl.state.update(index=4, enabled=True)
    nightcity.rewind_tick(2.1, 102.2, ctl)
    assert not nightcity.rewind_active() and ctl.calls == [('stream', 3)]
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
        def stream(self, index):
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
        def stream(self, index):
            if self.calls:
                raise RuntimeError('rpc')
            super().stream(index)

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
    """Off before: the start hides the subtitles; the stream waits for a seek, as at a run's end."""
    ctl = FakeCtl(3, True)
    assert nightcity.rewind_restart(ctl, {'/movies/clip.mkv': [1, False]}, '/movies/clip.mkv') == {}
    assert ctl.calls == [('show', False)]
    assert nightcity.REWIND_LATER == {'path': '/movies/clip.mkv', 'index': 1, 'left': 3}
    ctl = FakeCtl(3, True)
    assert nightcity.rewind_restart(ctl, {'/movies/clip.mkv': [1, True]}, '/movies/clip.mkv') == {}
    assert ctl.calls == [('stream', 1)]
    ctl = FakeCtl(3, True)
    assert nightcity.rewind_restart(ctl, {'/a.mkv': [1, False]}, '/b.mkv') == {'/a.mkv': [1, False]}
    assert ctl.calls == []


def test_no_run_stashes_nothing():
    ctl = FakeCtl()
    assert nightcity.rewind_stop(ctl, {'/a.mkv': [0, True]}) == {'/a.mkv': [0, True]}
    assert ctl.calls == []


def test_player_notice_clears_the_override(stash_io):
    class Home:
        props = {'nc.rewind.pick': '2', 'nc.rewind.over.pick': 'on'}

        def getProperty(self, key):
            return self.props.get(key, '')

        def clearProperty(self, key):
            self.props.pop(key, None)

    for method in ('Player.OnStop', 'Player.OnPlay'):
        home = Home()
        home.props = {'nc.rewind.pick': '2', 'nc.rewind.over.pick': 'on'}
        nightcity.player_notice(home, method)
        assert home.props == {}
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
    assert ctl.state == {'index': 3, 'enabled': False} and saved == [{}]
    assert nightcity.REWIND_LATER['index'] == 1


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
    ('', 0, (200, 30, 38)), ('200', 1, (210, 31, 39)), ('200', -1, (190, 28, 36)),
    ('600', 1, (600, 92, 100)), ('10', -1, (10, 0, 8)), ('x', 0, (200, 30, 38)),
    ('10', 0, (10, 0, 8)), ('37', 0, (40, 5, 13)), ('45', 0, (50, 6, 14)), ('45', -1, (40, 5, 13)),
    ('900', 0, (600, 92, 100)),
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
    assert calls == ['Skin.SetString(nc.rewind.max.secs,210)', 'Skin.SetString(nc.rewind.max.from,31)',
                     'Skin.SetString(nc.rewind.max.to,39)']


# Fewest stream switches: Kodi reopens a stream on Player.SetSubtitle(index), and CoreELEC's Kodi
# seeks to the play time for it (picture black, sound gone for a moment); on or off is free.

def test_a_stream_already_current_is_only_turned_on():
    ctl = FakeCtl(3, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [('show', True)] and nightcity.REWIND['before'] == (3, False)
    nightcity.rewind_tick(0.3, 135.0, ctl)
    assert ctl.calls == [('show', True), ('show', False)]
    assert nightcity.REWIND_LATER['index'] is None


def test_on_before_with_another_stream_switches_once_each_way():
    ctl = FakeCtl(1, True)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(0.3, 135.0, ctl)
    assert ctl.calls == [('stream', 3), ('stream', 1)] and ctl.shows() == (1, True)


def test_off_before_puts_the_stream_back_at_the_next_seek():
    ctl = FakeCtl(1, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(0.3, 135.0, ctl)
    ctl.calls.clear()
    nightcity.rewind_seek(_seek(200000, 60000), 1, False, ctl)
    assert ctl.calls == [('stream', 1)] and ctl.shows() == (1, False)
    assert nightcity.REWIND_LATER['index'] is None


def test_the_stream_waits_for_a_seek_of_any_kind():
    for seek, undoing in ((_seek(100000, -300000), False), (_seek(100000, -30000), True)):
        nightcity.REWIND_LATER.update(path='/movies/clip.mkv', index=1, left=3)
        ctl = FakeCtl(3, False)
        nightcity.rewind_seek(seek, 0, undoing, ctl)
        assert ctl.calls == [('stream', 1)] and not nightcity.rewind_active()


def test_the_user_turning_subtitles_on_keeps_their_stream():
    nightcity.REWIND_LATER.update(path='/movies/clip.mkv', index=1, left=3)
    ctl = FakeCtl(3, True)
    ctl.max = 10
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [] and nightcity.REWIND_LATER['index'] is None


def test_a_new_run_takes_over_the_waiting_stream():
    nightcity.REWIND_LATER.update(path='/movies/clip.mkv', index=1, left=3)
    ctl = FakeCtl(3, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [('show', True)] and nightcity.REWIND['before'] == (1, False)
    assert nightcity.REWIND_LATER['index'] is None
    nightcity.rewind_tick(0.3, 135.0, ctl)
    assert ctl.calls == [('show', True), ('show', False)]
    assert nightcity.REWIND_LATER == {'path': '/movies/clip.mkv', 'index': 1, 'left': 3}


def test_a_waiting_stream_of_another_file_is_dropped():
    nightcity.REWIND_LATER.update(path='/movies/other.mkv', index=1, left=3)
    ctl = FakeCtl(3, False)
    ctl.on = False
    nightcity.rewind_seek(_seek(100000, 30000), 0, False, ctl)
    assert ctl.calls == [] and nightcity.REWIND_LATER['index'] is None


def test_a_jump_forward_past_the_end_restores_all_at_that_seek():
    ctl = FakeCtl(1, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_seek(_seek(136000, 30000), 1, False, ctl)
    assert ctl.calls == [('stream', 3), ('show', True), ('show', False), ('stream', 1)]
    assert ctl.shows() == (1, False) and nightcity.REWIND_LATER['index'] is None


def test_undo_puts_all_back_at_once_before_its_seek(monkeypatch):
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
    ctl = FakeCtl(1, False)
    monkeypatch.setattr(nightcity, 'RewindKodi', lambda: ctl)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.seek_undo()
    assert ctl.calls[2:] == [('show', False), ('stream', 1)] and seeks == [130.0]
    nightcity.rewind_seek(_seek(130000, 30000), 1, True, ctl)
    assert ctl.calls[2:] == [('show', False), ('stream', 1)] and nightcity.REWIND_LATER['index'] is None


def test_a_stop_keeps_the_waiting_stream_for_the_next_start():
    nightcity.REWIND_LATER.update(path='/movies/clip.mkv', index=1, left=3)
    ctl = FakeCtl(3, False)
    assert nightcity.rewind_stop(ctl, {}) == {'/movies/clip.mkv': [1, False]}
    assert ctl.calls == [] and nightcity.REWIND_LATER['index'] is None


def test_the_override_on_the_current_stream_only_turns_it_on():
    ctl = FakeCtl(2, False)
    ctl.override_value = '2'
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [('show', True)] and nightcity.rewind_active()


class Late(FakeCtl):
    """Kodi applies a switch or an on/off only on its player thread: props() still shows the
    state before until apply()."""

    def __init__(self, *args):
        super().__init__(*args)
        self.queue = []

    def stream(self, index):
        self.calls.append(('stream', index))
        self.queue.append(('index', index))

    def show(self, enabled):
        self.calls.append(('show', enabled))
        self.queue.append(('enabled', enabled))

    def apply(self):
        for key, value in self.queue:
            self.state[key] = value
        self.queue.clear()


def test_a_run_ended_at_a_seek_puts_the_stream_back_though_kodi_is_late():
    ctl = Late(1, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    ctl.apply()
    nightcity.rewind_seek(_seek(136000, 30000), 1, False, ctl)
    assert ctl.calls == [('stream', 3), ('show', True), ('show', False), ('stream', 1)]
    ctl = Late(1, False)
    nightcity.rewind_seek(_seek(300000, -30000), 0, False, ctl)
    ctl.apply()
    nightcity.rewind_seek(_seek(300000, -201000), 1, False, ctl)
    assert ctl.calls[2:] == [('show', False), ('stream', 1)]


def test_a_taken_over_run_restores_when_kodi_stays_as_it_was():
    nightcity.REWIND_LATER.update(path='/movies/clip.mkv', index=1, left=3)
    ctl = Late(3, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(2.1, 102.2, ctl)  # Kodi has not shown the switch: still (3, False)
    assert not nightcity.rewind_active()
    assert ctl.calls == [('show', True), ('show', False)]
    assert nightcity.REWIND_LATER['index'] == 1


def test_a_failing_look_at_the_waiting_stream_still_lets_a_jump_start_a_run():
    nightcity.REWIND_LATER.update(path='/movies/clip.mkv', index=1, left=3)

    class Flaky(FakeCtl):
        failed = False

        def props(self):
            if not self.failed:
                self.failed = True
                raise RuntimeError('rpc')
            return super().props()

    ctl = Flaky(3, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert nightcity.rewind_active() and ctl.calls == [('show', True)]
    assert any('rpc' in line for line in ctl.logs), ctl.logs


def test_another_subtitle_shown_is_left_alone_unless_the_option_is_on():
    ctl = FakeCtl(1, True)
    ctl.over_on = False
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()
    assert any('another subtitle shown' in line for line in ctl.logs), ctl.logs
    ctl.over_on = True
    nightcity.rewind_seek(_seek(100000, -30000), 1, False, ctl)
    assert ctl.calls == [('stream', 3)] and nightcity.rewind_active()


def test_the_option_does_not_touch_hidden_or_the_same_subtitles():
    for state, expected in (((1, False), [('stream', 3), ('show', True)]), ((3, False), [('show', True)]),
                            ((None, False), [('stream', 3), ('show', True)]), ((3, True), [])):
        nightcity.REWIND.update(BLANK)
        ctl = FakeCtl(*state)
        ctl.over_on = False
        nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
        assert ctl.calls == expected, state


def test_the_override_stream_also_needs_the_option_over_another():
    ctl = FakeCtl(1, True)
    ctl.over_on, ctl.override_value = False, '2'
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    assert ctl.calls == [] and not nightcity.rewind_active()


@pytest.mark.parametrize('pick, setting, over', [
    ('', False, False), ('', True, True), ('on', False, True), ('off', True, False), ('x', True, True)])
def test_rewind_over(pick, setting, over):
    assert nightcity.rewind_over(pick, setting) is over


def test_a_seek_right_after_the_end_keeps_the_stream_though_kodi_is_late():
    """The jump forward: the play time ends the run (tick) before Kodi reports the seek, and Kodi
    has not turned the subtitles off yet when it does."""
    ctl = Late(1, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    ctl.apply()
    nightcity.rewind_tick(0.3, 130.0, ctl)
    nightcity.rewind_tick(0.35, 135.5, ctl)  # moved more than REWIND_JUMP since the last check: a jump
    nightcity.rewind_seek(_seek(135500, 5500), 0.36, False, ctl)
    assert ctl.calls == [('stream', 3), ('show', True), ('show', False), ('stream', 1)]
    assert nightcity.REWIND_LATER['index'] is None


def test_playing_past_the_end_is_no_jump():
    ctl = FakeCtl(1, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(0.3, 134.98, ctl)
    nightcity.rewind_tick(0.35, 135.03, ctl)
    assert ctl.calls == [('stream', 3), ('show', True), ('show', False)]


def test_a_late_check_while_playing_is_no_jump():
    """Play time that moved as much as the wall time between two checks is play, not a jump."""
    ctl = FakeCtl(1, False)
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_tick(10.0, 134.0, ctl)
    nightcity.rewind_tick(11.5, 135.5, ctl)
    assert ctl.calls == [('stream', 3), ('show', True), ('show', False)]


# CoreELEC's Kodi (p3i T5a) seeks to its clock on a stream switch, and until a seek landed the clock has
# the time from before: a switch sent with Kodi's report of the seek took the video back.

def _watch(ctl, *steps):
    """rewind_watch at each (now, play time); the calls after each."""
    return [(nightcity.rewind_watch(now, playtime, ctl), list(ctl.calls))[1] for now, playtime in steps]


def test_the_switch_waits_until_the_jump_landed():
    ctl = FakeCtl()
    nightcity.rewind_wait(_seek(100000, -30000), 0, False)
    assert ctl.calls == [] and nightcity.rewind_waits()
    # the clock from before the jump, however long; landed on a key frame before the target; settled
    assert _watch(ctl, (0.1, 130.0), (4.0, 130.1), (4.1, 96.0), (5.0, 96.9), (5.2, 97.1)) == [
        [], [], [], [], [('stream', 3)]]
    assert not nightcity.rewind_waits() and nightcity.REWIND['end'] == 135.0
    _watch(ctl, (6.0, 98.0), (45.0, 135.1))
    assert ctl.shows() == (1, True)


@pytest.mark.parametrize('second, landed, end', [
    ((90000, -10000), False, 135.0),  # back, back again before the first landed
    ((91000, -10000), True, 135.0),   # ... and after it
    ((110000, 10000), False, 135.0),  # back, forward a little
])
def test_jumps_in_quick_succession_are_one(second, landed, end):
    ctl = FakeCtl()
    nightcity.rewind_wait(_seek(100000, -30000), 0, False)
    now = 0.1
    if landed:
        _watch(ctl, (now, 100.0), (0.8, 100.7))
        now = 1.2
    nightcity.rewind_wait(_seek(*second), now, False)
    _watch(ctl, (now + 0.1, second[0] / 1000), (now + 0.9, second[0] / 1000 + 0.8))
    assert ctl.calls == []
    _watch(ctl, (now + 1.2, second[0] / 1000 + 1.1))
    assert ctl.calls == [('stream', 3)] and nightcity.REWIND['end'] == end


def test_forward_and_a_little_back_runs_to_where_it_came_from():
    ctl = FakeCtl()
    nightcity.rewind_wait(_seek(160000, 60000), 0, False)
    nightcity.rewind_wait(_seek(150000, -10000), 0.3, False)
    _watch(ctl, (0.5, 100.5), (2.0, 150.0), (3.1, 151.1))
    assert ctl.calls == [('stream', 3)] and nightcity.REWIND['end'] == 165.0


def test_a_run_is_not_ended_while_a_jump_waits():
    """Forward past the end: the play time alone would end it before the video settled."""
    ctl = FakeCtl()
    nightcity.rewind_seek(_seek(100000, -30000), 0, False, ctl)
    nightcity.rewind_wait(_seek(200000, 95000), 5, False)
    assert _watch(ctl, (5.1, 105.0), (5.3, 200.0), (6.0, 200.7), (6.4, 201.1)) == [
        [('stream', 3)]] * 3 + [[('stream', 3), ('stream', 1)]]
    assert not nightcity.rewind_active()


def test_a_waiting_stream_goes_back_after_the_landing():
    nightcity.REWIND_LATER.update(path='/movies/clip.mkv', index=1, left=3)
    ctl = FakeCtl(3, False)
    nightcity.rewind_wait(_seek(200000, 60000), 0, False)
    assert _watch(ctl, (0.1, 140.0), (0.5, 200.0), (1.6, 201.1)) == [[], [], [('stream', 1)]]


def test_a_seek_that_never_lands_changes_nothing():
    ctl = FakeCtl()
    nightcity.rewind_wait(_seek(100000, -30000), 0, False)
    _watch(ctl, (1, 130.0), (61, 131.0))
    assert ctl.calls == [] and not nightcity.rewind_waits() and not nightcity.rewind_active()


def test_a_stop_drops_the_waiting_jump(stash_io):
    class Home:
        def clearProperty(self, key):
            pass

    nightcity.rewind_wait(_seek(100000, -30000), 0, False)
    nightcity.rewind_watch(0.1, None, FakeCtl())
    assert nightcity.rewind_waits()
    nightcity.player_notice(Home(), 'Player.OnStop')
    assert not nightcity.rewind_waits()


def test_undo_drops_the_waiting_jump(monkeypatch):
    import types

    class Home:
        props = {'nc.undo.time': '130.000'}

        def getProperty(self, key):
            return self.props.get(key, '')

        def clearProperty(self, key):
            self.props.pop(key, None)

    fake = types.SimpleNamespace(LOGINFO=1, log=lambda *a: None, Player=lambda: types.SimpleNamespace(seekTime=lambda t: None))
    monkeypatch.setitem(sys.modules, 'xbmc', fake)
    monkeypatch.setattr(nightcity, '_home', Home)
    nightcity.rewind_wait(_seek(100000, -30000), 0, False)
    nightcity.seek_undo()
    assert not nightcity.rewind_waits()


def test_a_seek_without_times_waits_only_for_the_settling():
    nightcity.REWIND_LATER.update(path='/movies/clip.mkv', index=1, left=3)
    ctl = FakeCtl(3, False)
    nightcity.rewind_wait(None, 0, False)
    assert _watch(ctl, (0.1, 50.0), (1.2, 51.0)) == [[], [('stream', 1)]]
