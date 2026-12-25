"""The low head of a movie's or show's info page (owner 2026-12-14, sketch A2): the head of every
page (poster 290 by 435, text, buttons) stands low with the backdrop above it, the details in their
column top right; Down onto the credits slides the head up to its usual place, the details fade
and the credits come up under it. Nothing in the head resizes or reflows on the way."""
from conftest import ROOT, parse

SKIN = ROOT / '1080i'
INFO = parse(SKIN / 'DialogVideoInfo.xml')
INCLUDES = parse(SKIN / 'Includes_Info.xml')
LOW = '$EXP[InfoLowHead]'
DOWN = '$EXP[InfoPosterDown]'
DROP = 420


def expression(name):
    return next(e.text for e in INCLUDES.iter('expression') if e.get('name') == name)


def include(name):
    return next(i for i in INCLUDES.iter('include') if i.get('name') == name)


def params(inc):
    return {p.get('name'): p.get('value') for p in inc.findall('param')}


def anims(el):
    return [(a.get('effect'), a.get('end'), a.get('condition')) for a in el.findall('animation')]


def control(cid):
    return next(c for c in INFO.iter('control') if c.get('id') == cid)


def own_hero():
    return next(i for i in INFO.iter('include') if i.get('content') == 'HeroBody' and params(i).get('titleid') == '9030')


def test_only_movies_and_shows_with_a_poster_get_it():
    low = expression('InfoLowHead')
    assert '$EXP[InfoOwnHead]' in low
    assert 'String.IsEqual(ListItem.DBType,movie)' in low and 'String.IsEqual(ListItem.DBType,tvshow)' in low
    assert '!String.IsEmpty(ListItem.Art(poster))' in low
    assert expression('InfoPosterDown').startswith(LOW + ' + [ControlGroup(5400).HasFocus | ')
    for path in (SKIN / 'DialogVideoInfo.xml', SKIN / 'Includes_Info.xml', SKIN / 'Timers.xml'):
        assert 'InfoPosterBig' not in path.read_text(encoding='utf-8'), path.name


def test_back_from_a_person_opens_in_the_credits_state():
    """Reopened in a chain onto the credits it was left from: the credits state from the first
    frame (Kodi sets Conditional animations true at the start to their end), so the start reads
    the chain's properties, not the focus (still on the buttons, defaultcontrol); the onload
    keeps it until the focus is in the credits, the buttons end it."""
    down = expression('InfoPosterDown')
    assert '| $EXP[InfoPosterReturn] |' in down
    assert '[!ControlGroup(9000).HasFocus + !String.IsEmpty(Window(Home).Property(nc.info.down))]' in down
    back = expression('InfoPosterReturn')
    assert 'String.IsEqual(Window(Home).Property(TMDbHelper.Position),Window(Home).Property(nc.ret.top))' in back
    assert 'Control.HasFocus' not in back and 'ControlGroup' not in back
    text = (SKIN / 'DialogVideoInfo.xml').read_text(encoding='utf-8')
    clear = text.index('<onload>ClearProperty(nc.info.down,home)</onload>')
    keep = text.index('<onload condition="$EXP[InfoLowHead] + $EXP[InfoPosterReturn]">SetProperty(nc.info.down,1,home)</onload>')
    park = text.index('>SetFocus(9098)</onload>')
    assert clear < keep < park < text.index('NotifyAll(nightcity,info_back)')
    assert '<onunload>ClearProperty(nc.info.down,home)</onunload>' in text
    timers = (SKIN / 'Timers.xml').read_text(encoding='utf-8')
    assert '<onstart>ClearProperty(nc.info.down,home)</onstart>' in timers


def test_the_head_is_the_head_of_every_page():
    """The poster is the head's own, 290 by 435: no large poster, no second logo, no zoom."""
    hero = params(own_hero())
    assert hero['poster'] == '!String.IsEqual(ListItem.DBType,musicvideo)'
    for gone in ('logovisible', 'drop'):
        assert gone not in hero, gone
    ids = {c.get('id') for c in INFO.iter('control')}
    assert not ids & {'9054', '9055'}
    assert not [a for a in INFO.iter('animation') if a.get('effect') == 'zoom']
    names = {i.get('name') for i in INCLUDES.iter('include') if i.get('name')}
    assert not names & {'InfoPosterSlide', 'InfoPosterSlideDown', 'InfoPosterDrop', 'InfoPosterHeadDrop', 'InfoPosterFade'}


def test_the_head_stands_low_and_slides_up_on_the_credits():
    """Text, poster, progress line, buttons and the title menu slide down by one amount while the
    low head stands, and back up (animated) on the credits: the poster's bottom at 981, above the
    footer hint (1030), the progress line (579) under the buttons ends above it too."""
    # each way its own animation easing out, none played back (that eased in: owner 2026-12-14)
    assert anims(include('InfoLowHeadSlide')) == [('slide', '0,{}'.format(DROP), LOW + ' + !' + DOWN),
                                                  ('slide', '0,0', DOWN)]
    down, up = include('InfoLowHeadSlide').findall('animation')
    assert up.get('start') == '0,{}'.format(DROP)
    for slide in (down, up):
        assert (slide.get('time'), slide.get('tween'), slide.get('easing'), slide.get('reversible')) == \
            ('InfoPosterTime', 'cubic', 'out', 'false')
    assert 561 + DROP == 981 and 579 + 4 + DROP < 1030
    sliding = [c for c in INFO.iter('control') if 'InfoLowHeadSlide' in [i.text for i in c.findall('include')]]
    assert {c.get('id') for c in sliding} == {None, '9000', '9006'}
    [text] = [c for c in sliding if c.get('id') is None]
    assert own_hero() in text.findall('include')
    assert any(i.get('content') == 'ProgressLine' for i in text.iter('include'))
    # the buttons stay on the credits, as on every page: under the head, above the list (629)
    assert 'InfoPosterFade' not in (SKIN / 'DialogVideoInfo.xml').read_text(encoding='utf-8')


