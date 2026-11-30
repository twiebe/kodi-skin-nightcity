"""Focus fades: the highlight of what takes the focus (fill, frame, glow) fades in, the one it
leaves fades out; text never fades or moves (Includes_Base.xml, FocusFade).

Kodi fades a control with everything it draws, a button's label too. So the highlight is a layer
of its own: an image of a list's focused layout (Kodi draws the layout it left while its Unfocus
animation runs, GUIBaseContainer.cpp), or for a button a twin under it in a grouplist of the same
place (PillButtonTwin, MenuButton layer) that draws only the plate or the fill, while the button
itself draws only its text."""
import re

import pytest

from conftest import ROOT, layout_files, parse, window_files
from navigation import load

CONFUSE_LOOK = ROOT / 'skins' / 'confuse' / '1080i' / 'Includes_Look.xml'
TWIN_LAYER = re.compile(r'Control\.HasFocus\((\d+)\)')


def constants():
    return {el.get('name'): el.text.strip() for p in layout_files() for el in parse(p).iter('constant')}


def ms(value):
    return int(constants().get(value, value))


def includes():
    return {el.get('name'): el for p in layout_files() + [CONFUSE_LOOK] for el in parse(p).iter('include') if el.get('name')}


def animations(el, kinds):
    return [a for a in el.iter('animation') if (a.get('type') or a.text or '').strip() in kinds]


def test_times_are_short():
    """In about 120 ms, out about 100: longer feels slow on a remote."""
    assert ms('FocusFadeIn') == 120 and ms('FocusFadeOut') == 100
    assert 55 <= ms('FocusFadeFloor') <= 70


def test_focus_animations_only_fade():
    """No zoom or slide comes with the focus (a zoom blurs text with a 1080 GUI on a 4K output),
    and nothing longer than 150 ms. The cards' grow on focus is older than the fades and stays
    (LookCardFocusZoom)."""
    found = 0
    for path in layout_files() + [CONFUSE_LOOK]:
        for anim in animations(parse(path), ('Focus', 'Unfocus')):
            found += 1
            effects = anim.findall('effect') or [anim]
            for e in effects:
                kind = e.get('type') or e.get('effect')
                if kind == 'zoom':
                    assert e.get('end') == 'LookCardFocusZoom', path.name
                    continue
                assert kind == 'fade', (path.name, kind)
                assert ms(e.get('time') or '0') <= 150, (path.name, e.get('time'))
    assert found >= 6


def test_fade_includes_use_the_constants():
    defs = includes()
    for name in ('FocusFade', 'FocusFadeVisible', 'FocusFadeFill', 'FocusFadeLayer'):
        anims = list(defs[name].iter('animation'))
        assert anims and all(a.get('effect') == 'fade' for a in anims), name
        assert {a.get('time') for a in anims} <= {'FocusFadeIn', 'FocusFadeOut'}, name
        ins = [a for a in anims if a.get('end') == '100']
        outs = [a for a in anims if a.get('end') == '0']
        assert ins and outs, name
        assert all(a.get('time') == 'FocusFadeIn' for a in ins) and all(a.get('time') == 'FocusFadeOut' for a in outs), name
    # a fill under text that turns dark starts at the floor; a highlight without text from nothing
    assert {a.get('start') for a in defs['FocusFadeFill'].iter('animation')} == {'FocusFadeFloor'}
    assert {a.get('start') for a in defs['FocusFade'].iter('animation') if a.get('end') == '100'} == {'0'}
    # a twin's two fades go one way each: turned back halfway one never flashes up to full
    layer = list(defs['FocusFadeLayer'].iter('animation'))
    assert [a.get('reversible') for a in layer] == ['false', 'false']
    assert sorted(a.get('condition') for a in layer) == ['![Control.HasFocus($PARAM[button]) + [$PARAM[when]]]',
                                                         'Control.HasFocus($PARAM[button]) + [$PARAM[when]]']


def test_text_swaps_in_one_frame():
    """The dark text over a fill in a focused layout and its light stand-in switch with no fade."""
    defs = includes()
    for name in ('FocusFadeTextIn', 'FocusFadeTextOut'):
        (anim,) = defs[name].iter('animation')
        assert anim.get('time') == '0' and anim.get('start') == anim.get('end') == '0', name


TEXT_CONTROLS = ('label', 'fadelabel', 'textbox', 'button', 'togglebutton', 'radiobutton', 'edit')


@pytest.mark.parametrize('name', [p.name for p in window_files()])
def test_text_never_fades_with_the_focus(name):
    """Only a twin, whose text is not drawn (colour clear), fades with a focus; a label only swaps."""
    window = load(name)
    for control in window.iter('control'):
        if control.get('type') not in TEXT_CONTROLS:
            continue
        for anim in control.findall('animation'):
            kind = (anim.get('type') or anim.text or '').strip()
            if kind in ('Focus', 'Unfocus'):
                assert anim.get('time') == '0', (name, control.get('id'), kind)
            if TWIN_LAYER.search(anim.get('condition') or '') and anim.get('time') in ('FocusFadeIn', 'FocusFadeOut'):
                # disabled, a button draws its text in disabledcolor
                assert control.findtext('enable') == 'false', (name, control.get('id'))
                assert control.findtext('disabledcolor') == 'clear', (name, control.get('id'))


