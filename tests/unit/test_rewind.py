import importlib.util
import pathlib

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
