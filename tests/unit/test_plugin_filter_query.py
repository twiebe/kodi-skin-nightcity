"""The filter of a plugin's list (scripts/nightcity.py plugin_filter): a plugin that can filter
itself names its groups and values in container properties (docs/plugin-filter.md), the skin
builds the plugin's URL of a choice. No add-on is named: the properties are the only signal."""
import importlib.util
import pathlib
import urllib.parse
import xml.etree.ElementTree as ET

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
    (9, 'Duration(mins)', 'bar_runtime'), (40, 'DateAdded', 'bar_date'), (41, 'LastPlayed', 'bar_date')])
def test_the_video_bar_names_the_groups_of_these_sorts(method, label, group):
    """Container.SortMethod(id) is Kodi's SortBy: none (a plugin's own order, which has no sort
    label: the letter of the label), label, title, sort title, year, rating, time, date added, last
    played. Any other sort goes by pages."""
    assert nightcity.VIDEO_BAR_SORTS[method] == (label, getattr(nightcity, group))
    assert 42 not in nightcity.VIDEO_BAR_SORTS  # the play count


@pytest.mark.parametrize('region,order', [('%d/%m/%Y', 'dmy'), ('%m/%d/%Y', 'mdy'), ('%Y-%m-%d', 'ymd'),
                                          ('%#d.%#m.%y', 'dmy'), ('D.M.YYYY', 'dmy'), ('', '')])
def test_the_order_of_a_languages_date(region, order):
    assert nightcity.bar_date_order(region) == order


@pytest.mark.parametrize('value,order,month', [
    ('04.11.2026', 'dmy', 'Nov 26'), ('11/04/2026', 'mdy', 'Nov 26'), ('2026-11-04', 'ymd', 'Nov 26'),
    ('4. 2. 26', 'dmy', 'Feb 26'), ('', 'dmy', 'none'), ('04.11.2026', '', 'none'), ('4 Nov 2026', 'dmy', 'none')])
def test_the_month_of_a_languages_date(value, order, month):
    assert nightcity.bar_local_month(value, order) == month


def test_the_pages_of_a_list():
    assert nightcity.bar_pages(5, 2) == ['1/3', '1/3', '2/3', '2/3', '3/3']
    assert nightcity.bar_pages(0, 2) == []


class _Home(dict):
    setProperty = dict.__setitem__

    def clearProperty(self, name):
        self.pop(name, None)


@pytest.mark.parametrize('keys,page,groups', [
    (['A', 'B', 'C', 'C'], 2, [('A', 0), ('B', 1), ('C', 2)]),  # the sort's own groups come first
    ([None] * 5, 2, [('1/3', 0), ('2/3', 2), ('3/3', 4)]),
    (['A', 'A', 'B'], 2, [('1/2', 0), ('2/2', 2)]),  # two letters are too few
    ([None] * 2, 2, []),  # all on one page: nowhere to go
    ([None] * 5, None, []),  # the library and the music have no pages
])
def test_a_list_without_groups_goes_by_pages(monkeypatch, keys, page, groups):
    home = _Home()
    monkeypatch.setattr(nightcity, '_home', lambda: home)
    bar = nightcity.LibBar(0, 0, '', lambda: 50, lambda: list(keys), page=page and (lambda: page))
    bar.prepare()
    assert bar.groups == groups
    assert ('nc.lib.bar' in home) == bool(groups)


def test_the_page_sizes_are_those_of_the_views():
    """Kodi's whole rows on a page, times the columns, from MyVideoNav.xml."""
    root = ET.parse(str(ROOT / '1080i' / 'MyVideoNav.xml')).getroot()
    for (cid, special), size in nightcity.VIDEO_PAGES.items():
        view = root.find(".//control[@id='{}']".format(cid))
        layout = view.findall('focusedlayout')[0 if special else -1]
        rows = (int(view.findtext('height')) - int(layout.get('height'))) // int(layout.get('height')) + 1
        columns = int(view.findtext('width')) // int(layout.get('width')) if view.get('type') == 'panel' else 1
        assert rows * columns == size, (cid, special)


def test_a_filter_opens_as_a_step_of_its_own():
    """No replace: Kodi would build the history from the URL's path (browse/c1/, browse/), no
    folders of the plugin, and Back would leave the window (docs/plugin-filter.md)."""
    assert nightcity.PLUGIN_FILTER_UPDATE.format(BASE + '?genre=Drama') == 'Container.Update({}?genre=Drama)'.format(BASE)
    source = (ROOT / 'scripts' / 'nightcity.py').read_text(encoding='utf-8')
    for name in ('_plugin_filter_apply', '_music_plugin_filter'):
        body = source.split('def {}('.format(name), 1)[1].split('\ndef ', 1)[0]
        assert 'PLUGIN_FILTER_UPDATE' in body and 'replace' not in body, name
