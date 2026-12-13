"""scripts/listorder.py: a list of another add-on in an order of the skin's (crew: writing,
directing and producing first)."""
import importlib.util
import pathlib
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location('listorder', ROOT / 'scripts' / 'listorder.py')
listorder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(listorder)


def person(name, role, department):
    return {'label': name, 'customproperties': {'role': role, 'department': department}}


def names(items):
    return [i['label'] for i in items]


def test_crew_puts_writing_then_directing_then_producing_first():
    items = [
        person('Grip', 'Key Grip', 'Crew'),
        person('Exec', 'Executive Producer', 'Production'),
        person('Prod', 'Producer', 'Production'),
        person('Dir', 'Director', 'Directing'),
        person('Assoc', 'Associate Producer', 'Production'),
        person('Writer', 'Screenplay', 'Writing'),
        person('CoDir', 'Co-Director', 'Directing'),
    ]
    assert names(listorder.order_items('crew', items)) == [
        'Writer', 'Dir', 'CoDir', 'Prod', 'Exec', 'Assoc', 'Grip']


def test_crew_ranks_a_person_by_the_highest_of_their_jobs():
    items = [
        person('Joel', 'Producer', 'Production'),
        person('Lana', 'Executive Producer / Director', 'Production'),
    ]
    assert names(listorder.order_items('crew', items)) == ['Lana', 'Joel']


def test_crew_sorts_the_rest_by_department_then_job_then_name():
    items = [
        person('Zed', 'Editor', 'Editing'),
        person('Bea', 'Director of Photography', 'Camera'),
        person('Al', 'Camera Operator', 'Camera'),
        person('Cy', 'Camera Operator', 'Camera'),
        person('Ann', 'First Assistant Director', 'Directing'),
        person('Odd', 'Something', 'Unknown Department'),
    ]
    assert names(listorder.order_items('crew', items)) == ['Ann', 'Al', 'Cy', 'Bea', 'Zed', 'Odd']


def test_an_unknown_order_keeps_the_list_as_it_is():
    items = [person('B', 'Key Grip', 'Crew'), person('A', 'Director', 'Directing')]
    assert names(listorder.order_items('nonsense', items)) == ['B', 'A']


def test_items_without_role_or_department_go_last_in_their_order():
    items = [{'label': 'Bare'}, person('Dir', 'Director', 'Directing')]
    assert names(listorder.order_items('crew', items)) == ['Dir', 'Bare']


def test_parse_takes_the_order_and_the_list_path():
    path = 'plugin://plugin.video.themoviedb.helper/?info=crew&tmdb_type=movie&tmdb_id=603'
    query = '?' + urllib.parse.urlencode({'order': 'crew', 'path': path})
    assert listorder.parse(query) == ('crew', path)


def test_parse_takes_a_raw_path_as_it_is_when_it_comes_last():
    # the skin cannot url-encode a path it builds from infolabels: it puts it last, raw
    path = ('plugin://plugin.video.themoviedb.helper/?info=crew&tmdb_type=tv&query=Breaking Bad'
            '&season=1&episode=2&nextpage=false&cacheonly=true')
    assert listorder.parse('?order=crew&path=' + path) == ('crew', path)


def test_parse_without_a_path_gives_none():
    assert listorder.parse('?order=crew') == ('crew', None)
