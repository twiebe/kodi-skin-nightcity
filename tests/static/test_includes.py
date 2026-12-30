import pytest
import re

from conftest import ROOT, layout_files, parse
from navigation import lit, with_look

VAR = re.compile(r'\$VAR\[([^\],]+)')
ART = re.compile(r'Art\(')


def defined_includes():
    return {el.get('name') for p in layout_files() for el in parse(p).iter('include') if el.get('name')}


def used_includes():
    for p in layout_files():
        for el in parse(p).iter('include'):
            if el.get('name') or el.get('file'):
                continue
            name = el.get('content') or (el.text or '').strip()
            if name:
                yield p.name, name


def test_include_references_resolve():
    defined = defined_includes()
    # content="$PARAM[...]" names an include passed in as a parameter
    assert not [u for u in used_includes() if u[1] not in defined and not u[1].startswith('$PARAM[')]


def test_variable_references_resolve():
    defined = {el.get('name') for f in layout_files() for el in parse(f).iter('variable')}
    used = {(p.name, m) for p in layout_files() for m in VAR.findall(p.read_text())}
    assert not [u for u in used if u[1] not in defined]


def test_artwork_not_tinted():
    bad = []
    for p in layout_files():
        for el in parse(p).iter('control'):
            if el.get('type') != 'image':
                continue
            texture = el.findtext('texture') or ''
            if (el.findtext('description') or '') == 'fanart backdrop':
                continue  # the dimmed background fanart is tinted on purpose (FanartBackdrop)
            tex = el.find('texture')
            tint = tex.get('colordiffuse') if tex is not None else None
            if tint == '$VAR[ArtTint]':
                continue  # Tint artwork of the phosphor schemes, white otherwise (Variables.xml ArtTint)
            if ART.search(texture) and (el.find('colordiffuse') is not None or tint is not None):
                bad.append((p.name, texture))
    assert not bad


CONDITION_TAGS = ('visible', 'selected', 'enable', 'usealttexture', 'autoscroll', 'start', 'stop', 'reset')


def test_no_var_in_conditions():
    """Kodi cannot parse $VAR[...] inside boolean expressions ("Misplaced [")."""
    bad = []
    for p in layout_files():
        for el in parse(p).iter():
            texts = [el.get('condition') or '']
            if el.tag in CONDITION_TAGS:
                texts.append(el.text or '')
            bad += [(p.name, el.tag, t) for t in texts if '$VAR[' in t]
    assert not bad


PULSING_TYPES = ('button', 'togglebutton', 'radiobutton', 'edit', 'spincontrolex', 'sliderex', 'colorbutton')


def test_focused_controls_do_not_pulse():
    """Kodi pulses the focus texture of every focused button by default, which marks it dirty on
    every frame and keeps the whole screen redrawing (Home idled at ~750% CPU in kodi-dev)."""
    defaults = {el.get('type'): el.findtext('pulseonselect')
                for p in layout_files() for el in parse(p).iter('default')}
    assert {t: defaults.get(t) for t in PULSING_TYPES} == {t: 'false' for t in PULSING_TYPES}


def test_widget_focus_frame_not_clipped():
    """A list clips its items to its own rectangle; the focus glow reaches 24px past the card."""
    home = parse(ROOT / '1080i' / 'Includes_Home.xml')
    row = next(el for el in home.iter('include') if el.get('name') == 'RowBox')
    layout = row.find('.//focusedlayout')
    card = layout.find('control')
    assert card.get('type') == 'group'
    constants = look_constants()
    left, top, height = (int(constants[v]) for v in (card.findtext('left'), card.findtext('top'), layout.get('height')))
    assert left >= 24 and top >= 24
    assert height >= top + 276 + 24 + 14


NETRUNNER = ('Background', 'FanartBackdrop', 'PathLine', 'Kicker', 'GlitchTitle', 'Tag', 'PillButton', 'ProgressLine',
             'RowHeader', 'CutCard', 'TabButton')
REMOVED = ('Box', 'BoxTitle', 'BoxCounter', 'Chip', 'GradientBar', 'RatingMeter')
# files rebuilt in the netrunner look: all of 1080i
MIGRATED = {p.name for p in (ROOT / '1080i').glob('*.xml')}


def include(name):
    """The definition of an include, with what it takes from Includes_Look.xml in place."""
    for p in layout_files():
        for el in parse(p).iter('include'):
            if el.get('name') == name:
                return with_look(el)
    return None




def test_textures_exist():
    from PIL import Image
    ui = ROOT / 'media' / 'ui'
    for name in ('cut.png', 'cut_fill.png', 'cut_btn.png', 'cut_btn_fill.png', 'cut_glow.png', 'petrol_glow.png',
                 'fade_b.png', 'fade_t.png', 'tick.png', 'seek_head.png', 'seek_track.png',
                 'clear.png'):
        assert (ui / name).is_file(), name
    assert Image.open(ui / 'cut.png').size == (64, 64)
    assert Image.open(ui / 'petrol_glow.png').size == (1920, 1080)
    bottom = Image.open(ui / 'fade_b.png')
    assert bottom.size == (4, 256)
    assert bottom.getpixel((0, 0))[3] == 0 and bottom.getpixel((0, 255))[3] == 255  # opaque at the bottom








def test_osd_buttons_are_pills():
    osd = parse(ROOT / '1080i' / 'VideoOSD.xml')
    buttons = [i.get('content') for i in osd.iter('include') if i.get('content') in ('Button', 'PillButton')]
    assert buttons and set(buttons) == {'PillButton'}


def params(inc):
    return {p.get('name'): p.get('default') for p in inc.findall('param')}


def test_netrunner_includes_exist():
    assert [n for n in NETRUNNER if include(n) is None] == []


def test_migrated_files_have_no_framed_labels():
    for name in MIGRATED:
        path = ROOT / '1080i' / name
        used = {i.get('content') or (i.text or '').strip() for i in parse(path).iter('include') if not i.get('name')}
        assert not used & set(REMOVED), (name, used & set(REMOVED))
        assert '┤' not in path.read_text() and '├' not in path.read_text(), name


def test_pill_button_fill_only_on_focus():
    """The focused button is the glowing fill, the others stand on a dark plate (`plate`, alpha 0
    for a button that hides); a primary one only has its text in accent. Both padded for the glow
    of the fill (test_glow.py)."""
    button = include('PillButton').find('.//control')
    focus, nofocus = button.find('texturefocus'), button.find('texturenofocus')
    # the fill in the control's colour, which dims under a dialog (test_one_cursor.py)
    assert focus.text == 'ui/look/defaults/button_in.apng' and not focus.get('colordiffuse')
    assert button.findtext('colordiffuse') == '$VAR[RaisedColor]'
    assert nofocus.text == 'ui/look/defaults/button_out.apng' and nofocus.get('colordiffuse') == '$PARAM[plate]'
    assert params(include('PillButton'))['plate'] == 'art_plain'
    assert button.findtext('textcolor') == '$PARAM[textcolor]'
    assert button.findtext('focusedcolor') == '$PARAM[focustext]'
    assert params(include('PillButton'))['focustext'] == '$VAR[FocusTextColor]'
    assert button.get('type') == '$PARAM[type]' and params(include('PillButton'))['type'] == 'button'
    assert params(include('PillButton'))['color'] == 'border_dim'
    for path in layout_files():
        text = path.read_text()
        assert 'name="nofocus"' not in text, path.name  # the old always-filled primary button


