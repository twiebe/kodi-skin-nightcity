"""Focus fades: the highlight of what takes the focus (fill, frame, glow) fades in, the one it
leaves fades out; text never fades or moves (Includes_Base.xml, FocusFade).

Kodi fades a control with everything it draws, a button's label too. So the highlight is a layer
of its own: an image of a list's focused layout (Kodi draws the layout it left while its Unfocus
animation runs, GUIBaseContainer.cpp)."""
import pytest

from conftest import ROOT, layout_files, parse, window_files
from navigation import load

CONFUSE_LOOK = ROOT / 'skins' / 'confuse' / '1080i' / 'Includes_Look.xml'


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
    for name in ('FocusFade', 'FocusFadeVisible', 'FocusFadeFill'):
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


def test_text_swaps_in_one_frame():
    """The dark text over a fill in a focused layout and its light stand-in switch with no fade."""
    defs = includes()
    for name in ('FocusFadeTextIn', 'FocusFadeTextOut'):
        (anim,) = defs[name].iter('animation')
        assert anim.get('time') == '0' and anim.get('start') == anim.get('end') == '0', name


TEXT_CONTROLS = ('label', 'fadelabel', 'textbox', 'button', 'togglebutton', 'radiobutton', 'edit')


@pytest.mark.parametrize('name', [p.name for p in window_files()])
def test_text_never_fades_with_the_focus(name):
    """A label only swaps with the focus, in one frame."""
    window = load(name)
    for control in window.iter('control'):
        if control.get('type') not in TEXT_CONTROLS:
            continue
        for anim in control.findall('animation'):
            kind = (anim.get('type') or anim.text or '').strip()
            if kind in ('Focus', 'Unfocus'):
                assert anim.get('time') == '0', (name, control.get('id'), kind)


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


def test_lists_scroll_with_a_tween():
    """Every list that scrolls eases in the same way."""
    times = []
    for path in layout_files():
        for el in parse(path).iter('scrolltime'):
            if el.text.strip() != '0':
                times.append((path.name, el.text.strip(), el.get('tween')))
    assert len(times) >= 27
    assert [t for t in times if t[2] != 'quadratic'] == []
