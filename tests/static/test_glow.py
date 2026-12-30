"""A focused button or row glows like a focused card: a soft halo in its fill colour around the
fill (DESIGN.md, What the colours say).

Kodi draws a button's textures only inside the button, and a grouplist or a list clips what it
holds to its own rect. So a control that glows is GLOW px larger on each side and draws a padded
texture: the fill (or the outline when it has no focus) inset by GLOW, the halo in the margin.
A grouplist of such controls is GLOW px larger on each side too and puts them 2 * GLOW px
closer, so the visible pills and rows stay where they were."""
import xml.etree.ElementTree as ET

import pytest
from PIL import Image

from conftest import ROOT, layout_files, parse
from navigation import lit, with_look

GLOW = 10
UI = ROOT / 'media' / 'ui'
FOCUS = {'focus', 'accent', '$VAR[HomePagesFocusColor]'}
RAISED = 'ui/look/defaults/'
# the raised textures and their borders, all padded but the tile's plate, an image of its own
RAISED_BORDERS = {'button_in.apng': 22, 'button_out.apng': 22, 'button_plate.png': 22, 'row_in.apng': 22, 'row_fill.png': 22, 'tag_plate.png': 12, 'pill_fill.png': 22, 'pill_glow.png': 22, 'row_out.apng': 22, 'tile_glow.png': 26,
                  'record_in.apng': 22, 'tile_in.apng': 26, 'tile_out.apng': 26, 'tile_frame.png': 16}
# plain texture: its padded twin and the plain one's border
PADDED = {'ui/cut_fill.png': ('ui/cut_fill_glow.png', 16)}
PADDED_NAMES = ({padded for padded, _ in PADDED.values()}
                | {RAISED + name for name in RAISED_BORDERS if name != 'tile_frame.png'})
TEXTURE_TAGS = ('texture', 'texturefocus', 'texturenofocus', 'alttexturefocus', 'alttexturenofocus')

