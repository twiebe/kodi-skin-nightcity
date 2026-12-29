"""Sizes and edges (DESIGN.md): every head, a Home page's hero and an info page's head, has the
same grid: the poster 290 by 435 at 64, 126, its bottom on the pills' visual bottom (561), the text
column at LookHeroLeft, the pills at LookHeroPillsLeft and LookHeroPillsTop, the rows below at 629.
Square art (music) is 290 by 290 with its top on the kicker's cap top (128), its pills stay on the
poster's line. The music heads are read against the video info page. The Music page's hero on Home
has the cover as high as the poster: 435 square at 64, 126, its text and pills right of it."""
import pytest
import xml.etree.ElementTree as ET

from conftest import ROOT, parse
from navigation import load
from test_rows import GLOW

ART = 290
POSTER = 435
HOME_ART = 435
# the Kicker's capitals start 12 under its label's top
CAP = 12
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
              and g.findtext('top') in ('126', '128') and any('mask_' in (t.get('diffuse') or '') for t in g.iter('texture'))]
    assert groups, 'no cover'
    return groups[0]


def has(el, text):
    return any(text in (c.findtext('label') or '') or text in (c.findtext('texture') or '') for c in el.iter('control'))


def hero_scopes():
    """The music hero's two blocks on Home, the spotlight and the follow hero, each the group that
    holds the cover and the text."""
    home = load('Home.xml')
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


def grid(name):
    """The art's size and top, the text column's and the pills' left constant of a head."""
    if name.startswith('home'):
        return HOME_ART, 126, 'LookMusicHeroLeft', 'LookMusicHeroPillsLeft'
    return ART, CONSTANTS['LookHeroKickerTop'] + CAP, 'LookHeroLeft', 'LookHeroPillsLeft'


@pytest.mark.parametrize('name,root,scope,pill', heads(), ids=[h[0] for h in heads()])
def test_the_cover_is_square_at_its_place(name, root, scope, pill):
    """The info page's square art has its top on the kicker's cap top (owner D5), not on the
    label's top. The Home hero's is as high as the poster, on its lines (126 to 561)."""
    art, top, left, _ = grid(name)
    group = cover(scope)
    assert offset(root, group) == (64, top)
    assert CONSTANTS[left] == 64 + art + 40
    seen = 0
    for image in group.iter('control'):
        if image.get('type') == 'image' and image.findtext('width') in {str(art), str(art + 38), str(art + 48)}:
            diffuse = ' '.join((t.get('diffuse') or '') + t.get('colordiffuse', '') for t in image.iter('texture'))
            size = (image.findtext('width'), image.findtext('height'))
            if 'mask_' in diffuse:
                seen += 1
                assert size == (str(art), str(art)) and 'mask_%dx%d.png' % (art, art) in diffuse, (size, diffuse)
            elif 'cut_glow' in diffuse:
                assert size == (str(art + 48), str(art + 48)), size
            elif 'ui/cut.png' in diffuse:
                assert size == (str(art), str(art)), size
    assert seen, 'no mask image seen'


def test_the_home_cover_ends_on_the_pills_visual_bottom():
    assert 126 + HOME_ART == pills_bottom() == 561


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
    art, _, left, _ = grid(name)
    column = [c for c in column if not in_list(c) and 64 + art <= offset(root, c)[0] < 1000 and 100 <= offset(root, c)[1] < 480]
    assert len(column) >= 3, column
    left = CONSTANTS[left]
    # a title's glitch layers stand 2 px either side of it, the title itself on the column
    wrong = [(c.get('type'), c.get('id'), offset(root, c)[0]) for c in column if offset(root, c)[0] not in (left - 2, left, left + 2)]
    assert not wrong, wrong
    assert {offset(root, c)[0] for c in column if c.get('type') != 'label' or c.get('id')} == {left}


@pytest.mark.parametrize('name,root,scope,pill', heads(), ids=[h[0] for h in heads()])
def test_the_pills_stand_under_the_text_column_on_the_video_heads_line(name, root, scope, pill):
    _, _, left, pills_left = grid(name)
    assert pills(root, pill) == (CONSTANTS[left], 507)
    assert pills(root, pill) == (CONSTANTS[pills_left] + GLOW, CONSTANTS['LookHeroPillsTop'] + GLOW)
    assert pills(root, pill)[1] == pills(VIDEO, '9000')[1]


def test_the_rows_of_the_music_info_page_start_where_the_video_info_pages_do():
    assert offset(INFO, control(INFO, '5400')) == offset(VIDEO, control(VIDEO, '5400')) == (0, 629)


