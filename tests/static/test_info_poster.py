"""The large poster of a movie's or show's info page (owner 2026-12-09, sketch 01 with 01c): the
poster at twice the head's size left of the text, the details under the buttons with the cast's
first three; Down onto the credits zooms it back to the head of the other pages."""
from conftest import ROOT, parse

SKIN = ROOT / '1080i'
INFO = parse(SKIN / 'DialogVideoInfo.xml')
INCLUDES = parse(SKIN / 'Includes_Info.xml')


def expression(name):
    return next(e.text for e in INCLUDES.iter('expression') if e.get('name') == name)


def include(name):
    return next(i for i in INCLUDES.iter('include') if i.get('name') == name)


def params(inc):
    return {p.get('name'): p.get('value') for p in inc.findall('param')}


def anims(el):
    return [(a.get('effect'), a.get('end'), a.get('condition')) for a in el.findall('animation')]


def test_only_movies_and_shows_with_a_poster_get_it():
    big = expression('InfoPosterBig')
    assert '$EXP[InfoOwnHead]' in big
    assert 'String.IsEqual(ListItem.DBType,movie)' in big and 'String.IsEqual(ListItem.DBType,tvshow)' in big
    assert '!String.IsEmpty(ListItem.Art(poster))' in big
    assert expression('InfoPosterDown').startswith('$EXP[InfoPosterBig] + [ControlGroup(5400).HasFocus | ')


def test_back_from_a_person_opens_in_the_credits_state():
    """Reopened in a chain onto the credits it was left from: the credits state from the first
    frame (Kodi sets Conditional animations true at the start to their end), so the start reads
    the chain's properties, not the focus (still on the buttons, defaultcontrol); the onload
    keeps it until the focus is in the credits, the buttons end it."""
    down = expression('InfoPosterDown')
    # the start: the chain's properties alone, the focus is on the buttons then
    assert '| $EXP[InfoPosterReturn] |' in down
    assert '[!ControlGroup(9000).HasFocus + !String.IsEmpty(Window(Home).Property(nc.info.down))]' in down
    back = expression('InfoPosterReturn')
    assert 'String.IsEqual(Window(Home).Property(TMDbHelper.Position),Window(Home).Property(nc.ret.top))' in back
    assert 'Control.HasFocus' not in back and 'ControlGroup' not in back
    text = (ROOT / '1080i' / 'DialogVideoInfo.xml').read_text(encoding='utf-8')
    clear = text.index('<onload>ClearProperty(nc.info.down,home)</onload>')
    keep = text.index('<onload condition="$EXP[InfoPosterBig] + $EXP[InfoPosterReturn]">SetProperty(nc.info.down,1,home)</onload>')
    park = text.index('>SetFocus(9098)</onload>')
    assert clear < keep < park < text.index('NotifyAll(nightcity,info_back)')
    assert '<onunload>ClearProperty(nc.info.down,home)</onunload>' in text
    timers = (ROOT / '1080i' / 'Timers.xml').read_text(encoding='utf-8')
    assert '<onstart>ClearProperty(nc.info.down,home)</onstart>' in timers


def test_one_poster_twice_the_head_zooms_to_half_on_the_credits():
    groups = [g for g in INFO.iter('control') if g.get('type') == 'group' and g.findtext('visible') == '$EXP[InfoPosterBig]']
    assert len(groups) == 1
    poster = groups[0]
    assert (poster.findtext('left'), poster.findtext('top')) == ('64', '126')
    card = params(next(i for i in poster.findall('include') if i.get('content') == 'CutCard'))
    assert (card['width'], card['height'], card['mask']) == ('580', '870', 'ui/mask_580x870.png')
    assert (ROOT / 'media' / 'ui' / 'mask_580x870.png').exists()
    zoom = poster.find('animation')
    assert (zoom.get('effect'), zoom.get('end'), zoom.get('center'), zoom.get('condition')) == \
        ('zoom', '50', '64,126', '$EXP[InfoPosterDown]')


