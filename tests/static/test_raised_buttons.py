"""The raised buttons (Includes_Raised.xml, DESIGN.md): a set of textures per colour scheme, rendered
by tools/make_button_textures.py from the scheme's own colours."""
import pytest
from PIL import Image

from conftest import ROOT, parse, window_files
from navigation import load

LOOK = ROOT / 'media' / 'ui' / 'look'
SCHEMES = sorted(p.stem for p in (ROOT / 'colors').glob('*.xml'))
FILES = {'tag_plate.png', 'row_out.apng', 'tile_glow.png', 'pill_glow.png', 'button_in.apng', 'button_out.apng', 'button_plate.png', 'record_in.apng', 'row_fill.png', 'row_in.apng',
         'tile_frame.png', 'tile_in.apng', 'tile_out.apng'}
FADES = sorted(name for name in FILES if name.endswith('.apng'))


def colors(scheme):
    return {c.get('name'): tuple(int(c.text[i:i + 2], 16) for i in (2, 4, 6))
            for c in parse(ROOT / 'colors' / (scheme + '.xml')).iter('color')}


def frames(path):
    image = Image.open(path)
    out = []
    for n in range(image.n_frames):
        image.seek(n)
        out.append((image.convert('RGBA'), image.info['duration']))
    return out


def luminance(rgb):
    parts = [v / 255 / 12.92 if v / 255 <= .03928 else ((v / 255 + .055) / 1.055) ** 2.4 for v in rgb[:3]]
    return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + .05) / (low + .05)


def middle(image):
    """The pixels behind a label: the band in the middle of the stretched part."""
    band = image.convert('RGB').crop((24, 27, image.width - 24, 47))
    return [band.getpixel((x, y)) for x in range(0, band.width, 4) for y in range(0, band.height, 4)]


def test_every_scheme_has_its_set():
    assert sorted(p.name for p in LOOK.iterdir()) == SCHEMES
    for scheme in SCHEMES:
        assert {p.name for p in (LOOK / scheme).iterdir()} == FILES, scheme


@pytest.mark.parametrize('scheme', SCHEMES)
def test_a_window_takes_the_set_of_its_scheme(scheme):
    """One set and no other, for each scheme; a scheme without a condition would show the default's."""
    skin = {'Skin.CurrentColourTheme': 'SKINDEFAULT' if scheme == 'defaults' else scheme}
    found = {(el.text or '').split('/')[2] for el in load('VideoOSD.xml', skin).iter() if 'ui/look/' in (el.text or '')}
    assert found == {scheme}


@pytest.mark.parametrize('scheme', SCHEMES)
def test_fill_and_plate_have_the_colours_of_the_scheme(scheme):
    c = colors(scheme)
    for name, color in (('row_fill.png', c['focus']), ('button_plate.png', c['surface_alt'])):
        pixels = middle(Image.open(LOOK / scheme / name))
        mean = [sum(p[i] for p in pixels) / len(pixels) for i in range(3)]
        assert all(abs(a - b) < 40 for a, b in zip(mean, color)), (name, mean, color)


@pytest.mark.parametrize('scheme', SCHEMES)
def test_labels_stay_readable(scheme):
    c = colors(scheme)
    for name, color in (('row_fill.png', c['focus_text']), ('button_plate.png', c['text'])):
        assert min(contrast(p, color) for p in middle(Image.open(LOOK / scheme / name))) >= 4.5, name


@pytest.mark.parametrize('scheme', SCHEMES)
def test_labels_stay_readable_while_the_fill_fades(scheme):
    """Kodi changes the label's colour with the focus, at the first frame of the fade."""
    c = colors(scheme)
    for name, color in (('button_in.apng', c['focus_text']), ('button_out.apng', c['text'])):
        first = frames(LOOK / scheme / name)[0][0]
        assert min(contrast(p, color) for p in middle(first)) >= 3, name


