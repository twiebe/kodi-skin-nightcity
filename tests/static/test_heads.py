"""Sizes and edges (DESIGN.md): every head, a Home page's hero and an info page's head, has the
same grid: art at 64, 116 and 290 wide, the text column at LookHeroLeft, the pills at
LookHeroPillsLeft and LookHeroPillsTop, the rows below at 619. Square art (music) is 290 by 290,
its pills stay on the poster's line. The music heads are read against the video info page."""
import pytest

from conftest import ROOT, parse
from navigation import load
from test_rows import GLOW

ART = 290
CONSTANTS = {c.get('name'): int(c.text) for c in parse(ROOT / '1080i' / 'Includes_Look.xml').iter('constant')
             if c.text.strip().isdigit()}


def number(text, el):
    value = CONSTANTS.get((text or '0').strip(), (text or '0').strip())
    assert str(value).lstrip('-').isdigit(), ('not a number', text, el.get('type'), el.get('id'))
    return int(value)


def offset(root, el):
    """Left and top of el in the window: its own and every group's above it added up."""
    parents = {child: parent for parent in root.iter() for child in parent}
    left = top = 0
    while el is not None and el is not root:
        if el.tag == 'control':
            assert parents.get(el) is None or parents[el].get('type') != 'grouplist', \
                'grouplists stack their controls: compute those apart'
            left += number(el.findtext('left'), el)
            top += number(el.findtext('top'), el)
        el = parents.get(el)
    return left, top


def control(root, cid):
    return next(c for c in root.iter('control') if c.get('id') == cid and c.get('type') in ('group', 'grouplist'))


def pills(root, cid):
    """Where the pills' grouplist cid is as you see it: the glow inside its rect."""
    left, top = offset(root, control(root, cid))
    return left + GLOW, top + GLOW


def cover(scope):
    """The group of the art at the head's corner, in the music heads the one with a mask."""
    groups = [g for g in scope.iter('control') if g.get('type') == 'group' and g.findtext('left') == '64'
              and g.findtext('top') == '116' and any('mask_' in (t.get('diffuse') or '') for t in g.iter('texture'))]
    assert groups, 'no cover'
    return groups[0]


def has(el, text):
    return any(text in (c.findtext('label') or '') or text in (c.findtext('texture') or '') for c in el.iter('control'))


def hero_scopes(layout=None):
    """The music hero's two blocks on Home, the spotlight and the follow hero, each the group that
    holds the cover and the text."""
    home = load('Home.xml', layout=layout) if layout else load('Home.xml')
    follow = control(home, '9303')
    spot = next(g for g in home.iter('control') if g.get('type') == 'group' and has(g, 'Container(9002).ListItem.Art(thumb)')
                and not has(g, 'ListItem.Property(Plot)') and g.find('control') is not None
                and not any(c is follow for c in g.iter('control'))
                and any(k.get('type') == 'group' and k.findtext('left') == '64' and has(k, 'Container(9002)') for k in g))
    return home, {'spotlight': spot, 'follow': follow}


HOME, SCOPES = hero_scopes()
INFO = load('DialogMusicInfo.xml')
VIDEO = load('DialogVideoInfo.xml')


def heads():
    return [('home ' + n, HOME, s, '9850') for n, s in SCOPES.items()] + [('info', INFO, INFO, '9000')]


@pytest.mark.parametrize('name,root,scope,pill', heads(), ids=[h[0] for h in heads()])
def test_the_cover_is_290_square_at_64_116(name, root, scope, pill):
    group = cover(scope)
    assert offset(root, group) == (64, 116)
    seen = 0
    for image in group.iter('control'):
        if image.get('type') == 'image' and image.findtext('width') in ('280', '290', '328', '338'):
            diffuse = ' '.join((t.get('diffuse') or '') + t.get('colordiffuse', '') for t in image.iter('texture'))
            size = (image.findtext('width'), image.findtext('height'))
            if 'mask_' in diffuse:
                seen += 1
                assert size == (str(ART), str(ART)) and 'mask_290x290.png' in diffuse, (size, diffuse)
            elif 'cut_glow' in diffuse:
                assert size == (str(ART + 48), str(ART + 48)), size
            elif 'ui/cut.png' in diffuse:
                assert size == (str(ART), str(ART)), size
    assert seen, 'no mask image seen'