def kickers(root):
    """The Kicker labels of the music heads on Home: 34 high, at the text column's left and top 116.
    Labels in a grouplist are not placed by offset(), so they are left out."""
    found = []
    for c in root.iter('control'):
        if c.get('type') != 'label' or c.findtext('height') != '34':
            continue
        try:
            if offset(root, c) == (CONSTANTS['LookMusicHeroLeft'], 116):
                found.append(c)
        except AssertionError:
            pass
    return found


def test_the_music_kickers_end_where_they_did_before_the_head_grid():
    """The kicker's right edge stays at 1584 (1190 wide at 394 then, 1045 at 539 beside the big cover)."""
    found = [c for c in kickers(HOME) if 'Artist' in c.findtext('label') or 'MusicCardLine' in c.findtext('label')]
    assert len(found) == 2, found
    for c in found:
        assert offset(HOME, c)[0] + number(c.findtext('width'), c) == 1584, (c.get('id'), c.findtext('width'))


def test_the_music_info_rows_are_as_tall_as_the_video_info_rows():
    """The rows grouplist is 468 high on both info pages, the music one reached 1099 at 480."""
    assert control(INFO, '5400').findtext('height') == control(VIDEO, '5400').findtext('height') == '468'


def test_the_music_player_head_follows_the_head_grid():
    """The player screen's cover is 290 square with the 290 mask at 64, its text column at LookHeroLeft
    (before: 280 wide, text at 384)."""
    player = load('MusicVisualisation.xml')
    block = control(player, '9100')
    group = next(g for g in block.findall('control') if g.get('type') == 'group' and any(
        'mask_' in (t.get('diffuse') or '') for t in g.iter('texture')))
    assert offset(player, group)[0] == 64
    kicker = next(c for c in block.iter('control') if c.get('id') == '9027')
    assert offset(player, group)[1] == offset(player, kicker)[1] + CAP   # art top on the kicker's cap top
    masks = [i for i in group.iter('control') if i.get('type') == 'image'
             and any('mask_' in (t.get('diffuse') or '') for t in i.iter('texture'))]
    assert masks and all((i.findtext('width'), i.findtext('height')) == (str(ART), str(ART)) for i in masks)
    assert all('mask_290x290.png' in t.get('diffuse') for i in masks for t in i.iter('texture'))
    glow = [i for i in group.iter('control') if i.get('type') == 'image' and 'cut_glow' in ET.tostring(i).decode()]
    assert all(i.findtext('width') == i.findtext('height') == str(ART + 48) for i in glow)
    column = [c for c in block.iter('control') if c.get('id') in ('9027', '9029', '9030')
              or c.findtext('label') == '$VAR[MusicPlayerLine]' or 'PlayerState' in (c.findtext('label') or '')]
    assert len(column) == 5, column
    xs = {c.get('id') or c.findtext('label'): offset(player, c)[0] for c in column}
    assert set(xs.values()) == {CONSTANTS['LookHeroLeft']}, xs
    # the seek line and the next track stay on the page edge
    bar = next(c for c in block.findall('control') if c.get('type') == 'group' and c.findtext('top') == '340')
    assert offset(player, bar)[0] == 64


def test_an_album_without_a_description_pulls_pills_and_rows_up_by_its_height():
    """No empty band under the head (owner D8): the description's three lines (116) are gone, so
    the pills and the rows below slide up as one by their height, on an album only."""
    height = 116
    pill_list, rows = control(INFO, '9000'), control(INFO, '5400')
    parents = {child: parent for parent in INFO.iter() for child in parent}
    group = parents[pill_list]
    assert group is parents[rows] and group.get('type') == 'group', 'pills and rows share one group'
    assert group.findtext('left') is None and group.findtext('top') is None, 'the group adds no offset'
    anim = next(a for a in group.findall('animation') if a.get('type') == 'Conditional')
    effect = anim.find('effect')
    assert (effect.get('type'), effect.get('start'), effect.get('end'), effect.get('time')) == \
        ('slide', '0,0', '0,-%d' % height, '0')
    cond = anim.get('condition')
    assert 'String.IsEqual(ListItem.DBType,album)' in cond
    for part in ('Album_Description', 'Artist_Description', 'ListItem.Comment'):
        assert 'String.IsEmpty(ListItem.Property(%s))' % part in cond or part == 'ListItem.Comment' and \
            'String.IsEmpty(ListItem.Comment)' in cond, part


def pills_bottom():
    """The pills' visual bottom: the row's rect less the glow under them."""
    return CONSTANTS['LookHeroPillsTop'] + 74 - GLOW


