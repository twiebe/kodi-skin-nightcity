"""A card without a picture (a favourite whose thumbnail was set to none) shows a symbol in the
accent, a folder or play, and its name (CardExtras), not an empty card."""
import time

import pytest

from conftest import builtin, builtins, info, rpc, screenshot, wait_for

pytestmark = pytest.mark.e2e

FAVOURITES = (
    {'title': 'Neon folder', 'type': 'window', 'window': 'videos', 'windowparameter': 'videodb://movies/titles/'},
    {'title': 'Neon script', 'type': 'script', 'path': 'script.nightcity.none'},
    # Choose thumbnail > No thumb stores this (FavouritesUtils.cpp)
    {'title': 'Neon none', 'type': 'window', 'window': 'videos', 'windowparameter': 'videodb://tvshows/titles/',
     'thumbnail': 'thumb://None'},
)


def reset():
    builtins('Skin.Reset(nc.home.slot4)', 'Skin.Reset(nc.home.slot4.style)')


@pytest.fixture
def favourites(home):
    before = rpc('Favourites.GetFavourites')['favourites'] or []
    for fav in FAVOURITES:
        if not any(f['title'] == fav['title'] for f in before):
            rpc('Favourites.AddFavourite', fav)
    reset()
    yield
    for fav in FAVOURITES:  # AddFavourite of one that is there takes it out
        rpc('Favourites.AddFavourite', fav)
    reset()
    builtin('ReplaceWindow(Home)')


def show_row():
    builtin('Skin.SetString(nc.home.slot4,favourites)')
    builtin('ActivateWindow(SkinSettings)')
    wait_for('Window.IsActive(skinsettings)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    wait_for('Integer.IsGreater(Container(9204).NumItems,1)', timeout=15)


def item(n, label):
    key = 'Container(9204).ListItemAbsolute({}).{}'.format(n, label)
    return info(key)[key]


def test_favourites_without_a_thumbnail_show_a_symbol_and_their_name(favourites):
    show_row()
    labels = [item(n, 'Label') for n in range(int(info('Container(9204).NumItems')['Container(9204).NumItems']))]
    folder = labels.index('Neon folder')
    assert item(folder, 'Art(thumb)') == '' and item(folder, 'Art(poster)') == ''
    builtin('SetFocus(9204,{},absolute)'.format(folder))
    wait_for('Control.HasFocus(9204) + String.IsEqual(Container(9204).ListItem.Label,Neon folder)')
    time.sleep(1)
    screenshot('noart-favourites')
    # a favourite that opens a window gets the folder, one that runs something play
    path = item(folder, 'FolderPath')
    assert path.startswith('favourites://ActivateWindow'), path
    builtin('SetFocus(9204,{},absolute)'.format(labels.index('Neon script')))
    wait_for('String.IsEqual(Container(9204).ListItem.Label,Neon script)')
    assert not item(labels.index('Neon script'), 'FolderPath').startswith('favourites://ActivateWindow')
    none = labels.index('Neon none')
    assert item(none, 'Art(thumb)') == 'thumb://None'
    builtin('SetFocus(9204,{},absolute)'.format(none))
    wait_for('String.IsEqual(Container(9204).ListItem.Label,Neon none)')
    time.sleep(1)
    screenshot('noart-favourites-none')
