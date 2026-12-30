"""Buttons whose label changes as they are pressed (pause and resume, shuffle, repeat) keep their
width: the labels they can show stand unseen on lines of their own, Kodi takes the longest line."""
import re

import pytest

from conftest import ROOT, parse

UNSEEN = '[COLOR 00FFFFFF]'


def values(name):
    root = parse(ROOT / '1080i' / 'Variables.xml')
    return [v.text for v in next(v for v in root.iter('variable') if v.get('name') == name)]


def plain(line):
    return re.sub(r'\[/?COLOR[^\]]*\]', '', line)


@pytest.mark.parametrize('name, widest', [
    ('PlayPauseLabel', {'▶ $LOCALIZE[31043]', '❚❚ $LOCALIZE[31051]'}),
    ('MusicShuffleLabel', {'● $LOCALIZE[31411]'}),
    ('MusicRepeatLabel', {'● $LOCALIZE[31413]', '● $LOCALIZE[31414]'})])
def test_every_state_measures_the_widest_label(name, widest):
    for value in values(name):
        lines = value.split('[CR]')
        assert widest <= {plain(line) for line in lines}, value
        # the shown label in the middle of three: more lines Kodi cuts off (74 px, 33 px a line)
        assert len(lines) in (1, 3), value
        assert [line.startswith(UNSEEN) for line in lines] in ([False], [True, False, True]), value


def test_repeat_off_is_never_the_widest():
    """It is not among the unseen lines, there is no room for a third label."""
    for path in sorted((ROOT / 'resources' / 'language').glob('*/strings.po')):
        text = path.read_text(encoding='utf-8')
        off, every, one = (max(re.search(r'msgctxt "#{}"\nmsgid "(.*)"\nmsgstr "(.*)"'.format(i), text).groups()[::-1],
                               key=bool) for i in (31412, 31413, 31414))
        assert len(off) <= max(len(every), len(one)) + 2, (path.parent.name, off, every, one)