def test_the_low_heads_plot_runs_past_the_details_column():
    """The details stand top right, above the low head, and fade on the credits: the plot of the low
    head (9047) is 1176 wide from 394, three lines like every head's, in both states."""
    box = control('9047')
    assert box.findtext('visible') == LOW
    assert (box.findtext('left'), box.findtext('top'), box.findtext('width'), box.findtext('height')) == \
        ('394', '367', '1176', 'LookPlot3Height')
    assert params(own_hero())['plotvisible'] == '!' + LOW
    assert box.findtext('label') == '$VAR[InfoShowTagline]$INFO[ListItem.Plot]'


def test_the_details_stand_top_right_and_fade_on_the_credits():
    """Label and value on one row, 1400 to 1856, from 116: above the low head (its kicker at
    116 + 420), and faded on the credits, where the head's wide plot comes up beside them."""
    rows = next(c for c in INFO.iter('control') if c.get('type') == 'grouplist' and c.findtext('left') == '1400'
                and c.findtext('top') == '116' and c.findtext('width') == '456')
    assert rows.findtext('visible') is None
    assert 116 + int(rows.findtext('height')) <= 116 + DROP + 30
    fade = [(a.get('effect'), a.get('start'), a.get('end'), a.get('condition')) for a in rows.findall('animation')]
    assert fade == [('fade', '100', '0', DOWN)]
    keys = [params(i).get('key') for i in rows.iter('include') if i.get('content') in ('InfoDetail', 'InfoDetailIcon')]
    for key in ('31126', '31127', '31128', '31129', '31136', '31471', '31472'):
        assert '$LOCALIZE[{}]'.format(key) in keys, key
    # the stacked column of the large poster is gone
    assert not [c for c in INFO.iter('control') if c.get('type') == 'grouplist' and c.findtext('left') == '1456']
    star = next(g for g in rows.findall('control') if g.findtext('visible') == '$EXP[InfoStarringShown]')
    assert [c.get('id') for c in star.findall('control') if c.findtext('label') == '$VAR[InfoStarring0]'] == ['9048']


def test_the_starring_lines_take_the_first_three():
    variables = {v.get('name'): [x.text for x in v.findall('value')] for v in parse(SKIN / 'Variables.xml').iter('variable')}
    for n in range(3):
        values = variables['InfoStarring{}'.format(n)]
        assert 'Container(50).ListItemAbsolute({}).Label'.format(n) in values[0]
        assert 'Container(5500).ListItemAbsolute({}).Label'.format(n) in values[1]
    assert 'InfoStarring3' not in variables


def test_the_credits_wait_under_the_screen():
    """Out of sight while the low head stands. They come up only once the head has slid most of
    the way (owner 2026-12-14: they showed over it): a delayed animation of their own, not the
    hiding one played back, which faded them in at once. Neither is reversed."""
    credits = control('5400')
    assert 'InfoPosterCredits' in [i.text for i in credits.findall('include')]
    hidden = LOW + ' + !' + DOWN
    rows = [(a.get('effect'), a.get('start'), a.get('end'), a.get('delay'), a.get('condition'), a.get('reversible'))
            for a in include('InfoPosterCredits').findall('animation')]
    assert {r[0] for r in rows if r[4] == hidden} == {'fade', 'slide'}
    assert ('fade', '0', '100', '150', DOWN, 'false') in rows
    assert ('slide', '0,160', '0,0', '150', DOWN, 'false') in rows
    assert {r[5] for r in rows} == {'false'}
    # after 150 of the head's 300 ms (cubic out) it has 420 * 0.5 ** 3 = 52 px to go
    assert 420 * 0.5 ** 3 < 629 - 561


def test_a_footer_hint_names_the_credits_below():
    hint = next(i for i in INFO.iter('include') if i.get('content') == 'LevelHint' and params(i).get('id') == '9056')
    assert LOW in params(hint)['visible'] and 'ControlGroup(9000).HasFocus' in params(hint)['visible']


def test_info_pages_fade_in_and_out():
    """Overview to detail and back: a crossfade, as a dialog lies over its window."""
    for name in ('DialogVideoInfo.xml', 'DialogMusicInfo.xml'):
        window = parse(SKIN / name)
        assert 'InfoWindowFade' in [i.text for i in window.findall('include')], name
    fade = [(a.get('effect'), a.get('start'), a.get('end'), a.text) for a in include('InfoWindowFade').findall('animation')]
    assert fade == [('fade', '0', '100', 'WindowOpen'), ('fade', '100', '0', 'WindowClose')]
    times = {c.get('name'): int(c.text) for c in INCLUDES.iter('constant')}
    assert times['InfoOpenTime'] <= 200 and times['InfoCloseTime'] <= 150