def test_the_heads_own_poster_steps_aside():
    hero = next(i for i in INFO.iter('include') if i.get('content') == 'HeroBody' and params(i).get('titleid') == '9030')
    assert params(hero)['poster'].endswith('!$EXP[InfoPosterBig]')


def test_text_buttons_and_menu_move_right_by_the_extra_width():
    slide = anims(include('InfoPosterSlide'))
    assert slide == [('slide', '290,0', '$EXP[InfoPosterBig] + !$EXP[InfoPosterDown]')]
    # 64 + 580 + 40: the text starts as far from the large poster as from the small one
    assert 394 + 290 == 64 + 580 + 40
    # the buttons and the title menu on them also go down under the five lines of the plot
    assert anims(include('InfoPosterSlideDown')) == [('slide', '290,108', '$EXP[InfoPosterBig] + !$EXP[InfoPosterDown]')]
    for cid in ('9000', '9006'):
        ctl = next(c for c in INFO.iter('control') if c.get('id') == cid)
        assert 'InfoPosterSlideDown' in [i.text for i in ctl.findall('include')], cid
    text = next(g for g in INFO.iter('control') if 'InfoPosterSlide' in [i.text for i in g.findall('include')]
                and g.get('type') == 'group')
    assert any(i.get('content') == 'HeroBody' for i in text.findall('include'))


def test_buttons_and_details_fade_on_the_credits_which_come_up():
    assert anims(include('InfoPosterFade')) == [('fade', '0', '$EXP[InfoPosterDown]')]
    buttons = next(c for c in INFO.iter('control') if c.get('id') == '9000')
    assert 'InfoPosterFade' in [i.text for i in buttons.findall('include')]
    credits = next(c for c in INFO.iter('control') if c.get('id') == '5400')
    assert 'InfoPosterCredits' in [i.text for i in credits.findall('include')]
    hidden = '$EXP[InfoPosterBig] + !$EXP[InfoPosterDown]'
    assert {a[0] for a in anims(include('InfoPosterCredits')) if a[2] == hidden} == {'fade', 'slide'}


def test_the_details_stand_under_the_buttons_and_name_three_of_the_cast():
    details = include('InfoPosterDetails').find('definition').find('control')
    assert details.get('type') == 'grouplist'
    # stacked from the bottom: the last line on the poster's bottom edge
    assert (details.findtext('orientation'), details.findtext('align')) == ('vertical', 'right')
    assert (details.findtext('left'), details.findtext('width')) == ('684', '1172')
    # between the buttons (497 + 108 + 74) with their progress line and the poster's bottom
    assert int(details.findtext('top')) == 695
    assert int(details.findtext('top')) + int(details.findtext('height')) == 126 + 870
    assert 'InfoPosterFade' in [i.text for i in details.findall('include')]
    keys = [params(i).get('key') for i in details.iter('include') if i.get('content') in ('InfoDetail', 'InfoDetailIcon')]
    for key in ('31126', '31127', '31128', '31129', '31136', '31471', '31472'):
        assert '$LOCALIZE[{}]'.format(key) in keys, key
    starring = [c for c in details.iter('control') if c.findtext('label') == '$VAR[InfoStarring]']
    assert starring
    row = next(c for c in details.findall('control') if starring[0] in list(c.iter('control')))
    assert row.findtext('width') == '1172' and row.findtext('visible') == '$EXP[InfoStarringShown]'


def test_the_starring_line_takes_the_first_three():
    var = next(v for v in parse(SKIN / 'Variables.xml').iter('variable') if v.get('name') == 'InfoStarring')
    values = [v.text for v in var.findall('value')]
    for n in range(3):
        assert 'Container(50).ListItemAbsolute({}).Label'.format(n) in values[0]
        assert 'Container(5500).ListItemAbsolute({}).Label'.format(n) in values[1]
    assert 'ListItemAbsolute(3)' not in ''.join(values)


