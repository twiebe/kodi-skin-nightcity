"""A list without items takes no focus: Kodi's container refuses it (CGUIBaseContainer::CanFocus),
yet `SetFocus(id,pos,absolute)` hands it the focus all the same (CGUIWindow::OnMessage
GUI_MSG_SETFOCUS falls back to the control itself), and the focus is lost: no key moves it.

So every action that sets the focus on a position of a container holds on its items
(`Integer.IsGreater(Container(id).NumItems,0)` in its condition), or a later action of the same
kind moves the focus on in any case (the tour's pages before its button), or the container's
items are fixed (static content, the focused item and those before it without visible conditions). Where the condition fails nothing
runs and the focus stays where it is (the buttons under an empty list)."""
import re

import pytest

from conftest import window_files
from navigation import load

CONTAINERS = {'list', 'panel', 'wraplist', 'fixedlist'}
SETFOCUS = re.compile(r'SetFocus\((\d+),(\d*)')
FOCUS_MOVE = re.compile(r'(\d+|SetFocus\(\d+\))$')


def _fixed(container, position):
    content = container.find('content')
    if content is None or (content.text or '').strip():
        return False
    items = content.findall('item')
    return bool(items) and position and all(i.find('visible') is None for i in items[:int(position) + 1])


def _unguarded(name):
    window = load(name)
    containers = {c.get('id'): c for c in window.iter('control') if c.get('type') in CONTAINERS and c.get('id')}
    found = []
    for el in window.iter():
        kinds = [a for a in el if a.tag.startswith('on') and a.text]
        for i, act in enumerate(kinds):
            m = SETFOCUS.match(act.text.strip())
            if not m or m.group(1) not in containers:
                continue
            cid = m.group(1)
            if 'Integer.IsGreater(Container({}).NumItems,0)'.format(cid) in (act.get('condition') or ''):
                continue
            if any(b.tag == act.tag and not b.get('condition') and FOCUS_MOVE.match(b.text.strip())
                   for b in kinds[i + 1:]):
                continue
            if _fixed(containers[cid], m.group(2)):
                continue
            found.append((el.get('id') or el.tag, act.tag, act.text.strip()))
    return found


@pytest.mark.parametrize('name', window_files())
def test_setfocus_on_a_position_holds_on_items(name):
    assert _unguarded(name) == []