# Grouplists of glowing entries as they were before the glow: (left, top, width, height,
# itemgap). Now each is GLOW px further out on every side with the gap 2 * GLOW smaller.
# '#n' is the n-th grouplist of a file without id.
BEFORE = {
    ('AddonBrowser.xml', '9000'): ('1440', '100', '400', '600', '0'),
    ('Custom_1110_Library.xml', '5100'): ('1431', '719', '439', '334', '16'),
    ('Custom_1120_Onboarding.xml', '1140'): ('64', '758', '1352', '54', '24'),
    ('Custom_1180_News.xml', '1183'): ('40', '838', '1320', '54', '24'),
    ('Custom_1181_Update.xml', '1183'): ('40', '268', '1020', '54', '24'),
    ('Custom_1151_NextEpisode.xml', '1153'): ('856', '952', '1000', '54', '16'),
    ('Custom_1155_SkipSegment.xml', '1157'): ('856', '952', '1000', '54', '16'),
    ('DialogAddonInfo.xml', '9000'): ('40', '760', '1520', '54', '16'),
    ('DialogAddonSettings.xml', '3'): ('64', '84', '400', '720', '0'),
    ('DialogAddonSettings.xml', '5'): ('504', '84', '1080', '720', '0'),
    ('DialogAddonSettings.xml', '9002'): ('40', '0', '1320', '54', '24'),
    ('DialogConfirm.xml', '9000'): ('40', '336', '920', '54', '24'),
    ('DialogContextMenu.xml', '996'): ('64', '40', '640', 'auto', '0'),
    ('DialogKeyboard.xml', '9001'): ('40', '172', '1000', '54', '8'),
    ('DialogKeyboard.xml', '9002'): ('40', '232', '1000', '54', '8'),
    ('DialogKeyboard.xml', '9003'): ('40', '292', '1000', '54', '8'),
    ('DialogKeyboard.xml', '9004'): ('40', '352', '1000', '54', '8'),
    ('DialogKeyboard.xml', '9005'): ('40', '412', '1000', '54', '8'),
    ('DialogKeyboard.xml', '9006'): ('40', '482', '980', '54', '24'),
    ('DialogMediaSource.xml', '9000'): ('940', '84', '320', '400', '12'),
    ('DialogMediaSource.xml', '9001'): ('40', '676', '1220', '54', '24'),
    ('DialogMusicInfo.xml', '9000'): ('394', '507', '990', '54', '16'),
    ('DialogNumeric.xml', '9010'): ('40', '160', '400', '56', '20'),
    ('DialogNumeric.xml', '9011'): ('40', '228', '400', '56', '20'),
    ('DialogNumeric.xml', '9012'): ('40', '296', '400', '56', '20'),
    ('DialogNumeric.xml', '9013'): ('40', '364', '400', '56', '20'),
    ('DialogNumeric.xml', '9014'): ('480', '160', '180', '300', '20'),
    ('DialogPVRChannelManager.xml', '9001'): ('800', '84', '760', '500', '0'),
    ('DialogPVRChannelManager.xml', '9002'): ('40', '0', '1520', '54', '24'),
    ('DialogPVRGroupManager.xml', '9000'): ('1400', '144', '360', '312', '0'),
    ('DialogPVRGuideSearch.xml', '9001'): ('40', '84', '1320', '676', '0'),
    ('DialogPVRGuideSearch.xml', '9002'): ('40', '0', '1320', '54', '24'),
    ('DialogPVRInfo.xml', '9000'): ('40', '686', '1520', '54', '16'),
    ('MyPVRRecordings.xml', '9070'): ('1431', '746', '439', '264', '16'),
    ('DialogSelect.xml', '9001'): ('40', '740', '1020', '54', '24'),
    # Kodi's list and the jump back picks flow in 9098, so the picks follow however many rows Kodi adds
    ('DialogSettings.xml', '9098'): ('40', '84', '1320', '600', '20'),
    ('DialogSettings.xml', '5'): (None, None, '1320', '600', '0'),
    ('DialogSettings.xml', '9002'): ('40', '0', '1320', '54', '24'),
    ('DialogSettings.xml', '9100'): (None, '31', '1320', '104', '0'),
    ('DialogSubtitles.xml', '9003'): ('40', '734', '420', '52', None),
    ('DialogVideoInfo.xml', '9000'): ('394', '507', '1452', '54', '16'),
    ('DialogVideoManager.xml', '9000'): ('1040', '106', '320', '600', '12'),
    ('EventLog.xml', '9000'): ('1440', '100', '400', '600', '0'),
    ('FileBrowser.xml', '9000'): ('40', '820', '1320', '54', '24'),
    ('Includes_Home.xml', '#3'): ('394', '507', '1400', '54', '16'),
    ('Includes_Home.xml', '#4'): ('394', '507', '1400', '54', '16'),
    ('Includes_Home.xml', '9100'): ('-8', '22', '1500', '44', '0'),
    ('Includes_Music.xml', '9850'): ('539', '507', '1245', '54', '16'),
    ('Includes_MusicVideos.xml', '9950'): ('877', '507', '969', '54', '16'),
    ('Includes_Tv.xml', '8850'): ('877', '507', '969', '54', '16'),
    ('Includes_Player.xml', '#2'): ('12', '56', '576', '364', '0'),
    ('Includes_Settings.xml', '$PARAM[id]'): ('560', '100', '1240', '$PARAM[height]', '0'),
    ('MusicOSD.xml', '600'): ('64', '590', '1000', '54', '16'),
    ('MusicOSD.xml', '620'): ('1056', '590', '800', '54', '16'),
    ('MyMusicNav.xml', '9060'): ('1431', '760', '439', '264', '16'),  # like 9070 in MyVideoNav
    ('MyVideoNav.xml', '9060'): ('1431', '760', '439', '264', '16'),  # like 9060 in MyMusicNav
    ('MyVideoNav.xml', '9070'): ('1431', '719', '439', '334', '16'),  # the library's menu (1110 5100)
    ('Settings.xml', '9200'): ('64', '90', '520', '900', '0'),
    ('SettingsCategory.xml', '3'): ('120', '100', '400', '840', '0'),
    ('SettingsCategory.xml', '5'): ('560', '100', '1240', '800', '0'),
    ('SettingsCategory.xml', '9003'): ('120', '960', '400', '52', None),
    ('SettingsProfile.xml', '9000'): ('1200', '100', '600', '200', '0'),
    ('SettingsSystemInfo.xml', '9000'): ('120', '100', '400', '700', '0'),
    ('SkinSettings.xml', '9000'): ('120', '100', '400', '840', '0'),
    ('SmartPlaylistEditor.xml', '9001'): ('40', '84', '860', '420', '0'),
    ('SmartPlaylistEditor.xml', '9002'): ('940', '84', '420', '760', '12'),
    ('SmartPlaylistRule.xml', '9001'): ('40', '84', '920', '200', '0'),
    ('SmartPlaylistRule.xml', '9000'): ('40', '360', '920', '54', '24'),
    ('VideoOSD.xml', '600'): ('64', '952', '743', '54', '16'),
    ('VideoOSD.xml', '620'): ('827', '952', '1029', '54', '16'),
    ('VideoOSDBookmarks.xml', '9000'): ('836', '454', '1000', '54', '12'),
}
# The top line of Home only grows up and down: its entries keep their widths and gap (a glow
# image in the icon's group, the pill of what plays moved by its own left, HomeTop)
TALLER = {('Includes_Home.xml', '9190'): ('64', '22', '1792', '44', '16')}


