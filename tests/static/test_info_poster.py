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
    assert expression('InfoPosterDown') == '$EXP[InfoPosterBig] + ControlGroup(5400).HasFocus'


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


def test_from_a_spotlight_the_poster_grows_out_of_its_own():
    """The spotlight's poster (290 by 435 at 64,126) is the large one at half: it grows from
    there, and shrinks back onto it unless it is small already (on the credits)."""
    poster = next(g for g in INFO.iter('control') if g.get('type') == 'group' and g.findtext('visible') == '$EXP[InfoPosterBig]')
    assert 'InfoPosterGrow' in [i.text for i in poster.findall('include')]
    grow = {a.get('type'): (a.get('condition'), [(e.get('type'), e.get('start'), e.get('end'), e.get('center'))
                                                for e in a.findall('effect')])
            for a in include('InfoPosterGrow').findall('animation')}
    assert grow['WindowOpen'] == ('$EXP[InfoFromSpotlight]', [('zoom', '50', '100', '64,126')])
    assert grow['WindowClose'] == ('$EXP[InfoFromSpotlight] + !$EXP[InfoPosterDown]', [('zoom', '100', '50', '64,126')])
    assert expression('InfoFromSpotlight') == '$EXP[InfoFades] + !String.IsEmpty(Window(Home).Property(nc.info.grow))'


def test_home_says_while_its_spotlight_shows_the_focused_titles_poster():
    """nc.info.grow stands while the focus is on a spotlight's buttons or on a row card of a page
    whose spotlight follows the cards, for a movie or a show: OK, Info and the context menu on any
    of them open a page that grows out of that poster. A still spotlight's rows show the hero's
    title, not the card's: they only fade. The timer writes SpotlightRotates* out (Kodi resolves
    no $EXP in Timers.xml), so they must say the same."""
    home = parse(SKIN / 'Includes_Home.xml')
    exp = {e.get('name'): e.text for e in home.iter('expression')}
    timer = next(t for t in parse(SKIN / 'Timers.xml').iter('timer') if t.findtext('name') == 'nc_info_grow')
    cond = ('[ControlGroup(9050).HasFocus() | ControlGroup(9550).HasFocus() | [ControlGroup(9210).HasFocus() + {}] | '
            '[ControlGroup(9410).HasFocus() + {}] | [ControlGroup(9510).HasFocus() + {}]] + '
            '[String.IsEqual(ListItem.DBType,movie) | String.IsEqual(ListItem.DBType,tvshow)]').format(
        exp['SpotlightRotatesHome'], exp['SpotlightRotatesMovies'], exp['SpotlightRotatesShows'])
    assert timer.findtext('start') == 'Window.IsActive(home) + !System.HasActiveModalDialog + ' + cond
    # kept while a dialog (the context menu, the info page itself) is up: the close reads it
    assert timer.findtext('stop') == ('!Window.IsActive(home) | [!System.HasActiveModalDialog + '
                                      '!Window.IsVisible(movieinformation) + ![{}]]'.format(cond))
    assert [o.text for o in timer.findall('onstart')] == ['SetProperty(nc.info.grow,64-126,home)']
    assert [o.text for o in timer.findall('onstop')] == ['ClearProperty(nc.info.grow,home)']
    # the rows the spotlight follows are those of these groups
    assert '[ControlGroup(9210).HasFocus() + $EXP[SpotlightRotatesHome]]' in exp['SpotlightFollows']