@pytest.mark.parametrize('name,root,scope,pill', heads(), ids=[h[0] for h in heads()])
def test_the_text_column_starts_at_the_video_heads_left(name, root, scope, pill):
    art = list(cover(scope).iter('control'))
    column = [c for c in scope.iter('control') if c not in art and c.get('id') != pill and (
        c.get('type') in ('textbox', 'grouplist') or (c.get('type') == 'label' and (
            'UPPERCASE' in (c.findtext('label') or '') or 'ListItem.Rating' in (c.findtext('label') or ''))))]
    parents = {child: parent for parent in root.iter() for child in parent}

    def in_list(el):
        while el in parents:
            el = parents[el]
            if el.tag == 'control' and el.get('type') == 'grouplist':
                return True
        return False

    # the head's own text, right of the art: not the tags inside a grouplist, not the details on the right (left of
    # 1000 or more) nor the rows below
    column = [c for c in column if not in_list(c) and 64 + ART <= offset(root, c)[0] < 1000 and 100 <= offset(root, c)[1] < 480]
    assert len(column) >= 3, column
    left = CONSTANTS['LookHeroLeft']
    # a title's glitch layers stand 2 px either side of it, the title itself on the column
    wrong = [(c.get('type'), c.get('id'), offset(root, c)[0]) for c in column if offset(root, c)[0] not in (left - 2, left, left + 2)]
    assert not wrong, wrong
    assert {offset(root, c)[0] for c in column if c.get('type') != 'label' or c.get('id')} == {left}


@pytest.mark.parametrize('name,root,scope,pill', heads(), ids=[h[0] for h in heads()])
def test_the_pills_stand_where_the_video_heads_pills_do(name, root, scope, pill):
    assert pills(root, pill) == (394, 497)
    assert pills(root, pill) == pills(VIDEO, '9000') == (CONSTANTS['LookHeroPillsLeft'] + GLOW,
                                                         CONSTANTS['LookHeroPillsTop'] + GLOW)


def test_the_rows_of_the_music_info_page_start_where_the_video_info_pages_do():
    assert offset(INFO, control(INFO, '5400')) == offset(VIDEO, control(VIDEO, '5400')) == (0, 619)


def kickers(root):
    """The Kicker labels of the music heads on Home: 34 high, at the text column's left and top 116.
    Labels in a grouplist are not placed by offset(), so they are left out."""
    found = []
    for c in root.iter('control'):
        if c.get('type') != 'label' or c.findtext('height') != '34':
            continue
        try:
            if offset(root, c) == (CONSTANTS['LookHeroLeft'], 116):
                found.append(c)
        except AssertionError:
            pass
    return found


def test_the_music_kickers_end_where_they_did_before_the_head_grid():
    """The kicker is 1190 wide, not the Kicker include's 1200 default: its right edge stays at 1584."""
    found = [c for c in kickers(HOME) if 'Artist' in c.findtext('label') or 'MusicCardLine' in c.findtext('label')]
    assert len(found) == 2, found
    for c in found:
        assert offset(HOME, c)[0] + number(c.findtext('width'), c) == 1584, (c.get('id'), c.findtext('width'))


def test_the_music_info_rows_are_as_tall_as_the_video_info_rows():
    """The rows grouplist is 468 high on both info pages, the music one reached 1099 at 480."""
    assert control(INFO, '5400').findtext('height') == control(VIDEO, '5400').findtext('height') == '468'


def placed(root, el):
    try:
        offset(root, el)
    except AssertionError:
        return False
    return True


def test_the_music_heads_keep_their_text_off_the_cover_in_confuse_too(confuse_root, monkeypatch):
    """Confuse overrides LookHeroLeft, LookHeroPillsLeft and LookHeroPillsTop for its fanart hero: the
    music heads use literals (as DialogVideoInfo does), so their text stays right of the cover (64 to
    354) and the info page's pills end above its rows."""
    layout = confuse_root / '1080i'
    monkeypatch.setitem(CONSTANTS, 'LookHeroLeft', 112)
    monkeypatch.setitem(CONSTANTS, 'LookHeroPillsLeft', 102)
    monkeypatch.setitem(CONSTANTS, 'LookHeroPillsTop', 580)
    home, scopes = hero_scopes(layout)
    info = load('DialogMusicInfo.xml', layout=layout)
    for name, root, scope in [('home ' + n, home, s) for n, s in scopes.items()] + [('info', info, info)]:
        art = list(cover(scope).iter('control'))
        text = [c for c in scope.iter('control') if c not in art and c.get('type') in ('textbox', 'grouplist')
                and c.get('id') != '9000' and placed(root, c) and 100 <= offset(root, c)[1] < 480 and offset(root, c)[0] < 1000]
        assert text, name
        assert all(offset(root, c)[0] >= 64 + ART for c in text), (name, [offset(root, c) for c in text])
    left, top = offset(info, control(info, '9000'))
    assert left >= 64 + ART
    assert top + 74 <= offset(info, control(info, '5400'))[1]