def grouplists():
    """{(file, id or '#n'): grouplist}"""
    found = {}
    for path in layout_files():
        n = 0
        for el in parse(path).iter('control'):
            if el.get('type') == 'grouplist':
                n += 1
                found[(path.name, el.get('id') or '#{}'.format(n))] = el
    return found


def definitions():
    defs = {}
    for path in layout_files():
        for el in parse(path).iter('include'):
            if el.get('name'):
                defs[el.get('name')] = el
    return defs


def holds_padded(el, defs, depth=0):
    """Whether el draws a padded texture, through its includes; not into lists and grouplists,
    which clip their own content."""
    if depth > 12:
        return False
    for child in el:
        if child.tag == 'control' and child.get('type') in ('list', 'panel', 'grouplist', 'fixedlist', 'wraplist'):
            continue
        if child.tag in TEXTURE_TAGS and (child.text or '').strip() in PADDED_NAMES:
            return True
        if child.tag == 'include' and not child.get('name'):
            name = child.get('content') or (child.text or '').strip()
            if name in defs and holds_padded(defs[name], defs, depth + 1):
                return True
        if holds_padded(child, defs, depth + 1):
            return True
    return False


def _value(el, tag):
    """el's tag, or with the key hints shown the one of its HintRoomLeft or HintRoomWidth"""
    if el.find(tag) is not None:
        return el.findtext(tag)
    room = next((i for i in el.findall('include') if i.get('content') == 'HintRoom' + tag.capitalize()), None)
    return None if room is None else next(p.get('value') for p in room.findall('param') if p.get('name') == 'on')


def geometry(el):
    look = {c.get('name'): c.text for c in parse(ROOT / '1080i' / 'Includes_Look.xml').iter('constant')}
    return tuple(look.get(_value(el, k), _value(el, k)) for k in ('left', 'top', 'width', 'height', 'itemgap'))


def grown(before):
    def out(value, by):
        return value if value is None or not value.lstrip('-').isdigit() else str(int(value) + by)
    left, top, width, height, gap = before
    return (out(left, -GLOW), out(top, -GLOW), out(width, 2 * GLOW), out(height, 2 * GLOW), out(gap, -2 * GLOW))


def textures(path):
    """(tag, texture, border) of every texture in a layout file, include params with a texture
    and a colour as well, with what the file takes from Includes_Look.xml in place."""
    root = with_look(parse(path))
    for el in root.iter():
        if el.tag in TEXTURE_TAGS:
            yield el.tag, (el.text or '').strip(), el.get('border'), el.get('colordiffuse')
    for inc in root.iter('include'):
        args = {p.get('name'): p.get('value') for p in inc.findall('param')}
        if 'texture' in args and 'color' in args:
            yield 'param', args['texture'], None, args['color']


def test_focus_fills_glow():
    """No fill in a focus colour without its glow: the focused button, row, tile and pill all
    take the padded fill."""
    plain = [(path.name, tag, texture) for path in layout_files() for tag, texture, _, color in textures(path)
             if texture in ('ui/cut_btn_fill.png', 'ui/cut_fill.png') and color in FOCUS]
    assert plain == []
    glowing = [path.name for path in layout_files() for _, texture, _, color in textures(path)
               if (texture or '').startswith(RAISED) and texture.endswith('_in.apng')]
    assert len(glowing) >= 30


def test_padded_textures_have_a_wider_border():
    """The margin is part of the texture's border, so the corner keeps its size."""
    border = {padded: str(plain + GLOW) for padded, plain in PADDED.values()}
    border.update({RAISED + name: str(size) for name, size in RAISED_BORDERS.items()})
    bad = [(path.name, texture, b) for path in layout_files() for tag, texture, b, _ in textures(path)
           if tag != 'param' and texture in border and b != border[texture]]
    assert bad == []