def grouplists_with_twins(window):
    """(button grouplist, [twin grouplists]) of a window: the grouplists whose fill twins fade with
    the focus of a button in another grouplist."""
    lists = [g for g in window.iter('control') if g.get('type') == 'grouplist']
    by_button = {c.get('id'): g for g in lists for c in g.findall('control') if c.get('id')}
    pairs = {}
    for g in lists:
        for c in g.findall('control'):
            for anim in c.findall('animation'):
                m = TWIN_LAYER.search(anim.get('condition') or '')
                # a fill of a button outside a grouplist (the spotlight's lists) has its own test
                if m and anim.get('time') == 'FocusFadeIn' and m.group(1) in by_button:
                    pairs.setdefault(id(by_button[m.group(1)]), (by_button[m.group(1)], []))
                    pairs[id(by_button[m.group(1)])][1].append(g)
    return list(pairs.values())


GEOMETRY = ('left', 'top', 'width', 'height', 'orientation', 'align', 'itemgap')


def twin_of(twin, buttons):
    """Whether the grouplist `twin` places its entries as `buttons` does: the same widths, and each
    visible when its button is (its condition, or Control.IsVisible of the button). The text is the
    button's, also where Kodi sets it (Control.GetLabel)."""
    mine, theirs = twin.findall('control'), buttons.findall('control')
    return len(mine) == len(theirs) and all(
        a.findtext('width') == b.findtext('width')
        and a.findtext('visible') in (b.findtext('visible'), 'Control.IsVisible({})'.format(b.get('id')))
        for a, b in zip(mine, theirs))


@pytest.mark.parametrize('name, count', [('Home.xml', 3), ('DialogConfirm.xml', 1), ('DialogVideoInfo.xml', 2),
                                         ('VideoOSD.xml', 2), ('Custom_1141_OSDCast.xml', 1), ('MusicOSD.xml', 2),
                                         ('Custom_1110_Library.xml', 1), ('Custom_1151_NextEpisode.xml', 1),
                                         ('Custom_1155_SkipSegment.xml', 1), ('DialogMusicInfo.xml', 1),
                                         ('MyVideoNav.xml', 1)])
def test_twins_lie_under_their_buttons(name, count):
    """Plate and fill twins: the same place, the same entries (width, text, visibility) as the
    buttons, drawn before them; the buttons draw no fill or plate of their own."""
    window = load(name)
    pairs = grouplists_with_twins(window)
    assert len(pairs) == count, name
    order = list(window.iter('control'))
    for buttons, fills in pairs:
        twins = [g for g in window.iter('control') if g.get('type') == 'grouplist' and g is not buttons
                 and twin_of(g, buttons)]
        assert len(twins) == 2 and fills[0] in twins, name
        for twin in twins:
            assert [twin.findtext(k) for k in GEOMETRY] == [buttons.findtext(k) for k in GEOMETRY], name
            assert order.index(twin) < order.index(buttons), name
            # never focused, no id: a button disabled, a gap a group
            assert all((c.get('type') == 'group' or c.findtext('enable') == 'false') and not c.get('id')
                       for c in twin.findall('control')), name
        for button in buttons.findall('control'):
            # an alt look of its own may stay: a state the fill does not show (FocusFadeLayer when)
            tags = ('texturefocus', 'texturenofocus') + (() if button.find('usealttexture') is not None
                                                         else ('alttexturefocus', 'alttexturenofocus'))
            for tag in tags:
                assert not (button.findtext(tag) or '').strip(), (name, button.get('id'), tag)
        fill = fills[0]
        faded = {TWIN_LAYER.search(a.get('condition')).group(1) for c in fill.findall('control')
                 for a in c.findall('animation') if TWIN_LAYER.search(a.get('condition') or '')}
        # every button but a list, which fades its own focused layout (the … pill of the info page)
        focusable = {c.get('id') for c in buttons.findall('control')
                     if c.findtext('enable') != 'false' and c.get('type') != 'list'}
        assert focusable <= faded, (name, focusable - faded)


def test_card_glow_and_frame_fade():
    """A card's glow and frame are groups that fade: by the layout's focus in a list, by their
    visibility outside one (CutCard zoom Conditional)."""
    card = includes()['CutCard']
    groups = [g for g in card.iter('control') if g.get('type') == 'group' and g.findtext('visible') == '$PARAM[focused]']
    assert len(groups) == 2
    for g in groups:
        (call,) = [i for i in g.findall('include') if (i.get('content') or '').startswith('CardFocusFade')]
        assert call.get('content') == 'CardFocusFade$PARAM[zoom]'
        assert {i.get('content') for i in g.findall('include')} & {'LookCardFocus', 'LookCardFocusRing'}
    defs = includes()
    assert [i.get('content') for i in defs['CardFocusFadeFocus'].find('definition')] == ['FocusFade']
    assert [i.text for i in defs['CardFocusFadeConditional'].find('definition')] == ['FocusFadeVisible']


def test_both_looks_have_the_layers():
    """Confuse draws the same layers in its own textures."""
    nightcity = {el.get('name') for el in parse(ROOT / '1080i' / 'Includes_Look.xml').iter('include') if el.get('name')}
    confuse = {el.get('name') for el in parse(CONFUSE_LOOK).iter('include') if el.get('name')}
    for name in ('LookButtonPlate', 'LookButtonFillNoFocus', 'LookMenuPlate', 'LookMenuFill',
                 'LookTabPlate', 'LookTabFill'):
        assert name in nightcity and name in confuse, name


def test_lists_scroll_with_a_tween():
    """Every list that scrolls eases in the same way."""
    times = []
    for path in layout_files():
        for el in parse(path).iter('scrolltime'):
            if el.text.strip() != '0':
                times.append((path.name, el.text.strip(), el.get('tween')))
    assert len(times) >= 27
    assert [t for t in times if t[2] != 'quadratic'] == []