def test_glitch_title_layers_match():
    labels = [c for c in include('GlitchTitle').iter('control') if c.get('type') == 'label']
    assert len(labels) == 3
    keys = ('width', 'height', 'font', 'scroll', 'wrapmultiline', 'label', 'align')
    assert len({tuple(l.findtext(k) for k in keys) for l in labels}) == 1
    colors = [l.findtext('textcolor') for l in labels]
    assert colors[:2] == ['glitch_a', 'glitch_b'] and colors[2] == 'text'
    lefts = [l.findtext('left') for l in labels]
    assert lefts == ['-2', '2', '0']


def test_background_without_fanart():
    """Without fanart the page is the dark background with the petrol glow, never a hole."""
    images = [c for c in include('Background').iter('control') if c.get('type') == 'image']
    textures = [(i.findtext('texture'), i.find('texture').get('colordiffuse'), i.find('visible')) for i in images]
    assert ('ui/white.png', 'bg', None) in textures
    assert ('ui/petrol_glow.png', 'petrol', None) in textures
    fanart = include('FanartBackdrop').find('.//control')
    # shown: a still spotlight draws one per row, only its own shows
    assert fanart.findtext('visible') == '!String.IsEmpty($PARAM[art]) + [$PARAM[shown]]'
    assert fanart.find('texture').get('fallback', '') == ''
    assert fanart.find('texture').get('colordiffuse') == 'fanart'
    assert fanart.findtext('description') == 'fanart backdrop'


def test_info_page_fanart_backdrop():
    """The info page puts the item's fanart behind the page through FanartBackdrop, which hides
    the image while the art is empty (Control.IsVisible cannot see into dialogs over JSON-RPC)."""
    info = parse(ROOT / '1080i' / 'DialogVideoInfo.xml')
    arts = [p.get('value') for i in info.iter('include') if i.get('content') == 'FanartBackdrop'
            for p in i.findall('param') if p.get('name') == 'art']
    assert arts and all('Art(fanart)' in a for a in arts)


def test_seekbar_layers():
    """Thin line with buffer, position and chapter marks."""
    bar = include('PlayerBar')
    controls = [c for c in bar.iter('control') if c.get('type') in ('progress', 'ranges')]
    by_info = {c.findtext('info'): c for c in controls}
    assert by_info['Player.ProgressCache'].get('type') == 'progress'
    assert by_info['Player.SeekBar'].get('type') in ('progress', 'ranges')
    assert by_info['Player.Chapters'].get('type') == 'ranges'
    for info in ('Player.ProgressCache', 'Player.SeekBar'):  # the head is a taller layer of its own
        assert min(int(c.findtext('height')) for c in controls if c.findtext('info') == info) <= 6, info


def pill_buttons(path):
    for inc in parse(path).iter('include'):
        if inc.get('content') == 'PillButton':
            args = {p.get('name'): p.get('value') for p in inc.findall('param')}
            args['onclicks'] = [args.get('onclick', '')] + [o.text for o in inc.findall('onclick')]
            yield args


def test_osd_buttons():
    buttons = list(pill_buttons(ROOT / '1080i' / 'VideoOSD.xml'))
    clicks = {c: b for b in buttons for c in b['onclicks'] if c}
    for action in ('PlayerControl(Previous)', 'PlayerControl(Play)', 'PlayerControl(Next)',
                   'PlayerControl(Stop)'):
        assert action in clicks, action
    assert not any(b['label'] == '…' for b in buttons)  # no second level: the toggle is gone


def test_settings_dialog_has_no_category_template():
    """With a category button template (id 10) Kodi builds category tabs and gives up when the
    window has no category list (id 3): the OSD audio/subtitle/video settings came up empty."""
    templates = include('SettingsTemplates')
    assert not [c for c in templates.iter('control') if c.get('id') == '10']
    for path in layout_files():
        text = path.read_text()
        if 'SettingsCategoryTemplate' in text and path.name != 'Includes_Dialogs.xml':
            assert 'id="3"' in text, path.name


def test_seek_bubble_only_while_seeking():
    bubbles = include('SeekBubbles').find('control')
    assert bubbles.findtext('visible') == '$EXP[SeekBubbleShown]'


OLD_TEXTURES = ('box.png', 'box_fill.png', 'box_small.png', 'box_small_fill.png', 'frame', 'segment', 'glow.png')


def test_compat_includes_gone():
    assert not (ROOT / '1080i' / 'Includes_Compat.xml').exists()
    assert [n for n in REMOVED if include(n) is not None] == []


def test_old_textures_gone():
    ui = ROOT / 'media' / 'ui'
    assert not [f.name for f in ui.iterdir() if f.name.startswith(OLD_TEXTURES)]
    for path in layout_files():
        text = path.read_text()
        assert not re.findall(r'ui/(?:box|frame|segment)\w*\.png|ui/glow\.png', text), path.name


def layout(list_include, tag):
    return list_include.find('.//' + tag)


def check_current_mark(lst, selected):
    """The current value of a list: the text in state_text at the same place and with the same words
    as the other rows (nothing in front that moves it), and a slim pink bar at the row's left
    edge, before the text, shown only for that row, also over the cursor's fill."""
    for tag in ('itemlayout', 'focusedlayout'):
        controls = lit(layout(lst, tag)).findall('control')
        # a list whose focused row glows draws its rows in a group GLOW px in (test_glow.py)
        if len(controls) == 1 and controls[0].get('type') == 'group':
            controls = controls[0].findall('control')
        labels = [c for c in controls if c.get('type') == 'label' and c.findtext('align') != 'right']
        marked = [c for c in labels if (c.findtext('visible') or '').startswith(selected)]
        others = [c for c in labels if c not in marked]
        assert marked and others, tag
        assert {c.findtext('label') for c in labels} == {others[0].findtext('label')}, tag
        assert {c.findtext('left') for c in labels} == {others[0].findtext('left')}, tag
        assert '[COLOR' not in others[0].findtext('label'), tag
        if tag == 'itemlayout':
            assert all(c.findtext('textcolor') == 'state_text' for c in marked), tag
        bars = [c for c in controls if c.get('type') == 'image' and c.find('texture').get('colordiffuse') == 'state']
        assert len(bars) == 1, tag
        bar = bars[0]
        assert bar.findtext('visible') == selected, (tag, bar.findtext('visible'))
        assert bar.findtext('width') == '3', tag
        assert int(bar.findtext('left')) + 3 < int(others[0].findtext('left')), tag
        # drawn after the cursor's fill, so it stays on it
        fills = [c for c in controls if c.get('type') == 'image' and c is not bar]
        assert all(controls.index(f) < controls.index(bar) for f in fills), tag


def test_select_marks_current_value():
    """The current value of a list (DialogSelect, settings dropdowns): accent text and a pink
    bar, whether or not the cursor is on it."""
    check_current_mark(include('DialogList'), 'ListItem.IsSelected')