def test_padded_controls_have_no_plain_texture():
    """A control that grows by the margin draws its outline and alternative textures with the
    same margin: a plain outline would stand GLOW px off the fill."""
    bad = []
    for path in layout_files():
        for control in with_look(parse(path)).iter('control'):
            names = {(el.text or '').strip() for el in control if el.tag in TEXTURE_TAGS}
            if names & PADDED_NAMES and names & set(PADDED):
                bad.append((path.name, control.get('id'), sorted(names)))
    assert bad == []


@pytest.mark.parametrize('plain', sorted(PADDED))
def test_padded_textures_are_the_plain_ones_inset(plain):
    padded, _ = PADDED[plain]
    small = Image.open(ROOT / 'media' / plain).convert('RGBA')
    big = Image.open(ROOT / 'media' / padded).convert('RGBA')
    assert big.size == (small.width + 2 * GLOW, small.height + 2 * GLOW)
    inner = big.crop((GLOW, GLOW, GLOW + small.width, GLOW + small.height)).getchannel('A')
    alpha = small.getchannel('A')
    # the shape itself: where the plain texture is opaque, the padded one is too
    assert all(b == 255 for a, b in zip(alpha.tobytes(), inner.tobytes()) if a == 255)
    edge = big.getchannel('A')
    mid = big.height // 2
    if 'fill' in plain:
        # a halo next to the fill, fading out to the edge of the margin; about half the fill's
        # alpha next to it (the user asked for a stronger glow than the first 0.45)
        assert 100 <= edge.getpixel((GLOW - 1, mid)) <= 160
        assert edge.getpixel((0, mid)) < 16
    else:
        assert edge.getpixel((GLOW - 1, mid)) == 0


def test_grouplists_of_glowing_entries_keep_them_in_place():
    lists, defs = grouplists(), definitions()
    for key, before in BEFORE.items():
        assert geometry(lists[key]) == grown(before), key
    for key, before in TALLER.items():
        left, top, width, height, gap = before
        assert geometry(lists[key]) == (left, str(int(top) - GLOW), width, str(int(height) + 2 * GLOW), gap)
    # every grouplist of padded entries is one of them
    holding = {key for key, el in lists.items() if holds_padded(el, defs)}
    assert holding - set(BEFORE) - set(TALLER) == set()


def control_of(name):
    return with_look(definitions()[name]).find('.//control')


def test_pills_grow_by_the_margin():
    """Visible pill sizes as before (54 and 44 px high, text inset 24 and 16), now with the
    margin around them."""
    pill = control_of('PillButton')
    params = {p.get('name'): p.get('default') for p in definitions()['PillButton'].findall('param')}
    assert pill.findtext('height') == '$PARAM[height]'
    assert params['height'] == str(54 + 2 * GLOW)
    assert params['textoffsetx'] == str(24 + GLOW)
    menu = control_of('MenuButton')
    assert (menu.findtext('height'), menu.findtext('textoffsetx')) == (str(44 + 2 * GLOW), str(16 + GLOW))
    row = control_of('ListButton')
    assert (row.findtext('height'), row.findtext('textoffsetx')) == (str(52 + 2 * GLOW), str(20 + GLOW))
    look = with_look(definitions()['SpotlightPillLook']).find('definition')
    assert (look.findtext('height'), look.findtext('textoffsetx')) == (str(54 + 2 * GLOW), str(24 + GLOW))


def test_more_pill_list_grows_by_the_margin():
    """The … pill of the info page is a one-item list in the button row: as large as a padded
    pill, so it sits in the row like the others."""
    more = next(c for c in parse(ROOT / '1080i' / 'DialogVideoInfo.xml').iter('control') if c.get('id') == '9003')
    assert (more.findtext('width'), more.findtext('height')) == (str(96 + 2 * GLOW), str(54 + 2 * GLOW))
    for layout in more.findall('itemlayout') + more.findall('focusedlayout'):
        assert (layout.get('width'), layout.get('height')) == (str(96 + 2 * GLOW), str(54 + 2 * GLOW))


