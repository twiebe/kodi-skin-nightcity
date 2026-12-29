"""Lists and rows wrap round (DESIGN.md Navigation): every list, column and row wraps on the axis
it moves along, the last item to the first and the first to the last, scrolling ones too.

Kodi wraps a container or a grouplist on its own (CGUIBaseContainer::OnUp and the like,
CGUIControlGroupList::AddControl) where its action on that side is unset or leads to itself; a
`noop` or another target stops it there. So a list or row wraps here where none of its actions
on its axis leads elsewhere."""
import pytest

from conftest import window_files
from navigation import load

CONTAINERS = {'list', 'panel', 'wraplist', 'fixedlist', 'grouplist'}

# (window, id): the sides that do not wrap, and why. Everything else wraps.
NOT_WRAPPED = {
    # the library's grids wrap with the column kept; a single row of posters stays (test_list_wrap)
    ('Custom_1110_Library.xml', '5000'): {'onup'},
    ('MyMusicNav.xml', '51'): {'onup'},
    ('MyVideoNav.xml', '51'): {'onup'},
    # the tour's pages are a sequence with a first and a last page, its buttons with them
    ('Custom_1120_Onboarding.xml', '1121'): {'onleft', 'onright'},
    ('Custom_1120_Onboarding.xml', '1140'): {'onleft', 'onright'},
    # live TV: Up from the first row is the tabs, Down wraps
    ('MyPVRChannels.xml', '50'): {'onup'},
    ('MyPVRRecordings.xml', '50'): {'onup'},
    ('MyPVRTimers.xml', '50'): {'onup'},
    ('MyPVRSearch.xml', '50'): {'onup'},
    # the quick menu's tiles: Up and Down are its levels (the icon, the links)
    ('Custom_1170_QuickMenu.xml', '1220'): {'onup', 'ondown'},
    ('Home.xml', '1220'): {'onup', 'ondown'},
    # a page's column of rows: Up and Down are its levels (Home: Down on the last row does nothing)
    ('Home.xml', '9210'): {'onup', 'ondown'},
    ('Home.xml', '9410'): {'onup', 'ondown'},
    ('Home.xml', '9510'): {'onup', 'ondown'},
    ('Home.xml', '9610'): {'onup', 'ondown'},
    ('Home.xml', '9710'): {'onup', 'ondown'},
    ('Home.xml', '9810'): {'onup', 'ondown'},
    ('Home.xml', '9910'): {'onup', 'ondown'},
    ('Home.xml', '8810'): {'onup', 'ondown'},
    ('DialogMusicInfo.xml', '5400'): {'onup', 'ondown'},
    # the tracks of a music info page and the album queue of the music OSD: the column of the
    # page, Up leaves it for the buttons above, Down goes to the row below or nowhere
    ('DialogMusicInfo.xml', '5050'): {'onup', 'ondown'},
    ('MusicOSD.xml', '701'): {'onup', 'ondown'},
    # the spotlight's data lists hand their keys to its buttons, whose ends step the title
    ('Home.xml', '9000'): {'onleft', 'onright'},
    ('Home.xml', '9001'): {'onleft', 'onright'},
    ('Home.xml', '9002'): {'onleft', 'onright'},
    ('Home.xml', '9003'): {'onleft', 'onright'},
    ('Home.xml', '9005'): {'onleft', 'onright'},
    ('Home.xml', '8800'): {'onleft', 'onright'},
    ('Home.xml', '9010'): {'onleft', 'onright'},
    ('Home.xml', '9011'): {'onleft', 'onright'},
    ('Home.xml', '9012'): {'onleft', 'onright'},
    ('Home.xml', '9551'): {'onleft', 'onright'},
    ('Home.xml', '9552'): {'onleft', 'onright'},
    ('Home.xml', '9553'): {'onleft', 'onright'},
    ('Home.xml', '9850'): {'onleft', 'onright'},
    ('Home.xml', '9950'): {'onleft', 'onright'},
    ('Home.xml', '8850'): {'onleft', 'onright'},
    # Home's top line wraps round over the quick menu's icon, outside the menu's grouplist
    ('Home.xml', '9100'): {'onleft', 'onright'},
    ('Home.xml', '9190'): {'onleft', 'onright'},
    # the player's controls: one ring over both rows (and the music player's)
    ('MusicOSD.xml', '600'): {'onleft', 'onright'},
    ('MusicOSD.xml', '620'): {'onleft', 'onright'},
    ('VideoOSD.xml', '600'): {'onleft', 'onright'},
    ('VideoOSD.xml', '620'): {'onleft', 'onright'},
    # the skin settings' rows wrap through their rows' own Up and Down (test_settings_wrap.py)
    ('SkinSettings.xml', '200'): {'onup', 'ondown'},
    ('SkinSettings.xml', '300'): {'onup', 'ondown'},
    ('SkinSettings.xml', '400'): {'onup', 'ondown'},
    ('SkinSettings.xml', '1400'): {'onup', 'ondown'},
    ('SkinSettings.xml', '500'): {'onup', 'ondown'},
    ('SkinSettings.xml', '700'): {'onup', 'ondown'},
    ('SkinSettings.xml', '800'): {'onup', 'ondown'},
    ('SkinSettings.xml', '900'): {'onup', 'ondown'},
    # an invisible list on the button row that hands every key back to its pill
    ('DialogVideoInfo.xml', '9006'): {'onup', 'ondown'},
    # key pads keep their layout
    ('DialogNumeric.xml', '9010'): {'onright'},
    ('DialogNumeric.xml', '9011'): {'onright'},
    ('DialogNumeric.xml', '9012'): {'onright'},
    ('DialogNumeric.xml', '9013'): {'onright'},
    ('DialogNumeric.xml', '9014'): {'onup', 'ondown'},
    # buttons under a list close its round, the list's ends lead to them (test_button_round.py)
    ('DialogAddonSettings.xml', '5'): {'onup', 'ondown'},
    ('DialogMediaSource.xml', '10'): {'onup', 'ondown'},
    ('DialogPVRChannelManager.xml', '9001'): {'onup', 'ondown'},
    ('DialogPVRGuideSearch.xml', '9001'): {'onup', 'ondown'},
    ('DialogSelect.xml', '3'): {'onup', 'ondown'},
    ('DialogSelect.xml', '6'): {'onup', 'ondown'},
    ('DialogSettings.xml', '9098'): {'onup', 'ondown'},
    ('DialogSettings.xml', '9100'): {'onup', 'ondown'},
    ('DialogSubtitles.xml', '150'): {'onup', 'ondown'},
    ('DialogSubtitles.xml', '9003'): {'onup', 'ondown'},
    ('FileBrowser.xml', '450'): {'onup', 'ondown'},
    ('FileBrowser.xml', '451'): {'onup', 'ondown'},
    ('SettingsCategory.xml', '3'): {'onup', 'ondown'},
    ('SettingsCategory.xml', '9003'): {'onup', 'ondown'},
    ('SmartPlaylistRule.xml', '9001'): {'onup', 'ondown'},
    # the media source's buttons beside its paths, the player's panels and the playlist editor:
    # their own steps
    ('DialogMediaSource.xml', '9000'): {'ondown'},
    ('SmartPlaylistEditor.xml', '10'): {'onup'},
    ('SmartPlaylistEditor.xml', '9001'): {'ondown'},
    ('VideoOSD.xml', '651'): {'ondown'},
    ('VideoOSD.xml', '652'): {'ondown'},
    ('VideoOSD.xml', None): {'onup', 'ondown'},
}


