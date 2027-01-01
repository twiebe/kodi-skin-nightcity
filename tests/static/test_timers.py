"""Timers.xml: Kodi reads it on its own (CSkinTimerManager), not through the skin's includes, so
an $EXP, $VAR or $PARAM in it stays as written and the condition never parses."""
import re

from conftest import ROOT, parse


def test_timers_use_no_skin_expressions():
    text = (ROOT / '1080i' / 'Timers.xml').read_text(encoding='utf-8')
    body = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    assert not re.findall(r'\$(?:EXP|VAR|PARAM)\[', body)


def test_the_twin_timer_reads_whether_the_title_plays_from_the_info_page():
    timers = (ROOT / '1080i' / 'Timers.xml').read_text(encoding='utf-8')
    info = (ROOT / '1080i' / 'DialogVideoInfo.xml').read_text(encoding='utf-8')
    assert 'Control.IsVisible(9096)' in timers
    assert re.search(r'<control type="group" id="9096">\s*<visible>\$EXP\[InfoPlaying\]</visible>', info)


def test_a_page_leaves_nothing_for_the_next_one_to_draw():
    """Kodi draws the pictures of a page before its onload, and the episode list still holds the
    episodes of the page before: the state goes as the page closes, and the list counts as stale
    until it holds the page's own show."""
    info = parse(ROOT / '1080i' / 'DialogVideoInfo.xml')
    closes = [o.text for o in info.findall('onunload')]
    assert 'ClearProperty(nc.info.ready,home)' in closes
    for head in [g for g in info.iter('control') if g.findtext('visible') == '$EXP[InfoEpisodeLists]' and g.get('type') == 'group']:
        assert 'InfoEpisodesFresh' in [i.text for i in head.findall('include')]
    values = [v.get('condition', '') for v in next(
        v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable') if v.get('name') == 'InfoFanartEpisode')]
    assert values[-1] == '' and values[-2] == '$EXP[InfoEpisodesStale]'