# Lists and panels whose focused item glows clip it at their own rect: they reach GLOW px past
# their items on every side, and their layouts draw their items GLOW px further in, so the items
# stay where they were. Old rects (left, top, width, height):
CONTAINERS = {
    # 5050: six rows of 60 (360), so the last stays on the screen under the rows at 629 (test_heads.py)
    ('DialogMusicInfo.xml', '5050'): (40, 48, 1840, 360),
    ('DialogSubtitles.xml', '150'): (40, 106, 420, 600),
    ('DialogSubtitles.xml', '120'): (500, 106, 1060, 680),
    ('DialogVideoManager.xml', '50'): (40, 106, 960, 560),
    ('Includes_Home.xml', '9601'): (40, 44, 1880, 240),
    ('Includes_Home.xml', '1220'): (40, 336, 576, 292),
    ('Includes_Home.xml', '1230'): (40, 680, 384, 76),
    ('Includes_Player.xml', '$PARAM[id]'): (0, 56, 600, 416),
    ('MusicOSD.xml', '701'): (64, 44, 1792, 336),
    ('Includes_Pvr.xml', '50'): (120, 150, 1240, 840),
    ('Includes_Pvr.xml', '11'): (40, 100, 584, 840),
    ('MyMusicNav.xml', '50'): (120, 128, 1240, 896),
    ('MyVideoNav.xml', '50'): (50, 128, 1348, 896),
}
# a container wider than its plain rows: MyVideoNav's list is as wide as the library's for the
# library's rows (LibraryRow, conditional layouts), its plain row 70 px further in
PLAIN_INSET = {('MyVideoNav.xml', '50'): 70}


def _container(name, cid):
    return next(c for c in parse(ROOT / '1080i' / name).iter('control')
                if c.get('id') == cid and c.get('type') in ('list', 'panel'))


def _inset(layout, extra=0):
    """The layout holds one group, GLOW px in (and EXTRA px more from the left)."""
    kids = lit(layout).findall('control')
    return len(kids) == 1 and kids[0].get('type') == 'group' and \
        (kids[0].findtext('left'), kids[0].findtext('top')) == (str(GLOW + extra), str(GLOW))


def _plain(container, tag):
    """The layout a container draws its items with when no conditional one holds."""
    return next(el for el in container.findall(tag) if el.get('condition') is None)


def test_glowing_containers_reach_past_their_items():
    for (name, cid), (left, top, width, height) in CONTAINERS.items():
        c = _container(name, cid)
        rect = tuple(c.findtext(k) for k in ('left', 'top', 'width', 'height'))
        assert rect == tuple(str(v) for v in (left - GLOW, top - GLOW, width + 2 * GLOW, height + 2 * GLOW)), (name, cid)
        for tag in ('itemlayout', 'focusedlayout'):
            assert _inset(_plain(c, tag), PLAIN_INSET.get((name, cid), 0)), (name, cid, tag)
            # a grown container shows no more items than before (Kodi counts whole items)
            size = int(_plain(c, tag).get('height' if (c.findtext('orientation') or 'vertical') == 'vertical' else 'width'))
            span = height if (c.findtext('orientation') or 'vertical') == 'vertical' else width
            assert (span + 2 * GLOW) // size == span // size, (name, cid)


# DialogList callers whose list takes the focus, by old rect (left, top, width, height): the list
# reaches past its rows (rowwidth is the row, inset draws it GLOW px in); where 20 px more would
# fit one more row, only as much as keeps the rows per page.
DIALOG_LISTS = {
    ('AddonBrowser.xml', '50'): (120, 100, 1240, 920),
    ('DialogMediaSource.xml', '10'): (40, 84, 860, 400),
    ('DialogSelect.xml', '3'): (40, 84, 1020, 624),
    ('DialogSelect.xml', '6'): (40, 84, 1020, 624),
    ('EventLog.xml', '50'): (120, 100, 1240, 780),
    ('FileBrowser.xml', '450'): (40, 140, 1320, 624),
    ('FileManager.xml', '20'): (120, 140, 820, 780),
    ('FileManager.xml', '21'): (980, 140, 820, 780),
    ('SettingsProfile.xml', '2'): (120, 100, 1000, 800),
    ('SmartPlaylistEditor.xml', '10'): (40, 520, 860, 320),
}
ROW = 52


def _dialog_list_params(name, cid):
    for inc in parse(ROOT / '1080i' / name).iter('include'):
        params = {x.get('name'): x.get('value') for x in inc.findall('param')}
        if inc.get('content') == 'DialogList' and params.get('id') == cid:
            return params
    raise AssertionError((name, cid))