def test_the_right_column_waits_for_pages_without_the_large_poster():
    right = next(c for c in INFO.iter('control') if c.get('type') == 'grouplist' and c.findtext('left') == '1400')
    assert right.findtext('visible') == '!$EXP[InfoPosterBig]'


def test_a_footer_hint_names_the_credits_below():
    hint = next(i for i in INFO.iter('include') if i.get('content') == 'LevelHint' and params(i).get('id') == '9056')
    assert '$EXP[InfoPosterBig]' in params(hint)['visible'] and 'ControlGroup(9000).HasFocus' in params(hint)['visible']


def constant(name):
    return int(next(c.text for c in INCLUDES.iter('constant') if c.get('name') == name))


def test_a_larger_logo_and_four_lines_of_plot_beside_the_large_poster():
    """Owner 2026-12-10: the logo got lost next to the poster, now 720 by 180 instead of 760 by
    100; the plot four lines instead of three. Both the same in both states, so nothing resizes
    or reflows while the poster zooms. The other pages keep theirs (9050, three lines)."""
    hero = next(i for i in INFO.iter('include') if i.get('content') == 'HeroBody' and params(i).get('titleid') == '9030')
    assert params(hero)['plotvisible'] == '!$EXP[InfoPosterBig]'
    assert params(hero)['logovisible'] == '!$EXP[InfoPosterBig]'
    assert params(hero)['drop'] == 'InfoPosterHeadDrop'
    logo = next(c for c in INFO.iter('control') if c.get('id') == '9055')
    assert (logo.findtext('width'), constant(logo.findtext('height'))) == ('720', 180)
    assert logo.find('aspectratio').attrib == {'aligny': 'bottom', 'align': 'left'}
    assert not logo.findall('animation')
    logo_bottom = constant(logo.findtext('top')) + 180
    # the head's own logo ends at 261 (161 + 100), tags, ratings and plot go down by the difference
    drop = anims(include('InfoPosterHeadDrop'))
    assert drop == [('slide', '0,{}'.format(logo_bottom - 261), '$EXP[InfoPosterBig]')]
    box = next(c for c in INFO.iter('control') if c.get('id') == '9054')
    assert box.findtext('visible') == '$EXP[InfoPosterBig]'
    top, height, line = int(box.findtext('top')), constant(box.findtext('height')), 116 / 3
    assert top == 367 + logo_bottom - 261
    assert int(height / line) == 4
    # the buttons (497, 74 high) under the plot; on the credits the plot ends above them (629)
    assert top + height + 13 <= 497 + 108
    assert top + height < 629


def test_info_pages_fade_in_and_out():
    """Overview to detail and back: a crossfade, as a dialog lies over its window."""
    for name in ('DialogVideoInfo.xml', 'DialogMusicInfo.xml'):
        window = parse(SKIN / name)
        assert 'InfoWindowFade' in [i.text for i in window.findall('include')], name
    fade = [(a.get('effect'), a.get('start'), a.get('end'), a.text) for a in include('InfoWindowFade').findall('animation')]
    assert fade == [('fade', '0', '100', 'WindowOpen'), ('fade', '100', '0', 'WindowClose')]
    times = {c.get('name'): int(c.text) for c in INCLUDES.iter('constant')}
    assert times['InfoOpenTime'] <= 200 and times['InfoCloseTime'] <= 150


def test_the_page_only_fades_its_poster_does_not_grow():
    """Owner 2026-12-10: the crossfade alone feels better than the poster growing out of the
    spotlight's; only the credits zoom it (InfoPosterDown)."""
    poster = next(g for g in INFO.iter('control') if g.get('type') == 'group' and g.findtext('visible') == '$EXP[InfoPosterBig]')
    assert [a.get('type') or a.text for a in poster.iter('animation')] == ['Conditional']