def axis(control):
    vertical = (control.findtext('orientation') or 'vertical').strip() == 'vertical'
    return ('onup', 'ondown') if vertical else ('onleft', 'onright')


def stops(control, side):
    """True where Kodi does not wrap `control` on `side`: an action there leads elsewhere."""
    return any((a.text or '').strip() != control.get('id') for a in control.findall(side))


def stopped_sides(name, skin=None):
    out = {}
    for c in load(name, skin).iter('control'):
        if c.get('type') in CONTAINERS:
            sides = {side for side in axis(c) if stops(c, side)}
            if sides:
                out[(name, c.get('id'))] = sides
    return out


@pytest.mark.parametrize('name', [p.name for p in window_files()])
def test_every_list_and_row_wraps_on_its_axis(name):
    stopped = stopped_sides(name)
    unexpected = {key: sides - NOT_WRAPPED.get(key, set()) for key, sides in stopped.items()}
    assert {k: v for k, v in unexpected.items() if v} == {}


def test_the_exceptions_are_still_there():
    """An exception that wraps by now (or is gone) leaves the list."""
    names = {name for name, _ in NOT_WRAPPED}
    found = {}
    for name in names:
        found.update(stopped_sides(name))
    for key, sides in NOT_WRAPPED.items():
        assert sides <= found.get(key, set()), key


def _controls(name, skin=None):
    return {c.get('id'): c for c in load(name, skin).iter('control') if c.get('id')}


def test_genre_tabs_wrap():
    """The genre tabs of a genre row (GenreTabs): Left on the first goes to the picker, Right on
    the picker to the first, on every page."""
    controls = _controls('Home.xml')
    for cid in ('9430', '9830', '9930'):
        assert not stops(controls[cid], 'onleft') and not stops(controls[cid], 'onright'), cid


def test_quick_menu_tiles_wrap_along_their_rows():
    """The tiles are a panel of rows: Left and Right wrap within a row (Kodi's panel wraps the
    row where nothing else is set); Up and Down stay its levels."""
    for name in ('Home.xml', 'Custom_1170_QuickMenu.xml'):
        tiles = _controls(name)['1220']
        assert not stops(tiles, 'onleft') and not stops(tiles, 'onright'), name
        assert [tiles.findtext(d) for d in ('onup', 'ondown')] == ['1210', '1230']


def test_card_rows_wrap():
    """The card rows of the pages set nothing on Left and Right: Kodi wraps them."""
    window = load('Home.xml')
    rows = [c for c in window.iter('control') if c.get('type') == 'list' and c.get('id', '').isdigit()
            and 9200 <= int(c.get('id')) < 10000 and axis(c) == ('onleft', 'onright')]
    spotlight = {'9000', '9001', '9002', '9003', '9005', '9010', '9011', '9012', '9551', '9552', '9553'}
    assert len([c for c in rows if c.get('id') not in spotlight]) > 10
    for c in rows:
        if c.get('id') not in spotlight:
            assert not stops(c, 'onleft') and not stops(c, 'onright'), c.get('id')


def test_search_field_and_clear_wrap():
    """The search field and its clear button are a row of two: Right on the field goes to the
    button, Right on the button back to the field, Left the other way round."""
    controls = _controls('Home.xml')
    field, clear = controls['9750'], controls['9776']
    assert [(a.get('condition') or '', a.text) for a in field.findall('onleft')] == \
        [('Control.IsVisible(9776)', '9776'), ('', 'noop')]
    assert [(a.get('condition') or '', a.text) for a in field.findall('onright')] == \
        [('Control.IsVisible(9776)', '9776'), ('', 'noop')]
    assert [a.text for a in clear.findall('onleft')] == ['9750']
    assert [a.text for a in clear.findall('onright')] == ['9750']