def test_dialog_list_reaches_past_its_rows():
    inc = next(i for i in parse(ROOT / '1080i' / 'Includes_Dialogs.xml').iter('include') if i.get('name') == 'DialogList')
    lst = inc.find('definition/control')
    for tag in ('itemlayout', 'focusedlayout'):
        layout = lst.find(tag)
        assert layout.get('width') == '$PARAM[rowwidth]', tag
        kids = lit(layout).findall('control')
        assert len(kids) == 1 and [kids[0].findtext('left'), kids[0].findtext('top')] == ['$PARAM[inset]'] * 2, tag
    for (name, cid), (left, top, width, height) in DIALOG_LISTS.items():
        params = _dialog_list_params(name, cid)
        grown = height + 2 * GLOW
        if grown // ROW != height // ROW:
            grown = (height // ROW + 1) * ROW - 1
        assert (params['left'], params['top'], params['width'], params['height']) == \
            tuple(str(v) for v in (left - GLOW, top - GLOW, width + 2 * GLOW, grown)), (name, cid)
        assert (params['rowwidth'], params['inset']) == (str(width), str(GLOW)), (name, cid)
        # the last row of a page and its glow still fit
        assert GLOW + (height // ROW) * ROW + GLOW <= grown, (name, cid)


def test_card_glow_as_strong_as_the_buttons():
    """The focused card's glow matches the buttons' (fill_glow): coloured with the full focus
    colour, its strength in the texture, about as strong next to the card as a button's halo
    next to the button (alpha ~130), fading out over the card's wider margin (24 px)."""
    inc = with_look(definitions()['CutCard'])
    glow = next(t for t in inc.iter('texture') if (t.text or '').strip() == 'ui/cut_glow.png')
    assert glow.get('colordiffuse') == 'focus'
    alpha = Image.open(ROOT / 'media' / 'ui' / 'cut_glow.png').getchannel('A')
    mid = alpha.height // 2
    assert 100 <= alpha.getpixel((24, mid)) <= 160  # at the card's edge
    assert alpha.getpixel((0, mid)) < 16  # faded out at the margin's edge


# MyVideoNav's poster panel 51: its cards keep their place on the screen, the panel reaches past
# the glow of its focused card, zoomed (LookCardFocusZoom 106 about the card's centre; the glow
# 24 px round the card): the last column's ran 28 px past the panel's right edge, where Kodi cut
# it off. Per layout: item size, card size, card's place on the screen.
POSTER_PANEL_CARDS = {
    None: ((228, 340), (200, 300), (64, 108)),
    'Container.Content(musicvideos)': ((456, 332), (400, 225), (68, 108)),
}


def test_poster_panel_shows_the_whole_glow():
    panel = _container('MyVideoNav.xml', '51')
    left, top, width, height = (int(panel.findtext(k)) for k in ('left', 'top', 'width', 'height'))
    for condition, ((iw, ih), (cw, ch), (x, y)) in POSTER_PANEL_CARDS.items():
        for tag in ('itemlayout', 'focusedlayout'):
            layout = next(el for el in panel.findall(tag) if el.get('condition') == condition)
            group = layout.find('control')
            assert (left + int(group.findtext('left')), top + int(group.findtext('top'))) == (x, y), (condition, tag)
        # as many columns and rows as before (Kodi counts whole items)
        assert width // iw == 1368 // iw and height // ih == 996 // ih, condition
        columns = width // iw
        half_w, half_h = 1.06 * (cw + 48) / 2, 1.06 * (ch + 48) / 2
        first_cx, last_cx, cy = x + cw / 2, x + (columns - 1) * iw + cw / 2, y + ch / 2
        assert left <= first_cx - half_w and last_cx + half_w <= left + width, condition
        assert top <= cy - half_h, condition


def test_library_posters_show_the_whole_glow_under_the_title():
    """The library's posters (Custom_1110_Library.xml 5000): the glow of the last column reached
    28 px past the panel, cut off before the title and plot at 1431. The panel reaches under
    them; its left and top stay, so the posters and the rows of its list stay where they were."""
    panel = _container('Custom_1110_Library.xml', '5000')
    left, top, width = (int(panel.findtext(k)) for k in ('left', 'top', 'width'))
    assert (left, top) == (40, 84)
    assert width // 228 == 6 and width // 1368 == 1
    last_cx = left + 24 + 5 * 228 + 100
    assert last_cx + 1.06 * 124 <= left + width
