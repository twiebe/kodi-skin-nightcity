"""The large poster of a movie's or show's info page (owner 2026-12-09, sketch 01 with 01c; 2026-12-10
smaller, 520 by 780): the poster left of the text, the details stacked in a right column,
Starring under them; Down onto the credits zooms it back to the head of
the other pages."""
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


def test_one_poster_zooms_to_the_head_size_on_the_credits():
    groups = [g for g in INFO.iter('control') if g.get('type') == 'group' and g.findtext('visible') == '$EXP[InfoPosterBig]']
    assert len(groups) == 1
    poster = groups[0]
    assert (poster.findtext('left'), poster.findtext('top')) == ('64', '126')
    card = params(next(i for i in poster.findall('include') if i.get('content') == 'CutCard'))
    assert (card['width'], card['height'], card['mask']) == ('520', '780', 'ui/mask_520x780.png')
    assert (ROOT / 'media' / 'ui' / 'mask_520x780.png').exists()
    zoom = poster.find('animation')
    assert (zoom.get('effect'), zoom.get('end'), zoom.get('center'), zoom.get('condition')) == \
        ('zoom', '55.7692', '64,126', '$EXP[InfoPosterDown]')
    # 460 * 55.7692 % = 290 wide, 690 * 55.7692 % = 435 high: the head's poster
    assert round(520 * 0.557692) == 290 and round(780 * 0.557692) == 435


def test_the_heads_own_poster_steps_aside():
    hero = next(i for i in INFO.iter('include') if i.get('content') == 'HeroBody' and params(i).get('titleid') == '9030')
    assert params(hero)['poster'].endswith('!$EXP[InfoPosterBig]')


def test_text_buttons_and_menu_move_right_by_the_extra_width():
    slide = anims(include('InfoPosterSlide'))
    assert slide == [('slide', '230,0', '$EXP[InfoPosterBig] + !$EXP[InfoPosterDown]')]
    # 64 + 460 + 40: the text starts as far from the large poster as from the small one
    assert 394 + 230 == 64 + 520 + 40
    # the buttons and the title menu on them follow the plot: its last line + 25 is the pills' top,
    # as on the spotlight (box ends 483, pills 508); the x slide on its own, then one y slide per
    # line count, 1 to 9 (InfoPlotLinesN)
    # Owner 2026-12-11: they never travel, every slide is instant (time 0) and the buttons hold
    # their place on the credits too (InfoPosterBig only), where they are faded out
    line = 116 / 3
    ys = [round(n * line + 436 + 25 - 508) for n in range(1, 10)]
    big = '$EXP[InfoPosterBig]'
    want = [('slide', '230,0', big)] + [('slide', '0,{}'.format(y), big + ' + $EXP[InfoPlotLines{}]'.format(n)) for n, y in enumerate(ys, 1)]
    assert anims(include('InfoPosterSlideDown')) == want
    top = '$EXP[InfoPosterBig] + !$EXP[InfoPosterDown]'
    drop = [('slide', '0,{}'.format(y), top + ' + $EXP[InfoPlotLines{}]'.format(n)) for n, y in enumerate(ys, 1)]
    assert anims(include('InfoPosterDrop')) == drop + [('slide', '0,20', '$EXP[InfoPosterDown]')]
    for name in ('InfoPosterSlideDown', 'InfoPosterDrop'):
        assert {a.get('time') for a in include(name).findall('animation')} == {'0'}, name
    # a plot of nine lines: the pills (508 + dy, 53 high) end above the poster's bottom, 906
    assert 508 + ys[8] + 53 <= 126 + 780
    # the lines are counted by probe boxes of 1 to 8 lines (9071 to 9078, shown whenever the poster is, so the count holds on the credits): lines == n
    assert expression('InfoPlotLines1') == '!Container(9071).HasNext'
    for n in range(2, 9):
        assert expression('InfoPlotLines{}'.format(n)) == 'Container({}).HasNext + !Container({}).HasNext'.format(9070 + n - 1, 9070 + n)
    assert expression('InfoPlotLines9') == 'Container(9078).HasNext'
    for k in range(1, 9):
        probe = next(c for c in INFO.iter('control') if c.get('id') == str(9070 + k))
        assert probe.findtext('visible') == '$EXP[InfoPosterBig]'
        height = int(probe.findtext('height'))
        assert k * line < height < (k + 1) * line, k
        assert probe.findtext('width') == '736' and probe.findtext('label') == next(
            c for c in INFO.iter('control') if c.get('id') == '9047').findtext('label')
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