@pytest.mark.parametrize('scheme', SCHEMES)
def test_the_light_goes_out_as_one(scheme):
    """The edge line must not outlast the fill: it stood there as an empty bright frame."""
    all_frames = [f for f, _ in frames(LOOK / scheme / 'row_out.apng')]
    for frame in all_frames[:-1]:
        edge, fill = frame.getpixel((frame.width // 2, 11))[3], frame.getpixel((frame.width // 2, frame.height // 2))[3]
        assert fill > 0 and abs(edge - fill) <= 2, (edge, fill)
    assert sum(d for _, d in frames(LOOK / scheme / 'row_out.apng')[:-1]) <= 140


def test_no_fade_out_in_a_list():
    """Kodi draws the focused layout, dark label and all, until an Unfocus animation is over."""
    look = parse(ROOT / '1080i' / 'Includes_Look.xml')
    for name in ('LookListFocus', 'LookTileFocus'):
        assert next(i for i in look.iter('include') if i.get('name') == name).find('animation') is None, name


@pytest.mark.parametrize('name', FADES)
def test_fades_are_short_and_end_for_good(name):
    """33 ms a frame, since Kodi draws at most one per picture (24 Hz), and a last frame that
    stands: Kodi loops a loose file for ever."""
    all_frames = frames(LOOK / 'defaults' / name)
    assert {round(d) for _, d in all_frames[:-1]} == {33} and len(all_frames) <= 8
    assert all_frames[-1][1] >= 3600 * 1000


@pytest.mark.parametrize('scheme', SCHEMES)
def test_fades_end_where_the_still_ones_stand(scheme):
    folder = LOOK / scheme
    for fade, still in (('row_in.apng', 'row_fill.png'), ('button_out.apng', 'button_plate.png')):
        assert frames(folder / fade)[-1][0].tobytes() == Image.open(folder / still).convert('RGBA').tobytes(), fade


def test_new_settings_rows_do_not_light_up():
    """Kodi makes the rows of a settings window anew with each category, each with the fade out of a
    focus it never had: they draw it only while the focus is among the rows (RowRest)."""
    window = load('SettingsCategory.xml')
    rows = [c for c in window.iter('control') if (c.findtext('texturefocus') or '').endswith('row_in.apng')]
    assert rows and {c.find('texturenofocus').get('colordiffuse') for c in rows} == {'$VAR[RowRest]', '$VAR[RailRest]'}
    look = parse(ROOT / '1080i' / 'Includes_Look.xml')
    for name, group in (('RowRest', '5'), ('RailRest', '3')):
        values = [(v.get('condition'), v.text) for v in next(v for v in look.iter('variable') if v.get('name') == name)]
        assert any(c and c.startswith('Window.IsActive(SettingsCategory.xml) + ControlGroup({}).HasFocus() + '.format(group))
                   and color == 'FFFFFFFF' for c, color in values)
        assert values[-1] == (None, '00FFFFFF')


def test_every_lit_list_row_fades_out():
    """A focused layout with a fill has the three layers, all of the same list."""
    seen = 0
    for path in sorted((ROOT / '1080i').glob('*.xml')):
        for layout in parse(path).iter('focusedlayout'):
            names = {i.get('content') or (i.text or '').strip() for i in layout.iter('include')}
            if not names & {'LookListFocus', 'QuickTile', 'QuickLink', 'SystemTile', 'MusicTrackRow', 'MusicQueueRow'}:
                continue
            motion = [(i.get('content'), i.find('param').get('value')) for i in layout.iter('include')
                      if i.get('content') in ('FocusRest', 'FocusGlow', 'FocusLit')]
            if path.name == 'MyPVRGuide.xml':  # on the controls themselves
                assert [m[0] for m in motion] == ['FocusGlow', 'FocusLit']
            else:
                assert [m[0] for m in motion] == ['FocusRest', 'FocusGlow', 'FocusLit'], path.name
            assert len({m[1] for m in motion}) == 1, path.name
            seen += 1
    assert seen >= 17


def test_animations_outlast_the_fades():
    """A button asks for the next frame of its texture only while an animation runs, at 24 Hz too."""
    longest = max(len(frames(LOOK / 'defaults' / name)) for name in FADES)
    root = parse(ROOT / '1080i' / 'Includes_Raised.xml')
    times = [int(el.get('time')) for name in ('RaisedButtonFade', 'RaisedRowFade', 'RaisedCloneFade') for el in
             next(i for i in root.iter('include') if i.get('name') == name).iter() if el.get('start') == '98']
    assert len(times) == 10 and min(times) >= longest * 1000 / 24


def raised_controls():
    for path in window_files():
        for c in load(path.name).iter('control'):
            if any('ui/look/' in (el.text or '') for el in c if el.tag == 'texturefocus'):
                yield path.name, c


def test_animations_run_with_the_controls_own_focus():
    """Each raised control names itself in the condition, or the fade would stand at its first frame;
    a template Kodi clones under other ids has the Focus animation."""
    seen = 0
    for name, c in raised_controls():
        kinds = [(a.text or '').strip() for a in c.findall('animation')]
        own = [a for a in c.findall('animation') if a.get('condition') == 'Control.HasFocus({})'.format(c.get('id'))]
        # a spotlight pill, a layer that takes no focus; a fill that does not fade (LookListFocusStill)
        still = c.get('id') is None or not c.findtext('texturefocus').endswith('.apng')
        assert still or own or 'Focus' in kinds, (name, c.get('id'))
        seen += 1
    assert seen > 200


def test_no_focus_animation_holds_an_action_back():
    """Kodi runs a control's onfocus and onunfocus only once its Focus or Unfocus animation is over
    (GUIControl.cpp, UpdateStates): a category would show its rows a third of a second late."""
    bad = [(path.name, c.get('id')) for path in window_files() for c in load(path.name).iter('control')
           if {(a.text or a.get('type') or '').strip() for a in c.findall('animation')} & {'Focus', 'Unfocus'}
           and any((el.text or 'noop').strip() != 'noop' for tag in ('onfocus', 'onunfocus') for el in c.findall(tag))]
    assert bad == []


@pytest.mark.parametrize('scheme', SCHEMES)
def test_tags_stay_readable(scheme):
    c = colors(scheme)
    assert min(contrast(p, c['text']) for p in middle(Image.open(LOOK / scheme / 'tag_plate.png'))) >= 4.5


def test_a_row_chosen_without_the_focus_is_not_empty():
    """The library's letters move the selection while the list has no focus. The lit layer of a row
    the cursor had left stays out then, so the layer under it must not wait for that focus."""
    rest = next(i for i in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('include') if i.get('name') == 'FocusRest')
    assert rest.find('.//visible') is None
    moves = {(a.text, a.get('start'), a.get('end')) for a in rest.iter('animation')}
    assert moves == {('Conditional', '0,-3000', '0,-3000'), ('Unfocus', '0,3000', '0,3000')}


@pytest.mark.parametrize('name', ['RaisedButtonFade', 'RaisedRowFade', 'RaisedCloneFade'])
def test_a_new_control_draws_its_fade_out_to_the_end(name):
    """A control Kodi builds anew (the skin loaded for another scheme) starts with the fade out of a
    focus it never had. Kodi draws no further frame of it unless an animation runs: without this one
    all categories of Skin settings stayed lit until the cursor moved."""
    root = parse(ROOT / '1080i' / 'Includes_Raised.xml')
    fade = next(i for i in root.iter('include') if i.get('name') == name)
    opening = [a for a in fade.iter('animation') if (a.get('type') or a.text) == 'WindowOpen']
    assert opening, name
    assert max(int(e.get('time')) for a in opening for e in ([a] if a.get('time') else a.iter('effect'))) >= 360


@pytest.mark.parametrize('window', ['SettingsCategory.xml', 'SkinSettings.xml'])
def test_new_rows_do_not_light_up(window):
    """Rows come up with the fade out of a focus they never had. The colour of that light waits for a
    control Kodi takes as hidden until the fade is over, so a page opens without all of them flashing."""
    look = parse(ROOT / '1080i' / 'Includes_Look.xml')
    for name in ('RowRest', 'RailRest'):
        variable = next(v for v in look.iter('variable') if v.get('name') == name)
        lit = [v for v in variable if v.text != '00FFFFFF']
        assert lit and all('Control.IsVisible(9097)' in v.get('condition') for v in lit), name
    ready = next(i for i in parse(ROOT / '1080i' / 'Includes_Base.xml').iter('include') if i.get('name') == 'RestReady')
    assert int(ready.find('.//animation').get('delay')) > 360
    controls = parse(ROOT / '1080i' / window).find('controls')
    assert 'RestReady' in [i.text for i in controls.findall('include')]


def test_a_new_settings_level_does_not_light_up_the_categories():
    """Kodi builds the categories anew when the level button changes the level: no glow until the
    button is left. Not cleared by onunfocus, which Kodi runs while it builds them."""
    window = parse(ROOT / '1080i' / 'SettingsCategory.xml')
    button = next(i for i in window.iter('include') if i.get('content') == 'ListButton'
                  and i.find('param').get('value') == '20')
    assert [c.text for c in button.findall('onclick')] == ['SetProperty(nc.level.changed,1)']
    assert not button.findall('onunfocus')
    group = next(c for c in window.iter('control') if c.get('id') == '9003')
    for tag in ('onup', 'ondown'):
        assert group.findall(tag)[0].text == 'ClearProperty(nc.level.changed)'
    look = parse(ROOT / '1080i' / 'Includes_Look.xml')
    rail = next(v for v in look.iter('variable') if v.get('name') == 'RailRest')
    assert any('nc.level.changed' in (v.get('condition') or '') for v in rail)