def poster_groups(name):
    """The groups at the head's corner that hold the 290 by 435 poster (the pages' heroes, HeroBody)
    or the person photo (a CutCard 435 high)."""
    found = []
    for g in parse(ROOT / '1080i' / name).iter('control'):
        if g.get('type') != 'group' or g.findtext('left') != '64':
            continue
        for inc in g.findall('include'):
            params = {p.get('name'): p.get('value') for p in inc.findall('param')}
            if inc.get('content') in ('LookHeroPoster', '$PARAM[posterlook]') or (
                    inc.get('content') == 'CutCard' and params.get('height') == str(POSTER)):
                found.append(g)
    return found


@pytest.mark.parametrize('name,least', [('Includes_Home.xml', 2), ('Includes_Sections.xml', 36), ('DialogVideoInfo.xml', 1)])
def test_the_poster_ends_on_the_pills_visual_bottom(name, least):
    """Owner D5: the poster and the person photo stay 290 by 435 and stand 10 lower, at 126: their
    bottom is the pills' visual bottom (561)."""
    groups = poster_groups(name)
    assert len(groups) >= least, len(groups)
    assert {g.findtext('top') for g in groups} == {'126'}
    assert 126 + POSTER == pills_bottom() == 561


def test_the_plot_keeps_three_lines_24_above_the_pills():
    """Owner D5: the plot keeps 3 lines (116 high from 367, its box a little deeper for what hangs
    under the last one); the pills' visual top is 24 under them."""
    assert (CONSTANTS['LookHeroPlotTop'], CONSTANTS['LookHeroPlotHeight']) == (367, 122)
    assert CONSTANTS['LookHeroPillsTop'] + GLOW - (367 + 116) == 24
    assert (CONSTANTS['LookHeroFocusTop'], CONSTANTS['LookHeroProgressTop'], CONSTANTS['LookPageRowsTop']) == (507, 579, 629)


def test_the_info_pages_literals_follow_the_constants():
    """The video info page sets the pills, the progress line and the rows by number: the same as
    the constants."""
    info = (ROOT / '1080i' / 'DialogVideoInfo.xml').read_text(encoding='utf-8')
    more = next(c for c in VIDEO.iter('control') if c.get('id') == '9006')
    assert offset(VIDEO, control(VIDEO, '9000')) == offset(VIDEO, more) == \
        (CONSTANTS['LookHeroPillsLeft'], CONSTANTS['LookHeroPillsTop'])
    assert info.count('<param name="top" value="%d"/>' % CONSTANTS['LookHeroProgressTop']) == 3
    assert offset(VIDEO, control(VIDEO, '5400'))[1] == CONSTANTS['LookPageRowsTop']


@pytest.mark.parametrize('slide', [0, 116], ids=['with description', 'without description'])
def test_no_track_row_of_the_album_page_crosses_the_screen_bottom(slide):
    """The tracks (5050) under the rows at 629: every row the panel draws, its last full one and the
    part of the next it clips, stays above 1080, with the description and without it (the pills and
    rows slid up by its height). A row is 60, its box 56 from 10 in (MusicTrackRow)."""
    panel = next(c for c in INFO.iter('control') if c.get('id') == '5050')
    item = int(panel.find('itemlayout').get('height'))
    rows_list, tracks = control(INFO, '5400'), control(INFO, '5410')
    # the tracks' group is the first in the rows grouplist: it stands at the grouplist's top
    assert rows_list.find('control') is tracks and tracks.findtext('top') is None
    top = offset(INFO, rows_list)[1] + int(panel.findtext('top')) - slide
    height = int(panel.findtext('height'))
    rows = height // item
    assert rows == 6, rows
    assert top + GLOW + (rows - 1) * item + 56 <= top + height <= 1080, (top, height)


def test_an_episode_has_its_first_aired_day_where_a_film_has_its_year():
    """HeroBody: the day where the library knows it, else the year, never both."""
    body = next(i for i in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('include') if i.get('name') == 'HeroBody')
    tags = {}
    for tag in body.iter('include'):
        if tag.get('content') == 'Tag':
            tags.update({tag.find("param[@name='label']").get('value'): tag.find("param[@name='visible']").get('value')})
    item = '$PARAM[item]'
    assert tags['$INFO[{}.Premiered]'.format(item)] == (
        'String.IsEqual({0}.DBType,episode) + !String.IsEmpty({0}.Premiered)'.format(item))
    assert tags['$INFO[{}.Year]'.format(item)] == (
        '!String.IsEmpty({0}.Year) + [!String.IsEqual({0}.DBType,episode) | String.IsEmpty({0}.Premiered)]'.format(item))