def test_list_labels_keep_colour_when_selected():
    """Kodi draws a label of a selected item (ListItem.IsSelected) in its selectedcolor, which
    defaults to nothing visible: without it the current value of a dropdown is a blank row."""
    for path in layout_files():
        for lay in [e for e in parse(path).iter() if e.tag in ('itemlayout', 'focusedlayout')]:
            for c in lay.iter('control'):
                if c.get('type') == 'label' and c.find('textcolor') is not None:
                    assert c.findtext('selectedcolor') == c.findtext('textcolor'), (path.name, c.findtext('label'))


def test_dialog_frame_is_opaque():
    """The settings behind a dialog must not show through its panel."""
    first = include('DialogFrame').find('control')
    assert first.find('texture').get('colordiffuse') == 'bg'


def test_toggle_settings_use_check():
    """Kodi's toggle settings (template 8) and the skin's own share one look."""
    template = next(c for c in include('SettingsTemplates').iter('control') if c.get('id') == '8')
    assert template.find('include').get('content') == 'SettingsToggleLook'
    radio = include('SettingsToggleLook').find('definition')
    # the box with clear room on its right: the padded row's edge is 10 px further out
    # (test_glow.py)
    assert radio.findtext('textureradioonnofocus') == 'ui/check_on_pad.png'
    assert radio.findtext('textureradiooffnofocus') == 'ui/check_off_pad.png'
    assert (ROOT / 'media' / 'ui' / 'check_on_pad.png').is_file()


def test_dialog_heading_above_content():
    heading = include('DialogHeading')
    assert [c for c in heading.iter('control') if c.get('id') == '$PARAM[id]'][0].get('type') == 'label'
    assert int(heading.find('.//control').findtext('top') or 0) >= 0  # inside the frame, not on its line


def test_track_panel_marks_the_playing_track():
    """The playing track of an OSD panel (subtitles, audio): accent text and a dark blue bar."""
    check_current_mark(include('TrackPanel'), 'String.IsEqual(ListItem.Property(current),1)')


@pytest.mark.parametrize('name', ['TabButton', 'CreditsTab'])
def test_tab_focus_differs_from_active(name):
    """A tab entry that is focused looks different from the active (shown) one: the focus draws
    the cyan line, the active one without focus the same line in dark blue (state), in the same place (one
    texture), so the label does not move; the label stays as it is."""
    tab = include(name).find('.//control')
    # the line with the focus in the control's colour, which dims under a dialog (test_one_cursor.py)
    for tag, colour in (('texturefocus', '$VAR[AccentFillColor]'), ('alttexturefocus', '$VAR[AccentFillColor]'), ('alttexturenofocus', 'state')):
        drawn = tab.find(tag).get('colordiffuse') or tab.findtext('colordiffuse')
        assert (tab.findtext(tag), drawn) == ('ui/tab_line.png', colour), tag
        # the ends of the texture are clear and keep their size: the line leaves out the
        # padding (textoffsetx) up to TAB_LINE_OVERHANG, it fits the text
        assert tab.find(tag).get('border') == '{0},0,{0},0'.format(TAB_LINE_INSET), tag
    assert int(tab.findtext('textoffsetx')) - TAB_LINE_INSET == TAB_LINE_OVERHANG
    assert not tab.find('texturenofocus').text
    assert tab.findtext('altlabel') == tab.findtext('label')


# a tab's underline overhangs the text by a few px on each side (plus the letters' own side
# bearings), not the whole padding of the button
TAB_LINE_INSET = 8
TAB_LINE_OVERHANG = 2


def test_tab_line_texture_has_clear_ends():
    from PIL import Image
    alpha = Image.open(ROOT / 'media' / 'ui' / 'tab_line.png').split()[-1]
    width, height = alpha.size
    assert height == 44 and width > 2 * TAB_LINE_INSET
    for x in range(width):
        column = [alpha.getpixel((x, y)) for y in range(height)]
        inside = TAB_LINE_INSET <= x < width - TAB_LINE_INSET
        assert column == ([0] * 40 + [255] * 2 + [0] * 2 if inside else [0] * 44), x


def test_season_tab_active_line():
    """The shown season: a dark blue line under it without focus, the focus line with it. A list
    layout has no auto width, so the line is the season's own label again in font_caps_line,
    whose letters are bars as wide as the letters of font_caps: as long as the text."""
    seasons = next(c for c in parse(ROOT / '1080i' / 'DialogVideoInfo.xml').iter('control') if c.get('id') == '5200')
    controls = with_look(seasons).find('focusedlayout').findall('control')
    assert not [c for c in controls if c.get('type') == 'image']
    lines = [c for c in controls if c.get('type') == 'label' and c.findtext('font') == 'font_caps_line']
    assert sorted((c.findtext('textcolor'), c.findtext('visible')) for c in lines) == [
        ('focus', 'Control.HasFocus(5200)'), ('state', '!Control.HasFocus(5200)')]
    text = [c for c in include('SeasonTab').iter('control') if c.get('type') == 'label']
    assert len(text) == 1
    text = text[0]
    for line in lines:
        assert line.findtext('font') == 'font_caps_line', line.findtext('font')
        assert line.findtext('label') == text.findtext('label')
        assert line.findtext('selectedcolor') == line.findtext('textcolor')
        for tag in ('left', 'width', 'height', 'align', 'aligny'):
            assert line.findtext(tag) == text.findtext(tag), tag


def test_no_triangle_marker():
    """No ◢ in any label: header lines separate their parts with the dark blue middle dot."""
    for path in layout_files():
        for el in parse(path).iter():
            if isinstance(el.tag, str):
                assert '◢' not in (el.text or ''), (path.name, el.tag, el.text)


