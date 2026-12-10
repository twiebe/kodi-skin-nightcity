"""Back in a plugin's folders that filter themselves (docs/plugin-filter.md), with Kodi's parent
folder item hidden, the folder opened as a favourite does it (ActivateWindow(Videos,...,return)).
The fake add-on's lib/movies sits at a path whose parent (lib/) is no folder, as Jellybear's
browse/<cid>/<id>: a filter must not make Kodi rebuild the history from that path, or Back
leaves the window and there is no way up."""
import urllib.parse

import pytest

from conftest import action, builtin, info, rpc, wait_for
from test_plugin_filter import ROOT_URL, COLUMN_FILTER, _count_is, _group, _open, _tick, addon, clean  # noqa: F401

pytestmark = pytest.mark.e2e

LIB = ROOT_URL + 'lib/movies'
PARENT_ITEMS = 'filelists.showparentdiritems'


@pytest.fixture
def no_parent_items(clean):
    was = rpc('Settings.GetSettingValue', {'setting': PARENT_ITEMS})['value']
    rpc('Settings.SetSettingValue', {'setting': PARENT_ITEMS, 'value': False})
    yield
    rpc('Settings.SetSettingValue', {'setting': PARENT_ITEMS, 'value': was})


def _path_is(path):
    wait_for('String.IsEqual(Container.FolderPath,{}) + !Container.IsUpdating'.format(path), timeout=15)


def _into(label):
    builtin('SetFocus(50,0,absolute)')
    for _ in range(int(info('Container(50).NumItems')['Container(50).NumItems']) + 1):
        if info('ListItem.Label')['ListItem.Label'] == label:
            break
        action('down', delay=0.3)
    wait_for('String.IsEqual(ListItem.Label,{})'.format(label))
    action('select')


def _filter(group, value):
    builtin('SetFocus({})'.format(COLUMN_FILTER))
    wait_for('Control.HasFocus({})'.format(COLUMN_FILTER))
    action('select')
    wait_for('Window.IsActive(selectdialog) + Integer.IsEqual(Container(6).NumItems,4)', timeout=10)
    _group(group)
    action('select')
    wait_for('Window.IsActive(selectdialog) + Control.IsVisible(3)')
    _tick(value)
    wait_for('Window.IsActive(selectdialog) + Control.IsVisible(6)')
    action('back')
    wait_for('!Window.IsActive(selectdialog)')


def _back_to(path):
    builtin('SetFocus(50)')
    action('back')
    _path_is(path)


def test_back_steps_out_of_a_filtered_empty_folder(no_parent_items):
    _open('Videos', ROOT_URL, 5)
    _into('lib movies')
    _path_is(LIB)
    _count_is(6)
    _filter(1, 2)  # genre: Drama
    drama = LIB + '?' + urllib.parse.urlencode({'genre': 'Drama'})
    _path_is(drama)
    _count_is(2)
    _filter(2, 3)  # resolution: SD, no Drama is: an empty folder
    _count_is(0)
    _back_to(drama)
    _back_to(LIB)
    _back_to(ROOT_URL)
    action('back')
    wait_for('Window.IsActive(home)', timeout=10)


def test_the_favourite_opens_where_it_was_left_and_back_still_goes_up(no_parent_items):
    """Kodi's ",return": a window opened again on a folder it is still below keeps that folder
    (CGUIMediaWindow); Back from there must reach the favourite's folder."""
    _open('Videos', ROOT_URL, 5)
    _into('lib movies')
    _path_is(LIB)
    _filter(1, 2)
    drama = LIB + '?' + urllib.parse.urlencode({'genre': 'Drama'})
    _path_is(drama)
    builtin('ActivateWindow(home)')
    wait_for('Window.IsActive(home)')
    builtin('ActivateWindow(Videos,{},return)'.format(ROOT_URL))
    _path_is(drama)
    _back_to(LIB)
    _back_to(ROOT_URL)


def _escape_to(path):
    builtin('SetFocus(50)')
    rpc('Input.ButtonEvent', {'button': 'escape', 'keymap': 'KB'})
    _path_is(path)


def test_escape_goes_up_as_back_does(no_parent_items):
    """A remote whose back key sends escape (PreviousMenu): one folder up, not out of the window
    from any folder; at the favourite's folder out."""
    _open('Videos', ROOT_URL, 5)
    _into('lib movies')
    _path_is(LIB)
    _escape_to(ROOT_URL)
    rpc('Input.ButtonEvent', {'button': 'escape', 'keymap': 'KB'})
    wait_for('Window.IsActive(home)', timeout=10)
