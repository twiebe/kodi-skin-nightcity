"""The filter of a plugin's list (scripts/nightcity.py plugin_filter): a plugin that can filter
itself names its groups and values in container properties (docs/plugin-filter.md), the skin
builds the plugin's URL of a choice. No add-on is named: the properties are the only signal."""
import importlib.util
import pathlib
import urllib.parse

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location('nightcity', ROOT / 'scripts' / 'nightcity.py')
nightcity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nightcity)

BASE = 'plugin://plugin.video.example/browse/c1/f1'


def test_groups_in_the_dialogs_order_unknown_ones_left_out():
    assert nightcity.plugin_filter_groups('studio,res,watched,colour,genre') == ['watched', 'genre', 'res', 'studio']
    assert nightcity.plugin_filter_groups(' genre , hdr ') == ['genre', 'hdr']
    assert nightcity.plugin_filter_groups('') == []


def test_values_of_a_free_group():
    assert nightcity.plugin_filter_values('Drama|Crime||Sci-Fi & Fantasy') == ['Drama', 'Crime', 'Sci-Fi & Fantasy']
    assert nightcity.plugin_filter_values('') == []


def test_the_active_query_is_the_choice():
    groups = ['watched', 'genre', 'res', 'studio']
    active = 'watched=unwatched&genre=Drama&genre=Sci-Fi+%26+Fantasy&res=2160&res=4k&hdr=dolbyvision'
    # a value the group does not know is left out, so is a group the folder does not offer
    assert nightcity.plugin_filter_load(active, groups) == {
        'watched': ['unwatched'], 'genre': ['Drama', 'Sci-Fi & Fantasy'], 'res': ['2160']}
    assert nightcity.plugin_filter_load('', groups) == {}


def test_a_choice_is_one_parameter_per_value_in_the_dialogs_order():
    groups = ['watched', 'genre', 'res', 'hdr', 'audio', 'channels', 'studio']
    choice = {'studio': ['A24'], 'res': ['2160', '1080'], 'genre': ['Sci-Fi & Fantasy'], 'watched': ['unwatched']}
    query = nightcity.plugin_filter_query(groups, choice)
    assert urllib.parse.parse_qsl(query) == [('watched', 'unwatched'), ('genre', 'Sci-Fi & Fantasy'),
                                             ('res', '2160'), ('res', '1080'), ('studio', 'A24')]


def test_watched_and_unwatched_together_filter_nothing():
    assert nightcity.plugin_filter_query(['watched'], {'watched': ['unwatched', 'watched']}) == ''


def test_nothing_chosen_is_the_plain_folder():
    assert nightcity.plugin_filter_query(['genre'], {}) == ''
    assert nightcity.plugin_filter_url(BASE, '') == BASE


def test_the_url_of_a_choice():
    assert nightcity.plugin_filter_url(BASE, 'res=2160') == BASE + '?res=2160'
    assert nightcity.plugin_filter_url(BASE + '?sort=x', 'res=2160') == BASE + '?sort=x&res=2160'


def test_the_label_names_the_choice_like_the_librarys():
    groups = ['genre', 'res', 'channels']
    choice = {'res': ['2160'], 'genre': ['Drama', 'Crime'], 'channels': ['8']}
    assert nightcity.plugin_filter_label(groups, choice) == 'Drama, Crime  ·  4K  ·  7.1'
    assert nightcity.plugin_filter_label(groups, {}) == ''


@pytest.mark.parametrize('method,label,group', [
    (0, 'Label', 'bar_letter'), (1, 'SortLetter', 'bar_letter'), (7, 'SortLetter', 'bar_letter'),
    (29, 'SortLetter', 'bar_letter'), (16, 'Year', 'bar_year'), (17, 'Rating', 'bar_rating'),
    (9, 'Duration(mins)', 'bar_runtime')])
def test_the_video_bar_names_the_groups_of_these_sorts(method, label, group):
    """Container.SortMethod(id) is Kodi's SortBy: none (a plugin's own order, which has no sort
    label: the letter of the label), label, title, sort title, year, rating, time. Any other sort
    has no groups to name."""
    assert nightcity.VIDEO_BAR_SORTS[method] == (label, getattr(nightcity, group))
    assert 40 not in nightcity.VIDEO_BAR_SORTS  # the added date: a plugin's has no database row to ask


def test_a_filter_opens_as_a_step_of_its_own():
    """No replace: Kodi would build the history from the URL's path (browse/c1/, browse/), no
    folders of the plugin, and Back would leave the window (docs/plugin-filter.md)."""
    assert nightcity.PLUGIN_FILTER_UPDATE.format(BASE + '?genre=Drama') == 'Container.Update({}?genre=Drama)'.format(BASE)
    source = (ROOT / 'scripts' / 'nightcity.py').read_text(encoding='utf-8')
    for name in ('_plugin_filter_apply', '_music_plugin_filter'):
        body = source.split('def {}('.format(name), 1)[1].split('\ndef ', 1)[0]
        assert 'PLUGIN_FILTER_UPDATE' in body and 'replace' not in body, name