@pytest.mark.parametrize('name', ['PlayerPath', 'InfoPath'])
def test_header_parts_split_by_a_dark_blue_dot(name):
    """"MOVIES · METROPOLIS": the parts of a header line split by a dark blue middle dot, spaced like
    the " · " of the episode view."""
    var = next(v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable') if v.get('name') == name)
    for value in var.findall('value'):
        assert ' [COLOR state_text]·[/COLOR] ' in value.text, value.text


def test_hero_titles_fit_long_names():
    """A hero title takes about 30 characters (Everything Everywhere All at Once): width per
    pixel of font size of at least 16."""
    sizes = {f.findtext('name'): int(f.findtext('size')) for f in parse(ROOT / '1080i' / 'Font.xml').find("fontset[@id='Default']").iter('font')}
    hero = include('HeroBody')
    defaults = {p.get('name'): p.get('default') for p in hero.findall('param')}
    for path in layout_files():
        for call in parse(path).iter('include'):
            if call.get('content') != 'HeroBody':
                continue
            args = dict(defaults, **{p.get('name'): p.get('value') for p in call.findall('param')})
            assert int(args['titlewidth']) / sizes[args['titlefont']] >= 16, (path.name, args['titlewidth'], args['titlefont'])



def test_spotlight_rests_behind_dialogs():
    """The spotlight does not rotate (and load fanart) while a dialog such as the info page covers
    Home."""
    for path in layout_files():
        for c in parse(path).iter('control'):
            auto = c.find('autoscroll')
            if auto is not None and c.get('type') != 'textbox':
                assert 'Window.IsActive(movieinformation)' in auto.text and 'System.HasActiveModalDialog' in auto.text, path.name


def test_movie_hero_kicker_names_genre():
    call = next(c for c in include('MovieHeroBody').iter('include') if c.get('content') == 'HeroBody')
    kicker = next(p.get('value') for p in call.findall('param') if p.get('name') == 'kicker')
    assert 'ListItem.Genre' in kicker


def test_row_title_leaves_heading_room():
    """The focused title on the right of a row header starts right of the heading."""
    row = include('RowBox')
    title = next(c for c in row.iter('control') if c.get('type') == 'label' and 'ListItem.Label' in (c.findtext('label') or ''))
    assert int(title.findtext('left')) >= 560


def test_no_dead_definitions():
    """Every variable and include is used, every texture in media/ui is referenced."""
    texts = '\n'.join(p.read_text(encoding='utf-8') for p in layout_files())
    for path in layout_files():
        for el in parse(path).iter():
            name = el.get('name')
            if el.tag == 'variable':
                assert re.search(r'\$VAR\[' + name + r'[\],]', texts), name
            elif el.tag == 'include' and name and el.get('content') is None and path.name != 'Includes.xml':
                # also passed by name (or as a param's default) to an include that has
                # content="$PARAM[...]"
                assert texts.count('>' + name + '<') + texts.count('content="' + name + '"') + \
                    texts.count('value="' + name + '"') + texts.count('default="' + name + '"') >= 1, name
    for png in (ROOT / 'media' / 'ui').glob('*.png'):
        assert 'ui/' + png.name in texts or png.name in texts, png.name


def test_manual_spotlight_move_resets_timer():
    """Moving the spotlight by hand starts a short hold timer; while it runs the autoscroll
    condition is false, which resets Kodi's autoscroll delay, so the next automatic change comes
    a full interval later."""
    timers = parse(ROOT / '1080i' / 'Timers.xml')
    timer = next(t for t in timers.iter('timer') if t.findtext('name') == 'nc_spot_hold')
    assert 'Skin.TimerElapsedSecs(nc_spot_hold)' in timer.findtext('stop')
    auto = include('SpotlightAutoscroll').find('.//autoscroll').text
    assert '!Skin.TimerIsRunning(nc_spot_hold)' in auto
    text = (ROOT / '1080i' / 'Includes_Home.xml').read_text(encoding='utf-8')
    for group in [c for c in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('control')
                  if any('Control.Move(900' in (e.text or '') for e in c.findall('onleft') + c.findall('onright'))]:
        actions = [e.text for e in group.findall('onleft') + group.findall('onright')]
        assert actions.count('Skin.TimerStart(nc_spot_hold)') == 2, group.get('id')


def test_conditional_fades_name_start():
    """A conditional fade without start reverses to alpha 0 once its condition turns false again
    (cards of a row vanished after the focus left the row)."""
    for path in layout_files():
        for anim in parse(path).iter('animation'):
            if anim.get('effect') == 'fade' and (anim.text or '').strip() == 'Conditional':
                assert anim.get('start') is not None, (path.name, anim.attrib)


def test_button_rows_fit_buttons():
    """A grouplist clips its children: rows of 54 px buttons must be at least 54 high, or the
    bottom line of each button is cut off."""
    for path in layout_files():
        for row in parse(path).iter('control'):
            if row.get('type') != 'grouplist' or row.findtext('orientation') != 'horizontal':
                continue
            if any(c.get('content') in ('PillButton', 'Button') for c in row.findall('include')):
                assert int(row.findtext('height')) >= 54, (path.name, row.get('id'))


def _menu_tab(tab_id):
    menu = include('MainMenu')
    call = next(c for c in menu.iter('include') if c.get('content') == 'MenuButton'
                and any(p.get('value') == tab_id for p in c.findall('param')))
    return {p.get('name'): p.get('value') for p in call.findall('param')}


def test_search_is_a_page():
    """Search switches the page on focus like the other menu entries."""
    for tab_id, page, target in (('9104', 'search', '9750'),):
        tab = _menu_tab(tab_id)
        assert tab['onfocus'] == 'SetProperty(nc.page,{},home)'.format(page)
        assert page in tab['active'] and tab['onclick'] == 'SetFocus({})'.format(target)
    home = (ROOT / '1080i' / 'Home.xml').read_text(encoding='utf-8')
    for rows in ('9710',):
        assert 'value="{}"'.format(rows) in home
    assert 'NotifyAll(nightcity,home)' in home  # genres and search history


def test_search_page_rows():
    """Library movies, shows and episodes, then TMDb movies and shows, from the script's paths;
    each row has its own loader so it refills when the term changes."""
    rows = include('SearchWidgets')
    calls = [{p.get('name'): p.get('value') for p in c.findall('param')}
             for c in rows.iter('include') if c.get('content') == 'RowBox']
    kinds = ['movies', 'tvshows', 'episodes', 'tmdb_movies', 'tmdb_tvshows']
    paths = ['$VAR[SearchPath_{}]'.format(k) for k in kinds]
    assert [c['content1'] for c in calls] == paths
    loaders = [c for c in include('SearchWidgetLoaders').iter('include') if c.get('content') == 'WidgetLoader']
    assert [{p.get('name'): p.get('value') for p in c.findall('param')}['content1'] for c in loaders] == paths
    variables = {v.get('name'): v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable')}
    for kind in kinds:
        # only on the search page: TMDb runs a plugin for every load
        value = variables['SearchPath_' + kind].find('value')
        assert value.get('condition').startswith('String.IsEqual(Window(Home).Property(nc.page),search)')
        assert value.text == '$INFO[Window(Home).Property(nc.search.{})]'.format(kind)
    assert len({c['loader'] for c in calls}) == 5 and all(c['loader'] != c['id'] for c in calls)
    field = next(c for c in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('control') if c.get('id') == '9750')
    assert 'search' in field.findtext('onclick')


def test_click_routing_shows_need_dbid():
    """Only library shows go to their next episode; a TMDb show has no DBID and opens its info."""
    clicks = include('ClickRouting').findall('onclick')
    show = next(c for c in clicks if 'next_episode' in c.text)
    assert '!String.IsEmpty(ListItem.DBID)' in show.get('condition')
    info = next(c for c in clicks if c.text == 'Action(Info)')
    assert 'String.IsEmpty(ListItem.DBID)' in info.get('condition')


def test_no_space_aligned_columns():
    """Rajdhani is proportional: columns padded with runs of spaces do not line up."""
    for p in layout_files():
        for el in parse(p).iter('label'):
            assert not re.search(r'\S {3,}\[/COLOR\]', el.text or ''), (p.name, el.text)


def test_system_facts_in_columns():
    """The system page holds what the power page showed: memory instead of free disk space
    (System.FreeSpace), and the CPU temperature where Kodi knows it."""
    for hero, keys in (('SystemHero', ['kodi', 'ip', 'memory', 'uptime', 'temp']),):
        calls = [c for c in include(hero).iter('include') if c.get('content') == 'FactLine']
        assert [{p.get('name'): p.get('value') for p in c.findall('param')}['key'] for c in calls] == keys


def test_main_menu_entries_are_buttons():
    """The top menu: the focused entry is a filled accent button with dark text, the shown page
    a plate like a button's; no underline, no ◢. Padded for the glow (test_glow.py)."""
    calls = [c for c in include('MainMenu').iter('include') if c.get('content') in ('TabButton', 'MenuButton')]
    assert calls and all(c.get('content') == 'MenuButton' for c in calls)
    button = include('MenuButton').find('.//control')
    # the fill in the control's colour, which dims under a dialog (test_one_cursor.py)
    assert button.find('texturefocus').text == 'ui/look/defaults/row_in.apng' and not button.find('texturefocus').get('colordiffuse')
    assert button.findtext('colordiffuse') == '$VAR[RaisedColor]'
    assert button.find('alttexturefocus').text == 'ui/look/defaults/row_in.apng'
    assert button.find('alttexturenofocus').text == 'ui/look/defaults/button_out.apng' and button.find('alttexturenofocus').get('colordiffuse') == 'art_plain'
    # nothing without the focus: its light fades in a layer under the menu (MenuGlow)
    assert button.find('texturenofocus').get('colordiffuse') == '$VAR[NoColor]'
    assert button.findtext('focusedcolor') == '$VAR[FocusTextColor]'
    assert '◢' not in button.findtext('altlabel') and 'tab_line' not in ''.join(button.itertext())


def test_main_menu_focus_text_readable():
    """No fixed colour in the labels: the focus text colour must win on the accent fill."""
    button = include('MenuButton').find('.//control')
    assert '[COLOR' not in button.findtext('label') and '[COLOR' not in button.findtext('altlabel')


def test_search_page_starts_tmdb_rows_one_after_the_other():
    """Entering the search page loads the tv search two seconds after the movie search: two TMDb
    Helper searches starting at once crash Kodi."""
    timers = parse(ROOT / '1080i' / 'Timers.xml')
    timer = next(t for t in timers.iter('timer') if t.findtext('name') == 'nc_search_page')
    page = 'String.IsEqual(Window(Home).Property(nc.page),search)'
    assert timer.findtext('start') == page and timer.find('start').get('reset') == 'true'
    assert timer.findtext('stop') == '!' + page
    var = next(v for v in parse(ROOT / '1080i' / 'Variables.xml').iter('variable')
               if v.get('name') == 'SearchPath_tmdb_tvshows')
    assert [v.get('condition') for v in var.iter('value')] == [
        page + ' + Skin.TimerIsRunning(nc_search_page) + Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_search_page),2)']


def test_row_loads_after_its_loader():
    """A row's list loads once its loader has items, not together with it: two plugin loads of
    the same path starting at once start two Python interpreters at once, which crashes Kodi.
    A row that is its own loader loads right away."""
    row = include('RowBox')
    lst = next(c for c in row.iter('control') if c.get('type') == 'list')
    # and once the loader holds this row's items, not those of a search before (test_stale_lists.py)
    assert lst.findtext('visible') == '!$PARAM[wait] | [Integer.IsGreater(Container($PARAM[loader]).NumItems,0) + [$PARAM[fresh]]]'
    assert next(p for p in row.findall('param') if p.get('name') == 'wait').get('default') == 'false'
    for name in ('Includes_Home.xml',):
        for call in parse(ROOT / '1080i' / name).iter('include'):
            if call.get('content') != 'RowBox':
                continue
            args = {p.get('name'): p.get('value') for p in call.findall('param')}
            assert args.get('wait', 'false') == ('true' if args['loader'] != args['id'] else 'false'), args['id']


def settings_template(control_id):
    return next(c for c in include('SettingsTemplates').iter('control') if c.get('id') == control_id)


def test_toggle_box_inside_the_row():
    """Kodi puts the toggle box at the row's left + radioposx when it is set: a negative value
    drew it left of the row, off the panel, and the toggles looked like plain buttons."""
    radio = include('SettingsToggleLook').find('definition')
    assert float(radio.findtext('radioposx') or 0) >= 0
    assert int(radio.findtext('radiowidth')) >= 24


def ET_tostring(el):
    import xml.etree.ElementTree as ET
    return ET.tostring(el, encoding='unicode')


def test_spin_settings_show_minus_and_plus():
    """A setting with a value range (System > Display > Delay after change of refresh rate)
    shows - and + next to its value, focused or not."""
    spin = include('SettingsSpinLook').find('definition')
    assert int(spin.findtext('spinwidth')) >= 20 and int(spin.findtext('spinheight')) >= 20
    for tag in ('texturedown', 'texturedownfocus', 'textureup', 'textureupfocus'):
        texture = spin.findtext(tag)
        assert texture, tag
        assert (ROOT / 'media' / texture).is_file(), texture


def test_active_slider_nib_is_light():
    """Kodi draws the focus nib only while the slider is being moved, on the cyan focus row and
    its dark bar: a dark nib vanished there, pink stood alone in the settings. Light text colour."""
    slider = settings_template('13')
    assert slider.find('textureslidernibfocus').get('colordiffuse') == 'text'


def test_focused_spin_row_shows_both_signs():
    """On the cyan focus row Kodi draws the sign that is not selected with its normal texture,
    the same as on a dark row. It is a light sign with a dark rim, so it shows on both, without a
    plate. The selected one is a dark chip with the sign cut out (cyan shows through), in the
    dark ink of the focus row, not pink."""
    from PIL import Image
    spin = include('SettingsSpinLook').find('definition')
    for sign in ('minus', 'plus'):
        tag = 'texturedown' if sign == 'minus' else 'textureup'
        normal = spin.find(tag)
        focus = spin.find(tag + 'focus')
        assert focus.text == 'ui/spin_{}_focus.png'.format(sign)
        assert focus.get('colordiffuse') == 'focus_text'
        assert normal.get('colordiffuse') == 'text_dim'
        mark = Image.open(ROOT / 'media' / normal.text).convert('RGBA')
        assert mark.getpixel((3, 3))[3] == 0  # no plate
        mid = mark.width // 2
        assert min(mark.getpixel((mid, mid))[:3]) > 200 and mark.getpixel((mid, mid))[3] > 200
        rim = [p for p in mark.getdata() if p[3] > 200 and max(p[:3]) < 60]
        assert rim, sign
        box = Image.open(ROOT / 'media' / focus.text).convert('RGBA')
        assert box.getpixel((3, 3))[3] > 200 and box.getpixel((mid, mid))[3] < 60
        assert box.getpixel((1, 1))[3] == 0  # air to the other sign


def test_settings_rows_are_not_pink():
    for cid in ('7', '8', '9', '12', '13'):
        assert 'accent2' not in ET_tostring(settings_template(cid)), cid


def test_nothing_overlaps_a_dialog_heading():
    """The heading label of DialogHeading ends at 82 px. The path line of the file browser
    (install from zip) sat at 64 and nearly touched the heading. A grouplist of glowing
    entries, or a list of them, reaches 10 px above its entries (test_glow.py)."""
    import xml.etree.ElementTree as ET
    from test_glow import BEFORE, GLOW
    for path in (ROOT / '1080i').glob('*.xml'):
        for group in ET.parse(path).getroot().iter('control'):
            kids = list(group)
            heading = [k for k in kids if k.tag == 'include' and k.get('content') == 'DialogHeading']
            if not heading:
                continue
            width = int(next((p.get('value') for p in heading[0].findall('param') if p.get('name') == 'width'), 920))
            for k in kids:
                if k.tag == 'control':
                    left, top = k.findtext('left'), k.findtext('top')
                elif k.tag == 'include' and k.get('content') != 'DialogHeading':
                    params = {p.get('name'): p.get('value') for p in k.findall('param')}
                    left, top = params.get('left'), params.get('top')
                else:
                    continue
                if not (top or '').isdigit() or ((left or '0').isdigit() and int(left or 0) >= 40 + width):
                    continue
                margin = GLOW if (path.name, k.get('id')) in BEFORE else 0
                # a DialogList whose focused row glows reaches GLOW px above its rows too
                if k.tag == 'include' and params.get('inset'):
                    margin = int(params['inset'])
                assert int(top) + margin >= 84, (path.name, k.get('id') or k.get('content'), top)


def test_file_browser_hides_disabled_buttons():
    """Kodi disables OK, new folder and flip when they do not apply (install from zip): a
    disabled pill showed as an empty frame."""
    import xml.etree.ElementTree as ET
    root = ET.parse(ROOT / '1080i' / 'FileBrowser.xml').getroot()
    buttons = {next(p.get('value') for p in i.findall('param') if p.get('name') == 'id'): i
               for i in root.iter('include') if i.get('content') == 'Button'}
    for bid in ('413', '415', '416'):
        visible = next((p.get('value') for p in buttons[bid].findall('param') if p.get('name') == 'visible'), None)
        assert visible == 'Control.IsEnabled({})'.format(bid), bid


def test_file_browser_shows_thumbs_view():
    """Choose thumbnail (a favourite, a library item) opens the browser in its thumbs view 451
    (Kodi picks it when a quarter of the items are files): parked off screen, it took the focus
    unseen and only the path line moved. It is a grid of cards in the frame, with the art Kodi
    gives (current thumb) or the label, Down leads to the buttons (their round,
    test_button_round.py)."""
    import xml.etree.ElementTree as ET
    root = ET.parse(ROOT / '1080i' / 'FileBrowser.xml').getroot()
    panel = next(c for c in root.iter('control') if c.get('id') == '451')
    assert panel.get('type') == 'panel'
    left, top = int(panel.findtext('left')), int(panel.findtext('top'))
    width, height = int(panel.findtext('width')), int(panel.findtext('height'))
    assert 0 <= left and left + width <= 1400 and 128 <= top and top + height <= 800
    assert panel.findtext('ondown') == '9000'
    for tag in ('itemlayout', 'focusedlayout'):
        layout = panel.find(tag)
        assert int(layout.get('width')) >= 200 and int(layout.get('height')) >= 200, tag
        text = ET.tostring(layout, encoding='unicode')
        assert 'ImageCard' in text, tag


def test_search_hint_dark_on_focus():
    """The hint in the empty search field takes the focus text colour like every other focused
    label; only without focus it is muted."""
    import xml.etree.ElementTree as ET
    var = next(v for v in ET.parse(ROOT / '1080i' / 'Variables.xml').getroot().iter('variable')
               if v.get('name') == 'SearchFieldLabel')
    muted = [v for v in var.findall('value') if 'text_mute' in v.text]
    assert muted and all('!Control.HasFocus(9750)' in (v.get('condition') or '') for v in muted)
    assert var.findall('value')[-1].text == '$LOCALIZE[31141]'


def test_keyboard_field_plain_with_inset_text():
    """No > prompt in front of the typed text: with a label Kodi right-aligns the text, so the
    cursor hung on the right edge under the cut corner. Without it the text starts left, inset
    by textoffsetx on both sides."""
    import xml.etree.ElementTree as ET
    field = next(c for c in ET.parse(ROOT / '1080i' / 'DialogKeyboard.xml').getroot().iter('control')
                 if c.get('id') == '312')
    assert not (field.findtext('label') or '').strip()
    assert int(field.findtext('textoffsetx') or 0) >= 20


def test_keyboard_keys_fit_wide_letters():
    """A 68 px key with 24 px text offset on each side left 20 px for the letter: w and m showed
    as an ellipsis. The keys are 88 px with the 10 px margin of their glow (test_glow.py)."""
    import xml.etree.ElementTree as ET
    from navigation import load
    keys = [c for c in load('DialogKeyboard.xml').iter('control')
            if c.get('type') == 'button' and c.findtext('width') == '88']
    assert keys
    for key in keys:
        assert int(key.findtext('width')) - 2 * int(key.findtext('textoffsetx')) >= 44, key.get('id')


def spotlight_autoscrolls():
    return {(i.get('condition') or ''): next(p.get('value') for p in i.findall('param') if p.get('name') == 'time')
            for i in include('SpotlightList').iter('include') if i.get('content') == 'SpotlightAutoscroll'}


def test_spotlight_interval_is_a_skin_setting():
    """15 s by default; the home pages settings offer 10, 30 and 60 s and still. Kodi reads the
    autoscroll time once, so each choice is a conditional include (Kodi reloads Home when the
    condition changes). Per list: the skin string in `interval`, `follow` when empty means home's."""
    autos = spotlight_autoscrolls()
    times = {}
    for cond, time in autos.items():
        for value in ('4', '10', '30', '60'):
            if cond.startswith('String.IsEqual(Skin.String($PARAM[interval]),{})'.format(value)):
                times[value] = time
    # 4 s is for the e2e tests alone, no choice of the settings
    steps = re.search(r'^SPOTLIGHT_STEPS = (.*)$', (ROOT / 'scripts' / 'nightcity.py').read_text(), re.M).group(1)
    assert "'4'" not in steps
    assert times == {'4': '4000', '10': '10000', '30': '30000', '60': '60000'}
    default = [t for c, t in autos.items() if c.startswith('![')]
    assert default == ['15000']
    assert 'String.IsEqual(Skin.String($PARAM[interval]),off)' in [c for c in autos if c.startswith('![')][0]
    defn = include('SpotlightAutoscroll').find('.//autoscroll')
    assert defn.get('time') == '$PARAM[time]'


def test_spotlight_preloads_next_three():
    """The spotlight list holds the focused item and the next three in view (focus at the left),
    each with the fanart, poster and logo the hero shows, so a change finds them loaded."""
    lst = include('SpotlightList').find('.//control')
    assert lst.findtext('focusposition') == '0'
    item = lst.find('itemlayout')
    assert int(lst.findtext('width')) == 4 * int(item.get('width'))
    for layout in (item, lst.find('focusedlayout')):
        art = [c.findtext('texture') for c in layout.iter('control') if c.get('type') == 'image']
        assert art == ['$INFO[ListItem.Art(fanart)]', '$INFO[ListItem.Art(poster)]', '$PARAM[picture]']
    # the logo; on the TV page the picture of the programme
    picture = next(p for p in include('SpotlightList').findall('param') if p.get('name') == 'picture')
    assert picture.get('default') == '$INFO[ListItem.Art(clearlogo)]'


def test_search_field_skips_the_recent_terms_from_above():
    """DESIGN.md: a selector is skipped from above. Down from the search field lands on the
    result rows once they show; the recent terms above them are reached with Up from there.
    Before a search (no rows) Down reaches the terms."""
    field = next(c for c in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('control') if c.get('id') == '9750')
    rows = ' | '.join('Control.IsVisible({})'.format(g) for g in range(9711, 9716))
    assert [(d.get('condition'), d.text) for d in field.findall('ondown')] == [
        ('[{}]'.format(rows), '9710'),
        ('!String.IsEmpty(Window(Home).Property(nc.search.recent.1))', '9770'),
        (None, '9710'),
    ]


def test_settings_page_has_a_system_and_a_settings_section():
    """The page of the quick menu's settings link: titled Settings, the machine facts under a
    System heading, Kodi's settings groups under a Settings heading, both in the white heading."""
    hero = include('SystemHero')
    titles = [c for c in hero.iter('include') if c.get('content') == 'GlitchTitle']
    assert [{p.get('name'): p.get('value') for p in t.findall('param')}['label'] for t in titles] == ['$LOCALIZE[5]']
    headings = [{p.get('name'): p.get('value') for p in c.findall('param')}
                for c in list(hero.iter('include')) + list(include('SystemWidgets').iter('include'))
                if c.get('content') == 'SectionHeading']
    assert [h['label'] for h in headings] == ['$LOCALIZE[31033]', '$LOCALIZE[5]']
    label = include('SectionHeading').find('.//control')
    assert label.findtext('textcolor') == 'text'


def test_only_the_look_file_names_the_skin():
    """The skin id is Kodi's at run time: a layout names it only in Includes_Look.xml, which the
    overlay replaces."""
    assert not [p.name for p in layout_files()
                if p.name != 'Includes_Look.xml' and 'skin.nightcity' in p.read_text(encoding='utf-8')]
    assert 'skin.nightcity' in (ROOT / '1080i' / 'Includes_Look.xml').read_text(encoding='utf-8')


def test_confuse_look_file_names_confuse(confuse_root):
    text = (confuse_root / '1080i' / 'Includes_Look.xml').read_text(encoding='utf-8')
    assert 'skin.confuse' in text and 'skin.nightcity' not in text
    assert 'Includes_Look.xml' in (confuse_root / '1080i' / 'Includes.xml').read_text(encoding='utf-8')


# the look of these files lives in Includes_Look.xml, which skins/confuse replaces; the dialogs,
# settings and music follow with the rest of the windows
LOOK_MOVED = ('Includes_Base.xml', 'Includes_Home.xml', 'Includes_Info.xml', 'Includes_Player.xml')
LOOK_INCLUDES = ('LookBackground', 'LookCardFocus', 'LookCardUnwatched', 'LookCardFrame', 'LookButtonTextures',
                 'LookTabTextures', 'LookMenuTextures', 'LookPanel', 'LookTag', 'LookKicker', 'LookRowNumber',
                 'LookDecoration', 'LookListFocus', 'LookCardArt', 'LookCardArtFocused',
                 'LookPillText', 'LookPillDisabled', 'LookTabText', 'LookMenuText', 'LookLabelCase')
LOOK_CONSTANTS = ('LookCardFocusZoom', 'LookRowGap')


def test_cut_textures_only_in_look_includes():
    """border="..." and the cut textures stand in Includes_Look.xml, not in the files that move."""
    found = []
    for name in LOOK_MOVED:
        for el in parse(ROOT / '1080i' / name).iter():
            texts = [el.text or '', el.get('value') or '', el.get('default') or '']
            if el.get('border') or any('ui/cut' in t for t in texts):
                found.append((name, el.tag, el.get('border'), (el.text or el.get('value') or el.get('default') or '').strip()))
    assert found == []


@pytest.mark.parametrize('look', [ROOT / '1080i' / 'Includes_Look.xml', ROOT / 'skins' / 'confuse' / '1080i' / 'Includes_Look.xml'])
def test_look_names_exist(look):
    root = parse(look)
    includes = {el.get('name') for el in root.findall('include')}
    constants = {el.get('name') for el in root.findall('constant')}
    assert set(LOOK_INCLUDES) - includes == set()
    assert set(LOOK_CONSTANTS) - constants == set()


def test_both_look_files_have_the_same_names():
    """A name only one skin has would break the other as soon as a shared file asks for it."""
    def names(path):
        root = parse(path)
        return {(el.tag, el.get('name')) for el in root if el.get('name')}
    assert names(ROOT / '1080i' / 'Includes_Look.xml') == names(ROOT / 'skins' / 'confuse' / '1080i' / 'Includes_Look.xml')


def test_every_look_name_is_used_outside_the_look_file():
    text = '\n'.join(p.read_text(encoding='utf-8') for p in layout_files() if p.name != 'Includes_Look.xml')
    look = (ROOT / '1080i' / 'Includes_Look.xml').read_text(encoding='utf-8')
    root = parse(ROOT / '1080i' / 'Includes_Look.xml')
    for el in root.findall('include'):
        name = el.get('name')
        # also as a parameter that names an include (RowBox's card)
        assert any(form.format(name) in text + look for form in ('content="{0}"', '>{0}<', 'value="{0}"', 'default="{0}"')), name
    for el in root.findall('constant'):
        assert '>{0}<'.format(el.get('name')) in text or '"{0}"'.format(el.get('name')) in text, el.get('name')


def look_constants():
    return {el.get('name'): el.text for el in parse(ROOT / '1080i' / 'Includes_Look.xml').findall('constant')}


def test_card_artwork_is_look():
    """An overlay gives both artwork images its own corners over a mask, also the unfocused one:
    CutCard itself keeps only the size and when each shows."""
    raw = next(el for el in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('include') if el.get('name') == 'CutCard')
    assert not [t for t in raw.iter('texture') if '$PARAM[image]' in (t.text or '')]
    uses = {i.get('content'): {x.get('name') for x in i.findall('param')} for i in raw.iter('include') if i.get('content')}
    for name in ('LookCardArt', 'LookCardArtFocused'):
        assert {'image', 'mask', 'fadetime'} <= uses[name], name


def test_letter_case_lives_in_the_look():
    """The case stays in the Look: tools/build.py strips [UPPERCASE] from an overlay, and a window with
    the tag in its own layout would read differently in the two skins until then."""
    for name in ('Includes_Base.xml', 'Includes_Home.xml'):
        assert '[UPPERCASE]' not in (ROOT / '1080i' / name).read_text(encoding='utf-8'), name


@pytest.mark.parametrize('name, look', [('PillButton', 'LookPillText'), ('SpotlightPillLook', 'LookPillText'),
                                        ('TabButton', 'LookTabText'), ('MenuButton', 'LookMenuText')])
def test_button_text_is_look(name, look):
    """Label case, font and text colours of a button are the overlay's; id, on* and visible are not."""
    raw = next(el for p in layout_files() for el in parse(p).iter('include') if el.get('name') == name)
    holder = raw.find('definition')
    holder = holder.find('control') if holder.find('control') is not None else holder
    for tag in ('label', 'altlabel', 'font', 'textcolor', 'focusedcolor'):
        assert holder.find(tag) is None, (name, tag)
    assert look in [i.get('content') for i in holder.findall('include')], name
    assert with_look(raw).find('.//focusedcolor') is not None, name


def test_the_glow_layer_lines_up_with_the_menu():
    """Both layers of the top menu hold the same entries and gaps, or a light falls beside its entry."""
    glow, menu = include('MainMenu').findall('.//control')[:2] if include('MainMenu').find('definition') is not None \
        else include('MainMenu').findall('control')[:2]

    def entries(layer):
        out = []
        for call in layer.findall('include'):
            params = {p.get('name'): p.get('value') for p in call.findall('param')}
            if call.get('content') in ('MenuButton', 'MenuGlow'):
                out.append((params.get('id') or params.get('button'), params['label'], params['active'], params.get('visible')))
            elif call.get('content') == 'TabGap':
                out.append((params['width'], params['height'], params.get('visible')))
        return out
    assert len(entries(menu)) > 10 and entries(glow) == entries(menu)
    for tag in ('left', 'top', 'width', 'height', 'itemgap'):
        assert glow.findtext(tag) == menu.findtext(tag), tag


def test_card_zoom_is_a_constant():
    inc = include('CutCard')
    zooms = [a for a in inc.iter('animation') if a.get('effect') == 'zoom']
    grow, shrink = zooms[::2], zooms[1::2]
    assert len(zooms) == 4 and {(a.get('end'), a.get('time')) for a in grow} == {('LookCardFocusZoom', 'LookCardFocusTime')}
    assert {(a.get('start'), a.get('end'), a.get('time')) for a in shrink} == {('LookCardFocusZoom', '100', 'LookFocusOut')}
    assert (look_constants()['LookCardFocusZoom'], look_constants()['LookCardFocusTime']) == ('106', '150')


def test_row_gap_is_a_constant():
    assert include('PageRows').find('.//itemgap').text == 'LookRowGap'
    assert look_constants()['LookRowGap'] == '0'


ROW_CONSTANTS = {'LookRowListLeft': '40', 'LookRowListTop': '44', 'LookRowListWidth': '1880', 'LookRowListHeight': '424',
                 'LookRowItemLeft': '24', 'LookRowItemTop': '34', 'LookRowItemWidth': '228'}


def test_row_padding_is_in_constants():
    """A list clips its items: what a look's zoom and shadow need around a card comes from these."""
    assert {k: look_constants().get(k) for k in ROW_CONSTANTS} == ROW_CONSTANTS
    row = next(el for el in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('include') if el.get('name') == 'RowBox')
    rows = next(c for c in row.iter('control') if c.get('type') == 'list')
    assert (rows.findtext('left'), rows.findtext('top'), rows.findtext('width'), rows.findtext('height')) == (
        'LookRowListLeft', 'LookRowListTop', 'LookRowListWidth', 'LookRowListHeight')
    widths = {p.get('name'): p.get('default') for p in row.findall('param')}
    assert widths['itemwidth'] == 'LookRowItemWidth' and widths['card'] == 'LookRowCard'
    for layout in (rows.find('itemlayout'), rows.find('focusedlayout')):
        assert (layout.get('width'), layout.get('height')) == ('$PARAM[itemwidth]', 'LookRowListHeight')
        card = layout.find('control')
        assert (card.findtext('left'), card.findtext('top')) == ('LookRowItemLeft', 'LookRowItemTop')


@pytest.mark.parametrize('look', [ROOT / '1080i' / 'Includes_Look.xml', ROOT / 'skins' / 'confuse' / '1080i' / 'Includes_Look.xml'])
def test_row_padding_constants_are_paired(look):
    """Kodi constants cannot add up, so each pair is two numbers: more padding, less list. The card
    stays where the rest of a row expects it (headers at 64, its number at the right edge)."""
    c = {el.get('name'): float(el.text) for el in parse(look).findall('constant')}
    assert c['LookRowListLeft'] + c['LookRowItemLeft'] == 64
    assert c['LookRowListTop'] + c['LookRowItemTop'] == 78
    assert c['LookRowListLeft'] + c['LookRowListWidth'] == 1920


def test_skin_name_variables_exist():
    for look in (ROOT / '1080i' / 'Includes_Look.xml',):  # Confuse paused
        names = {v.get('name') for v in parse(look).iter('variable')}
        assert {'SkinTitle', 'SkinVersion'} <= names, look


@pytest.mark.parametrize('look', [ROOT / '1080i' / 'Includes_Look.xml', ROOT / 'skins' / 'confuse' / '1080i' / 'Includes_Look.xml'])
def test_disabled_pill_greys_out(look):
    """A pill Kodi disables (the add-on dialog's Configure, Uninstall and so on where the add-on has
    none) shows its label in text_mute, not in the colour of a pill that can be chosen."""
    pill = next(el for el in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('include')
                if el.get('name') == 'PillButton')
    disabled = next(el for el in pill.iter('include') if el.get('content') == 'LookPillDisabled')
    assert {p.get('name'): p.get('value') for p in disabled.iter('param')} == {'color': 'text_mute'}
    look_def = next(el for el in parse(look).iter('include') if el.get('name') == 'LookPillDisabled')
    assert look_def.find('definition/disabledcolor').text == '$PARAM[color]'


def test_addon_dialog_auto_update_greys_out():
    """The add-on dialog's auto-update switch (13), which Kodi disables where it does not apply."""
    radio = next(el for el in parse(ROOT / '1080i' / 'DialogAddonInfo.xml').iter('control') if el.get('id') == '13')
    assert radio.findtext('disabledcolor') == 'text_mute'


@pytest.mark.parametrize('font, style', [(ROOT / '1080i' / 'Font.xml', 'uppercase'),
                                         (ROOT / 'skins' / 'confuse' / '1080i' / 'Font.xml', 'capitalize')])
def test_pill_font_sets_the_case(font, style):
    """Kodi gives a pill's text its case by the font, so a label Kodi sets at run time (the add-on
    dialog's Use, Uninstall) gets it too: font_caps in each fontset, with the style."""
    for fontset in parse(font).iter('fontset'):
        fonts = {f.findtext('name'): f for f in fontset.iter('font')}
        caps, pill = fonts['font_caps'], fonts['font_caps_pill']
        assert (pill.findtext('filename'), pill.findtext('size')) == (caps.findtext('filename'), caps.findtext('size'))
        assert pill.findtext('style') == style


@pytest.mark.parametrize('look', [ROOT / '1080i' / 'Includes_Look.xml', ROOT / 'skins' / 'confuse' / '1080i' / 'Includes_Look.xml'])
def test_pill_text_case_by_its_font(look):
    """No [UPPERCASE] or [CAPITALIZE] around a pill's label: its font does it."""
    text = next(el for el in parse(look).iter('include') if el.get('name') == 'LookPillText')
    assert text.findtext('definition/font') == 'font_caps_pill'
    assert text.findtext('definition/label') == '$PARAM[label]'


def test_no_pill_label_of_bare_digits():
    """A label of digits only is a string id to Kodi: the number pad passes $NUMBER[n]."""
    bad = []
    for p in layout_files():
        for el in parse(p).iter('include'):
            if el.get('content') in ('Button', 'PillButton'):
                for param in el.iter('param'):
                    if param.get('name') == 'label' and (param.get('value') or '').strip().isdigit():
                        bad.append((p.name, param.get('value')))
    assert bad == []
