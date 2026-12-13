"""A list of another add-on in an order of the skin's: the skin calls

    plugin://skin.nightcity/?order=crew&path=<the add-on's list path, url-encoded>

and gets the same items back, sorted. TMDb Helper lists a title's crew in no order, so the
writers, directors and producers are somewhere in the middle of the grips and drivers.

The items come through JSON-RPC (Files.GetDirectory with customproperties, Kodi 20 or later):
label, art, path and every property stay; label2, which JSON-RPC does not give, is set from the
property the order names (crew: role). Kept small on purpose: Kodi starts it as a plugin for
every list it serves, so it imports no more than it needs.
"""
import json
import sys
import urllib.parse

# Jobs listed first, one tuple per rank: writers, directors, then producers by seniority
CREW_RANKS = (
    (
        'Writer', 'Screenplay', 'Teleplay', 'Story', 'Original Story', 'Novel', 'Author',
        'Book', 'Short Story', 'Comic Book', 'Graphic Novel', 'Characters', 'Theatre Play',
        'Musical', 'Original Concept', 'Idea', 'Adaptation', 'Co-Writer', 'Creator',
        'Original Series Creator'),
    ('Director',),
    ('Co-Director',),
    ('Producer',),
    ('Executive Producer',),
    (
        'Co-Producer', 'Co-Executive Producer', 'Associate Producer', 'Line Producer',
        'Supervising Producer', 'Consulting Producer', 'Coordinating Producer'),
)
CREW_RANK = {job: rank for rank, jobs in enumerate(CREW_RANKS) for job in jobs}

# Everyone else by department, then job
CREW_DEPARTMENTS = (
    'Directing', 'Writing', 'Production', 'Camera', 'Editing', 'Sound', 'Art',
    'Costume & Make-Up', 'Visual Effects', 'Lighting', 'Crew',
)
CREW_DEPARTMENT = {department: rank for rank, department in enumerate(CREW_DEPARTMENTS)}

LAST = 99


def _crew_job_key(job, department):
    if job in CREW_RANK:
        return (CREW_RANK[job], 0, '')
    return (LAST, CREW_DEPARTMENT.get(department, LAST), job.lower())


def crew_key(item):
    """A person with several jobs ("Director / Writer") goes by the highest of them."""
    properties = item.get('customproperties') or {}
    department = properties.get('department') or ''
    jobs = [job.strip() for job in (properties.get('role') or '').split(' / ') if job.strip()]
    best = min((_crew_job_key(job, department) for job in jobs), default=(LAST, LAST + 1, ''))
    return best, (item.get('label') or '').lower()


# order name: (sort key, property shown as label2)
ORDERS = {
    'crew': (crew_key, 'role'),
}


def order_items(order, items):
    """The items in the order named; an unknown order keeps them as they are."""
    if order not in ORDERS:
        return list(items)
    return sorted(items, key=ORDERS[order][0])


def parse(query):
    """(order, path) of the plugin call's query string. The path comes last: the skin builds it
    from infolabels and cannot url-encode it, so everything after path= is the path, raw, unless
    it was encoded (plugin%3A...)."""
    query = query.lstrip('?')
    head, _, path = query.partition('path=')
    params = urllib.parse.parse_qs(head)
    if path.startswith('plugin%3A'):
        path = urllib.parse.unquote(path)
    return (params.get('order') or [None])[0], path or None


def get_directory(path):
    import xbmc
    request = {
        'jsonrpc': '2.0', 'id': 1, 'method': 'Files.GetDirectory',
        'params': {'directory': path, 'media': 'video', 'properties': ['art', 'customproperties']},
    }
    response = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
    if 'error' in response:
        xbmc.log('Nightcity listorder: {} failed: {}'.format(path, response['error']), xbmc.LOGWARNING)
        return None
    return response.get('result', {}).get('files') or []


def list_item(item, label2_property):
    import xbmcgui
    properties = item.get('customproperties') or {}
    li = xbmcgui.ListItem(item.get('label') or '', properties.get(label2_property) or '',
                          path=item.get('file') or '', offscreen=True)
    li.setArt(item.get('art') or {})
    li.setProperties(properties)
    return li


def main(argv):
    import xbmcplugin
    handle = int(argv[1])
    order, path = parse(argv[2] if len(argv) > 2 else '')
    items = get_directory(path) if path else None
    if items is None:
        xbmcplugin.endOfDirectory(handle, succeeded=False, cacheToDisc=False)
        return
    label2 = ORDERS.get(order, (None, None))[1]
    xbmcplugin.addDirectoryItems(handle, [
        (item.get('file') or '', list_item(item, label2), item.get('filetype') == 'directory')
        for item in order_items(order, items)])
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)


if __name__ == '__main__':
    main(sys.argv)