def test_the_details_stand_stacked_in_the_right_column_with_the_cast_under_them():
    """Owner 2026-12-11: the details beside the poster as stacked pairs, the label on a line of
    its own, bottom-aligned close above the value (pair 62, 22 between pairs), in a column 400 wide (1456 to 1856), 72 px from the plot,
    with Starring under them: the first three of the cast one name a line. They fade out on the
    credits, where the cast row comes up under them. A page without a poster keeps the rows."""
    stack = next(c for c in INFO.iter('control') if c.get('type') == 'grouplist' and c.findtext('left') == '1456')
    assert stack.findtext('visible') == '$EXP[InfoPosterBig]'
    assert (stack.findtext('top'), stack.findtext('width'), stack.findtext('itemgap')) == ('116', '400', '22')
    assert 1456 + 400 == 1856 and 394 + 230 + 760 + 72 == 1456
    fade = [(a.get('effect'), a.get('start'), a.get('end'), a.get('condition')) for a in stack.findall('animation')]
    assert fade == [('fade', '100', '0', '$EXP[InfoPosterDown]')]
    keys = [params(i).get('key') for i in stack.iter('include') if i.get('content') in ('InfoStack', 'InfoStackIcon')]
    for key in ('31126', '31127', '31128', '31129', '31136', '31471', '31472'):
        assert '$LOCALIZE[{}]'.format(key) in keys, key
    for i in stack.iter('include'):
        assert {k: v for k, v in params(i).items() if k in ('width', 'labh', 'valh', 'h')} == {'width': '400', 'labh': '30', 'valh': '32', 'h': '62'}
    star = next(g for g in stack.findall('control') if g.findtext('visible') == '$EXP[InfoStarringShown]')
    names = [c.findtext('label') for c in star.findall('control') if c.findtext('label', '').startswith('$VAR[InfoStarring')]
    assert names == ['$VAR[InfoStarring0]', '$VAR[InfoStarring1]', '$VAR[InfoStarring2]']
    assert [c.findtext('top') for c in star.findall('control')[1:]] == ['30', '66', '102']
    assert any(c.get('id') == '9048' for c in star.iter('control'))
    # seven pairs and Starring (28 + 3 * 36) with the gaps stay above the poster's bottom (906)
    assert 116 + 7 * (62 + 22) + 30 + 3 * 36 <= 126 + 780 and int(stack.findtext('height')) == 790
    # a page without a poster keeps the one-row details, left 1400, 456 wide
    rows = next(c for c in INFO.iter('control') if c.get('type') == 'grouplist' and c.findtext('left') == '1400')
    assert rows.findtext('visible') == '!$EXP[InfoPosterBig]'
    assert (rows.findtext('top'), rows.findtext('width')) == ('116', '456')
    assert 116 + int(rows.findtext('height')) < 629
    assert 'InfoPosterDetails' not in (SKIN / 'DialogVideoInfo.xml').read_text(encoding='utf-8')


def test_the_starring_lines_take_the_first_three():
    variables = {v.get('name'): [x.text for x in v.findall('value')] for v in parse(SKIN / 'Variables.xml').iter('variable')}
    for n in range(3):
        values = variables['InfoStarring{}'.format(n)]
        assert 'Container(50).ListItemAbsolute({}).Label'.format(n) in values[0]
        assert 'Container(5500).ListItemAbsolute({}).Label'.format(n) in values[1]
    assert 'InfoStarring3' not in variables


def test_a_footer_hint_names_the_credits_below():
    hint = next(i for i in INFO.iter('include') if i.get('content') == 'LevelHint' and params(i).get('id') == '9056')
    assert '$EXP[InfoPosterBig]' in params(hint)['visible'] and 'ControlGroup(9000).HasFocus' in params(hint)['visible']


def constant(name):
    return int(next(c.text for c in INCLUDES.iter('constant') if c.get('name') == name))


def test_a_larger_logo_and_a_tall_plot_beside_the_large_poster():
    """Owner 2026-12-10: the logo got lost next to the poster, now 760 by 180 instead of 760 by
    100. The plot (760 wide, so it stays out from under the details column at 1400) has nine
    lines from the meta line down to the buttons (9047), four on the credits (9054), where the
    list comes up under them. The other pages keep theirs (9050, three lines)."""
    hero = next(i for i in INFO.iter('include') if i.get('content') == 'HeroBody' and params(i).get('titleid') == '9030')
    assert params(hero)['plotvisible'] == '!$EXP[InfoPosterBig]'
    assert params(hero)['logovisible'] == '!$EXP[InfoPosterBig]'
    assert params(hero)['drop'] == 'InfoPosterHeadDrop'
    # title and ratings beside the poster end before the details column too: 624 + 760 + 16 <= 1400
    assert params(hero)['titlewidth'] == params(hero)['ratingswidth'] == '760'
    logo = next(c for c in INFO.iter('control') if c.get('id') == '9055')
    assert (logo.findtext('width'), constant(logo.findtext('height'))) == ('760', 180)
    assert 394 + 230 + 760 + 16 <= 1400
    assert logo.find('aspectratio').attrib == {'aligny': 'bottom', 'align': 'left'}
    assert not logo.findall('animation')
    logo_bottom = constant(logo.findtext('top')) + 180
    # the head's own logo ends at 261 (161 + 100), tags, ratings and plot go down by the difference
    drop = anims(include('InfoPosterHeadDrop'))
    assert drop == [('slide', '0,{}'.format(logo_bottom - 261), '$EXP[InfoPosterBig]')]
    line = 116 / 3
    for cid, lines, state in (('9054', 4, '$EXP[InfoPosterBig] + $EXP[InfoPosterDown]'),
                              ('9047', 9, '$EXP[InfoPosterBig] + !$EXP[InfoPosterDown]')):
        box = next(c for c in INFO.iter('control') if c.get('id') == cid)
        assert box.findtext('visible') == state
        top, height = int(box.findtext('top')), constant(box.findtext('height'))
        assert top == 367 + logo_bottom - 261
        # 24 px short of the logo's width: the "…" hint stands in that gutter, off the last word
        assert box.findtext('width') == '736'
        assert int(height / line) == lines, cid
        if cid == '9054':
            # on the credits the plot ends above the list (629)
            assert top + height < 629
        else:
            # beside the poster the buttons stand under it, their bottom on the poster's (906)
            assert top + height + line <= 508 + 345  # an empty line above the pill top
    # the buttons: the poster's bottom edge
    assert 561 + 345 == 126 + 780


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
